# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/agents/tests/agents_support.py
# Responsibility:   Test support for the Agents program: temporary state and registry directories, agents.json, stubs of the work-mode hook modules and a short-lived background process.
# Dependencies:     danaco_agents
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Wsparcie testów programu Agents: katalogi stanu i rejestru w katalogu tymczasowym, plik `agents.json`, zastępcze moduły hooka trybów
pracy (`state`, `limits`, `gateway_runner`) i krótkotrwały proces w miejsce procesu w tle agenta. Testy nie uruchamiają Danaco Code CLI."""
from __future__ import annotations

import contextlib
import json
import os
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from typing import ClassVar
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
for _entry in ("packages/core/src", "services/agents/src"):
    if str(ROOT / _entry) not in sys.path:
        sys.path.insert(0, str(ROOT / _entry))

from danaco_agents import messages, processes, registry, storage  # noqa: E402

SESSION = "11111111-2222-3333-4444-555555555555"
ACCOUNT = "konto-testowe"
AGENTS_CONFIG = {
    "konta": [ACCOUNT], "miejsca": {"ogolny": "{konto}/subagent-ogolny", "rozpoznanie": "{konto}/subagent-rozpoznanie",
                                     "orkiestrator": "{konto}/subagent-orkiestrator"},
    "modele": ["claude-opus-5-5", "claude-sonnet-5-5"], "model_domyslny": {"ogolny": "claude-sonnet-5-5"}, "limit_jednoczesnych": 8,
    "limit_naraz": 0, "okno_naraz_s": 60, "czas_pracy_s": 3600, "zamkniecie_po_bezczynnosci_s": 30, "podglad_krokow": 10,
}
TASK = "Sprawdź testy projektu i zapisz raport w katalogu sesji."


class HookStore:
    """Klasa zastępuje magazyn stanu sesji hooka trybów pracy i zapisuje wpisy dziennika w pamięci."""

    entries: ClassVar[list[dict]] = []

    def load(self, session: str) -> dict:
        """Zwraca pusty stan sesji."""
        return {"sesja": session}

    def lock(self) -> contextlib.AbstractContextManager:
        """Zwraca pusty menedżer kontekstu w miejsce blokady stanu."""
        return contextlib.nullcontext()

    def save(self, state: dict, extra: object) -> None:
        """Pomija zapis stanu sesji."""

    def append_entry(self, entry: dict) -> None:
        """Zapisuje wpis dziennika sesji w pamięci klasy."""
        HookStore.entries.append(entry)


def hook_modules() -> dict[str, types.SimpleNamespace]:
    """Zwraca zastępcze moduły hooka trybów pracy według nazwy modułu."""
    state = types.SimpleNamespace(Store=HookStore, agent_state=lambda value: {"blokady": {"praca": True, "czytanie": False}},
                                  safe_session=lambda session: session, startup_locks=lambda: ["praca"], state_dir=lambda: "",
                                  consume_approval=lambda value: None)
    limits = types.SimpleNamespace(session_dir=lambda session: "")
    return {"state": state, "limits": limits}


class AgentsTestCase(unittest.TestCase):
    """Klasa przygotowuje katalogi stanu, rejestr, `agents.json`, zastępcze moduły hooka i proces w miejsce procesu w tle."""

    def setUp(self) -> None:
        """Zakłada katalog tymczasowy i podmienia położenia stanu, rejestru i konfiguracji oraz uruchamianie procesu w tle."""
        self.scratch = tempfile.TemporaryDirectory(prefix="agents-test-")
        self.addCleanup(self.scratch.cleanup)
        base = Path(self.scratch.name)
        (base / "config").mkdir()
        (base / "config" / "agents.json").write_text(json.dumps(AGENTS_CONFIG), encoding="utf-8")
        self.runners: list[subprocess.Popen] = []
        self.addCleanup(self.stop_runners)
        HookStore.entries = []
        modules = hook_modules()
        patches = [
            mock.patch.object(storage, "base_dir", lambda account=None: str(base / "state")),
            mock.patch.object(storage, "system_account", lambda: ACCOUNT),
            mock.patch.object(storage, "CONFIG_FILE", str(base / "config" / "agents.json")),
            mock.patch.object(storage, "ROLES_FILE", str(base / "config" / "roles.json")),
            mock.patch.object(storage, "hook_module", lambda name: modules[name]),
            mock.patch.object(registry, "registry_dir", lambda: str(base / "registry")),
            mock.patch.object(processes, "launch_runner", self.fake_runner),
            mock.patch.object(messages, "STOP_WAIT_S", 0.1),
            mock.patch.object(messages, "STOP_GRACE_S", 0.2),
            mock.patch.dict(os.environ, {"DANACO_CODE_MCP_AGENTS_LAUNCH_ENABLED": "1"}),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        os.makedirs(str(base / "registry"), exist_ok=True)

    def fake_runner(self, directory: str) -> int:
        """Uruchamia krótkotrwały proces w nowej sesji systemowej w miejsce procesu w tle agenta i zwraca jego pid."""
        process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"], start_new_session=True)
        self.runners.append(process)
        return process.pid

    def stop_runners(self) -> None:
        """Kończy procesy uruchomione w miejsce procesów w tle."""
        for process in self.runners:
            if process.poll() is None:
                process.kill()
            process.wait()

    def agent_file(self, number: int, *parts: str) -> Path:
        """Zwraca ścieżkę pliku w katalogu agenta `number` sesji testowej."""
        return Path(storage.agent_dir(SESSION, number), *parts)

    def update_agent(self, number: int, **fields: object) -> None:
        """Zmienia pola `agent.json` agenta `number`."""
        path = self.agent_file(number, "agent.json")
        data = json.loads(path.read_text(encoding="utf-8"))
        data.update(fields)
        path.write_text(json.dumps(data), encoding="utf-8")

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
