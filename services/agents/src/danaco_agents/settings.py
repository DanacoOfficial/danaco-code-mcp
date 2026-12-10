# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/agents/src/danaco_agents/settings.py
# Responsibility:   Reads the account settings of background agents (DANACO_CODE_MCP_AGENTS_* variables) with group heads and lenient values, and builds the variables handed to agent processes.
# Dependencies:     packages/core/src/danaco_core/config.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Ustawienia konta agentów w tle: zmienne `DANACO_CODE_MCP_AGENTS_*` z pliku konta sesji (środowisko sesji dziedziczone przez serwer MCP).

Każdy plik konta jest samodzielny: zmienna, której w nim nie ma, albo wartość spoza przyjmowanych ma wartość bezpieczną (agenci i orkiestracja
wyłączeni, limity i modele z `agents.json`). Przełącznik grupy (`…_ENABLED`) równy `1` włącza grupę; zmienne grupy działają tylko przy włączonym
przełączniku. Funkcje odczytu nie zgłaszają wyjątków: zła wartość oznacza wartość domyślną.

Zasady wykonywane przez hooki w procesie agenta w tle (zakazy narzędzi, serwerów MCP, programów powłoki, blokady, typy plików, prośby do agenta
głównego) i w procesie orkiestratora (zakazy dla jego podagentów, wiadomości, narzędzia) serwer tylko przekazuje: `background_snapshot`
i `orchestrator_snapshot` zwracają je pod nazwami, które czytają hooki (HOOK_NAMES)."""
from __future__ import annotations

from collections.abc import Iterable

from danaco_core import config

PREFIX = config.PREFIX + "AGENTS_"
#: Krotka wymienia rodzaje agentów w tle (klucz `miejsca` pliku `agents.json`).
AGENT_TYPES = ("ogolny", "rozpoznanie", "wykonawca", "planowanie", "weryfikator", "orkiestrator")
#: Krotka wymienia role zespołu z rodzajem agenta w tle (plik `roles.json`); koordynatorem jest sesja główna.
AGENT_ROLES = ("researcher", "executor", "controller", "debugger")
#: Krotka wymienia poziomy wysiłku modelu Danaco Code CLI od najniższego.
EFFORT_LEVELS = ("low", "medium", "high", "xhigh", "max")
#: Krotka wymienia modele agentów w tle (klucz `modele` pliku `agents.json`).
MODELS = ("claude-opus-5-5", "claude-fable-5-1", "claude-sonnet-5-5", "claude-haiku-5-5", "claude-haiku-4-5", "claude-sonnet-5", "claude-opus-5",
          "claude-fable-5", "claude-opus-4-8", "claude-opus-4-7", "claude-opus-4-6", "claude-sonnet-4-6")
#: Krotka wymienia konta modelu w magazynie bramy API.
MODEL_ACCOUNTS = ("account-1", "account-2", "account-3", "account-4", "account-5")
#: Słownik przypisuje rodzajowi agenta przyrostek zmiennej jego limitu pracujących agentów.
TYPE_LIMIT_SUFFIXES = {"ogolny": "GENERAL_RUNNING_MAX", "rozpoznanie": "RESEARCH_RUNNING_MAX", "wykonawca": "EXECUTOR_RUNNING_MAX",
                       "planowanie": "PLANNING_RUNNING_MAX", "weryfikator": "VERIFIER_RUNNING_MAX", "orkiestrator": "ORCHESTRATOR_RUNNING_MAX"}

#: Słownik przypisuje przyrostkowi zmiennej serwera nazwę, pod którą hook trybów pracy czyta zasadę w procesie agenta w tle.
BACKGROUND_HOOK_NAMES = {
    "BACKGROUND_TOOLS_DENY_ENABLED": "DANACO_CODE_CLI_BACKGROUND_AGENT_TOOLS_DENY_ENABLED",
    "BACKGROUND_TOOLS_DENIED": "DANACO_BACKGROUND_AGENT_TOOLS_DENIED",
    "BACKGROUND_MCP_SERVERS_DENY_ENABLED": "DANACO_CODE_CLI_BACKGROUND_AGENT_MCP_SERVERS_DENY_ENABLED",
    "BACKGROUND_MCP_SERVERS_DENIED": "DANACO_BACKGROUND_AGENT_MCP_SERVERS_DENIED",
    "BACKGROUND_SHELL_PROGRAMS_DENY_ENABLED": "DANACO_CODE_CLI_BACKGROUND_AGENT_SHELL_PROGRAMS_DENY_ENABLED",
    "BACKGROUND_SHELL_PROGRAMS_DENIED": "DANACO_BACKGROUND_AGENT_SHELL_PROGRAMS_DENIED",
    "BACKGROUND_LOCKS_FORCE_ENABLED": "DANACO_CODE_CLI_BACKGROUND_AGENT_LOCKS_FORCE_ENABLED",
    "BACKGROUND_LOCKS_FORCED": "DANACO_BACKGROUND_AGENT_LOCKS_FORCED",
    "BACKGROUND_FILE_TYPES_PROTECT_ENABLED": "DANACO_CODE_CLI_BACKGROUND_AGENT_FILE_TYPES_PROTECT_ENABLED",
    "BACKGROUND_FILE_TYPES_PROTECTED": "DANACO_BACKGROUND_AGENT_FILE_TYPES_PROTECTED",
    "BACKGROUND_REQUESTS_ENABLED": "DANACO_CODE_CLI_BACKGROUND_AGENT_REQUESTS_ENABLED",
    "BACKGROUND_REQUESTS_MAX": "DANACO_BACKGROUND_AGENT_REQUESTS_MAX",
}
#: Słownik przypisuje przyrostkowi zmiennej serwera nazwę, pod którą hook czyta zasadę w procesie orkiestratora.
ORCHESTRATOR_HOOK_NAMES = {
    "ORCHESTRATOR_HELPERS_TOOLS_DENY_ENABLED": "DANACO_CODE_CLI_WORKFLOW_HELPERS_TOOLS_DENY_ENABLED",
    "ORCHESTRATOR_HELPERS_TOOLS_DENIED": "DANACO_WORKFLOW_HELPERS_TOOLS_DENIED",
    "ORCHESTRATOR_HELPERS_SHELL_PROGRAMS_DENIED": "DANACO_WORKFLOW_HELPERS_SHELL_PROGRAMS_DENIED",
    "ORCHESTRATOR_MESSAGES_ENABLED": "DANACO_CODE_CLI_WORKFLOW_ORCHESTRATOR_MESSAGES_ENABLED",
    "ORCHESTRATOR_TOOLS": "DANACO_CODE_CLI_WORKFLOW_ORCHESTRATOR_TOOLS",
}
#: Krotka wymienia zmienne Danaco Code CLI, którymi orkiestrator ogranicza liczbę podagentów i agentów przepływu pracy.
HELPERS_LIMIT_VARIABLES = ("CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS", "CLAUDE_CODE_WORKFLOW_MAX_CONCURRENT_AGENTS")
DEFAULT_HELPERS_LIMIT = 20


def name(suffix: str) -> str:
    """Zwraca pełną nazwę zmiennej `DANACO_CODE_MCP_AGENTS_<suffix>`."""
    return PREFIX + suffix


def raw(suffix: str) -> str | None:
    """Zwraca tekst zmiennej bez białych znaków na końcach albo None, gdy zmienna nie jest ustawiona."""
    value = config.raw(name(suffix))
    return None if value is None else value.strip()


def switch(suffix: str, default: bool = False) -> bool:
    """Zwraca przełącznik: `1` oznacza prawdę, `0` fałsz, a brak albo inna wartość wartość `default`."""
    return {"1": True, "0": False}.get(raw(suffix) or "", default)


def integer(suffix: str, default: int | None, low: int, high: int) -> int | None:
    """Zwraca liczbę całkowitą z przedziału `low`–`high`; brak albo wartość spoza przedziału daje `default`."""
    text = raw(suffix) or ""
    return int(text) if text.isdigit() and low <= int(text) <= high else default


def values(suffix: str, allowed: Iterable[str], default: tuple[str, ...] = ()) -> tuple[str, ...]:
    """Zwraca listę po przecinkach z wartości `allowed` bez powtórzeń; lista pusta albo z wartością spoza `allowed` daje `default`."""
    text = raw(suffix)
    if not text:
        return tuple(default)
    items = [item.strip() for item in text.split(",")]
    permitted = set(allowed)
    if any(item not in permitted for item in items) or len(set(items)) != len(items):
        return tuple(default)
    return tuple(items)


def choice(suffix: str, allowed: Iterable[str], default: str = "") -> str:
    """Zwraca jedną z wartości `allowed`; brak albo inna wartość daje `default`."""
    value = raw(suffix)
    return value if value is not None and value in set(allowed) else default


def text_list(suffix: str, default: list[str]) -> list[str]:
    """Zwraca listę po przecinkach bez pustych pozycji; brak zmiennej albo lista pusta daje `default`."""
    items = [item.strip() for item in (raw(suffix) or "").split(",") if item.strip()]
    return items or list(default)


def positive(suffix: str, default: int) -> int:
    """Zwraca dodatnią liczbę całkowitą zmiennej albo `default`."""
    text = raw(suffix) or ""
    return int(text) if text.isdigit() and int(text) > 0 else default


def group_enabled(head: str, default: bool = False) -> bool:
    """Zwraca, czy grupa działa: przełącznik grupy równy `1`; `default` dotyczy przełącznika, którego wartość domyślna to `1`."""
    return switch(head, default)


def group_members(head: str, member: str, allowed: Iterable[str]) -> tuple[str, ...]:
    """Zwraca listę zmiennej grupy, gdy przełącznik grupy jest równy `1`, inaczej pustą listę."""
    return values(member, allowed) if group_enabled(head) else ()


def background_snapshot() -> dict[str, str]:
    """Zwraca zasady konta dla procesu agenta w tle pod nazwami czytanymi przez hook w procesie agenta (tylko zmienne ustawione w sesji)."""
    return {hook: value for suffix, hook in BACKGROUND_HOOK_NAMES.items() if (value := raw(suffix)) is not None}


def orchestrator_snapshot() -> dict[str, str]:
    """Zwraca zasady konta dla procesu orkiestratora pod nazwami czytanymi przez hook w procesie orkiestratora (tylko zmienne ustawione w sesji)."""
    return {hook: value for suffix, hook in ORCHESTRATOR_HOOK_NAMES.items() if (value := raw(suffix)) is not None}


def orchestrator_environment() -> dict[str, str]:
    """Zwraca zmienne procesu orkiestratora: limit podagentów, model podagentów, przepływy pracy i przekazywane zasady konta."""
    limit = str(positive("ORCHESTRATOR_HELPERS_LIMIT", DEFAULT_HELPERS_LIMIT))
    result = {variable: limit for variable in HELPERS_LIMIT_VARIABLES}
    if group_enabled("ORCHESTRATOR_HELPERS_MODEL_FORCE_ENABLED"):
        result.update(CLAUDE_CODE_SUBAGENT_MODEL=choice("ORCHESTRATOR_HELPERS_MODEL", MODELS, MODELS[0]), CLAUDE_CODE_SUBAGENT_MODEL_FORCE="1")
    workflows = choice("ORCHESTRATOR_WORKFLOWS_ENABLED", ("1", "0"))
    if workflows:
        result["CLAUDE_CODE_DISABLE_WORKFLOWS"] = "0" if workflows == "1" else "1"
    result.update(orchestrator_snapshot())
    return result

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
