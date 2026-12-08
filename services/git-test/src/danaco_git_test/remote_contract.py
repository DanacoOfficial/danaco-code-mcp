#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/remote_contract.py
# Responsibility:   The contract between the remote provider and the ProgramsRun tool: the command that carries input files and returns output files, and the reading of the answer.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Umowa dostawcy zdalnego z narzędziem ProgramsRun serwera Danaco. Narzędzie przyjmuje pola `command` (polecenie bash do 20000 znaków, wykonywane w katalogu wyników
$OUTPUT_DIR), `files` (ścieżki plików na maszynie serwera, nie treść), `results_dir`, `timeout_s` i `keep_job`, a odpowiada tekstem (kod wyjścia, sekcje stdout i stderr)
oraz obiektem `structuredContent` z polami `type`, `exitCode`, `truncated`, `files` (ścieżki po stronie serwera). Dostawca nie ma więc kanału na treść plików, dlatego pliki wejściowe
niesie samo polecenie (base64 zapisane do katalogu bieżącego), a pliki wynikowe wraca w stdout jako wiersze `@@danaco-file <ścieżka base64> <treść base64>`. Moduł buduje to polecenie
i czyta odpowiedź; nie zależy od sieci."""
from __future__ import annotations

import base64
import posixpath
import re
import shlex
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

COMMAND_LIMIT = 20000
FILE_MARK = "@@danaco-file "
EMIT_FILES = ("find . -type f -print0 | while IFS= read -r -d '' f; do printf '\\n" + FILE_MARK + "%s %s' \"$(printf %s \"${f#./}\" | base64 -w0)\" \"$(base64 -w0 < \"$f\")\"; done")
OUTPUT_LINE = re.compile(r"\n" + re.escape(FILE_MARK) + r"(\S+) (\S*)")
STDOUT_SECTION = re.compile(r"--- stdout ---\n(.*?)(?:\n\n--- stderr ---\n|\n\nUWAGA: |\n\nWyniki: )", re.DOTALL)
STDERR_SECTION = re.compile(r"--- stderr ---\n(.*?)(?:\n\nUWAGA: |\n\nWyniki: )", re.DOTALL)


class ContractError(ValueError):
    """Wyjątek ContractError: wywołania albo odpowiedzi nie da się zapisać w umowie ProgramsRun (zbyt długie polecenie, niebezpieczna ścieżka, brak kodu wyjścia, obcięty wynik)."""


@dataclass
class Parsed:
    """Klasa Parsed opisuje odczytaną odpowiedź: kod wyjścia, wyjścia, pliki wynikowe i uwagę o zablokowaniu polecenia (pusty napis, gdy polecenie się wykonało)."""

    code: int
    stdout: str
    stderr: str
    files: dict[str, bytes] = field(default_factory=dict)
    blocked: str = ""


def safe_path(path: str) -> str:
    """Funkcja zwraca ścieżkę pliku względną i znormalizowaną; ścieżka bezwzględna albo wychodząca poza katalog bieżący to ContractError."""
    normal = posixpath.normpath(path)
    if posixpath.isabs(normal) or normal == ".." or normal.startswith("../"):
        raise ContractError(f"ścieżka pliku {path!r} musi leżeć w katalogu bieżącym zadania")
    return normal


def build_command(program: str, arguments: Sequence[str], files: Mapping[str, bytes]) -> str:
    """Funkcja zwraca polecenie bash do ProgramsRun: zapis plików wejściowych, uruchomienie programu, wypisanie plików wynikowych i kod wyjścia programu; za długie polecenie to ContractError."""
    lines = []
    for path, content in files.items():
        target = safe_path(path)
        lines.append(f"mkdir -p {shlex.quote(posixpath.dirname(target) or '.')} && printf %s {shlex.quote(base64.b64encode(content).decode('ascii'))} | base64 -d > {shlex.quote(target)}")
    lines += [shlex.join([program, *arguments]), "code=$?", EMIT_FILES, 'exit "$code"']
    command = "\n".join(lines)
    if len(command) > COMMAND_LIMIT:
        raise ContractError(f"polecenie ProgramsRun ma {len(command)} znaków, limit narzędzia to {COMMAND_LIMIT}; pliki wejściowe ({sum(len(c) for c in files.values())} B) są za duże na kanał zdalny")
    return command


def tool_arguments(program: str, arguments: Sequence[str], files: Mapping[str, bytes], timeout: int) -> dict:
    """Funkcja zwraca argumenty narzędzia ProgramsRun: `command` i `timeout_s` (najmniej 10 s, tyle wymaga schemat)."""
    return {"command": build_command(program, arguments, files), "timeout_s": max(10, int(timeout))}


def section(pattern: re.Pattern[str], text: str) -> str:
    """Funkcja zwraca treść sekcji odpowiedzi (stdout albo stderr) albo pusty napis, gdy program nic nie wypisał."""
    match = pattern.search(text)
    return match.group(1) if match else ""


def output_files(stdout: str, inputs: Mapping[str, bytes]) -> tuple[str, dict[str, bytes]]:
    """Funkcja zwraca stdout bez wierszy plików oraz pliki wynikowe; pliki wejściowe w niezmienionej postaci są pomijane."""
    produced: dict[str, bytes] = {}
    for match in OUTPUT_LINE.finditer(stdout):
        path, content = base64.b64decode(match.group(1)).decode("utf-8"), base64.b64decode(match.group(2))
        if inputs.get(path) != content:
            produced[path] = content
    return OUTPUT_LINE.sub("", stdout), produced


def parse_result(result: Mapping, inputs: Mapping[str, bytes]) -> Parsed:
    """Funkcja czyta odpowiedź narzędzia: kod z `structuredContent.exitCode`, stdout i stderr z sekcji tekstu, pliki z wierszy stdout; wynik zablokowany albo bez kodu wyjścia i wynik obcięty zgłaszają się jawnie."""
    data = result.get("structuredContent") or {}
    text = next((item.get("text", "") for item in result.get("content", []) if item.get("type") == "text"), "")
    if data.get("type") == "blocked":
        return Parsed(-1, "", "", {}, str(data.get("message") or text)[:300])
    if data.get("exitCode") is None:
        raise ContractError("narzędzie zdalne nie zwróciło kodu wyjścia: " + str(data.get("message") or text or "pusta odpowiedź")[:300])
    if data.get("truncated"):
        raise ContractError("wynik narzędzia zdalnego został obcięty (zapisany po stronie serwera): za dużo wyjścia albo plików wynikowych")
    stdout, files = output_files(section(STDOUT_SECTION, text), inputs)
    return Parsed(int(data["exitCode"]), stdout, section(STDERR_SECTION, text), files)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
