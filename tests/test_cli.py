import json
import sys
from pathlib import Path

import pytest

from ops_gate import cli
from ops_gate.gate import gate
from ops_gate.table import load_table
from tests.conftest import RETROSPEEDLAB, FakeHost


def run(monkeypatch: pytest.MonkeyPatch, *arguments: str) -> int:
    monkeypatch.setattr(sys, "argv", ["ops-gate", *arguments])
    return cli.main()


def test_the_owner_approves_by_hand_and_the_gate_runs_it_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    key, state = tmp_path / "approver.key", tmp_path / "state.json"
    state.write_text(json.dumps({"calls": {}, "used": {}}), encoding="utf-8")

    assert run(monkeypatch, "keygen", str(key)) == 0
    public = bytes.fromhex(capsys.readouterr().out.strip())
    assert key.stat().st_mode & 0o777 == 0o600
    args = ("approve", "--key", str(key), "--table", str(RETROSPEEDLAB), "--host", "main", "retire")
    assert run(monkeypatch, *args) == 0
    approved = capsys.readouterr().out.strip()

    host = FakeHost()
    gate(load_table(RETROSPEEDLAB), "main", public, approved, state, host)
    assert host.ran() == [["/usr/bin/dokku", "ps:retire"]]


def test_the_sudoers_command_prints_the_drop_in(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(monkeypatch, "sudoers", str(RETROSPEEDLAB)) == 0
    assert capsys.readouterr().out.startswith("maintainer-ops ALL=(root) NOPASSWD: /usr/bin/dokku apps\\:list\n")


def test_serve_refuses_a_login_without_a_command(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("SSH_ORIGINAL_COMMAND", raising=False)

    assert run(monkeypatch, "serve") == cli.REFUSED
    assert capsys.readouterr().err == "refused: no command given\n"
