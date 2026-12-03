import fcntl
import json
import re
import subprocess
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ops_gate.approval import APPROVAL, Refused, spend, verify_run
from ops_gate.table import PLACEHOLDER, Table

SUDO = ["/usr/bin/sudo", "--non-interactive", "--"]
TIMED_OUT = 124
LONGEST_COMMAND = 512
PRIVATE = 0o600
WORD = re.compile(r"[A-Za-z0-9._:=@-]+")
INTEGER = re.compile(r"[0-9]{1,6}")
COLOR = re.compile(r"\x1b\[[0-9;]*m")

Runner = Callable[[list[str], int], tuple[int, str]]


@dataclass(slots=True, frozen=True)
class Call:
    verb: str
    words: tuple[str, ...]
    values: dict[str, str]
    token: str | None


def words_of(command: str) -> list[str]:
    if len(command) > LONGEST_COMMAND:
        raise Refused("the command is too long")
    words = command.split(" ")
    if not all(WORD.fullmatch(word) for word in words):
        raise Refused("a command is plain words separated by single spaces")
    return words


def valid(table: Table, name: str, value: str, apps: Callable[[], set[str]]) -> bool:
    rule, listed = table["arguments"][name], table["apps"]
    match rule["kind"]:
        case "integer":
            return bool(INTEGER.fullmatch(value)) and rule["minimum"] <= int(value) <= rule["maximum"]
        case "choice":
            return value in rule["values"]
        case "app":
            return value in apps()
        case "restartable-app":
            return value in apps() and value not in listed["never"] + listed["guarded"]
        case _:
            return value in apps() and value in listed["guarded"]


def checked(table: Table, words: list[str], apps: Callable[[], set[str]]) -> Call:
    verb, given = words[0], words[1:]
    if verb not in table["verbs"]:
        raise Refused(f"{verb} is not a verb of this gate")
    entry = table["verbs"][verb]
    token = given.pop() if given and given[-1].startswith(APPROVAL) else None
    if (entry["class"] == "approval") != (token is not None):
        raise Refused(f"{verb} {'needs' if entry['class'] == 'approval' else 'takes no'} approval")
    if len(given) != len(entry["arguments"]):
        raise Refused(f"{verb} takes {len(entry['arguments'])} arguments")
    for name, value in zip(entry["arguments"], given, strict=True):
        if not valid(table, name, value, apps):
            raise Refused(f"{value} is not a valid {name}")
    return Call(verb, (verb, *given), dict(zip(entry["arguments"], given, strict=True)), token)


def limited(table: Table, verb: str, now: int, calls: dict[str, list[int]]) -> None:
    name = table["verbs"][verb]["limit"]
    limit = table["limits"][name]
    recent = [stamp for stamp in calls[name] if stamp > now - limit["seconds"]] if name in calls else []
    if len(recent) >= limit["calls"]:
        raise Refused(f"{name} are limited to {limit['calls']} per {limit['seconds']} seconds on this host")
    calls[name] = [*recent, now]


def replaced(path: Path, content: str) -> None:
    written = path.with_name(f".{path.name}.new")
    written.touch(mode=PRIVATE)
    written.write_text(content, encoding="utf-8")
    written.replace(path)


@contextmanager
def locked(path: Path) -> Iterator[Any]:
    with path.with_suffix(".lock").open("a", encoding="utf-8") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        state = json.loads(path.read_text(encoding="utf-8"))
        yield state
        replaced(path, json.dumps(state))


def tail(output: str, characters: int) -> str:
    return output if len(output) <= characters else output[-characters:].partition("\n")[2]


def executed(table: Table, call: Call, run: Runner) -> tuple[int, str]:
    worst, shown = 0, list[str]()
    for step in table["verbs"][call.verb]["steps"]:
        command = [PLACEHOLDER.sub(lambda found: call.values[found[1]], token) for token in step]
        code, output = run([*SUDO, *command], table["step_seconds"])
        worst = max(worst, code)
        shown.append(f"$ {' '.join(command)}\n{tail(COLOR.sub('', output), table['output_characters'])}")
    return worst, "\n".join(shown)


def host_apps(table: Table, run: Runner) -> set[str]:
    code, output = run([*SUDO, *table["apps"]["list"]], table["step_seconds"])
    if code != 0:
        raise RuntimeError(f"The app listing failed: {output}")
    lines = (line.strip() for line in output.splitlines())
    return {line for line in lines if line and not line.startswith(table["apps"]["header"])}


def gate(table: Table, host: str, key: bytes, command: str, state: Path, run: Runner) -> tuple[int, str]:
    call = checked(table, words_of(command), lambda: host_apps(table, run))
    now = int(time.time())
    with locked(state) as kept:
        if call.token is not None:
            approved = (table["purpose"], host, call.words, call.token, now, table["approval_seconds"])
            spend(*verify_run(key, *approved), now, kept["used"])
        limited(table, call.verb, now, kept["calls"])
    return executed(table, call, run)


def subprocess_run(command: list[str], seconds: int) -> tuple[int, str]:
    try:
        # the argv is a fixed step of the checked table, never a shell
        done = subprocess.run(command, capture_output=True, text=True, timeout=seconds, check=False)  # noqa: S603
    except subprocess.TimeoutExpired:
        return TIMED_OUT, f"timed out after {seconds} seconds"
    return done.returncode, done.stdout + done.stderr
