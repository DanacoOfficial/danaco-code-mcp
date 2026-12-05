# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/verify/src/danaco_verify/cli.py
# Responsibility:   Command danaco-project-verify: runs the engine from hooks, releases and other hosts.
# Dependencies:     danaco_verify/engine.py, danaco_verify/registry.py, danaco_verify/settings.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Polecenie danaco-project-verify: ten sam silnik co narzędzie MCP ProjectVerify, do hooków i wydań na dowolnym hoście; konfiguracja wyłącznie ze zmiennych DANACO_CODE_MCP_VERIFY_*."""
from __future__ import annotations

import argparse
import sys

from danaco_verify import engine, registry, settings


def build_parser() -> argparse.ArgumentParser:
    """Buduje parser argumentów polecenia."""
    parser = argparse.ArgumentParser(prog="danaco-project-verify", description="Weryfikacja projektu Danaco (silnik danaco_verify).")
    parser.add_argument("--path", default=".", help="katalog w repozytorium (domyślnie bieżący)")
    parser.add_argument("--mode", choices=engine.MODES, default="check", help="check: tylko sprawdza; fix: stosuje poprawki obszarów")
    parser.add_argument("--scope", choices=("staged", "full", "release"), default="full", help="zakres: staged (indeks), full, release")
    parser.add_argument("--areas", default="", help="obszary po przecinku (domyślnie wszystkie obszary zakresu)")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    parser.add_argument("--list-areas", action="store_true", help="wypisuje obszary i zmienne konfiguracji, bez uruchamiania")
    return parser


def main(argv: list[str] | None = None) -> int:
    """Funkcja main jest punktem wejścia i zwraca 0 dla zaliczonego przebiegu, 1 dla niezaliczonego albo braku programu, 2 dla błędu wywołania lub konfiguracji."""
    arguments = build_parser().parse_args(argv)
    try:
        current = settings.Settings.from_environment()
        registry.discover(current.plugins)
        if arguments.list_areas:
            for area in registry.areas().values():
                print(f"{area.id}\t{','.join(area.scopes)}\t{area.title}")
            for name, meaning, default in settings.DESCRIPTION:
                print(f"{settings.PREFIX}{name}\t{meaning} (domyślnie: {default})")
            return 0
        report = engine.run(arguments.path, mode=arguments.mode, scope=arguments.scope, areas=[item for item in arguments.areas.split(",") if item], settings=current)
    except (engine.VerifyError, registry.RegistryError, settings.SettingsError) as error:
        print(f"danaco-project-verify: {error}", file=sys.stderr)
        return 2
    print(report.render(arguments.format))
    return 0 if report.passed else 1


if __name__ == "__main__":
    sys.exit(main())

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
