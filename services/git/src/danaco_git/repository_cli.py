# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git/src/danaco_git/repository_cli.py
# Responsibility:   Polecenie danaco-git-repository: zakładanie projektu z wiersza poleceń tym samym przebiegiem co narzędzie MCP GitRepository.
# Dependencies:     danaco_core, danaco_git.repository, danaco_git.repository_tool
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Polecenie danaco-git-repository: zakłada projekt tym samym przebiegiem co narzędzie MCP GitRepository i przyjmuje jego parametry jako opcje.

Opcja ma nazwę pola narzędzia z myślnikami zamiast podkreśleń (pole parent_directory to opcja --parent-directory). Kontrole parametrów, przebieg
i postać wyniku są wspólne z narzędziem. Kody wyjścia: 0 oznacza projekt założony albo plan (--dry-run), 1 oznacza błąd przebiegu z kodem rdzenia
na stderr, 2 oznacza błąd wywołania albo parametrów.
"""
from __future__ import annotations

import argparse
import json
import sys
from typing import Any, Sequence

from danaco_core import mcp_core as core

from danaco_git import repository
from danaco_git.repo import GitError
from danaco_git.repository_scaffold import ScaffoldError
from danaco_git.repository_tool import build_options, render

PROGRAM = "danaco-git-repository"
VERSION = "1.0.0"
#: Słownik przypisuje polom tekstowym narzędzia GitRepository opis opcji polecenia.
TEXT_OPTIONS: dict[str, str] = {
    "name": "nazwa projektu i repozytorium (wymagana)",
    "parent_directory": "katalog nadrzędny projektu, ścieżka bezwzględna (wymagana)",
    "owner": "konto albo organizacja GitHub (wymagana)",
    "description": "opis repozytorium (wymagany)",
    "profile": "profil projektu: aplikacja, usluga, wieloskladnikowy, biblioteka, konfiguracja, archiwum (wymagany)",
    "visibility": "widoczność repozytorium: private (domyślnie) albo public",
    "title": "tytuł w README",
    "tagline": "zdanie pod tytułem README",
    "homepage": "adres strony projektu",
    "directory_mode": "tryb katalogów projektu, na przykład 2775",
    "remote_protocol": "protokół adresu zdalnego: ssh (domyślnie) albo https",
    "token_file": "plik środowiska z GH_TOKEN, ścieżka bezwzględna",
    "standard_mode": "tryb kontroli standardu projektu: block (domyślnie) albo report",
}
#: Krotka par wiąże opcje powtarzalne z polami listowymi narzędzia GitRepository.
LIST_OPTIONS: tuple[tuple[str, str], ...] = (("topic", "topics"), ("code_owner", "code_owners"), ("account_directory", "account_directories"))
FLAG_OPTIONS: tuple[str, ...] = ("local_only", "dry_run", "keep_on_failure")


def build_parser() -> argparse.ArgumentParser:
    """Buduje parser opcji polecenia; każda opcja odpowiada polu narzędzia GitRepository."""
    parser = argparse.ArgumentParser(prog=PROGRAM, description="Zakłada projekt Danaco tym samym przebiegiem co narzędzie MCP GitRepository.")
    parser.add_argument("--arguments", metavar="PLIK",
                        help="plik JSON z obiektem parametrów narzędzia GitRepository; znak - czyta standardowe wejście; opcje podane wprost mają pierwszeństwo")
    for name, text in TEXT_OPTIONS.items():
        parser.add_argument("--" + name.replace("_", "-"), dest=name, help=text)
    for option, field in LIST_OPTIONS:
        parser.add_argument("--" + option.replace("_", "-"), dest=option, action="append", help=f"pozycja pola {field}; opcja powtarzalna")
    parser.add_argument("--property", action="append", metavar="KLUCZ=WARTOŚĆ", help="właściwość organizacji (custom_properties); opcja powtarzalna")
    parser.add_argument("--catalog", metavar="PLIK", help="plik JSON z obiektem catalog (repository, file, section_pattern, entry_template)")
    independence = parser.add_mutually_exclusive_group()
    independence.add_argument("--host-independent", dest="host_independent", action="store_const", const=True, help="projekt niezależny od hosta")
    independence.add_argument("--host-dependent", dest="host_independent", action="store_const", const=False, help="projekt zależny od hosta")
    for name in FLAG_OPTIONS:
        parser.add_argument("--" + name.replace("_", "-"), dest=name, action="store_true", default=None, help=f"ustawia pole {name}")
    parser.add_argument("--json", action="store_true", help="wynik jako JSON zamiast tekstu")
    parser.add_argument("--version", action="version", version=f"{PROGRAM} {VERSION}")
    return parser


def read_json(path: str) -> Any:
    """Czyta wartość JSON z pliku albo ze standardowego wejścia (ścieżka -); błąd odczytu albo składni zgłasza ArgumentError."""
    try:
        if path == "-":
            return json.load(sys.stdin)
        with open(path, encoding="utf-8") as stream:
            return json.load(stream)
    except (OSError, ValueError) as error:
        raise core.ArgumentError(f"Nie można odczytać JSON z {path}: {error}") from None


def read_properties(items: Sequence[str]) -> dict[str, str]:
    """Zamienia wartości opcji --property w postaci KLUCZ=WARTOŚĆ na słownik; wartość bez znaku = albo bez klucza zgłasza ArgumentError."""
    properties: dict[str, str] = {}
    for item in items:
        key, separator, value = item.partition("=")
        if not separator or not key:
            raise core.ArgumentError(f"Opcja --property wymaga postaci KLUCZ=WARTOŚĆ: {item}")
        properties[key] = value
    return properties


def collect_arguments(parsed: argparse.Namespace) -> dict[str, Any]:
    """Składa obiekt parametrów narzędzia GitRepository z pliku --arguments i z opcji podanych wprost."""
    result: dict[str, Any] = {}
    if parsed.arguments:
        loaded = read_json(parsed.arguments)
        if not isinstance(loaded, dict):
            raise core.ArgumentError("Plik --arguments musi zawierać obiekt JSON.")
        result.update(loaded)
    for name in (*TEXT_OPTIONS, *FLAG_OPTIONS, "host_independent"):
        if getattr(parsed, name) is not None:
            result[name] = getattr(parsed, name)
    result.update({field: getattr(parsed, option) for option, field in LIST_OPTIONS if getattr(parsed, option)})
    if parsed.property:
        result["custom_properties"] = read_properties(parsed.property)
    if parsed.catalog:
        result["catalog"] = read_json(parsed.catalog)
    return result


def main(argv: Sequence[str] | None = None) -> int:
    """Uruchamia polecenie i zwraca kod wyjścia: 0 powodzenie, 1 błąd przebiegu, 2 błąd wywołania albo parametrów."""
    parsed = build_parser().parse_args(argv)
    try:
        options = build_options(collect_arguments(parsed))
    except core.ArgumentError as error:
        print(f"{PROGRAM}: invalid_argument: {error}", file=sys.stderr)
        return 2
    try:
        data = repository.execute(options)
    except GitError as error:
        print(f"{PROGRAM}: {error.code}: {error.message}" + (f"\n{error.hint}" if error.hint else ""), file=sys.stderr)
        return 2 if error.code == "invalid_argument" else 1
    except ScaffoldError as error:
        print(f"{PROGRAM}: internal: {error}", file=sys.stderr)
        return 1
    print(json.dumps(data, ensure_ascii=False, indent=1) if parsed.json else render(data))
    return 0

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
