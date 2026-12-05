# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           packages/core/src/danaco_core/mcp_resources.py
# Responsibility:   Zasoby MCP serwerów Danaco (`resources/*`, adresy `danaco://…`).
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Zasoby MCP serwerów Danaco (`resources/*`, adresy `danaco://…`): rejestr dostawców, odczyt z ochroną ścieżek i maskowaniem, subskrypcje
oraz powiadomienia `notifications/resources/updated` i `notifications/resources/list_changed`.

Moduł rdzenia, tylko biblioteka standardowa. Z rdzenia importuje wyłącznie `mcp_core`, `mcp_guard` i `activity`; katalog wyników sesji i pulpit
`session.json` bierze z atrybutów `mcp_core` (`results_output`, `session_summary`, `session_id`), więc nie powstaje nowa krawędź importu.
Serwery obszaru rejestrują własnych dostawców (`register`) przed `initialize`; rdzeń rejestruje zasoby wspólne (`register_core`): nadwyżkę
wyników i pliki katalogu wyników sesji. Zmienne: `DANACO_CODE_MCP_CORE_RESOURCES` (1), `DANACO_CODE_MCP_CORE_RESOURCES_MAX_BYTES` (1048576).

Adres szablonu: zmienna `{x}` odpowiada wyrażeniu `[^/]+` (dostawca z `greedy=True`: `.+`, aby `read_fn` sam odrzucił `..` kodem `-32602`).
Odczyt zwraca `{"contents": [{"uri", "mimeType", "text" | "blob"}]}`; błędy to `ResourceError` z kodem JSON-RPC (`-32002` brak zasobu
albo ścieżka chroniona, `-32602` nieprawidłowy adres, `-32603` błąd wewnętrzny).

