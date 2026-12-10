# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           packages/core/src/danaco_core/mcp_overflow.py
# Responsibility:   Przelew wyniku do pliku nadwyżki i odnośniki resource_link wyniku wywołania.
# Dependencies:     packages/core/src/danaco_core/mcp_settings.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Przelew wyniku do pliku nadwyżki i odnośniki `resource_link` wyniku wywołania.

Tekst dłuższy niż limit wyniku trafia do pliku w katalogu `danaco-tools-results`, a odpowiedź niesie początek tekstu i odnośnik
do pliku. Odnośniki bieżącego wywołania są przechowywane w pamięci wątku (`begin_links`, `note_link`, `take_links`).
"""
from __future__ import annotations

import importlib
import mimetypes
import os
import pathlib
import secrets
import sys
import threading
import time
import urllib.parse
from typing import Any

from danaco_core import mcp_guard
from . import config
from danaco_core.mcp_settings import DEFAULT_OVERFLOW_DIR, OVERFLOW_KEEP_S, RESULT_LIMIT, read_tool_hint, result_limit, setting


def overflow_dir(directory_name: str = DEFAULT_OVERFLOW_DIR) -> pathlib.Path:
    """Funkcja zwraca katalog plików nadwyżki w TMPDIR (bez zmiennej w katalogu `.cache` katalogu domowego) i tworzy go z prawami 0700."""
    base = config.raw("TMPDIR") or str(pathlib.Path.home() / ".cache")
    directory = pathlib.Path(base) / directory_name
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    return directory


def _prune_overflow(directory: pathlib.Path) -> None:
    """Funkcja usuwa pliki nadwyżki starsze niż OVERFLOW_KEEP_S; pliki niedostępne pomija."""
    now = time.time()
    for old in directory.glob("*.txt"):
        try:
            if now - old.stat().st_mtime > OVERFLOW_KEEP_S:
                old.unlink(missing_ok=True)
        except OSError:
            continue  # Plik zniknął albo należy do innego konta.


def _create_overflow_file(directory: pathlib.Path, label: str) -> tuple[int, pathlib.Path] | None:
    """Funkcja tworzy nowy plik nadwyżki (0600, bez nadpisania) i zwraca deskryptor ze ścieżką; po pięciu kolizjach nazw zwraca None."""
    for _ in range(5):
        path = directory / f"{label}-{time.strftime('%Y%m%d-%H%M%S')}-{secrets.token_hex(3)}.txt"
        try:
            return os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), path
        except FileExistsError:
            continue
    return None


_LINKS = threading.local()  # Odnośniki bieżącego wywołania (wątek na wywołanie): `core` — dokłada rdzeń, `tool` — narzędzia serwerów krotkowych.
LINK_DESCRIPTION_MAX = 80


def begin_links() -> None:
    """Czyści odnośniki wątku; woła rdzeń na początku każdego wywołania narzędzia."""
    _LINKS.core, _LINKS.tool = [], []


def note_link(path: str, description: str, kind: str = "file", rel: str = "") -> None:
    """Funkcja zapisuje odnośnik rdzenia do pliku wyniku w bieżącym wywołaniu.

    Argument `kind` przyjmuje `overflow` (plik nadwyżki), `session` (plik katalogu `files/` sesji; `rel` zawiera ścieżkę względną)
    albo `file` (inny plik). Bez wywołania `begin_links` odnośniki przechodzą do kolejnego wywołania.
    """
    if not hasattr(_LINKS, "core"):
        begin_links()
    _LINKS.core.append({"path": str(path), "description": description, "kind": kind, "rel": rel})


def add_call_link(path_or_uri: str, description: str = "", mime: str = "", name: str = "") -> None:
    """Funkcja dodaje odnośnik narzędzia bieżącego wywołania dla serwerów, których narzędzia przekazują krotki (programs, agents).

    Funkcja działa tak samo jak `ToolResult.add_link`. Argument to ścieżka bezwzględna albo adres `danaco://` lub `file://`.
    """
    if not hasattr(_LINKS, "tool"):
        begin_links()
    _LINKS.tool.append(link_item(path_or_uri, description, mime, name))


def take_links() -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    """Odnośniki rdzenia i narzędzia bieżącego wywołania; po odczycie lista wątku jest pusta."""
    taken = (list(getattr(_LINKS, "core", [])), list(getattr(_LINKS, "tool", [])))
    begin_links()
    return taken


def link_item(path_or_uri: str, description: str = "", mime: str = "", name: str = "") -> dict[str, str]:
    """Element `ToolResult.links`: {uri, name, mime, description}; puste pola są uzupełniane przez rdzeń."""
    return {"uri": path_or_uri, "name": name, "mime": mime, "description": description}


RESOURCE_METHODS = ("resources/list", "resources/templates/list", "resources/read", "resources/subscribe", "resources/unsubscribe")


def resources_enabled() -> bool:
    """`DANACO_CODE_MCP_CORE_RESOURCES` (domyślnie 1): serwer udostępnia zasoby sesji (`resources/*`, zdolność `resources` w `initialize`)."""
    return bool(setting("CORE", "RESOURCES", default=True, kind="bool") is True)


def result_links_enabled() -> bool:
    """`DANACO_CODE_MCP_CORE_RESULT_LINKS` (domyślnie 1): wynik niesie bloki `resource_link` po bloku tekstowym."""
    return bool(setting("CORE", "RESULT_LINKS", default=True, kind="bool") is True)


def _resource_registered(uri: str) -> bool:
    """Funkcja sprawdza, czy ten proces obsługuje `uri` w `resources/read`.

    Odpowiedź pochodzi z rejestru modułu `mcp_resources` (`is_registered(uri)`; moduł zwraca fałsz przy wyłączonych zasobach,
    a ustawienie zasobów należy do niego). Bez modułu (zasoby niewdrożone) żaden adres `danaco://` nie jest obsługiwany,
    więc odnośniki są adresami `file://`.
    """
    registry = sys.modules.get("mcp_resources") or sys.modules.get("danaco_core.mcp_resources")
    if registry is None:
        try:
            registry = importlib.import_module("danaco_core.mcp_resources")
        except ImportError:
            return False
    check = getattr(registry, "is_registered", None)
    return bool(callable(check) and check(uri))


def _file_uri(path: str) -> str:
    return pathlib.Path(path).as_uri()


def _core_link_uri(item: dict[str, str]) -> str:
    """Zwraca adres odnośnika rdzenia według specyfikacji: `danaco://overflow/<nazwa>`, `danaco://session/files/<ścieżka względna>` albo `file://`."""
    path, kind = item["path"], item.get("kind", "file")
    if kind == "overflow":
        uri = "danaco://overflow/" + urllib.parse.quote(os.path.basename(path))
    elif kind == "session" and item.get("rel"):
        uri = "danaco://session/files/" + urllib.parse.quote(item["rel"])
    else:
        return _file_uri(path)
    return uri if _resource_registered(uri) else _file_uri(path)


def _tool_link_uri(item: dict[str, str]) -> str:
    """Funkcja zwraca adres odnośnika narzędzia; ścieżkę bezwzględną zamienia na `file://`.

    Adres `danaco://` funkcja przyjmuje tylko dla zasobu zarejestrowanego w tym procesie; w przeciwnym razie zapisuje ostrzeżenie
    w dzienniku bezpieczeństwa (bez wartości) i zwraca pusty adres, więc odnośnik jest pominięty.
    """
    raw = str(item.get("uri") or item.get("path") or "")
    if raw.startswith("danaco://"):
        if _resource_registered(raw):
            return raw
        path = str(item.get("path") or "")
        mcp_guard.audit({"event": "resource_link_unregistered", "action": "file" if path.startswith("/") else "skipped"})
        return _file_uri(path) if path.startswith("/") else ""
    if raw.startswith("file://"):
        return raw
    return _file_uri(raw) if raw.startswith("/") else ""


def _link_block(item: dict[str, str], from_core: bool) -> dict[str, str] | None:
    """Funkcja zwraca blok `resource_link` odnośnika z zamaskowaną nazwą i opisem albo None, gdy odnośnik nie ma adresu."""
    uri = _core_link_uri(item) if from_core else _tool_link_uri(item)
    if not uri:
        return None
    name = item.get("name") or os.path.basename(urllib.parse.unquote(uri.split("://", 1)[1]).rstrip("/")) or uri
    mime = item.get("mime") or mimetypes.guess_type(name)[0] or "text/plain"
    description = mcp_guard.mask(item.get("description", ""))[:LINK_DESCRIPTION_MAX]
    return {"type": "resource_link", "uri": uri, "name": mcp_guard.mask(name), "mimeType": mime, "description": description}


def result_link_blocks(core_links: list[dict[str, str]], tool_links: list[dict[str, str]], failed: bool = False) -> list[dict[str, str]]:
    """Funkcja zwraca bloki `resource_link` odpowiedzi: najpierw odnośniki rdzenia, potem narzędzia, bez powtórzeń `uri`.

    Bloków jest najwyżej `DANACO_CODE_MCP_CORE_RESULT_LINKS_MAX` (20). Wynik to pusta lista przy `DANACO_CODE_MCP_CORE_RESULT_LINKS=0`
    i w odpowiedzi z błędem.
    """
    if failed or not result_links_enabled():
        return []
    limit = max(1, int(setting("CORE", "RESULT_LINKS_MAX", default=20, kind="int")))
    blocks: list[dict[str, str]] = []
    seen: set[str] = set()
    for from_core, items in ((True, core_links), (False, tool_links)):
        for item in items:
            block = _link_block(item, from_core)
            if block is None or block["uri"] in seen:
                continue
            seen.add(block["uri"])
            blocks.append(block)
            if len(blocks) >= limit:
                return blocks
    return blocks


def append_result_links(content: list[dict[str, Any]], tool_links: list[dict[str, str]] | None = None, failed: bool = False,
                        suppressed: bool = False) -> None:
    """Funkcja dokłada do `content` bloki `resource_link` bieżącego wywołania; służy narzędziom `ToolSpec` i serwerom krotkowym.

    Flagi `suppressed` (odpowiedź „bez zmian”) i `failed` dają zero bloków; odnośniki wątku są zawsze zużywane.
    """
    core_links, call_links = take_links()
    if not suppressed:
        content.extend(result_link_blocks(core_links, [*(tool_links or []), *call_links], failed))


def _lines_in(text: str) -> int:
    return text.count("\n") + (0 if text.endswith("\n") or not text else 1)


def store_overflow(label: str, text: str, directory_name: str = DEFAULT_OVERFLOW_DIR) -> str:
    """Zapisuje pełną treść wyniku w pliku (0600) i zwraca jego ścieżkę; pusty napis, gdy zapis się nie powiódł.

    Po zapisie dokłada odnośnik rdzenia `nadwyżka wyniku (<N> wierszy)` do bieżącego wywołania (blok `resource_link`)."""
    try:
        directory = overflow_dir(directory_name)
        _prune_overflow(directory)
        created = _create_overflow_file(directory, label)
        if created is None:
            return ""
        fd, path = created
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(text)
        note_link(str(path), f"nadwyżka wyniku ({_lines_in(text)} wierszy)", "overflow")
        return str(path)
    except OSError:
        return ""


def deliver(text: str, label: str, limit: int = RESULT_LIMIT, directory_name: str = DEFAULT_OVERFLOW_DIR) -> str:
    """Wynik w granicach `limit`; dłuższy zapisany w całości w pliku, odpowiedź podaje jego ścieżkę (format serwerów istniejących)."""
    limit = min(limit, result_limit())
    if len(text) <= limit:
        return text
    cut = text[:limit]
    cut = cut[: cut.rfind("\n")] if "\n" in cut[limit // 2:] else cut
    path = store_overflow(label, text, directory_name)
    where = f"pełna treść: {path} (odczytaj plik narzędziem {read_tool_hint()})" if path else "pełnej treści nie zapisano"
    return f"{cut}\n[… pokazano {len(cut)} z {len(text)} znaków; {where}]"


def finalize_text(text: str, limit: int, label: str = "result") -> tuple[str, bool, str]:
    """Funkcja dopasowuje tekst wyniku nowego typu do limitu i zwraca (tekst, czy ucięto, ścieżka pliku).

    Dłuższy tekst jest ucinany na granicy wiersza, pełna treść trafia do pliku 0600, a tekst kończy jedna linia sterująca
    `…[+<N>L, plik=<ścieżka>]`.
    """
    if len(text) <= limit:
        return text, False, ""
    cut = text[:limit]
    cut = cut[: cut.rfind("\n")] if "\n" in cut[limit // 3:] else cut
    omitted = text[len(cut):].count("\n") + (0 if text.endswith("\n") else 1)
    path = store_overflow(label, text)
    return f"{cut}\n…[+{omitted}L, plik={path}]" if path else f"{cut}\n…[+{omitted}L]", True, path

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
