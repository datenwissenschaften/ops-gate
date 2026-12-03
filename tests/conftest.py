import json
import time
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from ops_gate.approval import sign_run
from ops_gate.table import Table, load_table

RETROSPEEDLAB = Path(__file__).parents[1] / "examples" / "retrospeedlab" / "verbs.toml"
APPROVER = Ed25519PrivateKey.from_private_bytes(bytes(range(32)))
KEY = APPROVER.public_key().public_bytes_raw()
PURPOSE = "retro-speedlab-ops"
APP_LIST = "=====> My Apps\nbugs\nretro-speedlab-backend\nretro-speedlab-maintainer\n"
SUDO = ["/usr/bin/sudo", "--non-interactive", "--"]


class FakeHost:
    def __init__(self) -> None:
        self.commands: list[list[str]] = []

    def __call__(self, command: list[str], seconds: int) -> tuple[int, str]:
        self.commands.append(command)
        return 0, APP_LIST if command[-1] == "apps:list" else "done"

    def ran(self) -> list[list[str]]:
        return [command[len(SUDO) :] for command in self.commands if command[-1] != "apps:list"]


def approval(words: tuple[str, ...], host: str, seconds: int, signer: Ed25519PrivateKey = APPROVER) -> str:
    return sign_run(signer, PURPOSE, host, words, int(time.time()) + seconds)


@pytest.fixture
def table() -> Table:
    return load_table(RETROSPEEDLAB)


@pytest.fixture
def state(tmp_path: Path) -> Path:
    path = tmp_path / "state.json"
    path.write_text(json.dumps({"calls": {}, "used": {}}), encoding="utf-8")
    return path
