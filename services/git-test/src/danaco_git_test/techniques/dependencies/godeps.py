# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/dependencies/godeps.py
# Responsibility:   Go dependencies: go.mod requirements, imports of the sources and go.sum.
# Dependencies:     services/git-test/src/danaco_git_test/techniques/findings.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Zależności Go: wymagania go.mod, importy plików .go i sumy go.sum. Reguły: `dependencies.undeclared` (import modułu, którego go.mod nie wymaga), `dependencies.unused`
(wymagany moduł bezpośredni bez importu), `dependencies.duplicate` (ten sam moduł dwa razy w go.mod) i `dependencies.lockfile-mismatch` (wymaganie bez sumy w go.sum)."""
from __future__ import annotations

import os
import re

from danaco_git_test.techniques.compat import Finding

REQUIRE = re.compile(r"^\s*(?:require\s+)?([A-Za-z0-9][\w.\-]*\.[\w.\-]*/[\w.\-/~]+)\s+(v[\w.+\-]+)(\s*//\s*indirect)?\s*$")
IMPORT_LINE = re.compile(r'^\s*(?:[\w.]+\s+)?"([^"]+)"')


def requirements(text: str) -> list[tuple[str, str, int, bool]]:
    """Funkcja zwraca wymagania go.mod: moduł, wersję, wiersz i znacznik zależności pośredniej."""
    found, inside = [], False
    for number, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if stripped.startswith("require ("):
            inside = True
            continue
        if inside and stripped == ")":
            inside = False
            continue
        if stripped.startswith("require ") or inside:
            match = REQUIRE.match(line)
            if match:
                found.append((match.group(1), match.group(2), number, bool(match.group(3))))
    return found


def go_imports(text: str) -> list[tuple[str, int, int]]:
    """Funkcja zwraca ścieżki importów pliku .go z wierszem i kolumną."""
    found, block = [], False
    for number, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if stripped.startswith("import ("):
            block = True
            continue
        if block and stripped == ")":
            block = False
            continue
        if block or stripped.startswith("import "):
            target = stripped[len("import "):] if stripped.startswith("import ") else stripped
            match = IMPORT_LINE.match(target)
            if match:
                found.append((match.group(1), number, line.index(match.group(1)) + 1))
    return found


def analyze(files: dict[str, str], skip: set[str]) -> list[Finding]:
    """Funkcja zwraca ustalenia zależności Go dla plików (ścieżka do treści); każdy go.mod obejmuje pliki .go swojego katalogu i podkatalogów bez własnego go.mod."""
    found: list[Finding] = []
    mods = sorted(path for path in files if os.path.basename(path) == "go.mod")
    folders = {os.path.dirname(path) for path in mods}
    for mod in mods:
        folder, text = os.path.dirname(mod), files[mod]
        module = re.search(r"^module\s+(\S+)", text, re.MULTILINE)
        own = module.group(1) if module else ""
        needs = requirements(text)
        required = [item[0] for item in needs]
        used: set[str] = set()
        seen: dict[str, int] = {}
        for name, _, number, _ in needs:
            if name in seen:
                found.append(Finding("dependencies.duplicate", mod, number, 1, f"moduł {name} jest wymagany drugi raz (pierwsze wymaganie w wierszu {seen[name]}).", "zostaw jedno wymaganie", "dependencies", "go"))
            seen.setdefault(name, number)
        for path in sorted(files):
            if not path.endswith(".go") or (folder and not path.startswith(folder + "/")):
                continue
            nearest = max((item for item in folders if not item or path.startswith(item + "/")), key=len, default="")
            if nearest != folder:
                continue
            for target, number, column in go_imports(files[path]):
                if target == own or target.startswith(own + "/") if own else False:
                    continue
                hit = next((name for name in required if target == name or target.startswith(name + "/")), None)
                if hit:
                    used.add(hit)
                elif "." in target.split("/")[0] and target not in skip:
                    found.append(Finding("dependencies.undeclared", path, number, column, f"import {target}, którego żadne wymaganie w {mod} nie obejmuje; `go build` zakończy się błędem brakującego modułu.", f"uruchom `go get {target}` albo dopisz wymaganie do {mod}", "dependencies", "go"))
        for name, _, number, indirect in needs:
            if not indirect and name not in used and name not in skip:
                found.append(Finding("dependencies.unused", mod, number, 1, f"moduł {name} jest wymagany bezpośrednio, a żaden plik .go go nie importuje.", "uruchom `go mod tidy`", "dependencies", "go"))
        sums = os.path.join(folder, "go.sum")
        if sums in files:
            lines = files[sums]
            for name, version, number, _ in needs:
                if f"{name} {version}" not in lines:
                    found.append(Finding("dependencies.lockfile-mismatch", mod, number, 1, f"go.sum ({sums}) nie zawiera sumy {name} {version}; budowa z -mod=readonly zakończy się błędem.", "uruchom `go mod tidy` i zatwierdź go.sum", "dependencies", "go"))
    return found

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
