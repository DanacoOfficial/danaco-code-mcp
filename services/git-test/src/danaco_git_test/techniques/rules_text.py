#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/rules_text.py
# Responsibility:   Text rules: conflict markers, documentation freshness, header version source and comment coverage of functions.
# Dependencies:     services/git-test/src/danaco_git_test/techniques/findings.py, services/git-test/src/danaco_git_test/techniques/rules_source.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Reguły tekstu: znaczniki konfliktu scalania i pliki w stanie konfliktu (`conflict.marker`, `conflict.file`), aktualność dokumentacji (`docs.dangling-reference`: odnośnik
albo ścieżka w tekście do nieistniejącego pliku, `docs.transitional-wording`: opis stanu przejściowego), zgodność wersji w nagłówkach z jednym źródłem wersji
(`headers.version-source`) oraz pokrycie funkcji komentarzem formalnym (`comments.function-missing`, `comments.sentence`)."""
from __future__ import annotations

import ast
import fnmatch
import json
import os
import re
import subprocess

from danaco_git_test.techniques.compat import Finding, read_text
from danaco_git_test.techniques.rules_source import language_of, units_of

OPENING = re.compile(r"^<{7}(?: .*)?$")
SEPARATOR = re.compile(r"^={7}$")
CLOSING = re.compile(r"^>{7}(?: .*)?$")
CONFLICT_FILE = re.compile(r"(?:\.orig|\.rej|\.BACKUP\.\d+|\.BASE\.\d+|\.LOCAL\.\d+|\.REMOTE\.\d+)$|\(conflicted copy|_BASE_\d+|_LOCAL_\d+|_REMOTE_\d+")
LINK = re.compile(r"\]\((?P<target>[^)\s#]+)(?:#[^)\s]*)?(?:\s+\"[^\"]*\")?\)")
BACKTICK_PATH = re.compile(r"`(?P<target>(?:\./|\.\./)?[\w.-]+(?:/[\w.@-]+)+\.[A-Za-z0-9]{1,6})`")
TRANSITIONAL = re.compile(r"\b(?:tymczasowo|docelowo|w trakcie (?:wdrażania|migracji|prac)|do czasu wdrożenia|po wdrożeniu|wkrótce|planowan\w+|TODO|TBD|work in progress|temporary|will be replaced|to be implemented)\b", re.IGNORECASE)
HEADER_VERSION = re.compile(r"^[ \t]*(?:#|//|<!--|/\*|\*|--)\s*Version:\s*(?P<version>\d+\.\d+\.\d+(?:[-+][\w.]+)?)", re.MULTILINE)
DOC_EXTENSIONS = (".md",)
DOCUMENTATION_ROOTS = ("docs/", "README.md", "CONTRIBUTING.md", "SECURITY.md", "CHANGELOG.md")


def unmerged(root: str) -> list[str]:
    """Zwraca ścieżki w stanie konfliktu według indeksu git (wpisy niescalone)."""
    done = subprocess.run(["git", "-C", root, "ls-files", "-u", "-z"], capture_output=True, text=True, check=False)
    return sorted({entry.split("\t", 1)[1] for entry in done.stdout.split("\0") if "\t" in entry})


def conflict_findings(root: str, files: list[str]) -> list[Finding]:
    """Zwraca znaczniki konfliktu w treści plików tekstowych, pliki o nazwach pozostawianych przez narzędzia scalania i pliki niescalone w indeksie."""
    found = []
    for name in unmerged(root):
        found.append(Finding("conflict.file", name, 1, 1, "plik jest w stanie konfliktu scalania (wpis niescalony w indeksie)", "Rozwiąż konflikt i oznacz plik jako rozwiązany: git add.", "rules", ""))
    for name in files:
        if CONFLICT_FILE.search(os.path.basename(name)):
            found.append(Finding("conflict.file", name, 1, 1, "nazwa pliku wskazuje pozostałość konfliktu lub kopii scalania", "Usuń plik pozostawiony przez narzędzie scalania.", "rules", ""))
            continue
        open_conflict = False
        for number, line in enumerate(read_text(os.path.join(root, name)).splitlines(), 1):
            if OPENING.match(line):
                open_conflict = True
            elif open_conflict and SEPARATOR.match(line):
                pass
            elif open_conflict and CLOSING.match(line):
                open_conflict = False
            else:
                continue
            found.append(Finding("conflict.marker", name, number, 1, f"znacznik konfliktu scalania `{line[:7]}`", "Rozwiąż konflikt: zostaw jedną wersję i usuń znaczniki.", "rules", ""))
    return found


def _exists(root: str, base: str, target: str, files: set[str]) -> bool:
    """Sprawdza, czy ścieżka z dokumentu wskazuje plik albo katalog repozytorium (względem dokumentu albo korzenia)."""
    for candidate in (os.path.normpath(os.path.join(os.path.dirname(base), target)), os.path.normpath(target.lstrip("./")) if not target.startswith("..") else ""):
        candidate = candidate.replace(os.sep, "/")
        if candidate and (candidate in files or any(item.startswith(candidate.rstrip("/") + "/") for item in files) or os.path.exists(os.path.join(root, candidate))):
            return True
    return False


def documentation_findings(root: str, files: list[str], config: dict) -> list[Finding]:
    """Zwraca ustalenia aktualności dokumentów Markdown: odwołania do nieistniejących plików i opisy stanu przejściowego (pominięcie: CHANGELOG i wzorce rules.docs_ignore)."""
    known = set(files)
    ignore = config.get("rules", {}).get("docs_ignore", ["CHANGELOG.md", "docs/adr/*", "docs/decisions/*"])
    found = []
    for name in files:
        if not name.endswith(DOC_EXTENSIONS) or any(fnmatch.fnmatch(name, pattern) for pattern in ignore):
            continue
        in_fence = False
        for number, line in enumerate(read_text(os.path.join(root, name)).splitlines(), 1):
            if line.lstrip().startswith("```"):
                in_fence = not in_fence
                continue
            if in_fence:
                continue
            for pattern in (LINK, BACKTICK_PATH):
                for match in pattern.finditer(line):
                    target = match.group("target")
                    if re.match(r"^(?:[a-z]+:|/|~|\$|@|<)", target) or any(char in target for char in "*{}<>$") or target.startswith(("../../..",)):
                        continue
                    if not _exists(root, name, target, known):
                        found.append(Finding("docs.dangling-reference", name, number, match.start("target") + 1, f"odwołanie do nieistniejącego pliku {target}", "Popraw ścieżkę albo usuń odwołanie; dokument opisuje wyłącznie stan bieżący.", "rules", "markdown"))
            match = TRANSITIONAL.search(line)
            if match:
                found.append(Finding("docs.transitional-wording", name, number, match.start() + 1, f"opis stanu przejściowego: \"{match.group(0)}\"", "Dokument opisuje stan bieżący; usuń zapowiedzi, plany i stany tymczasowe (plan należy do zgłoszenia, nie do dokumentu).", "rules", "markdown"))
    return found


def version_source(root: str, config: dict) -> tuple[str, str] | None:
    """Zwraca jedyne źródło wersji repozytorium: nazwę i wersję z pliku VERSION, package.json, pyproject.toml albo Cargo.toml (pole rules.version_file wskazuje plik VERSION)."""
    explicit = config.get("rules", {}).get("version_file")
    candidates = [explicit] if explicit else ["VERSION", "package.json", "pyproject.toml", "Cargo.toml"]
    for name in candidates:
        path = os.path.join(root, name)
        if not os.path.isfile(path):
            continue
        text = read_text(path)
        if name.endswith("package.json"):
            version = str(json.loads(text).get("version", "")) if text.strip() else ""
        elif name.endswith((".toml",)):
            match = re.search(r'^version\s*=\s*"([^"]+)"', text, re.MULTILINE)
            version = match.group(1) if match else ""
        else:
            version = text.strip().splitlines()[0].strip() if text.strip() else ""
        if re.fullmatch(r"\d+\.\d+\.\d+(?:[-+][\w.]+)?", version):
            return name, version
    return None


def version_findings(root: str, files: list[str], config: dict) -> list[Finding]:
    """Zwraca nagłówki z wersją różną od jedynego źródła wersji; ręczna zmiana wersji w nagłówku jest odrzucana, nagłówek zapisuje narzędzie add-headers."""
    source = version_source(root, config)
    if source is None:
        return []
    found = []
    for name in files:
        if os.path.basename(name) in ("package.json", "pyproject.toml", "Cargo.toml", "VERSION") or not name.endswith((".py", ".ts", ".tsx", ".js", ".go", ".rs", ".md", ".sh", ".sql")):
            continue
        text = read_text(os.path.join(root, name))
        match = HEADER_VERSION.search("\n".join(text.splitlines()[:16]))
        if match and match.group("version") != source[1]:
            line = text[: text.find(match.group(0))].count("\n") + 1
            found.append(Finding("headers.version-source", name, line, match.start("version") - match.start(0) + 1, f"wersja nagłówka {match.group('version')} różni się od wersji {source[1]} z {source[0]}",
                                 "Wersję nagłówka zapisuje narzędzie z jednego źródła wersji; nie zmieniaj jej ręcznie.", "rules", language_of(name) or ""))
    return found


def fix_header_versions(root: str, found: list[Finding], config: dict) -> set[tuple[str, int]]:
    """Zapisuje w nagłówkach wskazanych ustaleniami wersję z jedynego źródła wersji i zwraca poprawione miejsca (ścieżka, wiersz); operacja jest idempotentna."""
    source = version_source(root, config)
    fixed: set[tuple[str, int]] = set()
    if source is None:
        return fixed
    for item in found:
        if item.rule != "headers.version-source":
            continue
        path = os.path.join(root, item.path)
        with open(path, encoding="utf-8", newline="") as stream:
            text = stream.read()
        lines = text.splitlines(keepends=True)
        line = lines[item.line - 1]
        start = item.column - 1
        replaced = re.sub(r"^\d+\.\d+\.\d+(?:[-+][\w.]+)?", source[1], line[start:])
        if replaced != line[start:]:
            lines[item.line - 1] = line[:start] + replaced
            with open(path, "w", encoding="utf-8", newline="") as stream:
                stream.write("".join(lines))
        fixed.add((item.path, item.line))
    return fixed


def _documented_before(lines: list[str], line: int, language: str) -> str | None:
    """Zwraca tekst komentarza dokumentującego bezpośrednio nad funkcją (pomijając dekoratory i atrybuty) albo None, gdy komentarza nie ma."""
    index = line - 2
    while index >= 0 and lines[index].strip().startswith(("@", "#[", "export ", "pub ", "async ")) and not lines[index].strip().startswith(("//", "/*")):
        index -= 1
    collected: list[str] = []
    while index >= 0 and (lines[index].strip().startswith(("//", "/*", "*", "///", "*/")) or lines[index].strip().endswith("*/")):
        collected.insert(0, lines[index].strip())
        index -= 1
    if index < 0 or (index == 0 and lines[0].startswith("#!")):
        collected = _without_file_header(collected)
    return " ".join(collected) if collected else None


def _without_file_header(collected: list[str]) -> list[str]:
    """Zwraca część bloku komentarza sięgającego początku pliku, która leży po nagłówku pliku (wiersz Copyright, koniec na wierszu License)."""
    if not any("Copyright" in row for row in collected):
        return collected
    ends = [position for position, row in enumerate(collected) if "License:" in row]
    return collected[ends[-1] + 1:] if ends else []


def comment_findings(root: str, files: list[str], config: dict) -> list[Finding]:
    """Zwraca funkcje bez komentarza formalnego (docstring Pythona, komentarz nad funkcją w TypeScript, Go i Rust) oraz komentarze niekończące się zdaniem."""
    minimum = int(config.get("rules", {}).get("comment_min_lines", 3))
    found = []
    for name in files:
        language = language_of(name)
        if language is None or name.endswith((".d.ts", ".min.js")) or re.search(r"(?:^|/)(?:tests?|test-suite|__tests__)/|_test\.go$|\.(?:test|spec)\.|(?:^|/)test_", name):
            continue
        text = read_text(os.path.join(root, name))
        lines = text.splitlines()
        if language == "python":
            found += _python_comments(name, text, minimum)
            continue
        for unit in units_of(name, text):
            if unit.lines < minimum:
                continue
            comment = _documented_before(lines, unit.line, language)
            if comment is None:
                found.append(Finding("comments.function-missing", name, unit.line, unit.column, f"funkcja {unit.name} nie ma komentarza formalnego", "Dodaj nad funkcją komentarz dokumentujący w pełnym zdaniu: co robi, zwraca i kiedy zgłasza błąd.", "rules", language,
                                     end_line=unit.line + unit.lines - 1))
            elif not re.search(r"[.:?!]\s*(?:\*/)?\s*$", comment):
                found.append(Finding("comments.sentence", name, unit.line, unit.column, f"komentarz funkcji {unit.name} nie kończy się pełnym zdaniem", "Zakończ komentarz kropką; komentarz ma być zdaniem oznajmującym.", "rules", language,
                                     end_line=unit.line + unit.lines - 1))
    return found


def _python_comments(name: str, text: str, minimum: int) -> list[Finding]:
    """Zwraca funkcje i klasy Pythona bez docstringu albo z docstringiem niekończącym się zdaniem."""
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return []
    found = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) or (node.end_lineno or node.lineno) - node.lineno + 1 < minimum:
            continue
        docstring = ast.get_docstring(node)
        kind = "klasa" if isinstance(node, ast.ClassDef) else "funkcja"
        if docstring is None:
            found.append(Finding("comments.function-missing", name, node.lineno, node.col_offset + 1, f"{kind} {node.name} nie ma komentarza formalnego (docstring)", "Dodaj docstring w pełnym zdaniu: co robi, zwraca i kiedy zgłasza błąd.", "rules", "python",
                                 end_line=node.end_lineno or node.lineno))
        elif not re.search(r"[.:?!)]\s*$", docstring.strip().splitlines()[0]):
            found.append(Finding("comments.sentence", name, node.lineno, node.col_offset + 1, f"docstring {node.name} nie kończy pierwszego wiersza pełnym zdaniem", "Zakończ pierwszy wiersz kropką; opis ma być zdaniem oznajmującym.", "rules", "python",
                                 end_line=node.end_lineno or node.lineno))
    return found


# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
