# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/names/checks.py
# Responsibility:   Checks members of file, directory and identifier names against the member dictionary and renames files together with their references in the fix mode.
# Dependencies:     services/git-test/src/danaco_git_test/techniques/names/settings.py, services/git-test/src/danaco_git_test/techniques/findings.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Nazwy według słownika. Człony nazw plików, katalogów i identyfikatorów (funkcje, klasy, stałe, typy) są porównywane z wykazem członów polskich (`file-name-members.tsv`: człon,
podpowiedź angielska), z tłumaczeniami (`member-translations.tsv`: człon, odpowiedniki po przecinku) i z wyjątkami (`file-name-exceptions.tsv`). Reguły: `names.polish-member`
(plik albo katalog), `names.polish-identifier` (identyfikator w kodzie). Tryb `check` tylko zgłasza z propozycją nowej nazwy, tryb `fix` zmienia nazwę pliku i odwołania w plikach tekstowych.
Brak ścieżki do słownika to ustalenie środowiskowe `environment.names-dictionary` (niesprawdzone), nigdy zaliczenie."""
from __future__ import annotations

import fnmatch
import os
import re
import unicodedata

from danaco_git_test.techniques.compat import Finding, read_text

from . import settings

SPLIT = re.compile(r"[^A-Za-z0-9ąćęłńóśźżĄĆĘŁŃÓŚŹŻ]+")
CAMEL = re.compile(r"(?<=[a-z0-9ąćęłńóśźż])(?=[A-Z])")
IDENTIFIER = {
    ".py": re.compile(r"^\s*(?:async\s+)?(?:def|class)\s+(\w+)"),
    ".go": re.compile(r"^\s*(?:func\s+(?:\([^)]*\)\s*)?|(?:var|const|type)\s+)(\w+)"),
    ".rs": re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:fn|struct|enum|trait|const|static|mod)\s+(\w+)"),
}
for _suffix in (".ts", ".tsx", ".js", ".jsx", ".mjs", ".mts"):
    IDENTIFIER[_suffix] = re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?(?:function\*?|class|const|let|var|interface|type|enum)\s+(\w+)")
TEXT_SUFFIXES = (".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".mts", ".go", ".rs", ".md", ".json", ".toml", ".yaml", ".yml", ".sh", ".tsv", ".txt", ".html", ".css")


def fold(text: str) -> str:
    """Funkcja zwraca tekst małymi literami bez znaków diakrytycznych (ł zamieniane na l)."""
    plain = text.lower().replace("ł", "l")
    return "".join(char for char in unicodedata.normalize("NFKD", plain) if not unicodedata.combining(char))


def members_of(name: str) -> list[str]:
    """Funkcja dzieli nazwę na człony po separatorach i granicach wielkości liter."""
    return [part for token in SPLIT.split(name) for part in CAMEL.split(token) if part]


class Dictionary:
    """Klasa Dictionary przechowuje wykaz członów polskich, ich angielskie odpowiedniki i wyjątki."""

    def __init__(self, members_text: str, translations_text: str, exceptions_text: str) -> None:
        self.hints: dict[str, str] = {}
        for line in members_text.splitlines():
            if line.strip() and not line.startswith("#"):
                fields = line.split("\t")
                self.hints[fold(fields[0].strip())] = fields[1].strip() if len(fields) > 1 else ""
        self.translations: dict[str, str] = {}
        for line in translations_text.splitlines():
            if line.strip() and not line.startswith("#") and "\t" in line:
                fields = line.split("\t")
                self.translations[fold(fields[0].strip())] = fields[1].split(",")[0].strip()
        self.words: set[str] = set()
        self.patterns: list[str] = []
        self.regexes: list[re.Pattern] = []
        self.identifiers: set[str] = set()
        for line in exceptions_text.splitlines():
            if not line.strip() or line.startswith("#"):
                continue
            pattern = line.split("\t")[0].strip()
            if pattern.startswith("re:"):
                self.regexes.append(re.compile(pattern[3:]))
            elif pattern.startswith("ident:"):
                self.identifiers.add(pattern[6:])
            elif "/" in pattern:
                self.patterns.append(pattern)
            else:
                self.words.add(fold(pattern))

    def replacement(self, member: str) -> str:
        """Funkcja zwraca angielski odpowiednik członu (podpowiedź ze wykazu członów, a gdy jej nie ma tłumaczenie) albo pusty napis."""
        key = fold(member)
        return self.hints.get(key) or self.translations.get(key, "")

    def polish(self, member: str) -> bool:
        """Funkcja zwraca prawdę, gdy człon jest na wykazie członów polskich i nie jest wyjątkiem."""
        key = fold(member)
        return key in self.hints and key not in self.words


def propose(dictionary: Dictionary, name: str) -> str:
    """Funkcja zwraca nazwę z członami polskimi zastąpionymi odpowiednikami; pusty napis, gdy któregoś członu nie da się zastąpić."""
    complete = True

    def swap(token: str) -> str:
        nonlocal complete
        if not dictionary.polish(token):
            return token
        target = dictionary.replacement(token)
        if not target:
            complete = False
            return token
        return target.capitalize() if token[:1].isupper() else target

    result = re.sub(r"[A-Za-ząćęłńóśźżĄĆĘŁŃÓŚŹŻ0-9]+", lambda run: "".join(swap(piece) for piece in CAMEL.split(run.group(0))), name)
    return result if complete and result != name else ""


def excepted(dictionary: Dictionary, path: str, name: str) -> bool:
    """Funkcja zwraca prawdę, gdy ścieżka albo nazwa jest objęta wyjątkiem."""
    return (any(fnmatch.fnmatch(path, item) or fnmatch.fnmatch("/" + path, item) for item in dictionary.patterns)
            or any(item.fullmatch(name) or item.fullmatch(os.path.splitext(name)[0]) for item in dictionary.regexes) or name in dictionary.identifiers)


def analyze_names(dictionary: Dictionary, files: dict[str, str]) -> list[Finding]:
    """Funkcja zwraca ustalenia nazw plików, katalogów i identyfikatorów dla plików (ścieżka do treści)."""
    found: list[Finding] = []
    seen: set[str] = set()
    for path in sorted(files):
        parts = path.split("/")
        for index, part in enumerate(parts):
            prefix = "/".join(parts[:index + 1])
            if prefix in seen:
                continue
            seen.add(prefix)
            stem = part if index < len(parts) - 1 else os.path.splitext(part)[0]
            if excepted(dictionary, prefix, part):
                continue
            bad = [member for member in members_of(stem) if dictionary.polish(member)]
            if bad:
                proposal = propose(dictionary, stem)
                kind = "katalogu" if index < len(parts) - 1 else "pliku"
                found.append(Finding("names.polish-member", prefix, 1, 1, f"nazwa {kind} {part} zawiera człon polski ({', '.join(sorted(set(bad)))}); nazwy nadaje się po angielsku według funkcji.",
                                     (f"zmień nazwę na {proposal}{part[len(stem):]}" if proposal else "wybierz standardowy termin techniczny (rules/glossary.md)"), "names", ""))
        pattern = IDENTIFIER.get(os.path.splitext(path)[1])
        if pattern is None:
            continue
        for number, line in enumerate(files[path].splitlines(), 1):
            match = pattern.match(line)
            if not match or match.group(1).startswith("__") or match.group(1) in dictionary.identifiers:
                continue
            bad = [member for member in members_of(match.group(1)) if dictionary.polish(member)]
            if bad:
                proposal = propose(dictionary, match.group(1))
                found.append(Finding("names.polish-identifier", path, number, match.start(1) + 1, f"identyfikator {match.group(1)} zawiera człon polski ({', '.join(sorted(set(bad)))}).",
                                     f"zmień nazwę na {proposal}" if proposal else "wybierz standardowy termin techniczny", "names", ""))
    return found


def rename_with_references(root: str, files: dict[str, str], findings: list[Finding], dictionary: Dictionary) -> list[Finding]:
    """Funkcja zmienia nazwy plików z ustaleniem `names.polish-member` i poprawia odwołania (pełna ścieżka i nazwa modułu bez rozszerzenia) w plikach tekstowych; zwraca ustalenia z fix_applied."""
    done: list[Finding] = []
    for item in findings:
        if item.rule != "names.polish-member" or item.expected.startswith("wybierz") or not os.path.isfile(os.path.join(root, item.path)):
            continue
        folder, base = os.path.split(item.path)
        stem, extension = os.path.splitext(base)
        target = propose(dictionary, stem)
        new_path = os.path.join(folder, target + extension)
        if not target or os.path.exists(os.path.join(root, new_path)):
            done.append(item)
            continue
        os.rename(os.path.join(root, item.path), os.path.join(root, new_path))
        for name, text in files.items():
            if name == item.path or not name.endswith(TEXT_SUFFIXES):
                continue
            changed = text.replace(item.path, new_path)
            changed = re.sub(rf"(?<![\w-]){re.escape(stem)}(?![\w-])", target, changed) if name.endswith((".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".mts", ".go", ".rs")) else changed
            if changed != text:
                with open(os.path.join(root, name), "w", encoding="utf-8") as stream:
                    stream.write(changed)
        done.append(Finding(**{**item.to_dict(), "stack": (), "fix_applied": True}))
    return done


def _read_files(root: str, names: list[str]) -> dict[str, str]:
    """Funkcja zwraca treść plików tekstowych repozytorium według nazw; pozostałe pliki (binarne, w node_modules, nieistniejące) mają pustą treść."""
    files = {name: read_text(os.path.join(root, name)) for name in names if os.path.isfile(os.path.join(root, name)) and name.endswith(TEXT_SUFFIXES) and "node_modules/" not in name}
    for name in names:
        files.setdefault(name, "")
    return files


def _apply_fixes(root: str, files: dict[str, str], found: list[Finding], dictionary: Dictionary) -> list[Finding]:
    """Funkcja zmienia nazwy plików z odwołaniami i zwraca ustalenia, w których poprawione pozycje mają znacznik fix_applied."""
    applied = rename_with_references(root, files, found, dictionary)
    keys = {(item.path, item.rule) for item in applied}
    return [next(item for item in applied if (item.path, item.rule) == (old.path, old.rule)) if (old.path, old.rule) in keys else old for old in found]


def analyze(root: str, names: list[str], config: dict, workdir: str) -> list[Finding]:
    """Funkcja czyta słownik z ustawień i zwraca ustalenia nazw repozytorium; w trybie `fix` zmienia nazwy plików. Bez słownika zwraca ustalenie środowiskowe."""
    paths = settings.dictionary_paths(config)
    if not paths:
        return [Finding("environment.names-dictionary", ".", 1, 1, "nie ustawiono ścieżek słownika nazw (DANACO_CODE_MCP_GIT_TEST_NAMES_MEMBERS, DANACO_CODE_MCP_GIT_TEST_NAMES_TRANSLATIONS, DANACO_CODE_MCP_GIT_TEST_NAMES_EXCEPTIONS); kontrola nazw jest niesprawdzona.")]
    dictionary = Dictionary(*(read_text(path) if path and os.path.isfile(path) else "" for path in paths))
    files = _read_files(root, names)
    found = analyze_names(dictionary, files)
    return _apply_fixes(root, files, found, dictionary) if config.get("fix") else found

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
