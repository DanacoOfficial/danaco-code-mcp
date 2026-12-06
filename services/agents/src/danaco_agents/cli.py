# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/agents/src/danaco_agents/cli.py
# Responsibility:   Implements the danaco-agents command: the background process of an agent (runner) and the views and actions for Danaco Official (list, preview, send, stop, result).
# Dependencies:     services/agents/src/danaco_agents/background.py, services/agents/src/danaco_agents/runner.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Polecenie `danaco-agents`.

Użycie:
  danaco-agents runner <katalog agenta>          proces w tle agenta (uruchamia go program Agents)
  danaco-agents list <sesja>                     wykaz agentów sesji
  danaco-agents preview <sesja> <nr>             ostatnie kroki przebiegu agenta
  danaco-agents send <sesja> <nr> <treść>        wiadomość Danaco Official do agenta
  danaco-agents stop <sesja> <nr>                zatrzymanie agenta
  danaco-agents result <sesja> <nr>              stan i wynik agenta
Kody wyjścia: 0 wykonano, 1 odmowa albo błąd agenta (komunikat na stderr), 2 błędne wywołanie."""
from __future__ import annotations

import sys
from collections.abc import Callable

from danaco_agents import background, runner

USAGE = "Użycie: danaco-agents runner <katalog> | list|preview|send|stop|result <sesja> [nr [treść]]"


def command_list(session: str, *_rest: str) -> str:
    """Zwraca wykaz agentów sesji."""
    return background.list_text(session)


def command_preview(session: str, number: str, *_rest: str) -> str:
    """Zwraca podgląd przebiegu agenta."""
    return background.preview_text(session, int(number))


def command_send(session: str, number: str, *words: str) -> str:
    """Wysyła wiadomość Danaco Official do agenta i zwraca opis agenta z treścią wiadomości."""
    text = " ".join(words)
    data = background.send(session, int(number), text, background.OPERATOR)
    return background.agent_description(data, False, message=text, message_from=background.OPERATOR)


def command_stop(session: str, number: str, *_rest: str) -> str:
    """Zatrzymuje agenta i zwraca jego opis."""
    return background.agent_description(background.stop(session, int(number)), False)


def command_result(session: str, number: str, *_rest: str) -> str:
    """Zwraca opis agenta z wynikiem bez czekania."""
    return background.agent_description(background.result(session, int(number), 0))


#: Słownik przypisuje podpoleceniu funkcję, która zwraca tekst wyniku.
COMMANDS: dict[str, Callable[..., str]] = {"list": command_list, "preview": command_preview, "send": command_send, "stop": command_stop,
                                           "result": command_result}
#: Słownik przypisuje podpoleceniu najmniejszą liczbę argumentów (sesja i numer agenta).
MINIMUM_ARGUMENTS = {"list": 1, "preview": 2, "send": 2, "stop": 2, "result": 2}


def main(argv: list[str] | None = None) -> int:
    """Wykonuje podpolecenie z wiersza poleceń i zwraca kod wyjścia."""
    arguments = list(sys.argv[1:] if argv is None else argv)
    if len(arguments) >= 2 and arguments[0] == "runner":
        return runner.run(arguments[1])
    if not arguments or arguments[0] not in COMMANDS or len(arguments) - 1 < MINIMUM_ARGUMENTS[arguments[0]]:
        print(USAGE, file=sys.stderr)
        return 2
    try:
        print(COMMANDS[arguments[0]](*arguments[1:]))
    except (background.AgentError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
