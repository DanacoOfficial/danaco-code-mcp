# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           packages/core/src/danaco_core/mcp_core.py
# Responsibility:   Wspólny rdzeń serwerów MCP Danaco (stdio, JSON-RPC 2.0, tylko biblioteka standardowa).
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Wspólny rdzeń serwerów MCP Danaco (stdio, JSON-RPC 2.0, tylko biblioteka standardowa).

Rdzeń zastępuje powielony kod `danaco-agents-mcp.py` i `danaco-programs-mcp.py` (protokół, wątek na wywołanie, `OUTPUT_LOCK`,
walidacja argumentów, przelew wyniku do pliku, filtr narzędzi konta) i dodaje typ `ToolSpec` dla kolejnych serwerów narzędzi.

Dwa rodzaje narzędzi w jednym `Server`:
- LEGACY — krotka `(obsługa, tytuł, opis, schemat, adnotacje, schemat wyniku)`; schemat i odpowiedzi są przekazywane bez zmian,
  więc `tools/list` istniejących serwerów pozostaje identyczny bajt w bajt;
- `ToolSpec` — narzędzie nowego typu: rdzeń wstrzykuje pola wspólne (verbosity, fields, format, meta, budget_tokens,
  unchanged_since, cursor, save_to, note) według macierzy `COMMON_MATRIX` i poziomu schematu `DANACO_CODE_MCP_CORE_SCHEMA_LEVEL`
  (basic|standard|full), buduje wspólną kopertę wyniku (`outputSchema`, wymagane tylko `ok`), renderuje tekst deterministycznie
  (`render_text`: text|json|markdown|compact, `quiet`, `verbose`, `TEXT_MODE`), liczy `etag`/„bez zmian”, zapisuje `save_to`,
  mierzy czas, składa `meta`, zapisuje zdarzenie w dzienniku aktywności (`activity.record`) i mapuje błędy na zwarte
  `{code, message, hint}` z zamkniętej listy `ERROR_CODES`.

Odnośniki do plików wyniku: po bloku tekstowym i blokach obrazu odpowiedź bez błędu niesie bloki `resource_link` (`ToolResult.links`,
odnośniki rdzenia do pliku nadwyżki i pliku `save_to`; `DANACO_CODE_MCP_CORE_RESULT_LINKS`, `DANACO_CODE_MCP_CORE_RESULT_LINKS_MAX`). Bloki nie wchodzą do
koperty, `structured.jsonl` ani dziennika aktywności; serwery krotkowe przekazują je kluczem `links` danych albo przez `add_call_link`.

