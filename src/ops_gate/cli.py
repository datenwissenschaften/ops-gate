import argparse
import os
import sys
import syslog
import time
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from ops_gate.approval import Refused, sign_run
from ops_gate.gate import LONGEST_COMMAND, gate, subprocess_run
from ops_gate.sudoers import sudoers
from ops_gate.table import TableError, load_table
from ops_gate.updater import update

CONFIG = Path("/etc/ops-gate")
TABLE = CONFIG / "verbs.toml"
HOST = CONFIG / "host"
APPROVER_KEY = CONFIG / "approver.pub"
APPROVALS_URL = CONFIG / "approvals-url"
STATE = Path("/var/lib/ops-gate/state.json")
UPDATER_STATE = Path("/var/lib/ops-updater/used.json")
SUDOERS_DIR = Path("/etc/sudoers.d")
REFUSED = 2
PRIVATE = 0o600


def setting(path: Path) -> str:
    return path.read_text(encoding="utf-8").strip()


def refusal(reason: str, command: str) -> int:
    syslog.syslog(syslog.LOG_WARNING, f"refused {command[:LONGEST_COMMAND]!r}: {reason}")
    print(f"refused: {reason}", file=sys.stderr)
    return REFUSED


def serve() -> int:
    syslog.openlog("ops-gate", syslog.LOG_PID, syslog.LOG_AUTH)
    if "SSH_ORIGINAL_COMMAND" not in os.environ:
        return refusal("no command given", "")
    command = os.environ["SSH_ORIGINAL_COMMAND"]
    try:
        table = load_table(TABLE)
        code, output = gate(table, setting(HOST), bytes.fromhex(setting(APPROVER_KEY)), command, STATE, subprocess_run)
    except (Refused, TableError) as refused:
        return refusal(str(refused), command)
    syslog.syslog(syslog.LOG_NOTICE, f"ran {command.split(' approval=')[0]!r}: exit {code}")
    print(output)
    return code


def keygen(path: Path) -> int:
    key = Ed25519PrivateKey.generate()
    path.touch(mode=PRIVATE, exist_ok=False)
    path.write_text(key.private_bytes_raw().hex(), encoding="utf-8")
    print(key.public_key().public_bytes_raw().hex())
    return 0


def approve(key_path: Path, table_path: Path, host: str, words: list[str]) -> int:
    table = load_table(table_path)
    key = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(setting(key_path)))
    expiry = int(time.time()) + table["approval_seconds"]
    print(" ".join([*words, sign_run(key, table["purpose"], host, tuple(words), expiry)]))
    return 0


def updated() -> int:
    syslog.openlog("ops-updater", syslog.LOG_PID, syslog.LOG_AUTH)
    host, key, url = setting(HOST), bytes.fromhex(setting(APPROVER_KEY)), setting(APPROVALS_URL)
    update(TABLE, host, key, url, UPDATER_STATE, SUDOERS_DIR, lambda line: syslog.syslog(syslog.LOG_NOTICE, line))
    return 0


def parser() -> argparse.ArgumentParser:
    found = argparse.ArgumentParser(prog="ops-gate", description="Allowlisted, signed root commands for AI agents.")
    commands = found.add_subparsers(dest="command", required=True)
    commands.add_parser("serve", help="the SSH forced command: run SSH_ORIGINAL_COMMAND through the gate")
    rules = commands.add_parser("sudoers", help="print the sudoers drop-in a verb table allows")
    rules.add_argument("table", type=Path)
    made = commands.add_parser("keygen", help="write a new Ed25519 approver key and print its public half")
    made.add_argument("key", type=Path)
    signed = commands.add_parser("approve", help="sign one run of a command on one host")
    signed.add_argument("--key", type=Path, required=True)
    signed.add_argument("--table", type=Path, required=True)
    signed.add_argument("--host", required=True)
    signed.add_argument("words", nargs="+")
    commands.add_parser("update", help="install the approver-signed verb tables waiting for this host")
    return found


def main() -> int:
    arguments = parser().parse_args()
    match arguments.command:
        case "serve":
            return serve()
        case "sudoers":
            print(sudoers(load_table(arguments.table)), end="")
            return 0
        case "keygen":
            return keygen(arguments.key)
        case "approve":
            return approve(arguments.key, arguments.table, arguments.host, arguments.words)
        case _:
            return updated()


if __name__ == "__main__":
    sys.exit(main())
