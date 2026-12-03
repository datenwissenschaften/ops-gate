import re

from ops_gate.table import PLACEHOLDER, Table, allowed_steps

LITERAL = re.compile(r"[A-Za-z0-9/._=:@+-]+")
SUDOERS_ESCAPED = re.compile(r"([,:=\\])")
REGEX_ESCAPED = re.compile(r"([.+])")
APP_KINDS = ("app", "restartable-app", "guarded-app")


def pattern(table: Table, name: str) -> str:
    rule = table["arguments"][name]
    if rule["kind"] in APP_KINDS:
        return str(table["apps"]["pattern"])
    if rule["kind"] == "integer":
        return "[0-9]+"
    return "(" + "|".join(REGEX_ESCAPED.sub(r"[\1]", value) for value in rule["values"]) + ")"


def sudoers_token(token: str, table: Table) -> str:
    parts = PLACEHOLDER.split(token)
    for literal in parts[::2]:
        if literal and not LITERAL.fullmatch(literal):
            raise ValueError(f"{token} has characters sudoers cannot match exactly")
    return "".join(
        REGEX_ESCAPED.sub(r"[\1]", part) if index % 2 == 0 else pattern(table, part) for index, part in enumerate(parts)
    )


def sudoers_line(step: list[str], table: Table) -> str:
    program, arguments, user = step[0], step[1:], table["user"]
    if not arguments:
        return f'{user} ALL=(root) NOPASSWD: {program} ""'
    shown = " ".join(sudoers_token(token, table) for token in arguments)
    if any(PLACEHOLDER.search(token) for token in arguments):
        shown = f"^{shown}$"
    return f"{user} ALL=(root) NOPASSWD: {program} {SUDOERS_ESCAPED.sub(r'\\\1', shown)}"


def sudoers(table: Table) -> str:
    return "\n".join(dict.fromkeys(sudoers_line(step, table) for step in allowed_steps(table))) + "\n"
