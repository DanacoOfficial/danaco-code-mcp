# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           packages/core/src/danaco_core/results_output.py
# Responsibility:   Katalog wyników narzędzi dla Danaco Official (zmienna `DANACO_CODE_MCP_CORE_RESULTS_DIR`) i zapis wyniku do pliku (`save_to`).
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Katalog wyników narzędzi dla Danaco Official (zmienna `DANACO_CODE_MCP_CORE_RESULTS_DIR`) i zapis wyniku do pliku (`save_to`).

Układ katalogu wyników: katalog sesji z plikami `activity.jsonl`, `activity.md`, `tasks.md` oraz podkatalogami `reports/` i
`files/`. Domyślnie `$TMPDIR/danaco-tools/activity`; miejsce widoczne dla Danaco Official wskazuje zmienna, nie ten moduł.

`save_to`:
- ścieżka względna na pod podkatalogiem `files/` katalogu sesji (po rozwiązaniu nie może z niego wyjść, także przez dowiązanie);
- ścieżka bezwzględna na tylko w korzeniach z `DANACO_CODE_MCP_CORE_SAVE_TO_ROOTS` (domyślnie wyłącznie katalog wyników);
- każda ścieżka przechodzi `mcp_guard.check_path("write", …)`;
- plik 0660 (katalogi 0770), tworzony atomowo (`O_EXCL`); kolizja nazwy na sufiks `-2`, `-3`… (chyba że
  `DANACO_CODE_MCP_CORE_SAVE_TO_OVERWRITE=1`, wtedy nadpisanie przez plik tymczasowy i `os.replace`).
