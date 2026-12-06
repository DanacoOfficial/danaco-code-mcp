# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/agents/src/danaco_agents/processes.py
# Responsibility:   Starts and terminates the background process of an agent and reserves its place in the server-wide limit of running agents.
# Dependencies:     services/agents/src/danaco_agents/registry.py, services/agents/src/danaco_agents/storage.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Proces w tle agenta: uruchomienie polecenia `danaco-agents runner <katalog agenta>`, zakończenie po czasie łaski i rezerwacja pozycji
w pułapie łącznym agentów wszystkich sesji serwera."""
from __future__ import annotations

import os
import signal
import subprocess
import sys

from danaco_agents import registry, storage
from danaco_core import config

#: Stała wskazuje polecenie procesu w tle: `services/agents/bin/danaco-agents` tego samego wydania co moduł.
RUNNER_SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__)))), "bin", "danaco-agents")
#: Krotka wymienia zmienne środowiska przekazywane procesowi w tle (bez zmiennych sesji i poświadczeń).
RUNNER_ENVIRONMENT = ("PATH", "HOME", "USER", "LANG", "LC_ALL")


def runner_environment() -> dict[str, str]:
    """Zwraca środowisko procesu w tle: wyłącznie zmienne z RUNNER_ENVIRONMENT ustawione w procesie serwera."""
    return {name: value for name in RUNNER_ENVIRONMENT if (value := config.raw(name)) is not None}


def launch_runner(directory: str) -> int:
    """Uruchamia proces w tle agenta w nowej sesji systemowej (przeżywa koniec wywołania narzędzia) i zwraca jego pid."""
    # Proces w tle ma przeżyć wywołanie narzędzia, więc serwer nie czeka na niego i nie zamyka jego uchwytu; wejście to /dev/null,
    # a wyjście trafia do pliku zamykanego po starcie, więc serwer nie trzyma żadnego deskryptora procesu. Zakończony proces zbiera
    # moduł subprocess przy kolejnym uruchomieniu procesu potomnego.
    with open(os.path.join(directory, "runner.log"), "a", encoding="utf-8") as log:
        process = subprocess.Popen([sys.executable, "-I", RUNNER_SCRIPT, "runner", directory], stdin=subprocess.DEVNULL, stdout=log,
                                   stderr=log, start_new_session=True, close_fds=True, env=runner_environment())
    return process.pid


def terminate_runner(pid: object) -> None:
    """Wysyła SIGTERM do grupy procesu w tle, który nie zakończył się po znaczniku `zatrzymaj` w czasie łaski."""
    if not storage.process_alive(pid):
        return
    try:
        os.killpg(int(pid), signal.SIGTERM)  # type: ignore[call-overload]
    except (OSError, TypeError, ValueError):
        return


def total_limit_error(error: registry.TotalLimitReachedError) -> storage.AgentError:
    """Zwraca odmowę startu po osiągnięciu pułapu łącznego agentów w tle serwera."""
    return storage.AgentError(f"Odmowa: na serwerze pracuje już {error.running} agentów w tle (pułap łączny {error.limit}). "
                              "Poczekaj na zakończenie któregoś (AgentResult) albo zatrzymaj jednego (AgentStop).")


def reserve_slot(data: dict) -> None:
    """Rezerwuje pozycję agenta w pułapie łącznym; brak dostępu do rejestru wstrzymuje uruchomienie."""
    try:
        registry.reserve(storage.registry_key(data), data)
    except registry.TotalLimitReachedError as error:
        raise total_limit_error(error) from None
    except OSError as error:
        raise storage.AgentError(f"Rejestr agentów w tle jest niedostępny ({error.__class__.__name__}: {error}); uruchomienie wstrzymane.") from None

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
