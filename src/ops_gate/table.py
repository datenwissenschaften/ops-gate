import re
import tomllib
from pathlib import Path
from typing import Any

Table = dict[str, Any]

SETTINGS = (
    "user",
    "purpose",
    "programs",
    "hosts",
    "approval_seconds",
    "output_characters",
    "step_seconds",
    "apps",
    "limits",
    "arguments",
    "verbs",
)
APP_SETTINGS = ("list", "header", "pattern", "never", "guarded")
CLASSES = frozenset({"read", "repair", "approval"})
KINDS = frozenset({"integer", "choice", "app", "restartable-app", "guarded-app"})
PLACEHOLDER = re.compile(r"\{(\w+)\}")


class TableError(ValueError):
    pass


def load_table(path: Path) -> Table:
    return checked_table(tomllib.loads(path.read_text(encoding="utf-8")))


def checked_table(table: Table) -> Table:
    missing = [name for name in SETTINGS if name not in table]
    if missing:
        raise TableError(f"the table lacks {', '.join(missing)}")
    missing = [f"apps.{name}" for name in APP_SETTINGS if name not in table["apps"]]
    if missing:
        raise TableError(f"the table lacks {', '.join(missing)}")
    for name, rule in table["arguments"].items():
        if rule["kind"] not in KINDS:
            raise TableError(f"the argument {name} has the unknown kind {rule['kind']}")
    for verb, entry in table["verbs"].items():
        checked_verb(table, verb, entry)
    allowed_steps(table)
    return table


def checked_verb(table: Table, verb: str, entry: Table) -> None:
    if entry["class"] not in CLASSES:
        raise TableError(f"{verb} has the unknown class {entry['class']}")
    if entry["limit"] not in table["limits"]:
        raise TableError(f"{verb} names the unknown limit {entry['limit']}")
    for name in entry["arguments"]:
        if name not in table["arguments"]:
            raise TableError(f"{verb} names the unknown argument {name}")
    used = {found for step in entry["steps"] for token in step for found in PLACEHOLDER.findall(token)}
    if not used <= set(entry["arguments"]):
        raise TableError(f"{verb} fills {', '.join(sorted(used - set(entry['arguments'])))} it does not take")


def allowed_steps(table: Table) -> list[list[str]]:
    steps = [table["apps"]["list"], *(step for entry in table["verbs"].values() for step in entry["steps"])]
    for step in steps:
        if step[0] not in table["programs"]:
            raise TableError(f"{step[0]} is not a program the ops gate runs")
    return steps