Hierarchia ustawień (`setting`): pole wywołania > `DANACO_CODE_MCP_<OBSZAR>_<PARAMETR>` > `DANACO_CODE_MCP_CORE_<PARAMETR>` > domyślna.
Głowy grup: `DANACO_CODE_MCP_<OBSZAR>_ENABLED` (obszary FILES, SHELL, WEB, TASKS, CORE; domyślnie 1).
"""
from __future__ import annotations

import collections
import dataclasses
import errno
import importlib
import json
import mimetypes
import os
import pathlib
import re
import secrets
import sys
import threading
import time
import unicodedata
import urllib.parse
from collections.abc import Callable, Collection, Iterable
from typing import Any, Literal, TypedDict, Unpack, overload

from danaco_core import activity
from danaco_core import cache
from danaco_core import mcp_detach
from danaco_core import mcp_environment
from danaco_core import mcp_guard
from danaco_core import mcp_notify
from danaco_core import results_output
from danaco_core import session_summary
from . import config

sys.dont_write_bytecode = True

RESULT_LIMIT = 10000  # Stała określa domyślny sufit znaków wyniku (DANACO_CODE_MCP_CORE_RESULT_MAX_CHARS); reszta trafia do pliku.
OVERFLOW_KEEP_S = 2 * 86400
SHUTDOWN_GRACE_S = 5.0  # Stała określa czas oczekiwania na trwające wywołania po zamknięciu wejścia.
MAX_PARALLEL_CALLS = 64  # Stała ogranicza liczbę wywołań narzędzi naraz (wątek na wywołanie).
READ_TOOL = "mcp__Danaco__Read"  # Stała wskazuje domyślną nazwę narzędzia odczytu w komunikatach (DANACO_CODE_MCP_CORE_READ_TOOL).
DEFAULT_OVERFLOW_DIR = "danaco-tools-results"
OUTPUT_LOCK = threading.Lock()
TOOL_THREADS: list[threading.Thread] = []
#: Zamknięta lista kodów błędów zwartych: `permission` — brak uprawnień systemu plików, `exists` — cel już istnieje, `loop` — pętla
#: (dowiązań, przekierowań), `network` — błąd połączenia, DNS, TLS albo przekroczenie limitu czasu sieci; `internal` — tylko nieprzewidziany wyjątek.
ERROR_CODES = ("not_found", "protected_path", "stale", "no_match", "ambiguous", "too_large", "binary", "timeout",
               "cursor_expired", "disabled", "invalid_argument", "limit", "ssrf_blocked", "permission", "exists", "loop", "network", "unavailable",
               "internal")
DENIED_CODES = ("protected_path", "disabled", "ssrf_blocked", "permission")
LIMIT_CODES = ("limit", "too_large", "timeout")
AREAS = ("FILES", "SHELL", "WEB", "TASKS", "CORE")
SEEN_LIMIT = 256  # Stała ogranicza liczbę wpisów pamięci wydanych wyników dla DANACO_CODE_MCP_CORE_DEDUPE=auto.
RESERVED_KEYS = ("ok", "meta", "activity", "error", "digest", "saved_to", "unchanged", "next_cursor", "danaco")
#: Oznaczenia modelu i środowiska (specyfikacja oznaczeń): jedna stała na wariant; pozostałe moduły importują je stąd (żaden moduł nie zapisuje brzmienia osobno).
DESCRIPTION_MAX_CHARS = 10000  # Najdłuższy opis narzędzia w znakach; klient Code CLI przyjmuje do CLAUDE_CODE_MAX_MCP_DESCRIPTION_LENGTH.
DESCRIPTION_SECTIONS = {"pl": ("# Instrukcje", re.compile(r"NIE|NIGDY")), "en": ("# Instructions", re.compile(r"\bNOT\b|\bNEVER\b"))}
DEFAULT_MARKERS = ("Domyślnie", "Default")


def description_language(description: str) -> str:
    """Zwraca język opisu narzędzia według sekcji instrukcji (pl albo en); opis bez żadnej z sekcji daje pusty napis."""
    for language, (heading, _prohibition) in DESCRIPTION_SECTIONS.items():
        if heading in description:
            return language
    return ""


def description_problems(description: str) -> list[str]:
    """Zwraca naruszenia kontraktu opisu narzędzia Danaco; pusta lista oznacza opis zgodny.

    Opis ma najwyżej DESCRIPTION_MAX_CHARS znaków, sekcję instrukcji po polsku (`# Instrukcje`) albo po angielsku (`# Instructions`)
    oraz zakaz w tym samym języku (`NIE`/`NIGDY` albo `NOT`/`NEVER`).
    """
    problems = []
    if len(description) > DESCRIPTION_MAX_CHARS:
        problems.append(f"opis ma {len(description)} znaków, limit {DESCRIPTION_MAX_CHARS}")
    language = description_language(description)
    if not language:
        problems.append("brak sekcji # Instrukcje albo # Instructions")
    elif not DESCRIPTION_SECTIONS[language][1].search(description):
        problems.append(f"brak zakazu w języku opisu ({language})")
    return problems


MARK_FULL = "Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official"
MARK_SHORT = "Danaco Agent [danaco-agent-5-0] · Danaco Code CLI"
MARK_MODEL = "Danaco Agent [danaco-agent-5-0]"
DANACO_META: dict[str, str] = {"model": "danaco-agent-5-0", "agent": "Danaco Agent", "environment": "Danaco Code CLI",
                               "publisher": "Danaco Official"}


def strip_mark(text: str) -> str:
    """Zwraca treść wyniku bez pierwszego wiersza oznaczenia (odwrotność `stamp_text`; teksty bez oznaczenia zostają bez zmian)."""
    first, separator, rest = text.partition("\n")
    return rest if separator and first.startswith(MARK_SHORT) else text


def stamp_text(text: str, verbosity: str = "normal") -> str:
    """Dodaje pierwszy wiersz wyniku: oznaczenie PEŁNE w trybie verbose, KRÓTKIE w pozostałych; operacja jest idempotentna."""
    if text.startswith(MARK_SHORT):
        return text
    return (MARK_FULL if verbosity == "verbose" else MARK_SHORT) + "\n" + text


class ArgumentError(ValueError):
    """Argument narzędzia jest nieprawidłowy; komunikat jest pełnym zdaniem z poprawną postacią."""


class ToolError(Exception):
    """Klasa reprezentuje błąd narzędzia nowego typu: kod z ERROR_CODES, komunikat i podpowiedź z gotowym poprawnym wywołaniem."""

    def __init__(self, code: str, message: str, hint: str = "") -> None:
        super().__init__(message)
        self.code, self.message, self.hint = code if code in ERROR_CODES else "internal", message, hint


_TRUE_WORDS = ("1", "true", "yes", "tak", "on")
_FALSE_WORDS = ("0", "false", "no", "nie", "off")


def _parse_bool(raw: str) -> bool:
    if raw.lower() in _TRUE_WORDS:
        return True
    if raw.lower() in _FALSE_WORDS:
        return False
    raise ValueError(raw)


def _parse_list(raw: str) -> list[str]:
    return [item.strip() for item in re.split(r"[,:\s]+", raw) if item.strip()]


_PARSERS: dict[str, Callable[[str], Any]] = {"int": int, "float": float, "bool": _parse_bool, "list": _parse_list}


def _parse(raw: str, kind: str, choices: Collection[str] | None = None) -> Any:
    raw = raw.strip()
    parser = _PARSERS.get(kind)
    if parser is not None:
        return parser(raw)
    if choices and raw not in choices:
        raise ValueError(raw)
    return raw


def setting(area: str, param: str, call_value: Any = None, default: Any = None, kind: str = "str",
            choices: Collection[str] | None = None) -> Any:
    """Wartość efektywna: pole wywołania > DANACO_CODE_MCP_<OBSZAR>_<PARAM> > DANACO_CODE_MCP_CORE_<PARAM> > domyślna z kodu.

    Nieczytelna wartość zmiennej przekazuje wybór na następny poziom hierarchii i zapisuje ostrzeżenie w dzienniku bezpieczeństwa (bez wartości)."""
    if call_value is not None and call_value != "":
        return call_value
    for name in dict.fromkeys((f"DANACO_CODE_MCP_{area.upper()}_{param.upper()}", f"DANACO_CODE_MCP_CORE_{param.upper()}")):
        raw = mcp_environment.env_get(name)
        if raw is None or not raw.strip():
            continue
        try:
            return _parse(raw, kind, choices)
        except ValueError:
            mcp_guard.audit({"event": "setting_invalid", "variable": name, "kind": kind})
    return default


def area_enabled(area: str) -> bool:
    """Zwraca stan głowy grupy `DANACO_CODE_MCP_<OBSZAR>_ENABLED`; brak wpisu oznacza grupę włączoną."""
    return str(mcp_environment.env_get(f"DANACO_CODE_MCP_{area.upper()}_ENABLED", "1")).strip() != "0"


def mask_results_enabled() -> bool:
    """Czy treść wyniku przechodzi maskowanie poświadczeń: wyłącza je wyłącznie `DANACO_CODE_MCP_CORE_MASK_RESULTS=0`.

    Głowa `DANACO_CODE_MCP_CORE_ENABLED` nie ma wpływu; nieczytelna wartość zmiennej zostawia maskowanie włączone."""
    return setting("CORE", "MASK_RESULTS", default=True, kind="bool") is not False


def allowed_tools(area: str) -> tuple[str, ...] | None:
    """Zwraca narzędzia obszaru dozwolone dla konta; None oznacza wszystkie. Lista `DANACO_CODE_MCP_<OBSZAR>_TOOLS_ALLOWED` obowiązuje tylko
    przy włączonej głowie `DANACO_CODE_MCP_<OBSZAR>_TOOLS_FILTER_ENABLED=1`."""
    if str(mcp_environment.env_get(f"DANACO_CODE_MCP_{area.upper()}_TOOLS_FILTER_ENABLED", "0")).strip() != "1":
        return None
    allowed = mcp_environment.env_get(f"DANACO_CODE_MCP_{area.upper()}_TOOLS_ALLOWED", "")
    names = [item for item in re.split(r"[,\s]+", str(allowed)) if item]
    return tuple(names) or None


session_id = mcp_environment.session_id


def detach_after_s() -> float:
    """Po ilu sekundach wywołanie narzędzia przechodzi w tło jako zadanie job-N (DANACO_CODE_MCP_CORE_DETACH_AFTER_S; domyślnie 3,
    0 wyłącza). Bash, PowerShell, Jobs i Monitor oddają wynik po 3 s same i są z tego wyłączone."""
    try:
        return max(0.0, float(setting("CORE", "DETACH_AFTER_S", default=3, kind="float")))
    except (TypeError, ValueError):
        return 3.0


def structured_output() -> bool:
    """Czy odpowiedzi niosą `structuredContent` i `outputSchema` (DANACO_CODE_MCP_CORE_STRUCTURED_OUTPUT; domyślnie nie).

    Code CLI podaje modelowi wyłącznie `structuredContent`, gdy jest w wyniku, a pomija tekst `content`; dlatego domyślnie model
    dostaje sam czysty tekst, a dane strukturalne trafiają do dziennika aktywności (`structured.jsonl`)."""
    return bool(setting("CORE", "STRUCTURED_OUTPUT", default=False, kind="bool") is True)


def result_limit() -> int:
    """Najwyższa liczba znaków wyniku, którą Code CLI przyjmie: MAX_MCP_OUTPUT_TOKENS (bez zmiennej 25000) razy
    DANACO_CODE_MCP_CORE_CHARS_PER_TOKEN (2,0) pomniejszone o DANACO_CODE_MCP_CORE_RESULT_MARGIN_PCT (20 %), ale nie więcej niż
    DANACO_CODE_MCP_CORE_RESULT_MAX_CHARS (10000). Dłuższy wynik Code CLI odrzuca, więc rdzeń sam przelewa nadwyżkę do pliku."""
    tokens = mcp_environment.env_int("MAX_MCP_OUTPUT_TOKENS", 25000)
    per_token = float(setting("CORE", "CHARS_PER_TOKEN", default=2.0, kind="float"))
    margin = int(setting("CORE", "RESULT_MARGIN_PCT", default=20, kind="int"))
    ceiling = int(setting("CORE", "RESULT_MAX_CHARS", default=RESULT_LIMIT, kind="int"))
    computed = int(max(tokens, 1) * max(per_token, 0.1) * (100 - min(max(margin, 0), 90)) / 100)
    return max(500, min(computed, ceiling))


def read_tool_hint() -> str:
    """Zwraca nazwę narzędzia odczytu podawaną w komunikatach o przelewie wyniku (DANACO_CODE_MCP_CORE_READ_TOOL; domyślnie `READ_TOOL`)."""
    return str(mcp_environment.env_get("DANACO_CODE_MCP_CORE_READ_TOOL", "")).strip() or READ_TOOL


def schema(properties: dict[str, Any], required: list[str] | None = None, *, always_required: bool = False,
           required_first: bool = True) -> dict[str, Any]:
    """Buduje schemat wejścia narzędzia: jeden obiekt bez pól spoza `properties`.

    Domyślnie `required` występuje tylko, gdy niepuste, przed `additionalProperties`. Serwery istniejące zachowują swój układ
    kluczy (bajt w bajt): agents — `always_required=True`; programs — `required_first=False` (required po additionalProperties)."""
    result: dict[str, Any] = {"type": "object", "properties": properties}
    if required_first and (required or always_required):
        result["required"] = required or []
    result["additionalProperties"] = False
    if not required_first and required:
        result["required"] = required
    return result


def text_argument(arg: dict[str, Any], name: str, required: bool = False, low: int = 1, high: int = 100000) -> str:
    value = arg.get(name)
    if value is None or (isinstance(value, str) and not value.strip() and not required):
        if required:
            raise ArgumentError(f"Pole {name} jest wymagane.")
        return ""
    if not isinstance(value, str):
        raise ArgumentError(f"Pole {name} musi być napisem.")
    if not low <= len(value.strip()) <= high:
        raise ArgumentError(f"Pole {name} musi mieć od {low} do {high} znaków; podano {len(value.strip())}.")
    return value.strip()


def number_argument(arg: dict[str, Any], name: str, default: float | None, low: float, high: float, integer: bool = True) -> Any:
    """Liczba (napis z liczbą akceptowany); `integer=False` dopuszcza ułamki; domyślne None czyni pole wymaganym."""
    value = arg.get(name, default)
    if isinstance(value, str):
        try:
            value = int(value.strip()) if integer else float(value.strip())
        except ValueError:
            raise ArgumentError(f"Pole {name} musi być liczbą od {low} do {high}.") from None
    if isinstance(value, bool) or not isinstance(value, int if integer else (int, float)):
        raise ArgumentError(f"Pole {name} musi być liczbą{' całkowitą' if integer else ''} od {low} do {high}.")
    if not low <= value <= high:
        raise ArgumentError(f"Pole {name} musi mieścić się w zakresie od {low} do {high}; podano {value}.")
    return value


def integer_argument(arg: dict[str, Any], name: str, default: int, low: int, high: int) -> int:
    """Zwraca liczbę całkowitą; napis jest akceptowany tylko w postaci cyfr (z minusem)."""
    value = arg.get(name, default)
    if isinstance(value, str) and value.strip().lstrip("-").isdigit():
        value = int(value.strip())
    if isinstance(value, bool) or not isinstance(value, int):
        raise ArgumentError(f"Pole {name} musi być liczbą całkowitą od {low} do {high}.")
    if not low <= value <= high:
        raise ArgumentError(f"Pole {name} musi mieścić się w zakresie od {low} do {high}; podano {value}.")
    return value


@overload
def boolean_argument(arg: dict[str, Any], name: str, default: bool | None, allow_none: Literal[True]) -> bool | None: ...


@overload
def boolean_argument(arg: dict[str, Any], name: str, default: bool, allow_none: Literal[False] = False) -> bool: ...


def boolean_argument(arg: dict[str, Any], name: str, default: bool | None, allow_none: bool = False) -> bool | None:
    """Wartość logiczna z pola (także napisy true i false); `allow_none` dopuszcza brak wartości."""
    value = arg.get(name, default)
    if isinstance(value, str) and value.strip().lower() in ("true", "false"):
        return value.strip().lower() == "true"
    if value is None and allow_none:
        return None
    if not isinstance(value, bool):
        raise ArgumentError(f"Pole {name} musi mieć wartość true albo false.")
    return value


def choice_argument(arg: dict[str, Any], name: str, allowed: Collection[Any], default: str = "", blank_default: bool = True) -> str:
    """Wartość z listy; `blank_default` traktuje brak i pusty napis jako wartość domyślną."""
    value = arg.get(name, default)
    if blank_default and value in (None, ""):
        return default
    if value not in allowed:
        raise ArgumentError(f"Pole {name} przyjmuje wyłącznie wartości: {', '.join(allowed)}; podano {value!r}.")
    return str(value)


def overflow_dir(directory_name: str = DEFAULT_OVERFLOW_DIR) -> pathlib.Path:
    base = config.raw("TMPDIR") or str(pathlib.Path.home() / ".cache")
    directory = pathlib.Path(base) / directory_name
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    return directory


def _prune_overflow(directory: pathlib.Path) -> None:
    now = time.time()
    for old in directory.glob("*.txt"):
        try:
            if now - old.stat().st_mtime > OVERFLOW_KEEP_S:
                old.unlink(missing_ok=True)
        except OSError:
            continue  # Plik zniknął albo należy do innego konta.


def _create_overflow_file(directory: pathlib.Path, label: str) -> tuple[int, pathlib.Path] | None:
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
    """Zapisuje odnośnik rdzenia do pliku wyniku w bieżącym wywołaniu. Argument `kind` przyjmuje `overflow` (plik nadwyżki), `session` (plik katalogu `files/`
    sesji; `rel` zawiera ścieżkę względną) albo `file` (inny plik). Bez wywołania `begin_links` odnośniki przechodzą do kolejnego wywołania."""
    if not hasattr(_LINKS, "core"):
        begin_links()
    _LINKS.core.append({"path": str(path), "description": description, "kind": kind, "rel": rel})


def add_call_link(path_or_uri: str, description: str = "", mime: str = "", name: str = "") -> None:
    """Dodaje odnośnik narzędzia bieżącego wywołania dla serwerów, których narzędzia przekazują krotki (programs, agents); działa tak samo jak
    `ToolResult.add_link`. Argument to ścieżka bezwzględna albo adres `danaco://` / `file://`."""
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
    """Czy ten proces obsługuje `uri` w `resources/read`, według rejestru modułu `mcp_resources` (`is_registered(uri)`; moduł zwraca fałsz przy
    wyłączonych zasobach, a ustawienie zasobów należy do niego). Bez modułu (zasoby niewdrożone) żaden adres `danaco://` nie jest obsługiwany,
    więc odnośniki są adresami `file://`."""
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
    """Zwraca adres odnośnika narzędzia: ścieżkę bezwzględną zamienia na `file://`; `danaco://` przyjmuje tylko dla zasobu zarejestrowanego w tym procesie, w przeciwnym razie zapisuje
    ostrzeżenie w dzienniku bezpieczeństwa (bez wartości) i zwraca pusty adres (odnośnik jest pominięty)."""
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
    uri = _core_link_uri(item) if from_core else _tool_link_uri(item)
    if not uri:
        return None
    name = item.get("name") or os.path.basename(urllib.parse.unquote(uri.split("://", 1)[1]).rstrip("/")) or uri
    mime = item.get("mime") or mimetypes.guess_type(name)[0] or "text/plain"
    description = mcp_guard.mask(item.get("description", ""))[:LINK_DESCRIPTION_MAX]
    return {"type": "resource_link", "uri": uri, "name": mcp_guard.mask(name), "mimeType": mime, "description": description}


def result_link_blocks(core_links: list[dict[str, str]], tool_links: list[dict[str, str]], failed: bool = False) -> list[dict[str, str]]:
    """Zwraca bloki `resource_link` odpowiedzi: najpierw odnośniki rdzenia, potem narzędzia, bez powtórzeń `uri`, najwyżej
    `DANACO_CODE_MCP_CORE_RESULT_LINKS_MAX` (20). Wynik to pusta lista przy `DANACO_CODE_MCP_CORE_RESULT_LINKS=0` i w odpowiedzi z błędem."""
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
    """Dokłada do `content` bloki `resource_link` bieżącego wywołania (procedura 2.4); jedna funkcja dla `ToolSpec` i serwerów
    krotkowych. `suppressed` (odpowiedź „bez zmian”) i `failed` dają zero bloków; odnośniki wątku są zawsze zużywane."""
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
    """Wynik nowego typu: ucięcie na granicy wiersza, pełna treść w pliku 0600 i jedna linia sterująca
    `…[+<N>L, plik=<ścieżka>]`. Zwraca (tekst, czy ucięto, ścieżka pliku)."""
    if len(text) <= limit:
        return text, False, ""
    cut = text[:limit]
    cut = cut[: cut.rfind("\n")] if "\n" in cut[limit // 3:] else cut
    omitted = text[len(cut):].count("\n") + (0 if text.endswith("\n") else 1)
    path = store_overflow(label, text)
    return f"{cut}\n…[+{omitted}L, plik={path}]" if path else f"{cut}\n…[+{omitted}L]", True, path


_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")
_FILLERS = ("Sukces", "Success", "Gotowe", "Done", "Wynik:", "Result:", "Operacja zakończona", "Poniżej", "Oto ")
_TECHNICAL_FIELD_NAMES = ("elapsed_ms", "request_id", "bytes_out", "est_tokens", "cached", "saved_tokens_est", "limits_hit")
_RULE_LINE = re.compile(r"^[=\-_*#~─━═┌└│]{3,}$")
_EMPTY_FIELD = re.compile(r"=(None|null|\[\]|\{\})(\s|$)")


_SURROGATE = re.compile("[\ud800-\udfff]")


def _surrogate_text(match: re.Match[str]) -> str:
    code = ord(match.group())
    return f"\\x{code - 0xDC00:02x}" if 0xDC80 <= code <= 0xDCFF else "�"


def scrub(value: Any) -> Any:
    """Zamienia znaki zastępcze (bajty spoza UTF-8 w nazwach plików) na zapis `\\xNN`, aby wynik dało się zapisać jako UTF-8.

    Działa rekurencyjnie na napisach, listach, krotkach i słownikach; inne wartości zwraca bez zmian."""
    if isinstance(value, str):
        return _SURROGATE.sub(_surrogate_text, value) if _SURROGATE.search(value) else value
    if isinstance(value, list):
        return [scrub(item) for item in value]
    if isinstance(value, tuple):
        return tuple(scrub(item) for item in value)
    if isinstance(value, dict):
        return {scrub(key): scrub(item) for key, item in value.items()}
    return value


def sanitize(text: str) -> str:
    """Usuwa BOM, sekwencje ANSI, znaki sterujące (poza nową linią i tabulatorem) oraz puste wiersze na początku i końcu."""
    text = _ANSI.sub("", scrub(text).lstrip("\ufeff")).replace("\r\n", "\n")
    return _CONTROL.sub("", text).strip("\n")


def kv_value(value: Any) -> str:
    """Wartość pary klucz=wartość: w cudzysłowie, gdy zawiera spację, tabulator, = albo \"; wartość logiczna jako 1 albo 0."""
    if isinstance(value, bool):
        return "1" if value else "0"
    text = str(value)
    if not text or re.search(r"[\s=\"]", text):
        return '"' + text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'
    return text