Odpowiedź po zapisie: `saved_to`, rozmiar, skrót i podgląd `DANACO_CODE_MCP_CORE_SAVE_PREVIEW_LINES` (10) pierwszych wierszy.
Po zapisie rdzeń dostaje odnośnik do pliku (`zapis save_to (<rozmiar>)`): ścieżka względna na zasób sesji `files/`, bezwzględna na plik.
"""
from __future__ import annotations

import hashlib
import os
import re
import secrets
import sys
from typing import Any

from danaco_core import mcp_environment
from danaco_core import mcp_guard

sys.dont_write_bytecode = True


class SaveError(Exception):
    """Wyjątek oznacza nieprawidłowy cel `save_to` (kod błędu invalid_argument)."""

    code = "invalid_argument"


def results_dir() -> str:
    return mcp_environment.env_get("DANACO_CODE_MCP_CORE_RESULTS_DIR") or os.path.join(mcp_environment.temp_dir(), "danaco-tools", "activity")


def safe_session(session: str) -> str:
    """Zwraca identyfikator sesji bezpieczny jako nazwa katalogu."""
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", session or "")[:80].strip(".")
    return cleaned or "bez-sesji"


def session_dir(session: str, create: bool = False) -> str:
    path = os.path.join(results_dir(), safe_session(session))
    if create:
        os.makedirs(path, mode=0o770, exist_ok=True)
    return path


def save_roots() -> list[str]:
    roots = [os.path.realpath(results_dir())]
    for item in mcp_environment.env_get("DANACO_CODE_MCP_CORE_SAVE_TO_ROOTS", "").split(":"):
        if item.strip():
            roots.append(os.path.realpath(os.path.expanduser(item.strip())))
    return roots


def _inside(path: str, root: str) -> bool:
    return path == root or path.startswith(root.rstrip("/") + "/")


def resolve_save_target(save_to: str, session: str, tool: str = "") -> str:
    """Docelowa ścieżka pliku (bez kolizji nazw nie rozstrzyga) albo SaveError / PolicyDenied."""
    if not isinstance(save_to, str) or not save_to.strip() or "\x00" in save_to:
        raise SaveError("Pole save_to musi być niepustą ścieżką.")
    value = os.path.expanduser(save_to.strip())
    if os.path.isabs(value):
        target = os.path.realpath(value)
        if not any(_inside(target, root) for root in save_roots()):
            raise SaveError("Ścieżka bezwzględna save_to leży poza dozwolonymi korzeniami (DANACO_CODE_MCP_CORE_SAVE_TO_ROOTS).")
    else:
        base = os.path.realpath(os.path.join(session_dir(session), "files"))
        target = os.path.realpath(os.path.join(base, value))
        if not _inside(target, base) or target == base:
            raise SaveError("Ścieżka względna save_to musi wskazywać plik w katalogu wyników sesji.")
    return mcp_guard.check_path("write", target, tool=tool)


def _create(target: str, overwrite: bool) -> tuple[int, str]:
    os.makedirs(os.path.dirname(target), mode=0o770, exist_ok=True)
    stem, extension = os.path.splitext(target)
    candidate, index = target, 1
    while True:
        try:
            if overwrite:
                temp = f"{target}.{secrets.token_hex(3)}.tmp"
                return os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o660), temp
            return os.open(candidate, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o660), candidate
        except FileExistsError:
            index += 1
            if index > 999:
                raise SaveError("Nie znaleziono wolnej nazwy pliku dla save_to.") from None
            candidate = f"{stem}-{index}{extension}"


def size_text(size: int) -> str:
    """Zwraca rozmiar pliku w opisie odnośnika: bajty, KB albo MB z jednym miejscem po przecinku."""
    if size < 1024:
        return f"{size} B"
    if size < 1024 * 1024:
        return f"{size / 1024:.1f} KB".replace(".", ",")
    return f"{size / (1024 * 1024):.1f} MB".replace(".", ",")


def _note_saved_link(core: Any, save_to: str, session: str, written: str, size: int) -> None:
    """Zapisuje odnośnik rdzenia do zapisanego pliku (`zapis save_to (<rozmiar>)`): ścieżkę względną zamienia na zasób sesji `files/`, a bezwzględną na plik."""
    description = f"zapis save_to ({size_text(size)})"
    base = os.path.realpath(os.path.join(session_dir(session), "files"))
    target = os.path.realpath(written)
    if not os.path.isabs(os.path.expanduser(save_to.strip())) and _inside(target, base) and target != base:
        core.note_link(written, description, "session", os.path.relpath(target, base))
    else:
        core.note_link(written, description, "file")


def save_text(text: str, save_to: str, session: str, tool: str = "", preview_lines: int | None = None, full_preview: bool = False) -> dict[str, Any]:
    """Zapisuje `text` i zwraca {saved_to, bytes, sha8, lines, preview}; podgląd = pierwsze wiersze (całość przy verbose)."""
    target = resolve_save_target(save_to, session, tool)
    overwrite = mcp_environment.env_get("DANACO_CODE_MCP_CORE_SAVE_TO_OVERWRITE", "0").strip() == "1"
    from danaco_core import mcp_core  # Import w funkcji: rdzeń importuje ten moduł (cykl).
    stamped = text if text.startswith(mcp_core.MARK_SHORT) else mcp_core.MARK_FULL + "\n" + text  # Oznaczenie staje się pierwszym wierszem pliku wyniku.
    data = stamped.encode("utf-8")
    fd, written = _create(target, overwrite)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
        if overwrite:
            os.replace(written, target)
            written = target
    except OSError as error:
        try:
            os.unlink(written)  # Niedokończony plik (tymczasowy albo częściowy) jest usuwany.
        except OSError:
            pass
        raise SaveError(f"Zapis save_to nie powiódł się: {error.strerror or error.__class__.__name__}.") from None
    try:
        count = int(mcp_environment.env_get("DANACO_CODE_MCP_CORE_SAVE_PREVIEW_LINES", "10")) if preview_lines is None else preview_lines
    except ValueError:
        count = 10
    _note_saved_link(mcp_core, save_to, session, written, len(data))
    lines = text.splitlines()
    return {"saved_to": written, "bytes": len(data), "sha8": hashlib.sha256(data).hexdigest()[:8], "lines": len(lines),
            "preview": "\n".join(lines if full_preview else lines[: max(0, count)])}

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
