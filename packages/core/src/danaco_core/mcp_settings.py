# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           packages/core/src/danaco_core/mcp_settings.py
# Responsibility:   Stałe rdzenia MCP, oznaczenia modelu, błędy narzędzi i hierarchia ustawień.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Stałe rdzenia MCP, oznaczenia modelu, błędy narzędzi i hierarchia ustawień.

Hierarchia ustawień (`setting`): pole wywołania > `DANACO_CODE_MCP_<OBSZAR>_<PARAMETR>` > `DANACO_CODE_MCP_CORE_<PARAMETR>` > domyślna.
Moduł sprawdza też opisy narzędzi (`description_problems`) i dokleja oznaczenie modelu do tekstu wyniku (`stamp_text`).
"""
from __future__ import annotations


import re
import threading
from collections.abc import Callable, Collection
from typing import Any

from danaco_core import mcp_environment
from danaco_core import mcp_guard


RESULT_LIMIT = 10000  # Stała określa domyślny sufit znaków wyniku (DANACO_CODE_MCP_CORE_RESULT_MAX_CHARS); reszta trafia do pliku.
OVERFLOW_KEEP_S = 2 * 86400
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
        """Metoda zapisuje kod, komunikat i podpowiedź; kod spoza ERROR_CODES zamienia na `internal`."""
        super().__init__(message)
        self.code, self.message, self.hint = code if code in ERROR_CODES else "internal", message, hint


_TRUE_WORDS = ("1", "true", "yes", "tak", "on")
_FALSE_WORDS = ("0", "false", "no", "nie", "off")


def _parse_bool(raw: str) -> bool:
    """Funkcja zamienia tekst ustawienia na wartość logiczną; nieznane słowo daje ValueError."""
    if raw.lower() in _TRUE_WORDS:
        return True
    if raw.lower() in _FALSE_WORDS:
        return False
    raise ValueError(raw)


def _parse_list(raw: str) -> list[str]:
    return [item.strip() for item in re.split(r"[,:\s]+", raw) if item.strip()]


_PARSERS: dict[str, Callable[[str], Any]] = {"int": int, "float": float, "bool": _parse_bool, "list": _parse_list}


def _parse(raw: str, kind: str, choices: Collection[str] | None = None) -> Any:
    """Funkcja zamienia tekst ustawienia na wartość rodzaju `kind`; wartość spoza `choices` daje ValueError."""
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
    """Zwraca stan przełącznika grupy `DANACO_CODE_MCP_<OBSZAR>_ENABLED`; brak wpisu oznacza grupę włączoną."""
    return str(mcp_environment.env_get(f"DANACO_CODE_MCP_{area.upper()}_ENABLED", "1")).strip() != "0"


def mask_results_enabled() -> bool:
    """Czy treść wyniku przechodzi maskowanie poświadczeń: wyłącza je wyłącznie `DANACO_CODE_MCP_CORE_MASK_RESULTS=0`.

    Przełącznik obszaru `DANACO_CODE_MCP_CORE_ENABLED` nie ma wpływu; nieczytelna wartość zmiennej zostawia maskowanie włączone."""
    return setting("CORE", "MASK_RESULTS", default=True, kind="bool") is not False


def allowed_tools(area: str) -> tuple[str, ...] | None:
    """Funkcja zwraca narzędzia obszaru dozwolone dla konta, a wartość None oznacza wszystkie narzędzia.

    Lista `DANACO_CODE_MCP_<OBSZAR>_TOOLS_ALLOWED` obowiązuje tylko przy włączonym przełączniku
    `DANACO_CODE_MCP_<OBSZAR>_TOOLS_FILTER_ENABLED=1`."""
    if str(mcp_environment.env_get(f"DANACO_CODE_MCP_{area.upper()}_TOOLS_FILTER_ENABLED", "0")).strip() != "1":
        return None
    allowed = mcp_environment.env_get(f"DANACO_CODE_MCP_{area.upper()}_TOOLS_ALLOWED", "")
    names = [item for item in re.split(r"[,\s]+", str(allowed)) if item]
    return tuple(names) or None


session_id = mcp_environment.session_id


def host_background_s() -> float:
    """Funkcja zwraca liczbę sekund, po której klient Code CLI sam przenosi wywołanie narzędzia MCP w tło; 0 oznacza klienta bez tej funkcji.

    Code CLI ze zmienną CLAUDE_CODE_MCP_AUTO_BACKGROUND_MS większą od zera czeka na odpowiedź serwera w tle i po jej nadejściu
    dostarcza modelowi pełny wynik powiadomieniem, które budzi agenta. Zmienna CLAUDE_CODE_DISABLE_BACKGROUND_TASKS wyłącza tę funkcję.
    """
    if (mcp_environment.env_get("CLAUDE_CODE_DISABLE_BACKGROUND_TASKS") or "").strip() not in ("", "0", "false"):
        return 0.0
    return max(0, mcp_environment.env_int("CLAUDE_CODE_MCP_AUTO_BACKGROUND_MS", 0)) / 1000.0


def detach_after_s() -> float:
    """Funkcja zwraca liczbę sekund, po której wywołanie narzędzia przechodzi w tło jako zadanie job-N; 0 wyłącza przenoszenie.

    Wartość ustawia DANACO_CODE_MCP_CORE_DETACH_AFTER_S. Bez niej serwer nie przenosi wywołań klienta, który przenosi je sam
    (`host_background_s`), bo odpowiedź „BG job-N” zastąpiłaby wtedy wynik w powiadomieniu klienta; dla innych klientów wartość
    domyślna wynosi 3. Bash, PowerShell, Jobs i Monitor oddają wynik po 3 s same i są z tego wyłączone.
    """
    if not (mcp_environment.env_get("DANACO_CODE_MCP_CORE_DETACH_AFTER_S") or "").strip() and host_background_s() > 0:
        return 0.0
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
    """Funkcja zwraca najwyższą liczbę znaków wyniku, którą Code CLI przyjmie.

    Limit to MAX_MCP_OUTPUT_TOKENS (bez zmiennej 25000) razy DANACO_CODE_MCP_CORE_CHARS_PER_TOKEN (2,0) pomniejszone
    o DANACO_CODE_MCP_CORE_RESULT_MARGIN_PCT (20 %), ale nie więcej niż DANACO_CODE_MCP_CORE_RESULT_MAX_CHARS (10000). Dłuższy wynik
    Code CLI odrzuca, więc rdzeń sam przelewa nadwyżkę do pliku.
    """
    tokens = mcp_environment.env_int("MAX_MCP_OUTPUT_TOKENS", 25000)
    per_token = float(setting("CORE", "CHARS_PER_TOKEN", default=2.0, kind="float"))
    margin = int(setting("CORE", "RESULT_MARGIN_PCT", default=20, kind="int"))
    ceiling = int(setting("CORE", "RESULT_MAX_CHARS", default=RESULT_LIMIT, kind="int"))
    computed = int(max(tokens, 1) * max(per_token, 0.1) * (100 - min(max(margin, 0), 90)) / 100)
    return max(500, min(computed, ceiling))


def read_tool_hint() -> str:
    """Zwraca nazwę narzędzia odczytu podawaną w komunikatach o przelewie wyniku (DANACO_CODE_MCP_CORE_READ_TOOL; domyślnie `READ_TOOL`)."""
    return str(mcp_environment.env_get("DANACO_CODE_MCP_CORE_READ_TOOL", "")).strip() or READ_TOOL

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
