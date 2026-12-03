import json
import time
from pathlib import Path
from typing import Any

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from ops_gate import updater
from ops_gate.approval import Refused, sign_table, spend, verify_table
from tests.conftest import APPROVER, KEY, PURPOSE, RETROSPEEDLAB

COMMIT = "0123456789abcdef0123456789abcdef01234567"
TABLE = RETROSPEEDLAB.read_text(encoding="utf-8")


def signed(host: str, seconds: int, signer: Ed25519PrivateKey = APPROVER) -> dict[str, Any]:
    return sign_table(signer, PURPOSE, host, COMMIT, TABLE, int(time.time()) + seconds)


def refusal(given: dict[str, Any]) -> str:
    with pytest.raises(Refused) as raised:
        verify_table(KEY, PURPOSE, "main", given, int(time.time()), 900)
    return str(raised.value)


def test_an_approver_signed_table_is_given_once() -> None:
    now, used, given = int(time.time()), dict[str, int](), signed("main", 600)

    assert verify_table(KEY, PURPOSE, "main", given, now, 900) == TABLE
    spend(str(given["nonce"]), int(given["expiry"]), now, used)
    with pytest.raises(Refused, match="used already"):
        spend(str(given["nonce"]), int(given["expiry"]), now, used)


def test_forged_expired_foreign_or_tampered_tables_are_refused() -> None:
    fresh = signed("main", 600)

    assert refusal(signed("main", 600, Ed25519PrivateKey.generate())) == "the approver did not sign this table"
    assert refusal(signed("main", -1)) == "the approval has expired or lasts too long"
    assert refusal(signed("main", 3600)) == "the approval has expired or lasts too long"
    assert refusal(signed("home-lab", 600)) == "the approval is for home-lab, not main"
    assert refusal({**fresh, "table": TABLE + "[verbs.shell]\n"}) == "the table does not match its signed digest"
    assert refusal({**fresh, "commit": "f" * 40}) == "the approver did not sign this table"
    assert refusal({**fresh, "signature": "zz"}) == "the signature is not hex"
    assert refusal({**fresh, "expiry": str(fresh["expiry"])}) == "the approval has the wrong shape"
    assert refusal({**fresh, "extra": 1}) == "the approval has the wrong shape"


def test_a_signed_table_running_a_program_off_the_allowlist_is_not_installed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    installed = tmp_path / "verbs.toml"
    installed.write_text("kept", encoding="utf-8")
    monkeypatch.setattr("shutil.chown", lambda path, user, group: None)

    with pytest.raises(Refused, match="/bin/sh is not a program the ops gate runs"):
        updater.installed(TABLE.replace('["/usr/bin/df", "-h"', '["/bin/sh", "-h"'), installed, tmp_path)

    assert installed.read_text(encoding="utf-8") == "kept"
    assert sorted(path.name for path in tmp_path.iterdir()) == ["verbs.toml"]


def test_the_updater_installs_each_waiting_table_and_logs_refusals(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    table, state, lines, placed = tmp_path / "verbs.toml", tmp_path / "used.json", list[str](), list[str]()
    table.write_text(TABLE, encoding="utf-8")
    state.write_text("{}", encoding="utf-8")
    good, foreign = signed("main", 600), signed("home-lab", 600)
    monkeypatch.setattr(updater, "waiting", lambda url, host: [good, foreign])
    monkeypatch.setattr(updater, "installed", lambda text, path, rules: placed.append(text))

    updater.update(table, "main", KEY, "https://api.retrospeedlab.com/ops/{host}", state, tmp_path, lines.append)

    assert placed == [TABLE]
    assert lines == [
        f"installed the table of {COMMIT} ({good['digest']})",
        "refused an approval: the approval is for home-lab, not main",
    ]
    assert list(json.loads(state.read_text(encoding="utf-8"))) == [good["nonce"]]


def test_an_approvals_url_that_is_not_https_or_lacks_the_host_is_refused() -> None:
    with pytest.raises(ValueError, match="lacks"):
        updater.waiting("https://api.retrospeedlab.com/ops", "main")
    with pytest.raises(ValueError, match="not https"):
        updater.waiting("file:///etc/{host}", "main")
