import fcntl
import json
import os
import shutil
import subprocess
import tempfile
import time
import tomllib
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ops_gate.approval import Refused, spend, verify_table
from ops_gate.gate import replaced
from ops_gate.sudoers import sudoers
from ops_gate.table import Table, TableError, checked_table, load_table

VISUDO = "/usr/sbin/visudo"
TIMEOUT_SECONDS = 20
HOST_PLACEHOLDER = "{host}"
HTTPS = "https://"

Log = Callable[[str], None]


def placed(content: str, target: Path, mode: int, group: str) -> Path:
    written = Path(tempfile.mkstemp(dir=target.parent, prefix=f".{target.name}.")[1])
    written.write_text(content, encoding="utf-8")
    written.chmod(mode)
    shutil.chown(written, "root", group)
    return written


def installed(text: str, table_path: Path, sudoers_dir: Path) -> None:
    try:
        table = checked_table(tomllib.loads(text))
    except (tomllib.TOMLDecodeError, TableError, KeyError) as error:
        raise Refused(f"the signed table is not valid: {error}") from error
    target = sudoers_dir / table["user"]
    staged = placed(text, table_path, 0o640, table["user"])
    rules = placed(sudoers(table), target.with_name(f"{target.name}-new"), 0o440, "root")
    if subprocess.run([VISUDO, "--check", "--quiet", f"--file={rules}"], check=False).returncode != 0:  # noqa: S603
        staged.unlink()
        rules.unlink()
        raise Refused("visudo rejected the generated sudoers drop-in")
    os.replace(rules, target)
    os.replace(staged, table_path)


def waiting(url: str, host: str) -> list[dict[str, Any]]:
    if not url.startswith(HTTPS) or HOST_PLACEHOLDER not in url:
        raise ValueError(f"The approvals URL {url} is not https or lacks {HOST_PLACEHOLDER}")
    with urllib.request.urlopen(url.replace(HOST_PLACEHOLDER, host), timeout=TIMEOUT_SECONDS) as response:  # noqa: S310
        found: list[dict[str, Any]] = json.loads(response.read())
    return found


def update(table_path: Path, host: str, key: bytes, url: str, state: Path, sudoers_dir: Path, log: Log) -> None:
    current: Table = load_table(table_path)
    with state.with_suffix(".lock").open("a", encoding="utf-8") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        used: dict[str, int] = json.loads(state.read_text(encoding="utf-8"))
        for approval in waiting(url, host):
            now = int(time.time())
            try:
                text = verify_table(key, current["purpose"], host, approval, now, current["approval_seconds"])
                spend(approval["nonce"], approval["expiry"], now, used)
                replaced(state, json.dumps(used))
                installed(text, table_path, sudoers_dir)
            except Refused as refused:
                log(f"refused an approval: {refused}")
                continue
            log(f"installed the table of {approval['commit']} ({approval['digest']})")