def _empty(value: Any) -> bool:
    """Wartość pusta: None, "", [] albo {}; 0 i False niosą informację i zostają."""
    return value is None or value == "" or value == [] or value == {}


def render_pairs(data: dict[str, Any], order: list[str] | None = None) -> str:
    """Zwraca wiersz `klucz=wartość` z pól skalarnych niepustych, w podanej kolejności."""
    keys = order if order is not None else list(data)
    return " ".join(f"{k}={kv_value(data[k])}" for k in keys if k in data and not _empty(data[k])
                    and isinstance(data[k], (str, int, float, bool)))


def render_rows(rows: list[dict[str, Any]], order: list[str]) -> str:
    """Zwraca wiersze tabelaryczne rozdzielone tabulatorem, bez nagłówka."""
    return "\n".join("\t".join(str(row.get(k, "")) for k in order) for row in rows)


def _without_empty(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _without_empty(v) for k, v in value.items() if not _empty(v)}
    if isinstance(value, list):
        return [_without_empty(v) for v in value]
    return value


def render_json(data: dict[str, Any]) -> str:
    """Zwraca JSON bez odstępów i bez pól pustych; klucze występują w kolejności danych wyniku."""
    return json.dumps(_without_empty(data), ensure_ascii=False, separators=(",", ":"))


def _json_view(env: dict[str, Any]) -> str:
    return render_json({k: v for k, v in env.items() if k not in ("meta", "activity")})


def _render_error(error: dict[str, Any]) -> str:
    line = f"ERR {error['code']}: {error['message'][:400]}"
    line += f"\nhint: {error['hint'][:200]}" if error.get("hint") else ""
    return line + (f"\ndetail: {error['detail']}" if error.get("detail") else "")


def _render_saved(saved: dict[str, Any], env: dict[str, Any], mode: str, verbosity: str) -> str:
    line = f"OK {saved['saved_to']} {saved['bytes']}B"
    if mode == "json":
        return _json_view(env)
    return line if verbosity == "quiet" or not saved.get("preview") else line + "\n" + saved["preview"]


def _render_quiet(result: ToolResult) -> str:
    quiet = result.confirm.get("quiet") if result.confirm and result.confirm.get("quiet") else None
    if quiet is not None:
        return quiet
    return result.text if result.text is not None else "OK"


def _render_normal(result: ToolResult) -> str:
    confirm = result.confirm.get("compact") if result.confirm else None
    if result.text is not None:
        return result.text
    return confirm if confirm is not None else "OK"


def _render_early(result: ToolResult, env: dict[str, Any], mode: str, verbosity: str) -> str | None:
    """Odpowiedzi bez treści właściwej: błąd, „bez zmian”, zapis `save_to` albo postać json; None, gdy należy renderować treść."""
    error = env.get("error")
    if error:
        return _render_error(error)
    if env.get("unchanged"):
        return f"= {env.get('etag', '')}" + (f"\nhint: {result.hint}" if result.hint else "")
    if result.saved:
        return _render_saved(result.saved, env, mode, verbosity)
    if mode == "json":
        return _json_view(env)
    return None


def _render_fields(env: dict[str, Any], fields: list[str]) -> str:
    """Zwraca pola wybrane przez `fields` jako `klucz=wartość`: skalary w zapisie `kv_value`, listy i obiekty jako zwarty JSON; `OK`, gdy puste."""
    parts: list[str] = []
    for key in dict.fromkeys(field.split(".")[0] for field in fields):
        value = env.get(key)
        if key in ("ok", "meta", "activity", "next_cursor") or _empty(value):
            continue
        if isinstance(value, (str, int, float, bool)):
            parts.append(f"{key}={kv_value(value)}")
        else:
            parts.append(f"{key}={json.dumps(_without_empty(value), ensure_ascii=False, separators=(',', ':'))}")
    return " ".join(parts) or "OK"


def _render_body(result: ToolResult, env: dict[str, Any], mode: str, verbosity: str, text_mode: str,
                 fields: list[str] | None) -> str:
    if fields:
        return _render_fields(env, fields)
    if text_mode == "summary":
        return result.summary or (result.confirm or {}).get("compact") or result.digest or "OK"
    if verbosity == "quiet":
        return _render_quiet(result)
    if mode == "markdown" and result.markdown is not None:
        return result.markdown
    return _render_normal(result)


def render_text(result: ToolResult, env: dict[str, Any], mode: str, verbosity: str, text_mode: str, fields: list[str] | None,
                header: str = "") -> str:
    """Zwraca tekst wyniku jako funkcję danych: błąd, „bez zmian”, zapis `save_to`, potwierdzenie albo treść."""
    early = _render_early(result, env, mode, verbosity)
    if early is not None:
        return f"{header}\n{early}" if header and verbosity == "verbose" and result.saved else early
    text = _render_body(result, env, mode, verbosity, text_mode, fields)
    if result.control:
        text = text + "\n" + "\n".join(result.control)
    if header:
        text = header + "\n" + text
    return text


def _has_technical_field(lines: list[str]) -> bool:
    return any(re.search(rf"\b{name}\b", line) for line in lines for name in _TECHNICAL_FIELD_NAMES
               if not line.startswith(("…[", "hint:")))


def _lint_findings(text: str, lines: list[str], mode: str) -> list[tuple[str, bool]]:
    """Reguły czystego wyniku w kolejności zgłaszania: (nazwa naruszenia, czy wystąpiło)."""
    return [
        ("puste wiersze na początku lub końcu", text != text.strip("\n") or text.endswith("\n")),
        ("podwójny pusty wiersz", "\n\n\n" in text),
        ("znak BOM", "\ufeff" in text),
        ("ślad wyjątku", any(line.startswith("Traceback (most recent call last)") for line in lines)),  # nazwy-ok: literał nagłówka śladu wyjątku Pythona, musi odpowiadać wyjściu interpretera
        ("sekwencje ANSI", bool(_ANSI.search(text)) or "\x1b" in text),
        ("linia ozdobna", mode != "markdown" and any(_RULE_LINE.match(line) for line in lines)),
        ("nagłówek Markdown", mode != "markdown" and any(line.startswith("#") for line in lines)),
        ("symbole piktograficzne", any(ord(ch) > 0x2190 and unicodedata.category(ch) == "So" for ch in text)),
        ("spacje końcowe", any(line != line.rstrip() for line in lines)),
        ("fraza-wypełniacz", any(line.startswith(filler) for line in lines for filler in _FILLERS)),
        ("pusta wartość pola", bool(_EMPTY_FIELD.search(text))),
        ("metadane techniczne w tekście", _has_technical_field(lines)),
    ]


def lint_text(text: str, mode: str = "text", verbatim: Iterable[str] | str = ()) -> list[str]:
    """Zwraca naruszenia reguł czystego wyniku w ramie tekstu (pusta lista oznacza wynik czysty). Wiersz nagłówkowy `@ …` (verbose) jest pomijany.

    `verbatim` to fragmenty treści pobranej albo odczytanej (dokument, plik, strona): są pomijane, bo narzędzie nie ma wpływu na ich
    postać (na przykład nagłówki Markdown w stronie). Sprawdzana jest tylko rama dodana przez narzędzie."""
    for fragment in ([verbatim] if isinstance(verbatim, str) else verbatim):
        if fragment:
            text = text.replace(fragment, "content")
    lines = text.split("\n")
    if lines and lines[0].startswith("@ "):
        lines = lines[1:]
        text = "\n".join(lines)
    return [message for message, found in _lint_findings(text, lines, mode) if found]


