# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/areas/conflicts.py
# Responsibility:   Reference area: merge conflict markers and conflict leftovers, used as the template of a plugin module and its corpus.
# Dependencies:     danaco_git_test/area.py, danaco_git_test/registry.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Obszar wzorcowy `conflicts`: znaczniki konfliktu scalania w treści plików oraz pliki w stanie konfliktu; służy jako wzór modułu wtyczki (rejestracja, ustalenia z miejscem, korpus)."""
from __future__ import annotations

import re

from danaco_git_test.area import Area, AreaContext
from danaco_git_test.finding import Finding
from danaco_git_test.registry import register
from danaco_git_test.techniques.languages.ecosystems import is_excluded

OPENING = re.compile(r"^<{7}(?: .*)?$")
SEPARATOR = re.compile(r"^={7}$")
CLOSING = re.compile(r"^>{7}(?: .*)?$")
LEFTOVER = re.compile(r"(?:\.orig|\.rej|\.BACKUP\.\d+|\.BASE\.\d+|\.LOCAL\.\d+|\.REMOTE\.\d+)$|\(conflicted copy")


@register
class Conflicts(Area):
    """Klasa Conflicts wykrywa znaczniki konfliktu scalania i pozostałości po narzędziach scalania."""

    id = "conflicts"
    title = "konflikty scalania"
    scopes = ("staged", "full", "release")

    def analyze(self, ctx: AreaContext) -> list[Finding]:
        """Zwraca ustalenia: nierozwiązane wpisy indeksu, nazwy pozostałości i kompletne bloki znaczników (otwarcie, separator, zamknięcie); korpus błędów, zależności i wyniki budowy są pomijane."""
        found = [Finding("conflict.file", name, 1, 1, "plik jest w stanie konfliktu scalania (wpis niescalony w indeksie)", "Rozwiąż konflikt i oznacz plik: git add.")
                 for name in sorted({entry.split("\t", 1)[1] for entry in ctx.git("ls-files", "-u", "-z").split("\0") if "\t" in entry})]
        for name in ctx.files:
            if is_excluded(name):
                continue
            if LEFTOVER.search(name):
                found.append(Finding("conflict.file", name, 1, 1, "nazwa pliku wskazuje pozostałość po konflikcie scalania", "Usuń plik pozostawiony przez narzędzie scalania."))
                continue
            inside = False
            for number, line in enumerate(ctx.read(name).splitlines(), 1):
                if OPENING.match(line):
                    inside = True
                elif inside and SEPARATOR.match(line):
                    pass
                elif inside and CLOSING.match(line):
                    inside = False
                else:
                    continue
                found.append(Finding("conflict.marker", name, number, 1, f"znacznik konfliktu scalania `{line[:7]}`", "Rozwiąż konflikt: zostaw jedną wersję i usuń znaczniki."))
        return found

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
