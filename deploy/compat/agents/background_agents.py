# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           deploy/compat/agents/background_agents.py
# Responsibility:   Compatibility module for the work-mode hook: keeps the former interface of background_agents (function and argument names) and forwards every call to danaco_agents.background of the production release.
# Dependencies:     danaco_agents.background (production release of danaco-code-mcp)
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Moduł zgodności `background_agents` dla hooka trybów pracy.

Plik kopiuje się do katalogu programów serwera `/<serwer>/danaco-programs/agents/danaco-mcp/background_agents.py` (krok wdrożenia
wykonywany przez roota). Hook importuje moduł z tego katalogu; moduł dołącza pakiety `danaco_core` i `danaco_agents` wydania produkcyjnego
(`/<serwer>/danaco-programs/agents/danaco-code-mcp`) i przekazuje wywołania do `danaco_agents.background`. Dawne nazwy funkcji
(`zatrzymaj`, `zglos`, `message`) i argumentów (`katalog_roboczy`, `czekaj_s`, `zyje`, `z_zadaniem`, `wiadomosc`, `wiadomosc_od`) zostają
przyjmowane bez zmian. Moduł usuwa się po przejściu hooka na `danaco_agents.background`.

Wywołanie jako program przekazuje dawne podpolecenia (`lista`, `podglad`, `napisz`, `zatrzymaj`, `wynik`, `runner`) do `danaco-agents`."""
from __future__ import annotations

import functools
import os
import socket
import sys
from collections.abc import Callable
from typing import Any

RELEASE = os.path.join("/" + socket.gethostname().split(".")[0], "danaco-programs", "agents", "danaco-code-mcp")
for _entry in ("packages/core/src", "services/agents/src"):
    _path = os.path.join(RELEASE, _entry)
    if _path not in sys.path:
        sys.path.append(_path)

from danaco_agents import background, cli  # noqa: E402

#: Słownik przypisuje dawnej nazwie argumentu nazwę argumentu w `danaco_agents.background`.
LEGACY_KEYWORDS = {
    "sesja": "session", "nr": "number", "typ": "kind", "zadanie": "task", "opis": "description", "katalog_roboczy": "workdir",
    "czekaj_s": "wait_s", "tekst": "text", "od": "sender", "ile": "count", "zyje": "alive", "okres_s": "period_s", "zbieranie_s": "collect_s",
    "odstep_s": "interval_s", "z_wynikiem": "with_result", "pelny": "full", "z_zadaniem": "with_task", "wiadomosc": "message",
    "wiadomosc_od": "message_from",
}
#: Słownik przypisuje dawnemu podpoleceniu programu podpolecenie `danaco-agents`.
LEGACY_COMMANDS = {"lista": "list", "podglad": "preview", "napisz": "send", "zatrzymaj": "stop", "wynik": "result", "runner": "runner"}


def english_keywords(function: Callable[..., Any]) -> Callable[..., Any]:
    """Zwraca funkcję, która przed wywołaniem `function` zamienia dawne nazwy argumentów nazwanych na nazwy angielskie."""

    @functools.wraps(function)
    def call(*arguments: Any, **keywords: Any) -> Any:
        """Wywołuje funkcję interfejsu z argumentami nazwanymi pod nazwami angielskimi."""
        return function(*arguments, **{LEGACY_KEYWORDS.get(key, key): value for key, value in keywords.items()})

    return call


AgentError = background.AgentError
FINAL_STATES = background.FINAL_STATES
WORKING_STATES = background.WORKING_STATES
STATE_LABELS = background.STATE_LABELS
launch = english_keywords(background.launch)
message = english_keywords(background.send)
zatrzymaj = english_keywords(background.stop)
result = english_keywords(background.result)
watch = english_keywords(background.watch)
zglos = english_keywords(background.report)
agent_description = english_keywords(background.agent_description)
preview_text = english_keywords(background.preview_text)
list_text = background.list_text
notifications = background.notifications
has_pending_message = background.has_pending_message
git = background.git
role_id = background.role_id
roles_config = background.roles_config
load = background.load
session_agents = background.session_agents
session_dir = background.session_dir
agent_dir = background.agent_dir
seconds = background.seconds
short_model = background.short_model
truncate = background.truncate
duration = background.duration
without_signature = background.without_signature
agent_cost = background.agent_cost

if __name__ == "__main__":
    _arguments = sys.argv[1:]
    if _arguments:
        _arguments[0] = LEGACY_COMMANDS.get(_arguments[0], _arguments[0])
    sys.exit(cli.main(_arguments))

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
