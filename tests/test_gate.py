import errno
import json
import time
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from ops_gate.approval import Refused
from ops_gate.gate import checked, gate, locked, words_of
from ops_gate.sudoers import sudoers
from ops_gate.table import Table, TableError, checked_table
from tests.conftest import KEY, FakeHost, approval

APPS = {"retro-speedlab-backend", "retro-speedlab-maintainer", "bugs"}
SMALL = ("vacuum-journal", "200M")


def refused(table: Table, command: str) -> str:
    with pytest.raises(Refused) as raised:
        checked(table, words_of(command), lambda: APPS)
    return str(raised.value)


@pytest.mark.parametrize(
    "command",
    [
        "disk; rm -rf /",
        "disk && id",
        "app-status $(id)",
        "app-status `id`",
        "disk\nid",
        "app-logs  retro-speedlab-backend 10",
        "app-status ../etc",
        "app-status retro-speedlab-backend|sh",
        "",
        "disk " + "x" * 600,
    ],
)
def test_shell_metacharacters_odd_spacing_and_long_commands_are_refused(command: str) -> None:
    with pytest.raises(Refused):
        words_of(command)


def test_unknown_verbs_and_wrong_arguments_are_refused(table: Table) -> None:
    assert refused(table, "shell") == "shell is not a verb of this gate"
    assert refused(table, "app-logs retro-speedlab-backend 501") == "501 is not a valid lines"
    assert refused(table, "app-logs retro-speedlab-backend -5") == "-5 is not a valid lines"
    assert refused(table, "app-logs gone 10") == "gone is not a valid app"
    assert refused(table, "journal sshd 60") == "sshd is not a valid unit"
    assert refused(table, "prune-builder 23") == "23 is not a valid builder_hours"
    assert refused(table, "disk now") == "disk takes 0 arguments"
    assert refused(table, "restart bugs") == "bugs is not a valid restartable"
    assert refused(table, "restart-guarded retro-speedlab-backend approval=1.2.3") == (
        "retro-speedlab-backend is not a valid guarded"
    )
    assert refused(table, f"disk approval={int(time.time())}.{'0' * 32}.{'0' * 64}") == "disk takes no approval"


def test_forged_expired_tampered_or_too_long_approvals_are_refused(table: Table, state: Path) -> None:
    fresh = approval(SMALL, "main", 600)
    cases = {
        f"vacuum-journal 200M {approval(SMALL, 'main', -1)}": "expired",
        f"vacuum-journal 200M {approval(SMALL, 'main', 3600)}": "lasts too long",
        f"vacuum-journal 1G {fresh}": "did not sign",
        f"vacuum-journal 200M {fresh[:-1]}{'0' if fresh[-1] != '0' else '1'}": "did not sign",
        f"vacuum-journal 200M {approval(SMALL, 'main', 600, Ed25519PrivateKey.generate())}": "did not sign",
        f"retire {approval(SMALL, 'main', 600)}": "did not sign",
        "vacuum-journal 200M approval=12.34.56": "malformed",
    }
    for command, reason in cases.items():
        with pytest.raises(Refused, match=reason):
            gate(table, "main", KEY, command, state, FakeHost())
    assert json.loads(state.read_text(encoding="utf-8"))["used"] == {}


def test_a_failing_app_listing_stops_the_call(table: Table, state: Path) -> None:
    with pytest.raises(RuntimeError, match="The app listing failed"):
        gate(table, "main", KEY, "app-status bugs", state, lambda command, seconds: (1, "dokku is down"))


def test_long_output_keeps_its_last_whole_lines(table: Table, state: Path) -> None:
    table["output_characters"] = 12
    code, output = gate(table, "main", KEY, "disk", state, lambda command, seconds: (3, "first\nsecond\nthird\n"))

    assert code == 3
    assert output.splitlines()[1:3] == ["third", ""]


def test_the_sudoers_drop_in_allows_exactly_the_table_commands(table: Table) -> None:
    lines = sudoers(table).splitlines()

    assert "maintainer-ops ALL=(root) NOPASSWD: /usr/bin/dokku apps\\:list" in lines
    assert "maintainer-ops ALL=(root) NOPASSWD: /usr/bin/dokku ps\\:retire" in lines
    assert "maintainer-ops ALL=(root) NOPASSWD: /usr/bin/dokku ^ps\\:restart [a-z0-9-]+$" in lines
    assert "maintainer-ops ALL=(root) NOPASSWD: /usr/bin/journalctl ^--vacuum-size\\=(200M|500M|1G)$" in lines
    assert (
        "maintainer-ops ALL=(root) NOPASSWD: /usr/bin/docker ^builder prune --all --force --filter until\\=[0-9]+h$"
        in lines
    )
    assert len(lines) == len(set(lines))


def test_a_token_sudoers_cannot_match_exactly_is_refused(table: Table) -> None:
    table["verbs"]["disk"]["steps"] = [["/usr/bin/df", "*"]]

    with pytest.raises(ValueError, match="cannot match exactly"):
        sudoers(table)


@pytest.mark.parametrize("program", ["/bin/sh", "/usr/bin/bash", "/usr/bin/docker2", "docker", "/tmp/usr/bin/dokku"])
def test_a_table_whose_step_runs_a_program_off_the_allowlist_is_refused(table: Table, program: str) -> None:
    table["verbs"]["disk"]["steps"] = [[program, "-c", "id"]]

    with pytest.raises(TableError, match=f"{program} is not a program the ops gate runs"):
        checked_table(table)


def test_a_state_write_that_fails_on_a_full_disk_keeps_the_previous_state(
    state: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = state.read_text(encoding="utf-8")

    def full(path: Path, content: str, encoding: str) -> int:
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(Path, "write_text", full)
    with pytest.raises(OSError), locked(state) as kept:
        kept["calls"]["reads"] = [int(time.time())]
    monkeypatch.undo()
    assert state.read_text(encoding="utf-8") == before