_ALL = None
COMMON_MATRIX: dict[str, set[str] | None] = {
    "verbosity": _ALL,
    "fields": {"read", "glob", "grep", "shell", "shell_job", "web_fetch", "web_search", "task_get", "task_list", "stat", "report", "status"},
    "format": {"read", "glob", "grep", "notebook_edit", "shell", "shell_job", "web_fetch", "web_search", "task_create", "task_get",
               "task_list", "task_update", "stat", "report", "status"},
    "meta": _ALL,
    "budget_tokens": {"read", "glob", "grep", "shell", "shell_job", "web_fetch", "web_search", "notebook_edit", "task_list", "report"},
    "unchanged_since": {"read", "glob", "grep", "web_fetch", "web_search", "notebook_edit", "task_get", "task_list", "stat", "report",
                        "status"},
    "cursor": {"glob", "grep", "shell_job", "web_search", "report", "task_list"},
    "save_to": {"glob", "grep", "read", "notebook_edit", "shell", "shell_job", "web_fetch", "web_search", "task_list", "edit", "report"},
    "note": {"write", "edit", "notebook_edit", "shell", "task_create", "task_update"},
}
#: Poziom pola wspólnego określa litera: V oznacza zawsze (także basic), S standard i full, F tylko full.
COMMON_LEVELS = {"verbosity": "V", "fields": "S", "format": "S", "meta": "F", "budget_tokens": "F", "unchanged_since": "S",
                 "cursor": "S", "save_to": "S", "note": "F"}
COMMON_FIELDS: dict[str, tuple[dict[str, Any], str]] = {
    "verbosity": ({"type": "string", "enum": ["quiet", "normal", "verbose"], "default": "normal",
                   "description": "Szczegółowość wyniku: quiet, normal albo verbose. Domyślnie normal."},
                  "Quiet daje samo potwierdzenie, verbose dodaje wiersz nagłówkowy."),
    "fields": ({"type": "array", "items": {"type": "string"},
                "description": "Nazwy pól wyniku do zwrócenia; reszta pomijana. Domyślnie wszystkie."},
               "Nieznana nazwa daje błąd z listą dozwolonych."),
    "format": ({"type": "string", "enum": ["text", "json", "markdown", "compact"], "default": "text",
                "description": "Format tekstu wyniku: text, json, markdown albo compact. Domyślnie text."},
               "Compact pomija ozdobniki i puste pola."),
    "meta": ({"type": "string", "enum": ["none", "min", "full"], "default": "min",
              "description": "Zakres bloku meta: none, min albo full. Domyślnie min."},
             "Full dodaje wersję, identyfikatory i szacunek tokenów."),
    "budget_tokens": ({"type": "integer", "minimum": 0, "default": 0,
                       "description": "Przybliżony limit tokenów wyniku; 0 wyłącza. Domyślnie 0."},
                      "Nadwyżka trafia do pliku wskazanego w wyniku."),
    "unchanged_since": ({"type": "string",
                         "description": "Etag poprzedniego wyniku; zgodny daje wynik bez treści. Domyślnie brak."},
                        "Wartość none wymusza pełną treść."),
    "cursor": ({"type": "string", "description": "Wartość cursor lub next_cursor z poprzedniego wyniku. Domyślnie od początku."},
               "Kursor wygasa po 300 s (DANACO_CODE_MCP_CORE_CURSOR_TTL_S)."),
    "save_to": ({"type": "string", "description": "Plik zapisu wyniku; w wyniku tylko ścieżka i podgląd. Domyślnie brak."},
                "Ścieżka względna wskazuje katalog wyników sesji."),
    "note": ({"type": "string", "maxLength": 160, "description": "Cel wywołania (jedno zdanie, do 160 znaków). Domyślnie brak."},
             "Trafia do dziennika aktywności."),
}
LEVEL_ORDER = {"basic": ("B", "V"), "standard": ("B", "V", "S"), "full": ("B", "V", "S", "F")}
ENVELOPE_PROPERTIES: dict[str, Any] = {
    "ok": {"type": "boolean"}, "meta": {"type": "object"}, "digest": {"type": "string"}, "saved_to": {"type": "string"},
    "unchanged": {"type": "boolean"}, "etag": {"type": "string"}, "next_cursor": {"type": "string"},
    "error": {"type": "object", "properties": {"code": {"type": "string", "enum": list(ERROR_CODES)}, "message": {"type": "string"},
                                               "hint": {"type": "string"}, "detail": {"type": "string"}}, "required": ["code", "message"]},
    "activity": {"type": "object"}, "danaco": {"type": "object"},
}
ECHO_FIELDS = ("content", "old_string", "new_string", "command", "stdin", "url", "query")


def schema_level() -> str:
    return str(setting("CORE", "SCHEMA_LEVEL", default="standard", choices=("basic", "standard", "full")))


def short_name(name: str) -> str:
    """Zwraca klucz macierzy pól wspólnych: nazwa źródłowa bez `danaco_` albo odwzorowanie nazwy po zbudowaniu (`naming.LEGACY_SHORT`)."""
    from danaco_core import naming
    return naming.legacy_short(name)


@dataclasses.dataclass
class ToolResult:
    """Klasa przenosi wynik narzędzia nowego typu: dane (do `structuredContent`), treść istotną (do tekstu) i wskazówki dla rdzenia."""

    data: dict[str, Any] = dataclasses.field(default_factory=dict)
    text: str | None = None          # Pole zawiera treść istotną; None oznacza potwierdzenie z `confirm`.
    confirm: dict[str, str] | None = None  # Pole zawiera potwierdzenia w postaci {"quiet": "OK …", "compact": "OK …"}.
    markdown: str | None = None      # Pole zawiera postać dla format=markdown.
    summary: str | None = None       # Pole zawiera postać dla trybu tekstu summary.
    digest: str = ""                 # Pole zawiera zdanie po polsku do dziennika aktywności.
    etag: str = ""                   # Pole zawiera skrót treści do `unchanged_since`.
    next_cursor: str = ""
    control: list[str] = dataclasses.field(default_factory=list)  # Pole zawiera linie sterujące (ucięcie, warn:, unblocked:).
    truncated: bool = False
    cached: bool = False
    hidden_by_policy: int = 0
    saved_tokens_est: int = 0
    limits_hit: list[str] = dataclasses.field(default_factory=list)
    target: str = ""                 # Pole zawiera cel w skrócie do wiersza strumienia.
    ref: str = ""
    detail: list[str] = dataclasses.field(default_factory=list)
    status: str = ""                 # Wymusza status zdarzenia (ok, unchanged, error, denied, limit, running, exited, stopped).
    hint: str = ""
    saved: dict[str, Any] | None = None  # Wypełnia rdzeń przy save_to.
    allow_save: bool = True          # False: wynik nie nadaje się do save_to (na przykład potwierdzenie).
    verbatim: list[str] | str = dataclasses.field(default_factory=list)  # Pole zawiera treść dosłowną (dokument, plik, strona) w `text`; lint ją pomija.
    blocks: list[dict[str, Any]] = dataclasses.field(default_factory=list)  # Pole zawiera dodatkowe bloki content (na przykład obraz) po bloku tekstowym; występują tylko bez błędu.
    is_error: bool = False           # True: odpowiedź ma isError:true i ok:false mimo wyniku (na przykład kod wyjścia polecenia ≠ 0).
    links: list[dict[str, str]] = dataclasses.field(default_factory=list)  # Pole zawiera odnośniki do plików wyniku jako bloki `resource_link` po bloku tekstowym.

    def add_link(self, path_or_uri: str, description: str = "", mime: str = "", name: str = "") -> None:
        """Dodaje odnośnik do pliku wyniku (ścieżka bezwzględna, `file://` albo `danaco://`); rdzeń wylicza `uri`, `name` i `mimeType`."""
        self.links.append(link_item(path_or_uri, description, mime, name))


@dataclasses.dataclass
class Context:
    """Klasa niesie kontekst wywołania przekazywany obsłudze narzędzia nowego typu."""

    server: Server
    spec: ToolSpec
    session: str
    request_id: str
    verbosity: str
    fmt: str
    meta: str
    fields: list[str] | None
    budget_tokens: int
    unchanged_since: str
    cursor: str
    save_to: str
    note: str

    @property
    def area(self) -> str:
        return self.server.area or "CORE"

    def setting(self, param: str, call_value: Any = None, default: Any = None, kind: str = "str",
                choices: Collection[str] | None = None) -> Any:
        return setting(self.area, param, call_value, default, kind, choices)

    @property
    def snapshots(self) -> cache.SnapshotStore:
        return self.server.snapshots

    @property
    def content_cache(self) -> cache.ContentCache:
        return self.server.content_cache


@dataclasses.dataclass
class ToolSpec:
    """Opis narzędzia nowego typu; pola wspólne dokłada rdzeń według macierzy i poziomu schematu."""

    name: str
    handler: Callable[[dict[str, Any], Context], Any]
    title: str
    description: str
    properties: dict[str, Any]
    required: list[str] = dataclasses.field(default_factory=list)
    annotations: dict[str, Any] = dataclasses.field(default_factory=dict)
    result_properties: dict[str, Any] = dataclasses.field(default_factory=dict)
    kind: str = "read"
    common: list[str] | None = None
    levels: dict[str, str] = dataclasses.field(default_factory=dict)  # Pole zawiera poziom pól własnych: B (domyślnie), S albo F.
    target: Callable[[dict[str, Any]], str] | None = None
    etag_line: bool = False  # True: pierwszy wiersz wyniku w trybie domyślnym niesie etag (`@ etag=…`) dla unchanged_since.
    mask_output: bool = False  # True: treść wyniku przechodzi przez wspólny filtr maskujący poświadczenia (`mcp_guard.mask_result`).

    @property
    def short(self) -> str:
        return short_name(self.name)

    def common_fields(self) -> list[str]:
        if self.common is not None:
            return list(self.common)
        return [f for f, who in COMMON_MATRIX.items() if who is _ALL or self.short in who]

    def format_key(self) -> str:
        """Zwraca nazwę pola postaci wyniku: `format`, a przy kolizji z polem własnym `result_format`."""
        return "result_format" if "format" in self.properties else "format"

    def field_property(self, field: str) -> dict[str, Any]:
        definition, extra = COMMON_FIELDS[field]
        definition = dict(definition)
        if str(mcp_environment.env_get("DANACO_CODE_MCP_CORE_SCHEMA_COMPACT", "1")).strip() == "0":
            definition["description"] = f"{definition['description']} {extra}"
        return definition

    def all_properties(self) -> dict[str, Any]:
        props = dict(self.properties)
        for field in self.common_fields():
            props[self.format_key() if field == "format" else field] = self.field_property(field)
        return props

    def field_level(self, key: str) -> str:
        if key in self.properties:
            return self.levels.get(key, "B")
        field = "format" if key == self.format_key() else key
        return COMMON_LEVELS.get(field, "B")

    def input_schema(self, level: str | None = None) -> dict[str, Any]:
        visible = LEVEL_ORDER[level or schema_level()]
        props = {k: v for k, v in self.all_properties().items() if self.field_level(k) in visible}
        required = [r for r in self.required if r in props]
        return schema(props, required)

    def output_schema(self) -> dict[str, Any]:
        return {"type": "object", "properties": {**ENVELOPE_PROPERTIES, **self.result_properties}, "required": ["ok"]}

    def definition(self, level: str | None = None) -> dict[str, Any]:
        tool: dict[str, Any] = {"name": self.name, "title": self.title, "description": self.description,
                                "inputSchema": self.input_schema(level), "annotations": {"title": self.title, **self.annotations}}
        if structured_output():
            tool["outputSchema"] = self.output_schema()
        return tool


