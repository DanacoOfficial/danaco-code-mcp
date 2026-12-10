# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/files/src/danaco_files/outline.py
# Responsibility:   Zarys pliku bez programów zewnętrznych dla programu Files: Python (ast), Markdown, JSON, CSV, wzorce, koniec bloku i wycinek JSON.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Zarys pliku bez programów zewnętrznych dla narzędzi programu Files (czysta logika, tylko biblioteka standardowa).

Wiersz zarysu to krotka (początek, koniec albo None, głębokość, etykieta). Zarys z Universal Ctags i wybór metody zarysu leżą w module
`ops`, który udostępnia też nazwy tego modułu."""
from __future__ import annotations

import ast
import csv
import json
import re

_JSON_TOKEN = re.compile(r"\.?([^.\[\]]+)|\[(\d+)\]|\[\"([^\"]*)\"\]|\['([^']*)'\]")


def _python_signature(node) -> str:
    """Funkcja zwraca podpis klasy albo funkcji Pythona; argumenty dłuższe niż 80 znaków są skracane."""
    if isinstance(node, ast.ClassDef):
        bases = ", ".join(ast.unparse(base) for base in node.bases)
        return f"class {node.name}({bases})" if bases else f"class {node.name}"
    prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
    arguments = ast.unparse(node.args)
    if len(arguments) > 80:
        arguments = arguments[:77] + "…"
    return f"{prefix} {node.name}({arguments})"


def _python_nodes(tree) -> list[tuple[int, int, int, str, str, str]]:
    """Zwraca krotki (początek, koniec, głębokość, rodzaj, podpis, nazwa kwalifikowana) dla klas i funkcji."""
    found: list[tuple[int, int, int, str, str, str]] = []

    def walk(body, depth: int, scope: str) -> None:
        """Funkcja dopisuje klasy i funkcje z `body` oraz rekurencyjnie z ich ciał."""
        for node in body:
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                start = min([node.lineno] + [d.lineno for d in node.decorator_list])
                qualified = f"{scope}.{node.name}" if scope else node.name
                found.append((start, node.end_lineno or node.lineno, depth, "class" if isinstance(node, ast.ClassDef) else "def",
                              _python_signature(node), qualified))
                walk(node.body, depth + 1, qualified)

    walk(tree.body, 0, "")
    return found


def python_outline(text: str) -> list[tuple[int, int | None, int, str]]:
    """(początek, koniec, głębokość, podpis); SyntaxError przechodzi do wywołującego."""
    return [(s, e, d, sig) for s, e, d, _, sig, _ in _python_nodes(ast.parse(text))]


_REGEX_OUTLINE = re.compile(
    r"^\s*(?:export\s+)?(?:default\s+)?(?:public\s+|private\s+|protected\s+|static\s+|async\s+|abstract\s+|final\s+)*"
    r"(?:(?:def|class|function|func|fn|fun|interface|struct|enum|trait|impl|module|namespace|type|object|record)\s+[\w$.<>]+"
    r"|(?:const|let|var)\s+[\w$]+\s*=\s*(?:async\s*)?(?:\([^)]*\)|[\w$]+)\s*=>)")


def regex_outline(lines: list[str]) -> list[tuple[int, int | None, int, str]]:
    """Funkcja zwraca zarys z wierszy pasujących do wzorca deklaracji (klasy, funkcje, typy) dla języków bez parsera."""
    result: list[tuple[int, int | None, int, str]] = []
    for number, line in enumerate(lines, 1):
        if _REGEX_OUTLINE.match(line):
            indent = (len(line) - len(line.lstrip())) // 4
            result.append((number, None, min(indent, 6), line.strip()[:120]))
    return result


def markdown_outline(lines: list[str]) -> list[tuple[int, int | None, int, str]]:
    """Funkcja zwraca zarys z nagłówków Markdown poza blokami kodu."""
    result: list[tuple[int, int | None, int, str]] = []
    fenced = False
    for number, line in enumerate(lines, 1):
        if line.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
        match = None if fenced else re.match(r"^(#{1,6})\s+(.*\S)\s*$", line)
        if match:
            result.append((number, None, len(match.group(1)) - 1, f"{match.group(1)} {match.group(2)}"[:120]))
    return result


def json_outline(text: str) -> list[tuple[int, int | None, int, str]]:
    """Klucze najwyższego poziomu JSON z typem i rozmiarem (numer „wiersza” to kolejność klucza)."""
    data = json.loads(text)
    rows: list[tuple[int, int | None, int, str]] = []
    if isinstance(data, dict):
        for index, (key, value) in enumerate(data.items(), 1):
            rows.append((index, None, 0, f"{key}: {_shape(value)}"))
    else:
        rows.append((1, None, 0, _shape(data)))
    return rows


def _shape(value) -> str:
    """Funkcja zwraca opis wartości JSON: `obiekt(N)`, `lista(N)`, nazwę typu albo `null`."""
    if isinstance(value, dict):
        return f"obiekt({len(value)})"
    if isinstance(value, list):
        return f"lista({len(value)})"
    return type(value).__name__ if value is not None else "null"


def csv_outline(lines: list[str], delimiter: str) -> list[tuple[int, int | None, int, str]]:
    """Funkcja zwraca zarys pliku CSV albo TSV: kolumny nagłówka i liczbę wierszy danych."""
    if not lines:
        return []
    header = next(csv.reader([lines[0]], delimiter=delimiter), [])
    return [(1, None, 0, f"kolumny({len(header)}): " + ", ".join(header)[:300]), (len(lines), None, 0, f"wierszy danych: {max(len(lines) - 1, 0)}")]


def python_symbol_rows(text: str) -> list[str]:
    """Funkcja zwraca wiersze `<wiersz>: <rodzaj> <Klasa.metoda>(<argumenty>)` dla klas i funkcji Pythona, bez treści.

    Funkcja używa tego samego parsera `ast` co zarys; SyntaxError przechodzi do wywołującego."""
    rows: list[str] = []
    for start, _end, _depth, _kind, signature, qualified in _python_nodes(ast.parse(text)):
        head, bracket, tail = signature.partition("(")
        name = qualified.rsplit(".", 1)[-1]
        rows.append(f"{start}: {head[:len(head) - len(name)]}{qualified}{bracket}{tail}")
    return rows


def format_outline(rows: list[tuple[int, int | None, int, str]]) -> list[str]:
    """Funkcja zwraca wiersze zarysu w postaci `<początek>-<koniec>\\t<wcięcie><etykieta>`."""
    return [f"{start}-{end}\t{'  ' * depth}{label}" if end and end != start else f"{start}\t{'  ' * depth}{label}"
            for start, end, depth, label in rows]


def block_end(lines: list[str], start: int) -> int:
    """Zwraca koniec bloku rozpoczętego w wierszu `start` (1-based), wykrywany po nawiasach klamrowych albo wcięciu. To heurystyka dla języków bez parsera."""
    first = lines[start - 1]
    depth, seen = 0, False
    if "{" in first or (start < len(lines) and lines[start].strip().startswith("{")):
        for number in range(start, len(lines) + 1):
            for char in lines[number - 1]:
                if char == "{":
                    depth += 1
                    seen = True
                elif char == "}":
                    depth -= 1
            if seen and depth <= 0:
                return number
        return len(lines)
    indent = len(first) - len(first.lstrip())
    end = start
    for number in range(start + 1, len(lines) + 1):
        line = lines[number - 1]
        if line.strip() and len(line) - len(line.lstrip()) <= indent:
            break
        if line.strip():
            end = number
    return end


def json_select(data, path: str):
    """Wybiera element po ścieżce `a.b[0].c`; LookupError z opisem, gdzie ścieżka się urywa."""
    position, current = 0, data
    path = path.strip()
    if path in ("", "$"):
        return data
    path = path.removeprefix("$")
    walked = "$"
    while position < len(path):
        match = _JSON_TOKEN.match(path, position)
        if not match or match.end() == position:
            raise LookupError(f"Ścieżka json_path ma niepoprawną składnię w pozycji {position}: {path!r}.")
        position = match.end()
        key, index, double, single = match.groups()
        if index is not None:
            if not isinstance(current, list) or int(index) >= len(current):
                raise LookupError(f"Ścieżka json_path urywa się w {walked}: brak elementu [{index}].")
            current, walked = current[int(index)], f"{walked}[{index}]"
        else:
            name = key if key is not None else double if double is not None else single
            if not isinstance(current, dict) or name not in current:
                available = ", ".join(list(current)[:10]) if isinstance(current, dict) else ""
                raise LookupError(f"Ścieżka json_path urywa się w {walked}: brak klucza {name}." + (f" Dostępne: {available}." if available else ""))
            current, walked = current[name], f"{walked}.{name}"
    return current


def json_limit_depth(value, depth: int):
    """Zastępuje poddrzewa głębsze niż `depth` krótkimi znacznikami."""
    if depth < 0:
        return value
    if isinstance(value, dict):
        return {k: json_limit_depth(v, depth - 1) for k, v in value.items()} if depth > 0 else f"{{…{len(value)}}}"
    if isinstance(value, list):
        return [json_limit_depth(v, depth - 1) for v in value] if depth > 0 else f"[…{len(value)}]"
    return value

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
