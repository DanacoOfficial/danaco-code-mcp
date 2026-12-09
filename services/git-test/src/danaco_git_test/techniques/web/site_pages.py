# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/web/site_pages.py
# Responsibility:   List the HTML pages of the served directory for the runtime check and drop pages excluded by .gitignore, such as generated rustdoc output.
# Dependencies:     git, danaco_git_test/techniques/compat.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Strony HTML katalogu serwowanego dla kontroli `runtime` w przeglądarce.

Strony wykluczone przez `.gitignore` (wyniki budowy innych narzędzi, na przykład dokumentacja `target/doc` programu `cargo doc`) nie są trasami,
chyba że sam katalog serwowany jest wykluczony, bo wtedy jest wynikiem budowy strony (`dist`, `build`) i jego strony są sprawdzane."""
from __future__ import annotations

import os
import subprocess

from danaco_git_test.techniques import compat


def git_ignored(root: str, paths: list[str]) -> set[str]:
    """Funkcja zwraca ścieżki (względne wobec korzenia repozytorium), które wyklucza `.gitignore`; poza repozytorium git zwraca pusty zbiór."""
    if not paths:
        return set()
    try:
        done = subprocess.run(["git", "-C", root, "check-ignore", "--no-index", "-z", "--stdin"], input="\0".join(paths) + "\0", capture_output=True, text=True,
                              check=False, env=compat.child_environment(), timeout=60)
    except (OSError, subprocess.SubprocessError):
        return set()
    return {name for name in done.stdout.split("\0") if name}


def html_pages(site: str, root: str) -> dict[str, str]:
    """Funkcja zwraca strony HTML katalogu serwowanego jako mapę ścieżki względem tego katalogu na ścieżkę względem korzenia repozytorium (pustą bez korzenia)."""
    pages: dict[str, str] = {}
    for directory, names, files in os.walk(site):
        names[:] = sorted(name for name in names if name not in ("node_modules", ".git", "_next"))
        for name in sorted(item for item in files if item.endswith((".html", ".htm"))):
            full = os.path.join(directory, name)
            pages[os.path.relpath(full, site).replace(os.sep, "/")] = os.path.relpath(full, root).replace(os.sep, "/") if root else ""
    return pages


def without_ignored(root: str, site: str, pages: dict[str, str]) -> dict[str, str]:
    """Funkcja usuwa ze stron te, które wyklucza `.gitignore`, chyba że sam katalog serwowany jest wykluczony (wynik budowy strony, na przykład `dist`)."""
    if not root or not pages or not os.path.realpath(site).startswith(os.path.realpath(root)):
        return pages
    site_relative = os.path.relpath(site, root).replace(os.sep, "/")
    if site_relative != "." and git_ignored(root, [site_relative + "/"]):
        return pages
    ignored = git_ignored(root, [path for path in pages.values() if path])
    return {key: value for key, value in pages.items() if value not in ignored}

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