_JSON_KINDS: dict[str, type | tuple[type, ...]] = {
    "string": str, "integer": int, "number": (int, float), "boolean": bool, "object": dict, "array": list, "null": type(None),
}


def _type_matches(value: Any, declared: list[Any]) -> bool:
    return any(isinstance(value, _JSON_KINDS[t]) and not (t in ("integer", "number") and isinstance(value, bool))
               for t in declared if t in _JSON_KINDS)


def check_against_schema(data: dict[str, Any], output_schema: dict[str, Any]) -> list[str]:
    """Sprawdza zgodność `structuredContent` z `outputSchema` (wymagane pola i typy pól najwyższego poziomu)."""
    problems = [f"brak pola wymaganego {name}" for name in output_schema.get("required", []) if name not in data]
    for name, definition in output_schema.get("properties", {}).items():
        if name not in data:
            continue
        declared = definition.get("type")
        kinds = declared if isinstance(declared, list) else [declared]
        if kinds != [None] and not _type_matches(data[name], kinds):
            problems.append(f"pole {name}: zły typ {type(data[name]).__name__}")
    return problems


def _dig(value: Any, path: str) -> Any:
    for part in path.split("."):
        value = value.get(part) if isinstance(value, dict) else None
    return value


def _place(result: dict[str, Any], head: str, rest: str, value: Any) -> None:
    node = result.setdefault(head, {})
    parts = rest.split(".")
    for part in parts[:-1]:
        node = node.setdefault(part, {})
    node[parts[-1]] = value


def select_fields(env: dict[str, Any], fields: list[str], allowed: dict[str, Any]) -> dict[str, Any]:
    """Wybiera pola wyniku (`fields`, także ścieżki `a.b`); nieznana nazwa kończy się błędem ToolError z listą dozwolonych."""
    names = [name for name in allowed if name not in ("ok", "meta", "activity", "error", "digest", "saved_to", "unchanged", "etag",
                                                      "next_cursor")]
    result: dict[str, Any] = {"ok": env.get("ok", True)}
    for field in fields:
        head, _, rest = field.partition(".")
        if head not in allowed:
            raise ToolError("invalid_argument", f"Pole fields wskazuje nieznane pole {field}. Dozwolone: {', '.join(names)}.",
                            'Podaj nazwy z listy, np. fields=["' + (names[0] if names else "ok") + '"].')
        if head not in env:
            continue
        if not rest:
            result[head] = env[head]
            continue
        value = _dig(env[head], rest)
        if value is not None:
            _place(result, head, rest, value)
    for key in ("error", "unchanged", "next_cursor", "saved_to"):
        if key in env:
            result[key] = env[key]
    return result


class ServerOptions(TypedDict, total=False):
    """Klasa opisuje opcjonalne ustawienia `Server` (argumenty nazwane)."""

    names: list[str] | None
    area: str | None
    gate: Callable[[str], str | None] | None
    is_error: Callable[[dict[str, Any]], bool] | None
    known_errors: tuple[type[BaseException], ...]
    emit: Callable[[dict[str, Any]], None] | None
    lint_tools: tuple[str, ...]


@dataclasses.dataclass
class _Call:
    """Klasa przechowuje stan jednego wywołania narzędzia nowego typu i przekazuje go między etapami budowy odpowiedzi."""

    spec: ToolSpec
    arg: dict[str, Any]
    request_id: str
    session: str
    corr: str
    ctx: Context | None = None
    result: ToolResult = dataclasses.field(default_factory=ToolResult)
    error: dict[str, Any] | None = None
    status: str = "ok"
    elapsed: int = 0
    env: dict[str, Any] = dataclasses.field(default_factory=dict)
    etag: str = ""

    @property
    def failed(self) -> bool:
        return self.error is not None or self.result.is_error


def _as_result(produced: Any) -> ToolResult:
    """Zwraca wynik obsługi narzędzia jako `ToolResult`, ze znakami zastępczymi (nazwy plików spoza UTF-8) zamienionymi na `\\xNN`."""
    if isinstance(produced, ToolResult):
        result = produced
    elif isinstance(produced, str):
        result = ToolResult(text=produced)
    else:
        result = ToolResult(data=dict(produced or {}))
    for item in dataclasses.fields(result):
        value = getattr(result, item.name)
        if isinstance(value, (str, list, tuple, dict)):
            setattr(result, item.name, scrub(value))
    return result


_DISK_FULL_ERRORS = (errno.ENOSPC, errno.EDQUOT, errno.EROFS)


def _predictable_failure(caught: Exception) -> tuple[str, str, str] | None:
    """Zwraca krotkę (kod, komunikat, podpowiedź) dla niepowodzeń przewidywalnych w narzędziach plikowych: brak uprawnień, brak miejsca na dysku
    (także limit przydziału i system plików tylko do odczytu) oraz zbyt głębokie zagnieżdżenie danych; None dla innych wyjątków."""
    if isinstance(caught, PermissionError):
        return "permission", "Brak uprawnień systemu plików do wykonania operacji.", "Sprawdź prawa do pliku i katalogu."
    if isinstance(caught, OSError) and caught.errno in _DISK_FULL_ERRORS:
        return "limit", "Brak miejsca na dysku, przekroczony przydział albo system plików tylko do odczytu.", "Zwolnij miejsce i powtórz wywołanie."
    if isinstance(caught, RecursionError):
        return "invalid_argument", "Dane są zagnieżdżone zbyt głęboko, aby je przetworzyć.", "Użyj płytszej struktury albo mniejszego pliku."
    return None


def _unexpected_error(caught: Exception) -> dict[str, Any]:
    code = getattr(caught, "code", "")
    predictable = _predictable_failure(caught)
    if code in ERROR_CODES:
        error = {"code": code, "message": str(caught), "hint": getattr(caught, "hint", "")}
    elif predictable is not None:
        error = dict(zip(("code", "message", "hint"), predictable, strict=True))
    else:
        error = {"code": "internal", "message": f"{caught.__class__.__name__}: {caught}", "hint": ""}
    error["detail"] = caught.__class__.__name__
    return error


def _mask_value(value: Any, found: list[str]) -> Any:
    """Maskuje poświadczenia w napisach, listach i słownikach (rekurencyjnie); rodzaje zamaskowanych treści dopisuje do `found`."""
    if isinstance(value, str):
        masked, kinds = mcp_guard.mask_result(value)
        found.extend(kinds)
        return masked
    if isinstance(value, list):
        return [_mask_value(item, found) for item in value]
    if isinstance(value, dict):
        return {key: _mask_value(item, found) for key, item in value.items()}
    return value


def _mask_result(tool: str, result: ToolResult) -> None:
    """Wspólny filtr rdzenia usuwa poświadczenia z treści wyniku (tekst, postacie, linie sterujące, treść dosłowna, dane). Zamaskowane
    rodzaje trafiają do dziennika bezpieczeństwa i do szczegółów zdarzenia w dzienniku aktywności (bez wartości)."""
    found: list[str] = []
    for name in ("text", "markdown", "summary", "control", "verbatim", "data"):
        value = getattr(result, name, None)
        if value:
            setattr(result, name, _mask_value(value, found))
    if found:
        counts = dict(collections.Counter(found))
        mcp_guard.audit({"event": "masked", "tool": tool, "kinds": counts})
        result.detail = [*result.detail, "zamaskowano: " + ", ".join(f"{kind} ×{count}" for kind, count in counts.items())]


def _envelope_data(spec: ToolSpec, result: ToolResult, strict: bool) -> dict[str, Any]:
    """Dane wyniku bez pól wejścia powtórzonych w odpowiedzi i bez kluczy koperty zarezerwowanych dla rdzenia."""
    data = {k: v for k, v in (result.data or {}).items()
            if not (k in ECHO_FIELDS and k not in spec.result_properties and (strict or not _echo_allowed()))}
    reserved = [k for k in data if k in RESERVED_KEYS]
    if reserved:  # Klucze koperty ma wyłącznie rdzeń; narzędzie używa własnych nazw (na przykład identical).
        mcp_guard.audit({"event": "reserved_key", "tool": spec.name, "keys": reserved})
        data = {k: v for k, v in data.items() if k not in RESERVED_KEYS}
    return data


def _frame_problems(text: str, mode: str, verbatim: list[str] | str) -> list[str]:
    """Naruszenia czystego wyniku w ramie tekstu; treść dosłowna jest pomijana."""
    fragments = [verbatim] if isinstance(verbatim, str) else list(verbatim)
    return lint_text(text, mode, [sanitize(f) for f in fragments])


def _fit_to_limit(text: str, budget: int, limits_hit: list[str], label: str) -> tuple[str, list[str], bool]:
    """Ucina tekst do limitu wyniku albo budżetu tokenów; zwraca (tekst, trafione limity, czy ucięto)."""
    limit = result_limit()
    limits = list(limits_hit)
    budget_limit = max(200, budget * 4)
    if budget > 0 and budget_limit < limit:
        limit = budget_limit
    text, cut, _ = finalize_text(text, limit, label)
    if cut:
        limits.append("budget_tokens" if budget > 0 and limit == budget_limit else "result_limit")
    return text, limits, cut


def _header_line(call: _Call, verbosity: str) -> str:
    """Wiersz nagłówkowy wyniku: pełny w trybie verbose; w trybie domyślnym tylko etag (`@ etag=…`) dla narzędzi z `etag_line`,
    z pominięciem wyboru pól (`fields`), który sam zwraca żądane pola, w tym `etag`."""
    if verbosity == "verbose":
        etag = f" etag={call.etag}" if call.etag else ""
        return f"@ {call.spec.short} {call.elapsed}ms{etag} cached={int(call.result.cached)}"
    if call.spec.etag_line and call.etag and verbosity == "normal" and not (call.ctx and call.ctx.fields):
        return f"@ etag={call.etag}"
    return ""


def _stamp_result(result: dict[str, Any] | None) -> dict[str, Any] | None:
    """Wynik `tools/call`: pierwszy tekst zaczyna się od oznaczenia KRÓTKIEGO (PEŁNEGO zapisał już rdzeń w trybie verbose),
    a `_meta.danaco` niesie obiekt oznaczenia; inne odpowiedzi (na przykład `tools/list`) bez zmian."""
    if not isinstance(result, dict) or not isinstance(result.get("content"), list):
        return result
    content = list(result["content"])
    for index, block in enumerate(content):
        if isinstance(block, dict) and block.get("type") == "text":
            content[index] = {**block, "text": stamp_text(str(block.get("text", "")))}
            break
    stamped = {**result, "content": content}
    stamped["_meta"] = {**(result.get("_meta") or {}), "danaco": dict(DANACO_META)}
    return stamped


