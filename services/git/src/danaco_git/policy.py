# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git/src/danaco_git/policy.py
# Responsibility:   Polityka zapisów w repozytorium.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Polityka zapisów w repozytorium: gałęzie chronione, konwencja komunikatów, stopka autorstwa, pliki z poświadczeniami."""
from __future__ import annotations

import fnmatch
import os
import re

from danaco_core import mcp_environment, mcp_guard

from danaco_git.repo import GitError

FOOTER = "Co-Authored-By: Danaco Agent in Danaco Code CLI [danaco-agent-5-0] <support@danaco-group.pl>"
FOOTER_MARKER = "co-authored-by: danaco agent in danaco code cli"
PROTECTED_VARIABLE = "DANACO_CODE_MCP_GIT_PROTECTED_BRANCHES"
CONVENTION_VARIABLE = "DANACO_CODE_MCP_GIT_CONVENTIONAL_COMMITS"
DEFAULT_PROTECTED = "main,master,release/*"
COMMIT_TYPES = ("feat", "fix", "docs", "style", "refactor", "perf", "test", "build", "ci", "chore", "revert")
HEADER = re.compile(r"^(" + "|".join(COMMIT_TYPES) + r")(\([^)\s]+\))?!?: \S.*$")
TRAILER = re.compile(r"^[A-Za-z][A-Za-z-]*: \S")
SENSITIVE = (".env", ".env.*", "*.pem", "*.key", "*.p12", "*.pfx", "id_rsa*", "id_ed25519*", "id_ecdsa*", ".netrc", "*.kdbx",
             "credentials", "credentials.*", "secrets.*", ".credentials.json", ".credentials.json.*", "*oauth*.json", "*oauth*.json.*")
SENSITIVE_EXEMPT = ("*.example", "*.sample", "*.template", "*.pub")


def protected_branches() -> tuple[str, ...]:
    raw = mcp_environment.env_get(PROTECTED_VARIABLE, DEFAULT_PROTECTED)
    return tuple(item.strip() for item in str(raw).split(",") if item.strip())


def is_protected_branch(name: str) -> bool:
    return any(fnmatch.fnmatchcase(name, pattern) for pattern in protected_branches())


def is_sensitive(path: str) -> bool:
    """Czy nazwa pliku wskazuje poświadczenia; dopasowanie bez rozróżniania wielkości liter."""
    base = os.path.basename(path).lower()
    if any(fnmatch.fnmatchcase(base, pattern) for pattern in SENSITIVE_EXEMPT):
        return False
    return any(fnmatch.fnmatchcase(base, pattern) for pattern in SENSITIVE)


def conventional_required() -> bool:
    return str(mcp_environment.env_get(CONVENTION_VARIABLE, "1")).strip() != "0"


def check_message(message: str) -> str:
    """Zwraca komunikat po obcięciu białych znaków; odrzuca pusty i niezgodny z Conventional Commits (gdy wymagane)."""
    text = (message or "").strip()
    if not text:
        raise GitError("invalid_argument", "Komunikat rewizji jest wymagany.")
    header = text.splitlines()[0]
    if conventional_required() and not HEADER.match(header):
        raise GitError("invalid_argument", f"Nagłówek komunikatu nie spełnia Conventional Commits: {header[:80]!r}.",
                       "Użyj postaci typ(zakres): opis, gdzie typ to " + ", ".join(COMMIT_TYPES) + ".")
    return text


def ensure_footer(message: str) -> str:
    """Dopisuje stopkę autorstwa Danaco Agent, jeśli jej brak; nie powiela istniejącej."""
    text = message.rstrip()
    if FOOTER_MARKER in text.lower():
        return text + "\n"
    paragraphs = text.split("\n\n")
    last = paragraphs[-1].splitlines()
    separator = "\n" if len(paragraphs) > 1 and last and all(TRAILER.match(line) for line in last) else "\n\n"
    return f"{text}{separator}{FOOTER}\n"


def check_branch(branch: str) -> None:
    if is_protected_branch(branch):
        raise GitError("permission", f"Gałąź {branch} jest chroniona polityką repozytoriów (zmiany przez przegląd, nie bezpośrednio).",
                       f"Utwórz gałąź roboczą narzędziem GitBranch; lista chronionych: zmienna {PROTECTED_VARIABLE}.")


def check_files(paths: list[str], root: str | None = None) -> None:
    """Odmawia, gdy którakolwiek ścieżka (względem `root`) to plik z poświadczeniami albo ścieżka chroniona przez `mcp_guard`."""
    blocked = [path for path in paths if is_sensitive(path) or (root is not None and mcp_guard.is_protected(path, root))]
    if blocked:
        raise GitError("permission", "Polityka zabrania rewizji plików z poświadczeniami: " + ", ".join(blocked[:5]) + ".",
                       "Usuń plik z listy albo dodaj go do .gitignore.")

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
