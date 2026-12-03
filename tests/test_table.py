import pytest

from ops_gate.table import Table, TableError, checked_table


def refusal(table: Table) -> str:
    with pytest.raises(TableError) as raised:
        checked_table(table)
    return str(raised.value)


def test_a_table_without_a_setting_is_refused(table: Table) -> None:
    del table["purpose"], table["user"]

    assert refusal(table) == "the table lacks user, purpose"


def test_a_table_without_an_app_setting_is_refused(table: Table) -> None:
    del table["apps"]["header"]

    assert refusal(table) == "the table lacks apps.header"


def test_unknown_kinds_classes_limits_and_arguments_are_refused(table: Table) -> None:
    table["arguments"]["lines"]["kind"] = "path"
    assert refusal(table) == "the argument lines has the unknown kind path"
    table["arguments"]["lines"]["kind"] = "integer"

    table["verbs"]["disk"]["class"] = "admin"
    assert refusal(table) == "disk has the unknown class admin"
    table["verbs"]["disk"]["class"] = "read"

    table["verbs"]["disk"]["limit"] = "unlimited"
    assert refusal(table) == "disk names the unknown limit unlimited"
    table["verbs"]["disk"]["limit"] = "reads"

    table["verbs"]["disk"]["arguments"] = ["path"]
    assert refusal(table) == "disk names the unknown argument path"


def test_a_step_filling_an_argument_its_verb_does_not_take_is_refused(table: Table) -> None:
    table["verbs"]["disk"]["steps"] = [["/usr/bin/du", "{app}"]]

    assert refusal(table) == "disk fills app it does not take"
