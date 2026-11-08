#!/usr/bin/env python3
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Entrypoint serwera MCP `Danaco`: import pakietów programów, rejestracja `ProgramInfo` i jedna pętla stdio (`AggregateServer`).

Program dołącza się przez moduł `danaco_<klucz>.program` z funkcją `program() -> ProgramInfo`. Brak pakietu programu (katalog bez
modułu `program`) pomija program; błąd importu istniejącego programu zatrzymuje start (serwer nie startuje z częściową listą narzędzi).
"""
from __future__ import annotations

import importlib
import importlib.util
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))  # realpath: podmiana dowiązania instalacji nie zmienia kodu działającego procesu
VERSION = "1.0.0"
#: Kolejność programów = kolejność narzędzi w `tools/list`.
PROGRAMS = ("shell", "files", "web", "tasks", "session", "agents", "programs", "vm", "cron", "lsp", "git")
INSTRUCTIONS = ("Serwer Danaco łączy programy narzędzi Danaco Code CLI. Nazwy narzędzi: mcp__Danaco__<Narzędzie>. "
                "Polecenia powłoki wykonuje Bash (trwała sesja bash), procesy w tle obsługuje Jobs, obserwację strumieniową Monitor.")


def setup_path() -> None:
    for entry in ["core", *PROGRAMS]:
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


def server():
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