class Server:
    """Klasa realizuje serwer MCP po stdio: protokół, wątek na wywołanie, serializację wyjścia i wywołanie narzędzi obu rodzajów."""

    def __init__(self, name: str, version: str, tools: Callable[[], dict[str, Any]],
                 instructions: str | Callable[[], str], **options: Unpack[ServerOptions]) -> None:
        unknown = set(options) - set(ServerOptions.__annotations__)
        if unknown:
            raise TypeError(f"Nieznane argumenty Server: {', '.join(sorted(unknown))}.")
        self.name, self.version, self._tools, self._instructions = name, version, tools, instructions
        self._names, self.area = options.get("names"), options.get("area")
        self.gate, self.is_error = options.get("gate"), options.get("is_error")
        self.known_errors, self._emit = options.get("known_errors", ()), options.get("emit")
        self.lint_tools = tuple(options.get("lint_tools", ()))
        self.snapshots = cache.SnapshotStore()
        self.content_cache = cache.ContentCache()
        self._seen: collections.OrderedDict[tuple[str, str], tuple[str, float]] = collections.OrderedDict()
        self._seen_lock = threading.Lock()
        self.log_level: str | None = None  # Poziom z `logging/setLevel` (ma pierwszeństwo nad DANACO_CODE_MCP_CORE_LOG_NOTIFY_LEVEL).
        session_summary.set_server(name)

    # Poniżej leżą metody wyjścia.
    def respond(self, id_: Any, result: dict[str, Any] | None = None, error: dict[str, Any] | None = None) -> None:
        if id_ is not None and mcp_detach.capture(id_, result, error):
            return  # Wywołanie przeniesione w tło: odpowiedź trafiła do zadania job-N.
        if id_ is not None and mcp_notify.response_suppressed(id_):
            return  # Wywołanie anulowane przez klienta (notifications/cancelled): odpowiedź nie jest wysyłana.
        message: dict[str, Any] = {"jsonrpc": "2.0", "id": id_}
        if error:
            message["error"] = error
        else:
            message["result"] = _stamp_result(result)
        mcp_notify.response_started(id_)
        self._send(message)

    def _send(self, message: dict[str, Any]) -> None:
        """To jedyna ścieżka zapisu komunikatu JSON-RPC na wyjście (odpowiedzi i powiadomienia); działa pod `OUTPUT_LOCK`."""
        if self._emit:
            self._emit(message)
            return
        line = json.dumps(message, ensure_ascii=False)
        try:
            line.encode("utf-8")
        except UnicodeEncodeError:  # Znaki zastępcze (bajty spoza UTF-8) nie mają postaci UTF-8; zapis \uXXXX jest poprawnym JSON.
            line = json.dumps(message)
        with OUTPUT_LOCK:
            sys.stdout.write(line + "\n")
            sys.stdout.flush()

    def error_result(self, id_: Any, text: str) -> None:
        self.respond(id_, {"content": [{"type": "text", "text": text}], "isError": True})

    # Poniżej leżą metody listy narzędzi.
    def tool_names(self) -> list[str]:
        return list(self._names) if self._names is not None else list(self._tools())

    def tools_list(self) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        for name, entry in self._tools().items():
            if isinstance(entry, ToolSpec):
                result.append(entry.definition())
                continue
            _, title, description, input_schema, annotations, output_schema = entry
            tool: dict[str, Any] = {"name": name, "title": title, "description": description, "inputSchema": input_schema,
                    "annotations": {"title": title, **annotations}}
            if output_schema and structured_output():
                tool["outputSchema"] = output_schema
            result.append(tool)
        return result

    # Poniżej leżą metody wywołania.
    def call_tool(self, id_: Any, name: str, arg: dict[str, Any]) -> None:
        session_summary.set_server(self.name)  # Proces z kilkoma serwerami (testy) podpisuje pulpit nazwą serwera bieżącego wywołania.
        progress = mcp_notify.current()
        delay = detach_after_s()
        opened = mcp_detach.open(id_, name, delay, lambda tool, handle: self._deliver_detached(id_, tool, handle, delay, progress),
                                 lambda: mcp_notify.cancel(id_))
        try:
            self._call_tool(id_, name, arg)
        finally:
            if opened:
                mcp_detach.close(id_)

    def _deliver_detached(self, id_: Any, tool: str, handle: mcp_detach.Handle, delay: float, progress: Any) -> None:
        """Odpowiedź klientowi po przeniesieniu wywołania w tło; powiadomienia postępu zamkniętego żądania są wstrzymywane."""
        if progress is not None:
            with progress.lock:
                progress.closed = True
        if mcp_notify.response_suppressed(id_):
            return
        text = mcp_detach.detached_notice(tool, handle.job_id, delay)
        result = {"content": [{"type": "text", "text": text}], "isError": False}
        self._send({"jsonrpc": "2.0", "id": id_, "result": _stamp_result(result)})

    def _call_tool(self, id_: Any, name: str, arg: dict[str, Any]) -> None:
        if self.gate is not None:
            refusal = self.gate(name)
            if refusal:
                self.error_result(id_, refusal)
                return
        try:
            entry = self._tools()[name]
            if isinstance(entry, ToolSpec):
                self._call_spec(id_, entry, arg)
            else:
                self._call_legacy(id_, name, entry, arg)
        except ArgumentError as error:
            self.error_result(id_, f"Błąd argumentów: {error}")
        except self.known_errors as error:
            self.error_result(id_, f"Błąd: {error}")
        except Exception as error:  # noqa: BLE001 — granica narzędzia: dowolny błąd wraca do modelu jako wynik, serwer działa dalej
            self.error_result(id_, f"Błąd: {error.__class__.__name__}: {error}")

    def _call_legacy(self, id_: Any, name: str, entry: tuple[Any, ...], arg: dict[str, Any]) -> None:
        if not isinstance(arg, dict):
            raise ArgumentError("Argumenty narzędzia muszą być obiektem JSON.")
        handler, _, _, input_schema, _, _ = entry
        unknown = sorted(set(arg) - set(input_schema["properties"]))
        if unknown:
            raise ArgumentError(f"Pola {', '.join(unknown)} nie należą do narzędzia. Dozwolone pola: "
                                f"{', '.join(input_schema['properties']) or 'brak'}.")
        begin_links()
        result = handler(arg)
        if name in self.lint_tools:  # Tekst całkowicie sporządzony przez serwer: naruszenia trafiają do dziennika bezpieczeństwa.
            problems = lint_text(result[0] if isinstance(result, tuple) else result)
            if problems:
                mcp_guard.audit({"event": "lint", "tool": name, "violations": problems})
        if isinstance(result, tuple):
            self._respond_pair(id_, name, result)
        else:
            content: list[dict[str, Any]] = [{"type": "text", "text": result}]
            append_result_links(content)
            self.respond(id_, {"content": content, "isError": False})

    def _respond_pair(self, id_: Any, name: str, result: tuple[str, dict[str, Any]]) -> None:
        """Odpowiedź narzędzia krotkowego `(tekst, dane)`; klucz `links` danych (lista elementów `ToolResult.links`) niesie odnośniki
        do plików wyniku i nie trafia do `structuredContent` ani do dziennika."""
        text, data = result
        links = data.get("links") if isinstance(data, dict) else None
        blocks = data.get("content_blocks") if isinstance(data, dict) else None  # Bloki występują po tekście i przed odnośnikami.
        log_extra = data.get("log_extra") if isinstance(data, dict) else None  # Pola trafiają tylko do structured.jsonl.
        if isinstance(data, dict) and any(key in data for key in ("links", "content_blocks", "log_extra")):
            data = {key: value for key, value in data.items() if key not in ("links", "content_blocks", "log_extra")}
        failed = bool(self.is_error(data)) if self.is_error else False
        message: dict[str, Any] = {"content": [{"type": "text", "text": text}]}
        if isinstance(blocks, list) and not failed:
            message["content"].extend(blocks)
        if structured_output():
            message["structuredContent"] = data  # Schematy wyniku narzędzi tego rodzaju są stałe; oznaczenie niesie `_meta.danaco`.
        message["isError"] = failed
        append_result_links(message["content"], links if isinstance(links, list) else None, failed)
        logged = {**data, **log_extra} if isinstance(data, dict) and isinstance(log_extra, dict) else data
        activity.record_structured(session_id(), str(id_), name, logged, "error" if failed else "ok")
        self.respond(id_, message)

    def _context(self, spec: ToolSpec, arg: dict[str, Any], request_id: str) -> Context:
        area = self.area or "CORE"
        fields = None if "fields" in spec.properties else arg.get("fields")  # Pole własne narzędzia o tej nazwie nie wybiera pól wyniku rdzenia.
        if fields is not None and (not isinstance(fields, list) or not all(isinstance(f, str) and f for f in fields)):
            raise ArgumentError("Pole fields musi być listą niepustych nazw pól.")
        verbosity = choice_argument(arg, "verbosity", ("quiet", "normal", "verbose"), "")
        fmt = choice_argument(arg, spec.format_key(), ("text", "json", "markdown", "compact"), "")
        meta = choice_argument(arg, "meta", ("none", "min", "full"), "")
        budget = number_argument(arg, "budget_tokens", 0, 0, 10**7) if arg.get("budget_tokens") is not None else None
        self._check_text_arguments(arg)
        note = arg.get("note")
        if note is not None and (not isinstance(note, str) or len(note) > 160):
            raise ArgumentError("Pole note musi być napisem do 160 znaków.")
        return Context(self, spec, session_id(), request_id,
                       setting(area, "VERBOSITY", verbosity, "normal", choices=("quiet", "normal", "verbose")),
                       setting(area, "FORMAT", fmt, "text", choices=("text", "json", "markdown", "compact")),
                       setting(area, "META", meta, "min", choices=("none", "min", "full")), fields,
                       int(setting(area, "BUDGET_TOKENS", budget, 0, kind="int")), arg.get("unchanged_since") or "",
                       arg.get("cursor") or "", arg.get("save_to") or "", (note or "").strip())

    @staticmethod
    def _check_text_arguments(arg: dict[str, Any]) -> None:
        for key in ("unchanged_since", "cursor", "save_to"):
            if arg.get(key) is not None and not isinstance(arg[key], str):
                raise ArgumentError(f"Pole {key} musi być napisem.")

    @staticmethod
    def _check_arguments(spec: ToolSpec, arg: dict[str, Any]) -> None:
        """Argumenty muszą być obiektem z polami narzędzia dostępnymi na bieżącym poziomie schematu."""
        if not isinstance(arg, dict):
            raise ArgumentError("Argumenty narzędzia muszą być obiektem JSON.")
        unknown = sorted(set(arg) - set(spec.all_properties()))
        if unknown:
            raise ArgumentError(f"Pola {', '.join(unknown)} nie należą do narzędzia. Dozwolone pola: "
                                f"{', '.join(spec.input_schema()['properties']) or 'brak'}.")
        level = schema_level()
        beyond = [k for k in arg if spec.field_level(k) not in LEVEL_ORDER[level]]
        if beyond:
            needed = "full" if any(spec.field_level(k) == "F" for k in beyond) else "standard"
            raise ToolError("invalid_argument", f"Pole {', '.join(beyond)} jest dostępne na poziomie {needed} "
                                                "(DANACO_CODE_MCP_CORE_SCHEMA_LEVEL).", "Użyj pól widocznych w schemacie narzędzia.")

    def _check_enabled(self, spec: ToolSpec) -> None:
        """Obszar narzędzia i samo narzędzie muszą być dozwolone dla konta."""
        if self.area and not area_enabled(self.area):
            raise ToolError("disabled", f"Obszar {self.area.lower()} jest wyłączony (DANACO_CODE_MCP_{self.area}_ENABLED=0).")
        allowed = allowed_tools(self.area) if self.area else None
        if allowed is not None and spec.name not in allowed and spec.short not in allowed:
            raise ToolError("disabled", f"Narzędzie {spec.name} jest wyłączone dla konta "
                                        f"(DANACO_CODE_MCP_{self.area}_TOOLS_ALLOWED: {', '.join(allowed)}).", "Nie należy szukać obejścia.")

    def _start_timer(self, call: _Call) -> threading.Timer | None:
        """Zgłasza zdarzenie „w toku” dla długich operacji (exec, net) po `ACTIVITY_VIEW_START_AFTER_MS`."""
        delay = int(setting("CORE", "ACTIVITY_VIEW_START_AFTER_MS", default=2000, kind="int"))
        if call.spec.kind not in ("exec", "net") or not activity.view_enabled() or delay <= 0:
            return None
        timer = threading.Timer(delay / 1000, self._emit_start, args=(call.spec, call.arg, call.session, call.corr))
        timer.daemon = True
        timer.start()
        return timer

    def _call_spec(self, id_: Any, spec: ToolSpec, arg: dict[str, Any]) -> None:
        started = time.time()
        begin_links()
        call = _Call(spec, arg if isinstance(arg, dict) else {}, str(id_), session_id(), secrets.token_hex(4))  # Błąd argumentów zgłasza _check_arguments.
        timer: threading.Timer | None = None
        try:
            self._check_arguments(spec, arg)
            self._check_enabled(spec)
            call.ctx = self._context(spec, arg, call.request_id)
            timer = self._start_timer(call)
            call.result = _as_result(spec.handler(arg, call.ctx))
            if spec.mask_output and mask_results_enabled():
                _mask_result(spec.name, call.result)
        except ToolError as caught:
            call.error, call.status = {"code": caught.code, "message": caught.message, "hint": caught.hint}, "error"
        except ArgumentError as caught:
            call.error, call.status = {"code": "invalid_argument", "message": str(caught), "hint": ""}, "error"
        except Exception as caught:  # noqa: BLE001 — granica narzędzia: obsługa może zgłosić dowolny wyjątek, wynik niesie kod błędu
            call.error, call.status = _unexpected_error(caught), "error"
        finally:
            if timer is not None:
                timer.cancel()
        call.elapsed = int((time.time() - started) * 1000)
        self.respond(id_, self._build_response(call))

    def _emit_start(self, spec: ToolSpec, arg: dict[str, Any], session: str, corr: str) -> None:
        target = spec.target(arg) if spec.target else _default_target(arg)
        activity.record(activity.make_event(session, spec.name, spec.kind, "running", target, "Operacja w toku", phase="start", corr=corr))

    # Poniżej leżą metody budowy odpowiedzi narzędzia nowego typu.
    def _build_response(self, call: _Call) -> dict[str, Any]:
        strict = bool(setting("CORE", "CLEAN_STRICT", default=True, kind="bool"))
        self._fill_envelope(call, strict)
        self._settle_status(call)
        return self._compose(call, strict)

    def _fill_envelope(self, call: _Call, strict: bool) -> None:
        """Uzupełnia kopertę wyniku: `ok`, dane, `etag`, kursor, błąd, odpowiedź „bez zmian”, zapis `save_to` i wybór pól."""
        result = call.result
        call.env = {"ok": not call.failed}
        data = _envelope_data(call.spec, result, strict)
        call.etag = result.etag
        if call.error:
            call.env["error"] = {k: v for k, v in call.error.items() if v}
            if setting("CORE", "ERRORS", default="compact", choices=("compact", "verbose")) == "compact":
                call.env["error"].pop("detail", None)  # Nazwa klasy wyjątku pozostaje tylko w trybie verbose.
            return
        call.env.update(data)
        if call.etag:
            call.env["etag"] = call.etag
        if result.next_cursor:
            call.env["next_cursor"] = result.next_cursor
        self._apply_dedupe_and_save(call)
        ctx = call.ctx
        if call.env.get("ok") and ctx and ctx.fields and not call.env.get("unchanged") and not result.saved:
            self._select(call, ctx.fields)

    def _apply_dedupe_and_save(self, call: _Call) -> None:
        result, ctx = call.result, call.ctx
        dedupe = setting("CORE", "DEDUPE", default="explicit", choices=("off", "explicit", "auto"))
        claimed = ctx.unchanged_since if ctx else ""
        auto = self._auto_dedupe(call, dedupe, claimed)
        if call.etag and dedupe != "off" and not result.is_error and (auto or cache.is_unchanged(claimed, call.etag)):
            call.env = {"ok": True, "unchanged": True, "etag": call.etag}
            call.status = "unchanged"
            result.text = result.confirm = result.markdown = None
            result.control = []
        elif ctx and ctx.save_to and result.text is not None and result.allow_save:
            self._save_result(call, ctx)

    def _auto_dedupe(self, call: _Call, dedupe: str, claimed: str) -> bool:
        """Tryb `auto`: ten sam wynik wydany w oknie czasu dostaje odpowiedź „bez zmian”, o ile wywołujący nie podał etagu."""
        if not (call.etag and dedupe == "auto" and claimed != "none"):
            return False
        key = (call.spec.name, json.dumps(call.arg, sort_keys=True, default=str))
        window = int(setting("CORE", "DEDUPE_WINDOW_S", default=600, kind="int"))
        auto = self._remember_seen(key, call.etag, window) and not claimed
        if auto:
            call.result.hint = "Treść wydano wcześniej w tej sesji; unchanged_since=none wymusza ponowne podanie."
        return auto

    def _save_result(self, call: _Call, ctx: Context) -> None:
        try:
            call.result.saved = results_output.save_text(call.result.text or "", ctx.save_to, call.session, call.spec.name,
                                                         full_preview=ctx.verbosity == "verbose")
        except (results_output.SaveError, mcp_guard.PolicyDenied, OSError) as caught:
            code = getattr(caught, "code", "invalid_argument")
            call.error = {"code": code if code in ERROR_CODES else "invalid_argument", "message": str(caught), "hint": ""}
            call.env = {"ok": False, "error": call.error}
            call.status = "error"
            return
        call.env["saved_to"] = call.result.saved["saved_to"]
        for key in list(call.env):
            if key not in ("ok", "saved_to", "etag", "next_cursor"):
                call.env.pop(key)

    def _select(self, call: _Call, fields: list[str]) -> None:
        try:
            call.env = select_fields(call.env, fields, {**ENVELOPE_PROPERTIES, **call.spec.result_properties})
        except ToolError as caught:
            call.error = {"code": caught.code, "message": caught.message, "hint": caught.hint}
            call.env, call.status = {"ok": False, "error": call.error}, "error"

    @staticmethod
    def _settle_status(call: _Call) -> None:
        """Ustala status zdarzenia: błąd wyniku, odmowa, limit albo status wymuszony przez narzędzie."""
        result, error = call.result, call.error
        if call.status == "ok" and result.is_error:
            call.status = "error"
        if call.status == "error" and error:
            call.status = "denied" if error["code"] in DENIED_CODES else "limit" if error["code"] in LIMIT_CODES else "error"
        if result.status and not error:
            call.status = result.status

    def _compose(self, call: _Call, strict: bool) -> dict[str, Any]:
        """Buduje tekst, `meta`, zdarzenie dziennika i odpowiedź MCP na podstawie gotowej koperty."""
        result, ctx, env, error = call.result, call.ctx, call.env, call.error
        digest = result.digest or activity.digest_for(call.spec.name, {**(result.data or {}), **({"error": error} if error else {})},
                                                      call.status, ctx.note if ctx else "")
        if digest and not (ctx and ctx.fields) and not result.saved:
            env["digest"] = digest
        text, limits, truncated = self._final_text(call, strict)
        if (ctx.meta if ctx else "min") != "none":
            env["meta"] = self._meta(call, truncated, limits, text)
        event = self._log_event(call, digest, truncated)
        if activity.view_enabled():
            event = activity.record(event)
            env["activity"] = event
        return self._response(call, text, event)

    @staticmethod
    def _final_text(call: _Call, strict: bool) -> tuple[str, list[str], bool]:
        """Tekst odpowiedzi po renderze, lincie i ucięciu do limitu; zwraca (tekst, trafione limity, czy ucięto)."""
        result, ctx = call.result, call.ctx
        verbosity = ctx.verbosity if ctx else "normal"
        mode = ctx.fmt if ctx else "text"
        text_mode = setting("CORE", "TEXT_MODE", default="render", choices=("render", "summary"))
        header = _header_line(call, verbosity)
        if result.text is None and isinstance(result.verbatim, str) and result.verbatim:
            result.text = result.verbatim  # Sama treść dosłowna jest wynikiem.
        text = sanitize(render_text(result, call.env, mode, verbosity, text_mode, ctx.fields if ctx else None, header))
        problems = _frame_problems(text, mode, result.verbatim) if strict and mode != "json" else []
        text = stamp_text(text, verbosity)
        text, limits, cut = _fit_to_limit(text, ctx.budget_tokens if ctx else 0, result.limits_hit, call.spec.short)
        if problems:
            mcp_guard.audit({"event": "lint", "tool": call.spec.name, "violations": problems})
        return text, limits, cut or result.truncated

    @staticmethod
    def _log_event(call: _Call, digest: str, truncated: bool = False) -> dict[str, Any]:
        result, ctx, spec = call.result, call.ctx, call.spec
        target = result.target or (spec.target(call.arg) if spec.target else _default_target(call.arg))
        return activity.make_event(call.session, spec.name, spec.kind, call.status, target, digest, elapsed_ms=call.elapsed,
                                   ref=result.ref or call.env.get("saved_to", ""), corr=call.corr, note=ctx.note if ctx else "",
                                   detail=result.detail or ([call.error["message"]] if call.error else None),
                                   exit_code=(result.data or {}).get("exitCode") if call.status == "exited" else None,
                                   truncated=truncated)

    @staticmethod
    def _response(call: _Call, text: str, event: dict[str, Any]) -> dict[str, Any]:
        env, result = call.env, call.result
        content: list[dict[str, Any]] = [{"type": "text", "text": text}]
        if not call.failed and not env.get("unchanged") and not env.get("saved_to"):
            content.extend(result.blocks)  # Bloki (na przykład obraz) dochodzą tylko przy treści wydanej modelowi w tej odpowiedzi.
        if setting("CORE", "ACTIVITY_VIEW_BLOCK", default=False, kind="bool") and activity.view_enabled() and activity.block_wanted(event):
            content.append({"type": "text", "text": activity.format_row(event), "annotations": {"audience": ["user"]}})
        append_result_links(content, result.links, call.failed, bool(env.get("unchanged")))  # Odnośniki stoją po tekście i blokach obrazu, poza kopertą i dziennikiem.
        activity.record_structured(call.session, call.request_id, call.spec.name, {k: v for k, v in env.items() if k != "activity"},
                                   call.status, event.get("seq"))
        response: dict[str, Any] = {"content": content}
        if structured_output():
            response["structuredContent"] = {**env, "danaco": dict(DANACO_META)}
        response["isError"] = call.failed
        return response

    def _remember_seen(self, key: tuple[str, str], etag: str, window: int) -> bool:
        """Zapamiętuje wydany wynik (najwyżej SEEN_LIMIT wpisów, starsze niż okno usuwane); zwraca, czy ten sam wynik był w oknie."""
        now = time.time()
        with self._seen_lock:
            previous = self._seen.pop(key, None)
            for old in [k for k, v in self._seen.items() if now - v[1] > window]:
                del self._seen[old]
            self._seen[key] = (etag, now)
            while len(self._seen) > SEEN_LIMIT:
                self._seen.popitem(last=False)
        return bool(previous and previous[0] == etag and now - previous[1] <= window)

    def _meta(self, call: _Call, truncated: bool, limits: list[str], text: str) -> dict[str, Any]:
        result, ctx = call.result, call.ctx
        meta: dict[str, Any] = {"tool": call.spec.name, "elapsed_ms": call.elapsed, "cached": result.cached, "truncated": truncated}
        if call.etag:
            meta["etag"] = call.etag
        if ctx and ctx.meta == "full":
            meta.update({"version": self.version, "request_id": call.request_id, "session": call.session,
                         "bytes_out": len(text.encode("utf-8")), "est_tokens": len(text) // 4, "limits_hit": limits,
                         "hidden_by_policy": result.hidden_by_policy})
            if setting("CORE", "SAVINGS_STATS", default=True, kind="bool"):
                meta["saved_tokens_est"] = result.saved_tokens_est
        return meta

    # Poniżej leżą metody protokołu.
    def handle(self, message: dict[str, Any], sync: bool = False) -> None:
        method, id_ = message.get("method"), message.get("id")
        if id_ is None:
            if method == "notifications/cancelled" and isinstance(message.get("params"), dict):
                mcp_notify.cancel(message["params"].get("requestId"))
            return  # Powiadomienia (notifications/initialized, cancelled) nie mają odpowiedzi.
        params = message.get("params") or {}
        if not isinstance(params, dict):
            self.respond(id_, error={"code": -32602, "message": "Pole params musi być obiektem."})
        elif method == "initialize":
            self._initialize(id_, params)
        elif method == "ping":
            self.respond(id_, {})
        elif method == "logging/setLevel":
            self._set_level(id_, params)
        elif method == "tools/list":
            self.respond(id_, {"tools": self.tools_list()})
        elif method == "tools/call":
            self._tools_call(id_, params, sync)
        elif method in RESOURCE_METHODS and resources_enabled():
            self._resources_call(id_, str(method), params, sync)
        else:
            self.respond(id_, error={"code": -32601, "message": f"Nieobsługiwana metoda: {method}"})

    def _initialize(self, id_: Any, params: dict[str, Any]) -> None:
        version = params.get("protocolVersion") or "2025-06-18"
        instructions = self._instructions() if callable(self._instructions) else self._instructions
        capabilities: dict[str, Any] = {"tools": {"listChanged": False}}
        if mcp_notify.channel_enabled():
            capabilities["logging"] = {}
        mcp_notify.attach(self._send, mcp_guard.mask)
        if resources_enabled():
            capabilities["resources"] = {"subscribe": True, "listChanged": True}
        self.respond(id_, {"protocolVersion": version, "capabilities": capabilities,
                           "serverInfo": {"name": self.name, "version": self.version}, "instructions": instructions})

    # Poniżej leżą metody zasobów MCP (moduł mcp_resources ładuje się dopiero przy użyciu).
    def _attach_resources(self) -> Any:
        """Zwraca moduł `mcp_resources` związany z wysyłką tego serwera, z zarejestrowanymi zasobami rdzenia; operacja jest idempotentna."""
        module = importlib.import_module("danaco_core.mcp_resources")
        module.bind(self._send)
        module.register_core()
        return module

    def _resources_call(self, id_: Any, method: str, params: dict[str, Any], sync: bool) -> None:
        """Metody wykazów i subskrypcji (krótkie) działają w wątku głównym; odczyt zasobu działa w wątku na żądanie jak `tools/call`
        (odczyt pliku do 1 MiB, zapis zdarzenia aktywności i odświeżenie pulpitu mogą trwać)."""
        try:
            module = self._attach_resources()
        except Exception as error:  # noqa: BLE001 — granica metody: błąd ładowania modułu wraca jako błąd JSON-RPC
            self.respond(id_, error={"code": -32603, "message": f"ERR internal: {error.__class__.__name__}"})
            return
        if method != "resources/read" or sync:
            self._resources_dispatch(module, id_, method, params)
            return
        thread = threading.Thread(target=self._resources_dispatch, args=(module, id_, method, params), daemon=True)
        TOOL_THREADS[:] = [t for t in TOOL_THREADS if t.is_alive()]
        if len(TOOL_THREADS) >= MAX_PARALLEL_CALLS:
            self.respond(id_, error={"code": -32603, "message": f"ERR limit: Zbyt wiele równoległych wywołań ({MAX_PARALLEL_CALLS})."})
            return
        TOOL_THREADS.append(thread)
        thread.start()

    def _resources_dispatch(self, module: Any, id_: Any, method: str, params: dict[str, Any]) -> None:
        try:
            if method == "resources/list":
                result: dict[str, Any] = {"resources": module.list_resources()}
            elif method == "resources/templates/list":
                result = {"resourceTemplates": module.list_templates()}
            elif method == "resources/read":
                result = module.read(params.get("uri"))
            else:
                (module.subscribe if method == "resources/subscribe" else module.unsubscribe)(params.get("uri"))
                result = {}
        except module.ResourceError as error:
            self.respond(id_, error={"code": error.code, "message": error.message})
            return
        except Exception as error:  # noqa: BLE001 — granica metody: dowolny błąd dostawcy wraca jako błąd wewnętrzny, serwer działa dalej
            self.respond(id_, error={"code": -32603, "message": f"ERR internal: {error.__class__.__name__}"})
            return
        self.respond(id_, result)

    def _set_level(self, id_: Any, params: dict[str, Any]) -> None:
        """`logging/setLevel`: poziom trafia do `Server.log_level` i `mcp_notify`; nieznany poziom to błąd -32602."""
        level = params.get("level")
        if level not in mcp_notify.LEVELS:
            self.respond(id_, error={"code": -32602, "message": f"Nieznany poziom: {level}. Poziomy: {', '.join(mcp_notify.LEVELS)}."})
            return
        if mcp_notify.channel_enabled():
            self.log_level = level
            mcp_notify.set_level(level)
        self.respond(id_, {})

    def _tools_call(self, id_: Any, params: dict[str, Any], sync: bool) -> None:
        name = params.get("name")
        names = self.tool_names()
        if name not in names:
            self.respond(id_, error={"code": -32602, "message": f"Nieznane narzędzie: {name}. Narzędzia serwera: "
                                                               f"{', '.join(names)}."})
            return
        arguments = params.get("arguments") or {}
        meta = params.get("_meta")
        token = meta.get("progressToken") if isinstance(meta, dict) else None
        mcp_notify.register_call(id_)
        if sync:
            self._run_call(id_, name, arguments, token)
            return
        # Osobny wątek: jedna sesja z kilkoma agentami nie czeka na cudzy długi czas wywołania.
        thread = threading.Thread(target=self._run_call, args=(id_, name, arguments, token), daemon=True)
        TOOL_THREADS[:] = [t for t in TOOL_THREADS if t.is_alive()]
        if len(TOOL_THREADS) >= MAX_PARALLEL_CALLS:
            self.error_result(id_, f"ERR limit: Zbyt wiele równoległych wywołań ({MAX_PARALLEL_CALLS}).\nhint: Należy poczekać na zakończenie poprzednich.")
            return
        TOOL_THREADS.append(thread)
        thread.start()

    def _run_call(self, id_: Any, name: str, arguments: dict[str, Any], token: Any) -> None:
        """Obsługuje `tools/call` z kontekstem powiadomień postępu (`mcp_notify`); kontekst jest zamykany także po wyjątku."""
        mcp_notify.open_call(token, self._send, id_, self.area or "CORE")
        try:
            self.call_tool(id_, name, arguments)
        finally:
            mcp_notify.close_call()

    def serve(self) -> None:
        mcp_environment.restart_with_allowed_environment()
        mcp_environment.ensure_session_directory()  # DANACO_SESSION odtworzona z identyfikatora sesji, gdy launcher jej nie przekazał.
        if resources_enabled():
            self._attach_resources()  # Zasoby rdzenia rejestrowane przed `initialize`; odnośniki `danaco://` są emitowane tylko do nich.
        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            try:
                message = json.loads(line)
            except ValueError:
                self.respond(None, error={"code": -32700, "message": "Niepoprawny JSON"})
                continue
            for item in (message if isinstance(message, list) else [message]):
                if isinstance(item, dict):
                    self.handle(item)
                else:
                    self.respond(None, error={"code": -32600, "message": "Komunikat JSON-RPC musi być obiektem."})
        mcp_notify.detach()
        self._finish_calls()

    @staticmethod
    def _finish_calls() -> None:
        """Po końcu wejścia czeka na trwające wywołania nie dłużej niż `SHUTDOWN_GRACE_S`; zawieszone kończy razem z procesem.

        Wątki demoniczne giną z procesem, więc odpowiedzi trwających wywołań nie są gubione, o ile mieszczą się w czasie."""
        registry = sys.modules.get("mcp_resources") or sys.modules.get("danaco_core.mcp_resources")
        if registry is not None:
            registry.close()  # Po zamknięciu wejścia nie wychodzą już powiadomienia o zasobach.
        deadline = time.monotonic() + SHUTDOWN_GRACE_S
        for thread in tuple(TOOL_THREADS):
            thread.join(max(0.0, deadline - time.monotonic()))
        session_summary.flush()  # Zapis końcowy pulpitu sesji przed wyjściem (krótki, mieści się w SHUTDOWN_GRACE_S).
        if any(thread.is_alive() for thread in TOOL_THREADS):
            sys.stdout.flush()
            sys.stderr.flush()
            os._exit(0)


def _echo_allowed() -> bool:
    return setting("CORE", "ECHO_INPUT", default=False, kind="bool") is True


def _default_target(arg: dict[str, Any]) -> str:
    for key in ("file_path", "path", "command", "url", "pattern", "query", "job_id", "task_id", "subject"):
        value = arg.get(key)
        if isinstance(value, str) and value:
            return value
    return "-"

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