Powiadomienia: `notify_updated(uri)` wysyła komunikat tylko dla zasobu subskrybowanego, z odstępem co najmniej 500 ms dla tego samego adresu
(ostatnia zmiana w oknie idzie z opóźnieniem z wątku-timera); po `close()` nic nie wychodzi. Zmiany plików sesji dokonane przez inne procesy
wykrywa wątek obserwujący mtime co 2 s, uruchamiany dopiero przy pierwszej subskrypcji `danaco://session/*`.
"""
from __future__ import annotations

import base64
import dataclasses
import importlib
import json
import mimetypes
import os
import pathlib
import re
import sys
import threading
import time
import urllib.parse
from collections.abc import Callable
from typing import Any

from danaco_core import activity
from danaco_core import mcp_core
from danaco_core import mcp_guard
from . import config

sys.dont_write_bytecode = True

DEFAULT_MAX_BYTES = 1048576
MIN_MAX_BYTES = 1024
LIST_LIMIT = 500
LIST_NOTE = " (pierwsze 500)"
NOTIFY_INTERVAL_S = 0.5      # Stała określa najmniejszy odstęp powiadomień dla tego samego adresu.
OBSERVE_INTERVAL_S = 2.0     # Stała określa okres odpytywania mtime plików sesji.
OVERFLOW_PREFIX = "danaco://overflow/"
SESSION_PREFIX = "danaco://session/"
FILES_PREFIX = SESSION_PREFIX + "files/"
TEXT_MIMES = ("application/json", "application/x-ndjson")
CODE_NOT_FOUND = -32002
CODE_INVALID = -32602
CODE_INTERNAL = -32603
LIST_CHANGED_KEY = "\x00list_changed"

ReadResult = Any  # (bytes | str | pathlib.Path, mime) albo pathlib.Path.


class ResourceError(Exception):
    """Błąd metody `resources/*`: `code` to kod JSON-RPC, komunikat zaczyna się od `ERR <kod błędu rdzenia>: `."""

    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code, self.message = code, message


@dataclasses.dataclass
class Provider:
    """Dostawca zasobów: stały adres albo szablon RFC 6570 poziomu 1 (`{nazwa}`)."""

    uri: str                                            # Stały URI albo szablon.
    name: str
    description: str
    mime: str
    list_fn: Callable[[], list[dict[str, Any]]]         # Funkcja zwraca [{uri, name, description, mimeType}]; dla szablonu zwraca istniejące egzemplarze.
    read_fn: Callable[[str, dict[str, str]], ReadResult]  # (uri, params) zwraca (bytes | str | Path, mime) albo Path.
    subscribable: bool = False
    greedy: bool = False                                # True: zmienna szablonu obejmuje także `/`.

    @property
    def is_template(self) -> bool:
        return "{" in self.uri

    def pattern(self) -> re.Pattern[str]:
        body = ".+" if self.greedy else "[^/]+"
        parts = re.split(r"\{([A-Za-z_\u0080-￿][\w\u0080-￿]*)\}", self.uri)
        regex = "".join(re.escape(part) if index % 2 == 0 else f"(?P<v{index // 2}>{body})" for index, part in enumerate(parts))
        return re.compile(regex + r"\Z", re.DOTALL)

    def variables(self) -> list[str]:
        return re.findall(r"\{([^}]+)\}", self.uri)

    def match(self, uri: str) -> dict[str, str] | None:
        """Parametry szablonu dla `uri` (puste dla adresu stałego) albo None, gdy adres nie pasuje."""
        if not self.is_template:
            return {} if uri == self.uri else None
        found = self.pattern().match(uri)
        if found is None:
            return None
        names = self.variables()
        return {name: urllib.parse.unquote(found.group(f"v{index}")) for index, name in enumerate(names)}


_LOCK = threading.RLock()
_PROVIDERS: list[Provider] = []
_SUBSCRIBED: set[str] = set()
_LAST_SENT: dict[str, float] = {}
_TIMERS: dict[str, threading.Timer] = {}
_BASELINE: dict[str, tuple[Any, ...]] = {}
_STATE: dict[str, Any] = {"send": None, "closed": False, "observer": None, "stop": None}
_MUTED: dict[str, float] = {}   # Adres na moment (monotonic), do którego `updated` jest wyciszone po odczycie zasobu własnej grupy.
MUTE_S = OBSERVE_INTERVAL_S + 1.0
GROUPS = ((SESSION_PREFIX + "activity.md", SESSION_PREFIX + "activity.jsonl"), (SESSION_PREFIX + "session.json", SESSION_PREFIX + "status"))


# Poniżej leżą ustawienia.

def enabled() -> bool:
    """`DANACO_CODE_MCP_CORE_RESOURCES` (domyślnie 1): serwer udostępnia zasoby; nieczytelna wartość = domyślna."""
    return bool(mcp_core.setting("CORE", "RESOURCES", default=True, kind="bool") is True)


def max_bytes() -> int:
    """Zwraca wartość `DANACO_CODE_MCP_CORE_RESOURCES_MAX_BYTES` (domyślnie 1048576, najmniej 1024)."""
    value = int(mcp_core.setting("CORE", "RESOURCES_MAX_BYTES", default=DEFAULT_MAX_BYTES, kind="int"))
    return max(MIN_MAX_BYTES, value)


# Poniżej leży rejestr.

def register(provider: Provider) -> None:
    """Rejestruje dostawcę (serwer woła przy starcie, przed `initialize`); ponowna rejestracja tego samego adresu zastępuje poprzednią."""
    with _LOCK:
        _PROVIDERS[:] = [item for item in _PROVIDERS if item.uri != provider.uri]
        _PROVIDERS.append(provider)


def providers() -> list[Provider]:
    with _LOCK:
        return list(_PROVIDERS)


def _find(uri: str) -> tuple[Provider, dict[str, str]] | None:
    """Dostawca dla `uri`: adres stały ma pierwszeństwo przed szablonem."""
    candidates = sorted(providers(), key=lambda item: item.is_template)
    for provider in candidates:
        params = provider.match(uri)
        if params is not None:
            return provider, params
    return None


def is_registered(uri: str) -> bool:
    """Czy ten proces obsługuje `uri` w `resources/read` (dopasowanie adresów stałych i szablonów `{nazwa}`); fałsz przy
    `DANACO_CODE_MCP_CORE_RESOURCES=0`. Woła rdzeń przy wyborze adresu `danaco://` odnośnika `resource_link`."""
    return bool(isinstance(uri, str) and enabled() and _find(uri) is not None)


def _entry(item: dict[str, Any], provider: Provider) -> dict[str, Any]:
    return {"uri": item["uri"], "name": mcp_guard.mask(str(item.get("name") or item["uri"])),
            "description": str(item.get("description") or provider.description),
            "mimeType": item.get("mimeType") or provider.mime}


SMALL_PROVIDER = 50  # Dostawca z najwyżej tyloma pozycjami trafia na wykaz przed dostawcami dużymi (serwer zagregowany wielu programów).


def list_resources() -> list[dict[str, Any]]:
    """Zwraca sumę `list_fn` dostawców (stałe i szablonowe), bez stronicowania, najwyżej 500 pozycji (nadwyżka jest ucięta z dopiskiem w `description`).

    Najpierw idą dostawcy mali (zasoby sesji, zadania, stan), potem duzi (na przykład skille katalogu programów), więc duży dostawca jednego programu
    nie wypiera z limitu zasobów pozostałych programów. Kolejność w obu grupach jest kolejnością rejestracji."""
    listed: list[tuple[Provider, list[Any]]] = []
    for provider in providers():
        try:
            listed.append((provider, list(provider.list_fn())))
        except Exception:  # noqa: BLE001 — błąd jednego dostawcy nie psuje wykazu pozostałych
            continue
    ordered = [pair for pair in listed if len(pair[1]) <= SMALL_PROVIDER] + [pair for pair in listed if len(pair[1]) > SMALL_PROVIDER]
    result: list[dict[str, Any]] = []
    for provider, items in ordered:
        cut = len(items) > LIST_LIMIT
        for item in items[:LIST_LIMIT]:
            entry = _entry(item, provider)
            if cut:
                entry["description"] += LIST_NOTE
            result.append(entry)
    if len(result) > LIST_LIMIT:
        result = result[:LIST_LIMIT]
        result[-1] = dict(result[-1], description=str(result[-1].get("description", "")) + LIST_NOTE)
    return result


def list_templates() -> list[dict[str, Any]]:
    """Zwraca szablony adresów dostawców szablonowych: `uriTemplate`, `name`, `description`, `mimeType`."""
    return [{"uriTemplate": provider.uri, "name": provider.name, "description": provider.description, "mimeType": provider.mime}
            for provider in providers() if provider.is_template]


# Poniżej leży odczyt zasobów.

def _is_text(mime: str) -> bool:
    return mime.startswith("text/") or mime in TEXT_MIMES


def _read_file(path: pathlib.Path, limit: int) -> tuple[bytes, int]:
    """Zwraca pierwsze `limit` bajtów pliku i liczbę pominiętych bajtów."""
    with open(path, "rb") as stream:
        size = os.fstat(stream.fileno()).st_size
        data = stream.read(limit)
    return data, max(0, size - len(data))


def _whole_lines(data: bytes, omitted: int) -> tuple[bytes, int]:
    """Ucina `data` do pełnego wiersza (przy pominiętej reszcie); zwraca (dane, liczba pominiętych bajtów)."""
    if not omitted:
        return data, 0
    end = data.rfind(b"\n") + 1
    if end <= 0:
        return data, omitted
    return data[:end], omitted + len(data) - end


def _contents(uri: str, produced: ReadResult, provider: Provider) -> tuple[dict[str, Any], int, str]:
    """Element `contents` z wyniku `read_fn`; zwraca (element, rozmiar w bajtach, mime)."""
    mime = provider.mime
    source: Any = produced
    if isinstance(produced, tuple) and len(produced) == 2:
        source, mime = produced
    mime = str(mime or provider.mime)
    omitted, shown_path = 0, ""
    if isinstance(source, pathlib.Path):
        real = mcp_guard.check_path("read", str(source), tool="resource")
        shown_path = real
        data, omitted = _read_file(pathlib.Path(real), max_bytes())
        if _is_text(mime):
            data, omitted = _whole_lines(data, omitted)
    elif isinstance(source, bytes):
        data = source
    else:
        data = str(source).encode("utf-8")
    total = len(data) + omitted
    if not _is_text(mime):
        item: dict[str, Any] = {"uri": uri, "mimeType": mime, "blob": base64.b64encode(data).decode("ascii")}
        if omitted:
            item["_meta"] = {"truncated": True, "omittedBytes": omitted}
        return item, total, mime
    masked = mcp_guard.mask_result(data.decode("utf-8", "replace"))[0]
    if omitted:
        masked += ("" if masked.endswith("\n") or not masked else "\n") + f"…[+{omitted} bajtów, plik={shown_path}]"
    return {"uri": uri, "mimeType": mime, "text": masked}, total, mime


def _event(uri: str, status: str, digest: str) -> None:
    """Zdarzenie aktywności odczytu zasobu (`tool: resource`, `kind: read`) tą samą funkcją co narzędzia; poziom `mutations` pomija odczyt.

    Odczyt zasobu z grupy `activity.*` albo `session.json`/`status` wycisza `updated` tej grupy (zdarzenie odczytu zmienia te pliki)."""
    group = _group_of(uri)
    if group:
        _mute(group)
    activity.record(activity.make_event(mcp_core.session_id(), "resource", "read", status, uri, digest))
    if group:
        _rebaseline(group)


def _group_of(uri: str) -> tuple[str, ...]:
    return next((group for group in GROUPS if uri in group), ())


def _mute(uris: tuple[str, ...]) -> None:
    deadline = time.monotonic() + MUTE_S
    with _LOCK:
        for uri in uris:
            _MUTED[uri] = deadline


def _muted(uri: str) -> bool:
    return _MUTED.get(uri, 0.0) > time.monotonic()


def _rebaseline(uris: tuple[str, ...]) -> None:
    """Zapamiętuje bieżący stan plików jako znany (zmiana wywołana odczytem zasobu nie ma być zgłoszona przez obserwatora)."""
    with _LOCK:
        for uri in uris:
            if uri in _BASELINE:
                _BASELINE[uri] = _signature(uri)


def read(uri: str) -> dict[str, Any]:
    """Odczytuje zasób `uri` przez dostawcę: stosuje ochronę ścieżek, ucięcie do `RESOURCES_MAX_BYTES`, maskowanie tekstu, dziennik aktywności."""
    if not isinstance(uri, str) or not uri.strip():
        raise ResourceError(CODE_INVALID, "ERR invalid_argument: pole uri musi być niepustym napisem.")
    found = _find(uri)
    if found is None:
        _event(uri, "error", "brak zasobu")
        raise ResourceError(CODE_NOT_FOUND, f"ERR not_found: nieznany zasób {mcp_guard.mask(uri)}.")
    provider, params = found
    try:
        produced = provider.read_fn(uri, params)
        content, size, mime = _contents(uri, produced, provider)
    except mcp_guard.PolicyDenied as error:
        _event(uri, "denied", "ścieżka chroniona")
        raise ResourceError(CODE_NOT_FOUND, f"ERR protected_path: {error}") from None
    except FileNotFoundError:
        _event(uri, "error", "brak zasobu")
        raise ResourceError(CODE_NOT_FOUND, f"ERR not_found: zasób {mcp_guard.mask(uri)} nie istnieje.") from None
    except ValueError as error:
        _event(uri, "error", "nieprawidłowy adres")
        raise ResourceError(CODE_INVALID, f"ERR invalid_argument: {error}") from None
    except OSError as error:
        _event(uri, "error", error.__class__.__name__)
        raise ResourceError(CODE_INTERNAL, f"ERR internal: {error.strerror or error.__class__.__name__}.") from None
    _event(uri, "ok", f"{size} B, {mime}")
    return {"contents": [content]}


# Poniżej leżą subskrypcje i powiadomienia.

def bind(send: Callable[[dict[str, Any]], None]) -> None:
    """Funkcja wysyłki komunikatów serwera (`Server._send`, zapis pod `OUTPUT_LOCK`); od tej chwili powiadomienia mogą wychodzić."""
    with _LOCK:
        _STATE["send"], _STATE["closed"] = send, False


def close() -> None:
    """Po zamknięciu wejścia serwera nic nie jest już wysyłane; zegary i obserwator są zatrzymywane."""
    with _LOCK:
        _STATE["closed"] = True
        for timer in _TIMERS.values():
            timer.cancel()
        _TIMERS.clear()
    _stop_observer()


def is_session_uri(uri: str) -> bool:
    return uri.startswith(SESSION_PREFIX)


def subscribe(uri: str) -> None:
    """Subskrypcja adresu (także nieistniejącego: MCP nie wymaga istnienia); pierwsza subskrypcja `danaco://session/*` uruchamia obserwatora."""
    if not isinstance(uri, str) or not uri.strip():
        raise ResourceError(CODE_INVALID, "ERR invalid_argument: pole uri musi być niepustym napisem.")
    with _LOCK:
        _SUBSCRIBED.add(uri)
        if is_session_uri(uri):
            _BASELINE[uri] = _signature(uri)
    if is_session_uri(uri):
        _start_observer()


def unsubscribe(uri: str) -> None:
    with _LOCK:
        _SUBSCRIBED.discard(uri)
        _BASELINE.pop(uri, None)
        timer = _TIMERS.pop(uri, None)
        _LAST_SENT.pop(uri, None)
        remaining = any(is_session_uri(item) for item in _SUBSCRIBED)
    if timer is not None:
        timer.cancel()
    if not remaining:
        _stop_observer()


def subscribed(uri: str) -> bool:
    with _LOCK:
        return uri in _SUBSCRIBED


def _deliver(message: dict[str, Any]) -> None:
    with _LOCK:
        send, closed = _STATE["send"], _STATE["closed"]
    if send is None or closed:
        return
    try:
        send(message)
    except Exception:  # noqa: BLE001 — zerwane wyjście nie przerywa pracy serwera
        pass


def _fire(key: str, message: dict[str, Any]) -> None:
    with _LOCK:
        _TIMERS.pop(key, None)
        if _STATE["closed"] or (key != LIST_CHANGED_KEY and key not in _SUBSCRIBED):
            return
        _LAST_SENT[key] = time.monotonic()
    _deliver(message)


def _throttled(key: str, message: dict[str, Any]) -> None:
    """Wysyła od razu, gdy od poprzedniego komunikatu dla `key` minęło ≥ 500 ms; inaczej planuje jeden komunikat po upływie okna."""
    with _LOCK:
        if _STATE["closed"] or _STATE["send"] is None:
            return
        now = time.monotonic()
        last = _LAST_SENT.get(key)
        if last is not None and now - last < NOTIFY_INTERVAL_S:
            if key not in _TIMERS:
                timer = threading.Timer(NOTIFY_INTERVAL_S - (now - last), _fire, args=(key, message))
                timer.daemon = True
                _TIMERS[key] = timer
                timer.start()
            return
        _LAST_SENT[key] = now
    _deliver(message)


def notify_updated(uri: str) -> None:
    """Wysyła `notifications/resources/updated {"uri": uri}` tylko dla zasobu subskrybowanego; odstęp dla tego samego adresu wynosi co najmniej 500 ms."""
    if not enabled():
        return
    with _LOCK:
        if uri not in _SUBSCRIBED or _muted(uri):
            return
    _throttled(uri, {"jsonrpc": "2.0", "method": "notifications/resources/updated", "params": {"uri": uri}})


def notify_list_changed() -> None:
    """`notifications/resources/list_changed` (zmienił się wykaz zasobów)."""
    if enabled():
        _throttled(LIST_CHANGED_KEY, {"jsonrpc": "2.0", "method": "notifications/resources/list_changed"})


# Poniżej leży obserwator plików sesji.

def _session_dir() -> str:
    return mcp_core.results_output.session_dir(mcp_core.session_id())


def _report_path(directory: str) -> str:
    """Zwraca ostatni plik raportu w `reports/`: eksport md (najnowszy plik inny niż autosave `report.md`), inaczej `report.md`."""
    reports = os.path.join(directory, "reports")
    newest, stamp = "", -1.0
    try:
        for entry in os.scandir(reports):
            if entry.is_file() and entry.name.endswith(".md") and entry.name != "report.md" and entry.stat().st_mtime > stamp:
                newest, stamp = entry.path, entry.stat().st_mtime
    except OSError:
        pass
    return newest or os.path.join(reports, "report.md")


def watched_path(uri: str) -> str:
    """Plik, którego zmiana oznacza zmianę zasobu `danaco://session/*` (pusty napis, gdy zasób nie jest oparty na jednym pliku)."""
    directory = _session_dir()
    names = {"activity.md": "activity.md", "activity.jsonl": "activity.jsonl", "tasks.md": "tasks.md", "session.json": "session.json",
             "status": "session.json"}
    name = uri.removeprefix(SESSION_PREFIX)
    if name == "report.md":
        return _report_path(directory)
    return os.path.join(directory, names[name]) if name in names else ""


def _signature(uri: str) -> tuple[Any, ...]:
    path = watched_path(uri)
    try:
        info = os.stat(path)
    except OSError:
        return (path, None, None)
    return (path, info.st_mtime_ns, info.st_size)


def session_changed(*names: str) -> None:
    """Hak zmian własnego procesu (`activity.record`, `session_summary`, zapis raportu): zgłasza `updated` dla zasobów sesji
    powiązanych z plikami `names` (na przykład `activity.md`, `session.json`) i uznaje ich stan za znany obserwatorowi."""
    if not enabled():
        return
    with _LOCK:
        targets = [uri for uri in _SUBSCRIBED if is_session_uri(uri) and os.path.basename(watched_path(uri)) in names]
    for uri in targets:
        with _LOCK:
            _BASELINE[uri] = _signature(uri)
        notify_updated(uri)


def observe_once() -> list[str]:
    """Jeden przebieg obserwatora: adresy `danaco://session/*`, których plik zmienił mtime albo rozmiar; wysyła dla nich `updated`."""
    with _LOCK:
        known = {uri: _BASELINE.get(uri) for uri in _SUBSCRIBED if is_session_uri(uri)}
    changed: list[str] = []
    for uri, before in known.items():
        now = _signature(uri)
        if _muted(uri):
            with _LOCK:
                _BASELINE[uri] = now
        elif before is not None and now != before:
            with _LOCK:
                _BASELINE[uri] = now
            changed.append(uri)
        elif before is None:
            with _LOCK:
                _BASELINE[uri] = now
    for uri in changed:
        notify_updated(uri)
    return changed


def _observe(stop: threading.Event) -> None:
    while not stop.wait(OBSERVE_INTERVAL_S):
        try:
            observe_once()
        except Exception:  # noqa: BLE001 — obserwator jest dodatkiem: błąd jednego przebiegu nie kończy wątku
            continue


def _start_observer() -> None:
    with _LOCK:
        thread = _STATE["observer"]
        if thread is not None and thread.is_alive():
            return
        stop = threading.Event()
        thread = threading.Thread(target=_observe, args=(stop,), name="mcp-resources-observer", daemon=True)
        _STATE["observer"], _STATE["stop"] = thread, stop
        thread.start()


def _stop_observer() -> None:
    with _LOCK:
        thread, stop = _STATE["observer"], _STATE["stop"]
        _STATE["observer"] = _STATE["stop"] = None
    if stop is not None:
        stop.set()
    if thread is not None and thread is not threading.current_thread():
        thread.join(1.0)


def observer_running() -> bool:
    with _LOCK:
        thread = _STATE["observer"]
        return bool(thread is not None and thread.is_alive())


def reset() -> None:
    """Czyści rejestr, subskrypcje, zegary i obserwatora (testy)."""
    close()
    with _LOCK:
        _PROVIDERS.clear()
        _SUBSCRIBED.clear()
        _LAST_SENT.clear()
        _BASELINE.clear()
        _MUTED.clear()
        _STATE.update(send=None, closed=False)


# Poniżej leżą zasoby wspólne rdzenia (każdy serwer je udostępnia).

def _quote(name: str) -> str:
    return urllib.parse.quote(name)


def _overflow_dirs() -> list[pathlib.Path]:
    """Zwraca katalogi nadwyżki wyników: domyślny rdzenia i katalogi `danaco-*-results` serwerów (na przykład programów) w `$TMPDIR`; bez tworzenia."""
    base = pathlib.Path(config.raw("TMPDIR") or str(pathlib.Path.home() / ".cache"))
    found = [base / mcp_core.DEFAULT_OVERFLOW_DIR]
    try:
        found += sorted(path for path in base.glob("danaco-*-results") if path.is_dir() and path not in found)
    except OSError:
        pass
    return [path for path in found if path.is_dir()]


def _overflow_files() -> list[pathlib.Path]:
    now = time.time()
    files: list[tuple[float, pathlib.Path]] = []
    for directory in _overflow_dirs():
        try:
            for entry in os.scandir(directory):
                if entry.name.endswith(".txt") and entry.is_file(follow_symlinks=False):
                    stamp = entry.stat().st_mtime
                    if now - stamp <= mcp_core.OVERFLOW_KEEP_S:
                        files.append((stamp, pathlib.Path(entry.path)))
        except OSError:
            continue
    return [path for _stamp, path in sorted(files, key=lambda item: item[0], reverse=True)]


def _list_overflow() -> list[dict[str, Any]]:
    return [{"uri": OVERFLOW_PREFIX + _quote(path.name), "name": path.name, "description": "nadwyżka wyniku narzędzia",
             "mimeType": "text/plain"} for path in _overflow_files()[:LIST_LIMIT + 1]]


def _read_overflow(uri: str, params: dict[str, str]) -> ReadResult:
    name = params.get("nazwa", "")
    if not name or "/" in name or "\\" in name or ".." in name or "\x00" in name:
        raise ValueError("nazwa pliku nadwyżki nie może zawierać ukośników ani „..”.")
    for directory in _overflow_dirs():
        candidate = directory / name
        if candidate.is_file() and not candidate.is_symlink() and candidate.resolve().parent == directory.resolve():
            return candidate, "text/plain"
    raise FileNotFoundError(name)


def _session_file(name: str) -> Callable[[], list[dict[str, Any]]]:
    def listing() -> list[dict[str, Any]]:
        path = os.path.join(_session_dir(), name)
        uri = SESSION_PREFIX + name
        return [{"uri": uri, "name": name}] if os.path.isfile(path) else []
    return listing


def _read_session_file(name: str) -> Callable[[str, dict[str, str]], ReadResult]:
    def reading(uri: str, params: dict[str, str]) -> ReadResult:
        path = os.path.join(_session_dir(), name)
        if not os.path.isfile(path):
            raise FileNotFoundError(name)
        return pathlib.Path(path)
    return reading


def _list_report() -> list[dict[str, Any]]:
    path = _report_path(_session_dir())
    return [{"uri": SESSION_PREFIX + "report.md", "name": "report.md"}] if os.path.isfile(path) else []


def _read_report(uri: str, params: dict[str, str]) -> ReadResult:
    path = _report_path(_session_dir())
    if not os.path.isfile(path):
        raise FileNotFoundError("report.md")
    return pathlib.Path(path)


def _list_status() -> list[dict[str, Any]]:
    return [{"uri": SESSION_PREFIX + "status", "name": "status"}]


def _read_status(uri: str, params: dict[str, str]) -> ReadResult:
    """Stan sesji z `session_summary.build()` w renderze Markdown `status_tool.render_markdown` (PW-50/PW-56); gdy modułu renderu nie da się
    załadować, treść `session.json` w bloku kodu."""
    document = mcp_core.session_summary.build(_session_dir())
    from danaco_core import registry
    try:
        renderer = importlib.import_module(registry.status_renderer() or "danaco_session.status").render_markdown
    except ImportError:
        renderer = None
    if renderer is not None:
        return renderer(document).rstrip("\n") + "\n", "text/markdown"
    text = "```json\n" + json.dumps(document, ensure_ascii=False, indent=1) + "\n```\n"
    return text, "text/markdown"


def _files_root() -> pathlib.Path:
    return pathlib.Path(os.path.realpath(os.path.join(_session_dir(), "files")))


def _list_files() -> list[dict[str, Any]]:
    root = _files_root()
    items: list[dict[str, Any]] = []
    for current, directories, names in os.walk(root, followlinks=False):
        directories.sort()
        for name in sorted(names):
            path = pathlib.Path(current, name)
            if path.is_symlink():
                continue
            relative = path.relative_to(root).as_posix()
            items.append({"uri": FILES_PREFIX + _quote(relative), "name": relative, "description": "plik katalogu wyników sesji",
                          "mimeType": mimetypes.guess_type(name)[0] or "text/plain"})
            if len(items) > LIST_LIMIT:
                return items
    return items


def _read_files(uri: str, params: dict[str, str]) -> ReadResult:
    relative = params.get("ścieżka", "")
    parts = relative.split("/")
    if not relative or "\x00" in relative or relative.startswith("/") or ".." in parts or "" in parts:
        raise ValueError("ścieżka względna nie może być pusta, bezwzględna ani zawierać „..”.")
    root = _files_root()
    target = pathlib.Path(os.path.realpath(root / relative))
    if root != target and root not in target.parents:
        raise ValueError("ścieżka wychodzi poza katalog files/ sesji.")
    if not target.is_file():
        raise FileNotFoundError(relative)
    return target, mimetypes.guess_type(target.name)[0] or "text/plain"


def register_core() -> None:
    """Rejestruje zasoby wspólne rdzenia (PW-04 2.4): nadwyżka, pliki, stan i raport katalogu wyników sesji; idempotentnie."""
    session_files = (("activity.md", "dziennik aktywności sesji (czytelny)", "text/markdown", True),
                     ("activity.jsonl", "dziennik aktywności sesji (JSON Lines)", "application/x-ndjson", False),
                     ("tasks.md", "tablica zadań sesji", "text/markdown", True),
                     ("session.json", "pulpit sesji", "application/json", True))
    register(Provider(OVERFLOW_PREFIX + "{nazwa}", "overflow", "Nadwyżka wyniku narzędzia zapisana w pliku.", "text/plain",
                      _list_overflow, _read_overflow, False, greedy=True))
    for name, description, mime, can_subscribe in session_files:
        register(Provider(SESSION_PREFIX + name, name, description[0].upper() + description[1:] + ".", mime,
                          _session_file(name), _read_session_file(name), can_subscribe))
    register(Provider(SESSION_PREFIX + "status", "status", "Stan sesji: liczniki, trwające wywołania, zadania, agenci.", "text/markdown",
                      _list_status, _read_status, True))
    register(Provider(SESSION_PREFIX + "report.md", "report.md", "Ostatni raport sesji.", "text/markdown", _list_report, _read_report, True))
    register(Provider(FILES_PREFIX + "{ścieżka}", "files", "Plik z katalogu files/ wyników sesji.", "text/plain", _list_files, _read_files,
                      False, greedy=True))

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
