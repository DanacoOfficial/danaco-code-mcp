# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/programs/src/danaco_programs/run.py
# Responsibility:   Elementy narzędzia ProgramsRun.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Elementy narzędzia ProgramsRun: ucięcie i zapis wyjścia, konto na nexusie, odnośniki do wyników i podgląd obrazu."""
from __future__ import annotations

import base64
import mimetypes
import os
import pwd
import subprocess
import time

MAX_OUTPUT = 4000
PREVIEW_ENTRIES = 5
KIND_EXTENSIONS = {
    "obraz": ("png", "jpg", "jpeg", "gif", "webp", "svg"),
    "pdf": ("pdf",),
    "tekst": ("txt", "md", "csv", "json", "log"),
    "wideo": ("mp4", "webm", "mkv"),
    "audio": ("wav", "mp3", "flac"),
}
IMAGE_MIME_BY_EXTENSION = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "gif": "image/gif", "webp": "image/webp",
                           "svg": "image/svg+xml"}
INLINE_IMAGE_EXTENSIONS = ("png", "jpg", "jpeg", "gif", "webp")
TAIL_LINES = 10
TAIL_LINE_CHARS = 200
_ACCOUNT: dict[str, str] = {}
_FAILURE = {"at": float("-inf")}
ACCOUNT_RETRY_S = 60.0


def truncate(text: str, full_path: str = "") -> str:
    """Skraca wyjście polecenia w odpowiedzi ProgramsRun: do MAX_OUTPUT znaków (początek i koniec), z ścieżką pliku z pełnym wyjściem."""
    if len(text) <= MAX_OUTPUT:
        return text
    head = MAX_OUTPUT * 3 // 8
    tail = MAX_OUTPUT - head
    where = f"; pełne wyjście: {full_path}" if full_path else ""
    return f"{text[:head]}\n[… ucięto {len(text) - MAX_OUTPUT} znaków{where}]\n{text[-tail:]}"


def save_output(results_dir: str, name: str, text: str) -> str:
    """Zapisuje pełne wyjście w katalogu wyników, gdy przekracza limit odpowiedzi; zwraca ścieżkę albo pusty napis."""
    if len(text) <= MAX_OUTPUT:
        return ""
    path = os.path.join(results_dir, name)
    try:
        with open(path, "w", encoding="utf-8", errors="replace") as file:
            file.write(text)
    except OSError:
        return ""
    return path


def tail_lines(*streams: str) -> list[str]:
    """Zwraca ostatnie niepuste wiersze wyjścia (stdout, potem stderr) do zdarzenia podglądu; wiersz ma najwyżej TAIL_LINE_CHARS znaków."""
    lines = [line.rstrip() for text in streams for line in text.splitlines() if line.strip()]
    return [line[:TAIL_LINE_CHARS] for line in lines[-TAIL_LINES:]]


def nexus_account(local: bool, ssh_command: list[str], nexus: str, environment: dict[str, str] | None = None) -> str | None:
    """Zwraca konto serwera na nexusie (zapamiętane w procesie; po porażce ssh ponawia po ACCOUNT_RETRY_S s); lokalnie zwraca bieżące konto."""
    if _ACCOUNT.get("name"):
        return _ACCOUNT["name"]
    if local:
        _ACCOUNT["name"] = pwd.getpwuid(os.getuid()).pw_name
        return _ACCOUNT["name"]
    if time.monotonic() - _FAILURE["at"] < ACCOUNT_RETRY_S:
        return None
    try:
        result = subprocess.run([*ssh_command, nexus, "id -un"], stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                timeout=30, env=environment, check=False)
        if result.returncode == 0 and result.stdout.strip():
            _ACCOUNT["name"] = result.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        pass
    if not _ACCOUNT.get("name"):
        _FAILURE["at"] = time.monotonic()
    return _ACCOUNT.get("name")


def file_kind(name: str) -> str:
    """Zwraca rodzaj pliku wyniku po rozszerzeniu (obraz, pdf, tekst, wideo, audio, plik)."""
    extension = os.path.splitext(name)[1].lstrip(".").lower()
    for kind, extensions in KIND_EXTENSIONS.items():
        if extension in extensions:
            return kind
    return "plik"


def human_size(size: int) -> str:
    """Zwraca rozmiar w opisie odnośnika: `300 B`, `12 kB`, `1,2 MB`."""
    if size < 1000:
        return f"{size} B"
    if size < 1_000_000:
        return f"{size / 1000:.0f} kB"
    return f"{size / 1e6:.1f} MB".replace(".", ",")


def result_links(stdout_path: str, stderr_path: str, files: list[str]) -> list[dict[str, str]]:
    """Zwraca odnośniki wyniku ProgramsRun: zapisane stdout i stderr, potem pliki wyników z rodzajem i rozmiarem w opisie."""
    links = [{"uri": path, "name": "", "mime": "text/plain", "description": label}
             for path, label in ((stdout_path, "pełne stdout"), (stderr_path, "pełne stderr")) if path]
    for path in files:
        try:
            size = os.path.getsize(path)
        except OSError:
            continue
        mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
        links.append({"uri": path, "name": "", "mime": mime, "description": f"{file_kind(path)}, {human_size(size)}"})
    return links


def preview_entries(results_dir: str, files: list[str]) -> list[dict[str, object]]:
    """Zwraca pole `preview` zapisu structured.jsonl: `{name, kind, bytes}` pierwszych plików o rozpoznanym rodzaju."""
    entries: list[dict[str, object]] = []
    for path in files:
        kind = file_kind(path)
        if kind == "plik":
            continue
        try:
            size = os.path.getsize(path)
        except OSError:
            continue
        entries.append({"name": os.path.relpath(path, results_dir), "kind": kind, "bytes": size})
        if len(entries) >= PREVIEW_ENTRIES:
            break
    return entries


def preview_image_block(files: list[str], max_bytes: int) -> dict[str, str] | None:
    """Zwraca blok `image` z pierwszego obrazu wykazu (PNG, JPEG, GIF, WebP) mieszczącego się w `max_bytes`; None oznacza brak takiego obrazu.

    Skalowanie i konwersję większych obrazów wykonuje program Files, do którego Programs nie ma dostępu (kontrakt programu v1)."""
    for path in files:
        extension = os.path.splitext(path)[1].lstrip(".").lower()
        if file_kind(path) != "obraz" or extension not in INLINE_IMAGE_EXTENSIONS:
            continue
        try:
            with open(path, "rb") as stream:
                data = stream.read(max_bytes + 1)
        except OSError:
            return None
        if not data or len(data) > max_bytes:
            return None
        return {"type": "image", "data": base64.b64encode(data).decode("ascii"), "mimeType": IMAGE_MIME_BY_EXTENSION[extension]}
    return None

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
