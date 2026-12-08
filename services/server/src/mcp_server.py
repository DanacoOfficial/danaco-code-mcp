#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/server/src/mcp_server.py
# Responsibility:   Entrypoint serwera MCP `Danaco`.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Entrypoint serwera MCP `Danaco`: import pakietów programów, rejestracja `ProgramInfo` i jedna pętla stdio (`AggregateServer`).

Program dołącza się przez moduł `danaco_<klucz>.program` z funkcją `program() -> ProgramInfo`. Brak pakietu programu (katalog bez
modułu `program`) pomija program; błąd importu istniejącego programu zatrzymuje start (serwer nie startuje z częściową listą narzędzi).
"""
from __future__ import annotations

import importlib
import importlib.util
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__)))))  # Realpath: podmiana dowiązania instalacji nie zmienia kodu działającego procesu.
VERSION = "1.0.0"
#: Kolejność programów jest kolejnością narzędzi w `tools/list`.
PROGRAMS = ("shell", "files", "web", "tasks", "session", "agents", "programs", "vm", "cron", "lsp", "git")
INSTRUCTIONS = ("Serwer Danaco łączy programy narzędzi Danaco Code CLI. Nazwy narzędzi: mcp__Danaco__<Narzędzie>. "
                "Polecenia powłoki wykonuje Bash, procesy w tle obsługuje Jobs, obserwację strumieniową Monitor.")
#: Deskryptor katalogu wydania otwarty przez cały czas pracy procesu: wdrożenie (`releases_in_use`) widzi go w /proc/<pid>/fd
#: i nie usuwa wydania, z którego proces importuje moduły (wiersz polecenia wskazuje dowiązanie, nie wydanie).
RELEASE_FD: int | None = None


def setup_path() -> None:
    """Funkcja dopisuje na początek sys.path katalogi źródeł pakietu wspólnego, programu git-test i programów serwera, których jeszcze tam nie ma."""
    for entry in [os.path.join("packages", "core", "src"), os.path.join("services", "git-test", "src"), *(os.path.join("services", key, "src") for key in PROGRAMS)]:
        path = os.path.join(ROOT, entry)
        if path not in sys.path:
            sys.path.insert(0, path)


def load_programs() -> list:
    from danaco_core import registry
    loaded = []
    for key in PROGRAMS:
        module_name = f"danaco_{key}.program"
        if importlib.util.find_spec(f"danaco_{key}") is None or importlib.util.find_spec(module_name) is None:
            continue
        info = importlib.import_module(module_name).program()
        registry.register(info)
        loaded.append(info)
    return loaded


def hold_release() -> None:
    global RELEASE_FD
    if RELEASE_FD is None:
        try:
            RELEASE_FD = os.open(ROOT, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        except OSError:
            RELEASE_FD = None


def server():
    hold_release()
    setup_path()
    from danaco_core import registry
    load_programs()
    return registry.AggregateServer(VERSION, INSTRUCTIONS)


def main() -> None:
    instance = server()
    try:
        instance.check_names()
    except Exception as error:  # noqa: BLE001 — błąd kontroli nazw zatrzymuje start serwera
        from danaco_core import registry
        registry.main_exit(error)
    instance.serve()


if __name__ == "__main__":
    main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
