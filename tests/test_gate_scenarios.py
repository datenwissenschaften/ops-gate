from dataclasses import dataclass, field
from pathlib import Path

from pytest_bdd import given, parsers, scenarios, then, when

from ops_gate.approval import Refused
from ops_gate.gate import gate
from ops_gate.table import Table
from tests.conftest import KEY, FakeHost, approval

scenarios("gate.feature")


@dataclass(slots=True)
class Server:
    table: Table
    state: Path
    name: str = "main"
    host: FakeHost = field(default_factory=FakeHost)
    approved: str = ""
    refusals: list[str] = field(default_factory=list)

    def send(self, command: str) -> None:
        try:
            gate(self.table, self.name, KEY, command, self.state, self.host)
        except Refused as refused:
            self.refusals.append(str(refused))


@given('RetroSpeedLab\'s verb table on the server "main"', target_fixture="server")
def server(table: Table, state: Path) -> Server:
    return Server(table, state)


@given(parsers.parse('the owner approved "{command}" on "{host}"'))
def approved(server: Server, command: str, host: str) -> None:
    words = tuple(command.split(" "))
    server.approved = f"{command} {approval(words, host, 600)}"


@when(parsers.parse('the agent sends "{command}"'))
def send(server: Server, command: str) -> None:
    server.send(command)


@when(parsers.parse('the agent sends "{command}" {times:d} times'))
def send_repeatedly(server: Server, command: str, times: int) -> None:
    for _ in range(times):
        server.send(command)


@when("the agent sends the approved command")
def send_approved(server: Server) -> None:
    server.send(server.approved)


@when("the agent sends the approved command twice")
def send_approved_twice(server: Server) -> None:
    server.send(server.approved)
    server.send(server.approved)


@then(parsers.parse('the gate runs "{command}"'))
def runs(server: Server, command: str) -> None:
    assert server.host.ran() == [command.split(" ")]
    assert server.refusals == []


@then(parsers.parse('the gate runs "{command}" once'))
def runs_once(server: Server, command: str) -> None:
    assert server.host.ran() == [command.split(" ")]


@then(parsers.parse('the gate refuses with "{reason}"'))
def refuses(server: Server, reason: str) -> None:
    assert server.refusals[-1:] == [reason]


@then(parsers.parse('the second call is refused with "{reason}"'))
def second_refused(server: Server, reason: str) -> None:
    assert server.refusals == [reason]


@then("nothing runs")
def nothing_runs(server: Server) -> None:
    assert server.host.commands == []
