import hashlib
import re
import secrets
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

APPROVAL = "approval="
TOKEN = re.compile(r"approval=([0-9]{1,12})\.([0-9a-f]{32})\.([0-9a-f]{128})")
HEX = re.compile(r"[0-9a-f]+")
NONCE_BYTES = 16
RUN = "run"
ENABLE = "enable"
TABLE_FIELDS = {"host": str, "commit": str, "digest": str, "expiry": int, "nonce": str, "signature": str, "table": str}


class Refused(Exception):
    pass


def run_message(purpose: str, host: str, words: tuple[str, ...], expiry: int, nonce: str) -> bytes:
    return "\n".join([f"{purpose}-{RUN}", host, *words, str(expiry), nonce]).encode()


def table_message(purpose: str, host: str, commit: str, digest: str, expiry: int, nonce: str) -> bytes:
    return "\n".join([f"{purpose}-{ENABLE}", host, commit, digest, str(expiry), nonce]).encode()


def sign_run(key: Ed25519PrivateKey, purpose: str, host: str, words: tuple[str, ...], expiry: int) -> str:
    nonce = secrets.token_hex(NONCE_BYTES)
    return f"{APPROVAL}{expiry}.{nonce}.{key.sign(run_message(purpose, host, words, expiry, nonce)).hex()}"


def sign_table(
    key: Ed25519PrivateKey, purpose: str, host: str, commit: str, table: str, expiry: int
) -> dict[str, str | int]:
    nonce, digest = secrets.token_hex(NONCE_BYTES), hashlib.sha256(table.encode()).hexdigest()
    signature = key.sign(table_message(purpose, host, commit, digest, expiry, nonce)).hex()
    return {
        "host": host,
        "commit": commit,
        "digest": digest,
        "expiry": expiry,
        "nonce": nonce,
        "signature": signature,
        "table": table,
    }


def verify_run(
    key: bytes, purpose: str, host: str, words: tuple[str, ...], token: str, now: int, seconds: int
) -> tuple[str, int]:
    found = TOKEN.fullmatch(token)
    if found is None:
        raise Refused("the approval is malformed")
    expiry, nonce = int(found[1]), found[2]
    fresh(expiry, now, seconds)
    checked(key, bytes.fromhex(found[3]), run_message(purpose, host, words, expiry, nonce), "this command on this host")
    return nonce, expiry


def verify_table(key: bytes, purpose: str, host: str, approval: dict[str, Any], now: int, seconds: int) -> str:
    if set(approval) != set(TABLE_FIELDS) or not all(isinstance(approval[n], t) for n, t in TABLE_FIELDS.items()):
        raise Refused("the approval has the wrong shape")
    if approval["host"] != host:
        raise Refused(f"the approval is for {approval['host']}, not {host}")
    fresh(approval["expiry"], now, seconds)
    if not HEX.fullmatch(approval["signature"]) or len(approval["signature"]) % 2:
        raise Refused("the signature is not hex")
    message = table_message(
        purpose, host, approval["commit"], approval["digest"], approval["expiry"], approval["nonce"]
    )
    checked(key, bytes.fromhex(approval["signature"]), message, "this table")
    if hashlib.sha256(approval["table"].encode()).hexdigest() != approval["digest"]:
        raise Refused("the table does not match its signed digest")
    return str(approval["table"])


def fresh(expiry: int, now: int, seconds: int) -> None:
    if not now < expiry <= now + seconds:
        raise Refused("the approval has expired or lasts too long")


def checked(key: bytes, signature: bytes, message: bytes, what: str) -> None:
    try:
        Ed25519PublicKey.from_public_bytes(key).verify(signature, message)
    except InvalidSignature as error:
        raise Refused(f"the approver did not sign {what}") from error


def spend(nonce: str, expiry: int, now: int, used: dict[str, int]) -> None:
    if nonce in used:
        raise Refused("the approval was used already")
    for old in [kept for kept, until in used.items() if until <= now]:
        del used[old]
    used[nonce] = expiry
