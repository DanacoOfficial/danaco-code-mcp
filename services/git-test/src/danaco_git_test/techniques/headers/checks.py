# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/headers/checks.py
# Responsibility:   Checks the file header fields (generic Responsibility, hand-written version date) and the language of the formal comments of functions and classes.
# Dependencies:     services/git-test/src/danaco_git_test/techniques/headers/settings.py, services/git-test/src/danaco_git_test/techniques/findings.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Nagłówki i komentarze. Reguły: `headers.responsibility-generic` (pole Responsibility ogólnikowe: za krótkie, same ogólne czasowniki albo powtórzenie nazwy pliku, na przykład
„Implements x.”), `headers.version-date` (w polu Version zapisana data; wersję stempluje się z jednego źródła, czyli wersji projektu, bez daty; tryb `fix` usuwa datę) oraz
`headers.comment-language` (komentarz formalny funkcji albo klasy napisany w innym języku niż język zgodności repozytorium: `pl` domyślnie albo `en`,
pole `comment_language` sekcji `areas.headers`). Niepoprawny język zgodności daje ustalenie `headers.config-invalid`. Brak komentarza zgłasza grupa reguł `comments` kontroli reguł."""
from __future__ import annotations

import ast
import os
import re

from danaco_git_test.techniques.compat import Finding, read_text

from . import settings

FIELD = re.compile(r"^(?P<lead>[ \t]*(?:#|//|<!--|/\*|\*|--)\s*)(?P<name>Responsibility|Version):(?P<space>\s*)(?P<value>.*?)(?P<tail>\s*(?:-->|\*/)?)\s*$")
GENERIC_VERBS = {"implements", "handles", "contains", "defines", "provides", "manages", "does", "supports", "implementuje", "obsługuje", "zawiera", "definiuje", "udostępnia", "zarządza", "wykonuje"}
PLACEHOLDER_MARK = "@" * 2
PLACEHOLDERS = {"tbd", "todo", "n/a", "none", "misc", "...", "fixme", "xxx", "brak"}
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
POLISH = {"funkcja", "funkcje", "klasa", "klasy", "metoda", "zwraca", "oblicza", "sprawdza", "tworzy", "czyta", "zapisuje", "wykonuje", "dodaje", "usuwa", "ustala", "otwiera", "zamyka",
          "pobiera", "wysyła", "buduje", "zamienia", "opisuje", "przechowuje", "wczytuje", "łączy", "dzieli", "porównuje", "rozpoznaje", "uruchamia", "zgłasza", "i", "w", "z", "na", "nie",
          "dla", "oraz", "albo", "lub", "po", "do", "od", "jest", "są", "się", "gdy", "który", "która", "które", "pliku", "plik", "wartość", "listę", "ścieżkę", "tekst", "jeden", "jedną"}
ENGLISH = {"the", "and", "returns", "return", "this", "of", "is", "for", "to", "with", "function", "class", "method", "creates", "gets", "sets", "checks", "that", "from", "if", "in", "a", "an",
           "calculates", "reads", "writes", "adds", "removes", "builds", "converts", "validates", "handles", "when", "are", "be", "by", "or", "given", "into", "used"}
DEFINITION = {
    ".go": re.compile(r"^\s*func\s+"),
    ".rs": re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?(?:fn|struct|enum|trait)\s+"),
}
for _suffix in (".ts", ".tsx", ".js", ".jsx", ".mjs", ".mts"):
    DEFINITION[_suffix] = re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?(?:function\*?|class)\s+\w+")
COMMENT_LINE = re.compile(r"^\s*(?://+|/\*+|\*+/?|\*\s)\s?(.*)$")


def words_of(text: str) -> list[str]:
    """Funkcja zwraca słowa tekstu małymi literami."""
    return re.findall(r"[^\W\d_]+(?:['’-][^\W\d_]+)*", text.lower())


def generic(value: str, module: str) -> bool:
    """Funkcja zwraca prawdę, gdy opis odpowiedzialności jest ogólnikowy: pusty, zastępczy, za krótki, ogólny czasownik z jednym lub dwoma słowami albo nazwa pliku."""
    text = value.strip().rstrip(".").strip()
    words = words_of(text)
    if not words or text.lower() in PLACEHOLDERS or PLACEHOLDER_MARK in text:
        return True
    if len(words) <= 2:
        return True
    if words[0] in GENERIC_VERBS and len(words) <= 3:
        return True
    stem = set(words_of(os.path.splitext(os.path.basename(module))[0].replace("_", " ").replace("-", " ")))
    return bool(stem) and set(words) - GENERIC_VERBS <= stem | {"the", "a", "an", "and", "of", "for", "module", "file", "code"}


def header_findings(path: str, text: str, allow_date: bool, fix: bool) -> tuple[list[Finding], str]:
    """Funkcja zwraca ustalenia pól Responsibility i Version w pierwszych 40 wierszach pliku oraz treść po poprawce daty (w trybie fix)."""
    found: list[Finding] = []
    lines = text.splitlines(keepends=True)
    changed = False
    for index, raw in enumerate(lines[:40]):
        match = FIELD.match(raw.rstrip("\r\n"))
        if not match:
            continue
        number, column = index + 1, match.start("value") + 1
        if match.group("name") == "Responsibility" and not os.path.basename(path).startswith(".") and generic(match.group("value"), path):
            found.append(Finding("headers.responsibility-generic", path, number, column, f"pole Responsibility „{match.group('value')}” jest ogólnikowe; nie mówi, co moduł robi ani czym różni się od innych.",
                                 "opisz konkretną odpowiedzialność modułu jednym pełnym zdaniem (co, na czym, z jakim wynikiem)", "headers", ""))
        elif match.group("name") == "Version" and DATE.search(match.group("value")) and not allow_date:
            version = re.split(r"\s*,\s*", match.group("value"))[0].strip()
            applied = fix and bool(version) and PLACEHOLDER_MARK not in version and not DATE.fullmatch(version)
            if applied:
                lines[index] = raw.replace(match.group("value"), version, 1)
                changed = True
            found.append(Finding("headers.version-date", path, number, column, f"pole Version „{match.group('value')}” zawiera datę; wersję stempluje się z jednego źródła (wersja projektu), bez daty wpisywanej ręcznie.",
                                 f"zostaw wyłącznie wersję projektu: {version or 'wersja projektu'}", "headers", "", applied))
    return found, ("".join(lines) if changed else text)


def is_english(comment: str) -> bool:
    """Funkcja zwraca prawdę, gdy komentarz jest po angielsku: bez polskich znaków i z przewagą angielskich słów funkcyjnych."""
    if re.search(r"[ąćęłńóśźżĄĆĘŁŃÓŚŹŻ]", comment):
        return False
    words = words_of(comment)
    polish = sum(1 for word in words if word in POLISH)
    english = sum(1 for word in words if word in ENGLISH)
    return english >= 2 and english > polish * 2


def is_polish(comment: str) -> bool:
    """Funkcja zwraca prawdę, gdy komentarz jest po polsku: z polskimi znakami albo z przewagą polskich słów funkcyjnych."""
    words = words_of(comment)
    polish = sum(1 for word in words if word in POLISH)
    english = sum(1 for word in words if word in ENGLISH)
    if re.search(r"[ąćęłńóśźżĄĆĘŁŃÓŚŹŻ]", comment):
        return polish >= english
    return polish >= 2 and polish > english * 2


def language_issue(comment: str, language: str = "pl") -> bool:
    """Funkcja zwraca prawdę, gdy komentarz jest napisany w języku innym niż język zgodności `language` (`pl` albo `en`)."""
    return is_polish(comment) if language == "en" else is_english(comment)


def python_comments(path: str, text: str) -> list[tuple[int, int, str]]:
    """Funkcja zwraca komentarze formalne funkcji i klas Pythona: wiersz definicji, kolumnę i treść docstringu."""
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return []
    found = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            doc = ast.get_docstring(node)
            if doc and not node.name.startswith("__"):
                first = node.body[0]
                found.append((first.lineno, first.col_offset + 1, doc))
    return found


def other_comments(path: str, text: str) -> list[tuple[int, int, str]]:
    """Funkcja zwraca komentarze nad definicjami funkcji i klas w TypeScript, JavaScript, Go i Rust: wiersz pierwszego wiersza komentarza, kolumnę i treść."""
    pattern = DEFINITION.get(os.path.splitext(path)[1])
    if pattern is None:
        return []
    lines = text.splitlines()
    found = []
    for index, line in enumerate(lines):
        if not pattern.match(line):
            continue
        block, cursor = [], index - 1
        while cursor >= 0 and lines[cursor].strip() and COMMENT_LINE.match(lines[cursor]):
            block.insert(0, COMMENT_LINE.match(lines[cursor]).group(1))
            cursor -= 1
        if block:
            found.append((cursor + 2, 1, " ".join(block)))
    return found


LANGUAGE_TEXT = {
    "pl": ("komentarz formalny funkcji lub klasy jest napisany po angielsku; językiem zgodności repozytorium jest polski.",
           "przepisz komentarz po polsku pełnym zdaniem, zachowując nazwy identyfikatorów"),
    "en": ("komentarz formalny funkcji lub klasy jest napisany po polsku; językiem zgodności repozytorium jest angielski.",
           "przepisz komentarz po angielsku pełnym zdaniem, zachowując nazwy identyfikatorów"),
}


def comment_findings(path: str, text: str, language: str = "pl") -> list[Finding]:
    """Funkcja zwraca ustalenia języka komentarzy formalnych funkcji i klas pliku wobec języka zgodności `language`."""
    comments = python_comments(path, text) if path.endswith(".py") else other_comments(path, text)
    message, expected = LANGUAGE_TEXT[language]
    return [Finding("headers.comment-language", path, line, column, message, expected, "headers", "")
            for line, column, body in comments if language_issue(body, language)]


def analyze(root: str, names: list[str], config: dict, workdir: str) -> list[Finding]:
    """Funkcja zwraca ustalenia nagłówków i komentarzy plików repozytorium; w trybie `fix` usuwa datę z pola Version i zapisuje plik."""
    allow_date, fix = settings.allow_date(config), bool(config.get("fix"))
    try:
        language = settings.comment_language(config)
    except ValueError as error:
        return [Finding("headers.config-invalid", ".github/git-test.json", 1, 1, f"niepoprawny język zgodności komentarzy: {error}",
                        "ustaw comment_language na pl, en albo auto", "headers", "")]
    found: list[Finding] = []
    texts: dict[str, str] = {}
    for name in sorted(names):
        full = os.path.join(root, name)
        if not os.path.isfile(full) or any(part in ("node_modules", "vendor", "target", "dist") for part in name.split("/")) or "/corpus/" in name:
            continue
        text = read_text(full)
        items, updated = header_findings(name, text, allow_date, fix)
        if updated != text:
            with open(full, "w", encoding="utf-8", newline="") as stream:
                stream.write(updated)
        found += items
        texts[name] = updated
    return found + language_findings(texts, language, settings.configured_language(config))


def majority_language(comments: list[str]) -> tuple[str, int, int]:
    """Funkcja zwraca język przeważającej części komentarzy (`pl` albo `en`) oraz liczby komentarzy polskich i angielskich.

    Język jest pustym napisem, gdy rozpoznanych komentarzy jest mniej niż settings.MIN_COMMENTS albo żaden język nie ma udziału settings.MAJORITY."""
    polish = sum(1 for body in comments if is_polish(body))
    english = sum(1 for body in comments if is_english(body))
    total = polish + english
    if total < settings.MIN_COMMENTS:
        return "", polish, english
    if polish >= total * settings.MAJORITY:
        return "pl", polish, english
    if english >= total * settings.MAJORITY:
        return "en", polish, english
    return "", polish, english


def language_findings(texts: dict[str, str], language: str, configured: bool) -> list[Finding]:
    """Funkcja zwraca ustalenia języka komentarzy plików `texts`.

    Język `auto` (domyślny) to język przeważającej części komentarzy repozytorium; bez wyraźnej przewagi kontrola nie zgłasza ustaleń. Gdy język ustawiony w konfiguracji jest sprzeczny z przeważającym językiem repozytorium, wynikiem jest jedno ustalenie
    konfiguracji `headers.comment-language` zamiast ustalenia przy każdym komentarzu."""
    bodies = {name: [item for item in (python_comments(name, text) if name.endswith(".py") else other_comments(name, text))] for name, text in texts.items()}
    detected, polish, english = majority_language([body for items in bodies.values() for _line, _column, body in items])
    if language == settings.AUTO:
        if not detected:
            return []
        language = detected
    elif configured and detected and detected != language:
        names = {"pl": "polski", "en": "angielski"}
        return [Finding("headers.comment-language", ".github/git-test.json", 1, 1,
                        f"językiem zgodności komentarzy jest {names[language]} (comment_language={language}), a przeważająca część komentarzy repozytorium jest w języku "
                        f"{names[detected]} (polskich {polish}, angielskich {english}); kontrola nie zgłasza każdego komentarza osobno.",
                        f"ustaw comment_language na {detected} albo auto w sekcji areas.headers, albo przepisz komentarze na język {names[language]}", "headers", "")]
    message, expected = LANGUAGE_TEXT[language]
    return [Finding("headers.comment-language", name, line, column, message, expected, "headers", "")
            for name, items in bodies.items() for line, column, body in items if language_issue(body, language)]

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
