# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/agents/src/danaco_agents/policy.py
# Responsibility:   Applies the account rules of background agents: configuration from agents.json with account overrides, refusals for types, roles, effort, turns, budget, task, scope, worktree, session limits, depth and start bursts.
# Dependencies:     services/agents/src/danaco_agents/settings.py, services/agents/src/danaco_agents/storage.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Zasady konta dla agentów w tle: konfiguracja `agents.json` z nadpisaniami z pliku konta oraz odmowy zleceń niezgodnych z plikiem konta.

Każda odmowa jest wyjątkiem `AgentError` z nazwą zmiennej konta, która ją spowodowała; model nie ponawia zlecenia i nie szuka obejścia."""
from __future__ import annotations

import json
import os
import time

from danaco_agents import registry, settings, storage
from danaco_core import config

MAX_TURNS = 1000
MAX_BUDGET_USD = 1000.0
MAX_SCOPE_DIRS = 10
NOTIFICATION_MAX = 160
RESULT_MAX_LINES = 40
RESULT_MAX_CHARS = 4000
WAKEUP_INTERVAL_S = 5.0
DEFAULT_MAX_DEPTH = 2
DEFAULT_MAIN_RUNNING_LIMIT = 100
DEFAULT_SUBAGENT_RUNNING_LIMIT = 10
#: Stała nazywa zmienną głębokości sesji wywołującej: 0 to agent główny, 1 jego agent w tle, 2 agent w tle agenta w tle.
DEPTH_VARIABLE = "DANACO_SUBAGENT_DEPTH"
#: Stała nazywa zmienną procesu agenta, która ma wartość `1`, gdy agent może uruchamiać własnych agentów (czyta ją hook trybów pracy).
AGENTS_ALLOWED_VARIABLE = "DANACO_SUBAGENT_AGENTS_ALLOWED"


def load_config() -> dict:
    """Zwraca konfigurację `agents.json` z wartościami pliku konta: limity, okno startów, uruchamianie, orkiestracja i modele."""
    with open(storage.CONFIG_FILE, encoding="utf-8") as stream:
        data = json.load(stream)
    data["limit_jednoczesnych"] = settings.positive("RUNNING_LIMIT", int(data.get("limit_jednoczesnych", 0) or 0))
    data["limit_naraz"] = settings.positive("START_BURST_LIMIT", int(data.get("limit_naraz", 0) or 0))
    data["okno_naraz_s"] = settings.integer("START_BURST_WINDOW_SECONDS", int(data.get("okno_naraz_s", 60) or 60), 1, 3600)
    data["uruchamianie_wlaczone"] = settings.switch("LAUNCH_ENABLED")
    data["orkiestracja_wlaczona"] = settings.switch("ORCHESTRATION_ENABLED")
    data["modele"] = settings.text_list("ALLOWED_MODELS", list(data.get("modele") or []))
    data["model_domyslny_konta"] = settings.raw("DEFAULT_MODEL") or ""
    return data


def refusal(reason: str, suffix: str) -> storage.AgentError:
    """Zwraca odmowę z przyczyną i nazwą zmiennej pliku konta, która ją spowodowała."""
    return storage.AgentError(f"Odmowa: {reason} (plik konta Danaco Official, {settings.name(suffix)}). Nie ponawiaj i nie szukaj obejścia; "
                              "zmianę zasad zleca wyłącznie Danaco Official.")


def default_type() -> str:
    """Zwraca rodzaj agenta dla zlecenia bez typu i bez roli (bez zasady konta `ogolny`)."""
    if not settings.group_enabled("TYPES_FILTER_ENABLED"):
        return "ogolny"
    return settings.choice("DEFAULT_TYPE", settings.AGENT_TYPES, "ogolny")


def check_type_and_role(kind: str, role: str) -> None:
    """Odmawia rodzaju agenta albo roli spoza list dozwolonych oraz zlecenia bez roli, gdy konto wymaga roli."""
    allowed = settings.group_members("TYPES_FILTER_ENABLED", "TYPES_ALLOWED", settings.AGENT_TYPES)
    if allowed and kind not in allowed:
        raise refusal(f"rodzaj agenta {kind!r} niedozwolony; dozwolone: {', '.join(allowed)}", "TYPES_ALLOWED")
    if not settings.group_enabled("ROLES_FILTER_ENABLED"):
        return
    if not role and settings.switch("ROLE_REQUIRED"):
        raise refusal("agent w tle wymaga roli zespołu (parametr role)", "ROLE_REQUIRED")
    roles = settings.values("ROLES_ALLOWED", settings.AGENT_ROLES)
    if role and roles and role not in roles:
        raise refusal(f"rola {role!r} niedozwolona; dozwolone: {', '.join(roles)}", "ROLES_ALLOWED")


def effort(value: str) -> str:
    """Zwraca wysiłek modelu po zasadach konta: domyślny dla zlecenia bez wartości, odmowa powyżej najwyższego dozwolonego."""
    if not settings.group_enabled("EFFORT_LIMIT_ENABLED"):
        return value
    levels = settings.EFFORT_LEVELS
    value = value or settings.choice("EFFORT_DEFAULT", levels, "")
    highest = settings.choice("EFFORT_MAX", levels, "")
    if value and highest and value in levels and levels.index(value) > levels.index(highest):
        raise refusal(f"effort {value!r} powyżej najwyższego dozwolonego {highest!r}", "EFFORT_MAX")
    return value


def turns(max_turns: int) -> int:
    """Zwraca limit tur po zasadach konta: wartość domyślna, a bez niej najwyższa; powyżej najwyższej odmowa."""
    if not settings.group_enabled("TURNS_LIMIT_ENABLED"):
        return max_turns
    highest = settings.integer("TURNS_MAX", 0, 1, MAX_TURNS) or 0
    max_turns = max_turns or settings.integer("TURNS_DEFAULT", 0, 1, MAX_TURNS) or highest
    if highest and max_turns > highest:
        raise refusal(f"max_turns {max_turns} powyżej limitu {highest}", "TURNS_MAX")
    return max_turns


def budget(budget_usd: float) -> float:
    """Zwraca budżet po zasadach konta: wartość domyślna, a bez niej najwyższa; powyżej najwyższej i brak obowiązkowego budżetu to odmowa."""
    if not settings.group_enabled("BUDGET_LIMIT_ENABLED"):
        return budget_usd
    highest = settings.integer("BUDGET_MAX_USD", 0, 1, int(MAX_BUDGET_USD)) or 0
    budget_usd = budget_usd or float(settings.integer("BUDGET_DEFAULT_USD", 0, 1, int(MAX_BUDGET_USD)) or 0) or float(highest)
    if highest and budget_usd > highest:
        raise refusal(f"budget_usd {budget_usd:g} USD powyżej limitu {highest} USD", "BUDGET_MAX_USD")
    if not budget_usd and settings.switch("BUDGET_REQUIRED"):
        raise refusal("agent w tle wymaga budżetu (parametr budget_usd)", "BUDGET_REQUIRED")
    return budget_usd


def check_task(task: str, description: str) -> None:
    """Odmawia zadania krótszego albo dłuższego niż limity konta oraz zlecenia bez opisu celu, gdy konto go wymaga."""
    if not settings.group_enabled("TASK_SIZE_LIMIT_ENABLED"):
        return
    lowest, highest = settings.integer("TASK_MIN_CHARS", 0, 1, 100000), settings.integer("TASK_MAX_CHARS", 0, 1, 1000000)
    if lowest and len(task) < lowest:
        raise refusal(f"zadanie ma {len(task)} znaków, najmniej {lowest} (pełny zakres, zakazy i wynik)", "TASK_MIN_CHARS")
    if highest and len(task) > highest:
        raise refusal(f"zadanie ma {len(task)} znaków, najwyżej {highest} (długą treść podaj w pliku)", "TASK_MAX_CHARS")
    if not (description or "").strip() and settings.switch("DESCRIPTION_REQUIRED"):
        raise refusal("agent w tle wymaga krótkiego opisu celu (parametr description)", "DESCRIPTION_REQUIRED")


def check_scope(kind: str, scope: list[str], worktree: bool, role_scope: bool) -> None:
    """Odmawia zakresu zapisu dłuższego niż limit konta i zlecenia bez zakresu zapisu, gdy konto wymaga go dla rodzaju agenta."""
    if not settings.group_enabled("WRITE_SCOPE_REQUIRED_ENABLED"):
        return
    highest = settings.integer("WRITE_SCOPE_MAX_PATHS", 0, 1, MAX_SCOPE_DIRS)
    if highest and len(scope) > highest:
        raise refusal(f"write_scope ma {len(scope)} ścieżek, najwyżej {highest}", "WRITE_SCOPE_MAX_PATHS")
    exempt = settings.values("WRITE_SCOPE_EXEMPT_TYPES", settings.AGENT_TYPES)
    if kind not in exempt and not (scope or worktree or role_scope):
        raise refusal(f"agent rodzaju {kind} wymaga zakresu zapisu (write_scope albo worktree)", "WRITE_SCOPE_REQUIRED_ENABLED")


def check_workdir(workdir: str) -> None:
    """Odmawia katalogu roboczego spoza katalogu sesji zlecającej, gdy konto ogranicza katalog roboczy."""
    if not settings.group_enabled("WORKDIR_CONFINE_ENABLED"):
        return
    directory, session = os.path.realpath(workdir), os.path.realpath(os.getcwd())
    if not (directory == session or directory.startswith(session.rstrip("/") + "/")):
        raise refusal(f"katalog roboczy {directory} leży poza katalogiem sesji zlecającej {session}", "WORKDIR_CONFINE_ENABLED")


def worktree(kind: str, requested: bool) -> bool:
    """Zwraca decyzję o własnym drzewie roboczym po zasadach konta: zakaz dla wszystkich albo obowiązek dla rodzajów (zakaz ma pierwszeństwo)."""
    if not settings.group_enabled("WORKTREE_POLICY_ENABLED"):
        return requested
    if settings.switch("WORKTREE_FORBIDDEN"):
        if requested:
            raise refusal("własne drzewo robocze git (worktree) jest wyłączone", "WORKTREE_FORBIDDEN")
        return False
    return requested or kind in settings.values("WORKTREE_FORCED_TYPES", settings.AGENT_TYPES)


def check_session(kind: str, agents: list[dict]) -> None:
    """Odmawia startu ponad limity sesji z pliku konta: łączna liczba agentów, pracujący agenci rodzaju i koszt łączny."""
    total = settings.integer("SESSION_TOTAL_MAX", 0, 1, 100000) if settings.group_enabled("SESSION_TOTAL_LIMIT_ENABLED") else 0
    if total and len(agents) >= total:
        raise refusal(f"ta sesja uruchomiła już {len(agents)} agentów w tle (limit łączny {total})", "SESSION_TOTAL_MAX")
    suffix = settings.TYPE_LIMIT_SUFFIXES.get(kind)
    if suffix and settings.group_enabled("TYPE_LIMITS_ENABLED"):
        limit = settings.integer(suffix, 0, 1, 1000)
        working = sum(1 for agent in agents if agent.get("stan") in storage.WORKING_STATES and agent.get("typ") == kind)
        if limit and working >= limit:
            raise refusal(f"pracuje już {working} agentów rodzaju {kind} (limit {limit})", suffix)
    check_session_cost(agents)


def check_session_cost(agents: list[dict]) -> None:
    """Odmawia, gdy agenci w tle sesji wydali już limit kosztu sesji z pliku konta."""
    limit = settings.integer("SESSION_COST_MAX_USD", 0, 1, 100000) if settings.group_enabled("SESSION_COST_LIMIT_ENABLED") else 0
    spent = sum(storage.agent_cost(agent) for agent in agents)
    if limit and spent >= limit:
        raise refusal(f"agenci w tle tej sesji wydali już {spent:.2f} USD (limit sesji {limit} USD)", "SESSION_COST_MAX_USD")


def consent_required(kind: str) -> bool:
    """Zwraca, czy start agenta rodzaju `kind` wymaga zgody Danaco Official niezależnie od limitu startów naraz."""
    if not settings.group_enabled("CONSENT_REQUIRED_ENABLED"):
        return False
    kinds = settings.values("CONSENT_TYPES", settings.AGENT_TYPES)
    return not kinds or kind in kinds


def process_parameters() -> dict:
    """Zwraca pola `agent.json` dla procesu w tle (startuje bez środowiska sesji): czas pracy, bezczynność, konta modelu i zasady dla hooka."""
    result: dict = {"zmienne_konta": settings.background_snapshot()}
    if settings.group_enabled("RUNTIME_LIMIT_ENABLED"):
        result["czas_pracy_s"] = settings.integer("RUNTIME_SECONDS", None, 60, 86400)
        result["zamkniecie_po_bezczynnosci_s"] = settings.integer("IDLE_CLOSE_SECONDS", None, 5, 3600)
    if settings.group_enabled("MODEL_ACCOUNTS_FILTER_ENABLED"):
        result["konta_modelu_dozwolone"] = list(settings.values("MODEL_ACCOUNTS_ALLOWED", settings.MODEL_ACCOUNTS))
        result["konto_sesji_wspolne"] = settings.switch("SESSION_ACCOUNT_SHARED")
    return {key: value for key, value in result.items() if value not in (None, [])}


def sent_messages(directory: str) -> int:
    """Zwraca liczbę wiadomości wysłanych do agenta bez zadania startowego (pierwsza wiadomość skrzynki)."""
    try:
        return len([name for name in os.listdir(os.path.join(directory, "skrzynka")) if name.endswith((".json", ".odebrane"))]) - 1
    except OSError:
        return 0


def check_message(data: dict, directory: str, resume: bool) -> None:
    """Odmawia wiadomości agenta głównego ponad limit wiadomości, limit wznowień albo koszt sesji (Danaco Official pisze bez limitów)."""
    if settings.group_enabled("RESUME_LIMIT_ENABLED"):
        highest, sent = settings.integer("MESSAGES_MAX", 0, 1, 10000), sent_messages(directory)
        if highest and sent >= highest:
            raise refusal(f"agent #{data.get('nr')} dostał już {sent} wiadomości (limit {highest})", "MESSAGES_MAX")
        resumes = settings.integer("RESUME_MAX", None, 0, 1000)
        done = int(data.get("wznowien") or 0)
        if resume and resumes is not None and done >= resumes:
            raise refusal(f"agent #{data.get('nr')} był już wznawiany {done} razy (limit {resumes})", "RESUME_MAX")
    if resume:
        check_session_cost(storage.session_agents(data["sesja"]))


def notifications_enabled() -> bool:
    """Zwraca, czy agent główny dostaje powiadomienia o końcu pracy agentów (brak zmiennej oznacza tak)."""
    return settings.group_enabled("NOTIFICATIONS_ENABLED", True)


def notification_limit() -> int:
    """Zwraca najwyższą długość jednowierszowego powiadomienia."""
    if not notifications_enabled():
        return NOTIFICATION_MAX
    return settings.integer("NOTIFICATION_MAX_CHARS", NOTIFICATION_MAX, 40, 2000) or NOTIFICATION_MAX


def wakeups_enabled() -> bool:
    """Zwraca, czy czuwanie budzi bezczynną sesję główną; wyłączone powiadomienia wyłączają też wybudzenia."""
    return notifications_enabled() and settings.switch("WAKEUP_ENABLED", True)


def wakeup_interval() -> float:
    """Zwraca najmniejszy odstęp między wybudzeniami jednej sesji w sekundach."""
    if not notifications_enabled():
        return WAKEUP_INTERVAL_S
    return float(settings.integer("WAKEUP_INTERVAL_SECONDS", int(WAKEUP_INTERVAL_S), 5, 3600) or WAKEUP_INTERVAL_S)


def result_limits() -> tuple[int, int]:
    """Zwraca parę (wiersze, znaki) skróconego wyniku AgentResult."""
    if not settings.group_enabled("RESULT_SIZE_LIMIT_ENABLED"):
        return RESULT_MAX_LINES, RESULT_MAX_CHARS
    return (settings.integer("RESULT_MAX_LINES", RESULT_MAX_LINES, 1, 10000) or RESULT_MAX_LINES,
            settings.integer("RESULT_MAX_CHARS", RESULT_MAX_CHARS, 100, 1000000) or RESULT_MAX_CHARS)


def full_result_allowed() -> bool:
    """Zwraca, czy agent główny może odebrać pełny wynik agenta."""
    return not settings.group_enabled("RESULT_SIZE_LIMIT_ENABLED") or settings.switch("RESULT_FULL_ALLOWED", True)


def preview_limits() -> tuple[int | None, int]:
    """Zwraca parę (liczba kroków, znaki kroku) podglądu przebiegu; None oznacza liczbę kroków z `agents.json`."""
    if not settings.group_enabled("PREVIEW_DETAIL_ENABLED"):
        return None, 300
    return settings.integer("PREVIEW_STEPS", None, 1, 500), settings.integer("PREVIEW_STEP_CHARS", 300, 50, 5000) or 300


def team_budget_limit() -> int:
    """Zwraca budżet zespołu sesji z pliku konta w USD albo 0, gdy konto go nie ustala."""
    return (settings.integer("TEAM_BUDGET_USD", 0, 1, 10000) or 0) if settings.group_enabled("TEAM_BUDGET_ENABLED") else 0


def agent_depth() -> int:
    """Zwraca głębokość bieżącej sesji: zmienną głębokości, a bez niej 1 dla procesu agenta w tle i 0 dla agenta głównego."""
    text = (config.raw(DEPTH_VARIABLE) or "").strip()
    if text.isdigit():
        return int(text)
    if config.raw("DANACO_SUBAGENT") == "1" or registry.is_agent_session(config.raw("CLAUDE_CODE_SESSION_ID") or ""):
        return 1
    return 0


def max_depth(agents_config: dict) -> int:
    """Zwraca najgłębszy dozwolony poziom agenta w tle (`max_depth` z agents.json, domyślnie 2)."""
    return int(agents_config.get("max_depth") or DEFAULT_MAX_DEPTH)


def running_limit(agents_config: dict, depth: int) -> int:
    """Zwraca limit jednocześnie pracujących agentów sesji: agent główny 100, agent w tle 10, żaden ponad `limit_jednoczesnych`."""
    key, default = ("subagent_running_limit", DEFAULT_SUBAGENT_RUNNING_LIMIT) if depth else ("main_running_limit", DEFAULT_MAIN_RUNNING_LIMIT)
    return min(int(agents_config["limit_jednoczesnych"]), int(agents_config.get(key) or default))


def check_depth(agents_config: dict) -> int:
    """Odmawia startu z sesji leżącej na najgłębszym dozwolonym poziomie i zwraca głębokość sesji wywołującej."""
    depth, deepest = agent_depth(), max_depth(agents_config)
    if depth >= deepest:
        raise storage.AgentError(f"Odmowa: agent w tle poziomu {depth} nie uruchamia kolejnych agentów w tle (dopuszczalna głębokość: "
                                 f"{deepest}). Wykonaj zadanie samodzielnie albo opisz potrzebę w raporcie.")
    return depth


def starts_in_window(session: str, window: float) -> int:
    """Zwraca liczbę agentów sesji uruchomionych w ostatnich `window` sekundach."""
    border = time.time() - window
    return sum(1 for agent in storage.session_agents(session) if (storage.agent_start_time(agent) or 0) > border)


def use_consent(session: str, reason: str) -> bool:
    """Zużywa jedną zgodę Danaco Official ze stanu sesji hooka i zwraca, czy zgoda była dostępna."""
    try:
        state_module = storage.hook_module("state")
        store = state_module.Store()
        with store.lock():
            state = store.load(session)
            remaining = state_module.consume_approval(state)
            store.save(state, None)
            if remaining is None:
                return False
            store.append_entry({"zdarzenie": "agenci-zgoda-uzyta", "sesja": storage.safe_session(session),
                                "powod": f"{reason} za zgodą Danaco Official; pozostało {remaining}"})
            return True
    except Exception:  # noqa: BLE001 - bez dostępu do stanu hooka nie ma zgody, więc start zostaje odrzucony
        return False


def check_start_burst(session: str, agents_config: dict, consent_kind: str = "") -> None:
    """Odmawia startu ponad `limit_naraz` startów sesji w oknie `okno_naraz_s` albo startu rodzaju wymagającego zgody, gdy zgody brak.

    Wywołanie stoi pod blokadą sesji; okno liczy starty agentów o dowolnym stanie, więc stopniowe uruchamianie nie jest ograniczane."""
    limit = int(agents_config.get("limit_naraz", 0) or 0)
    window = float(agents_config.get("okno_naraz_s", 60))
    in_window = 0
    if not consent_kind:
        if limit <= 0:
            return
        in_window = starts_in_window(session, window)
        if in_window < limit:
            return
    reason = f"start agenta rodzaju {consent_kind} (zgoda wymagana w pliku konta)" if consent_kind else f"start ponad limit {limit} w {window:g} s"
    if use_consent(session, reason):
        return
    if consent_kind:
        storage.hook_log(session, "agenci-odmowa", f"start agenta rodzaju {consent_kind} wymaga zgody Danaco Official (plik konta)")
        raise storage.AgentError(
            f"Odmowa: start agenta w tle rodzaju {consent_kind} wymaga zgody Danaco Official (plik konta, "
            f"{settings.name('CONSENT_REQUIRED_ENABLED')}). Nie ponawiaj i nie szukaj obejścia. Zapytaj Danaco Official (AskUserQuestion albo "
            "wiadomość), czy zezwala, i poproś go o wpisanie /zespol-zgoda-on <liczba> [minuty].")
    storage.hook_log(session, "agenci-odmowa", f"{in_window} startów w ostatnich {window:g} s (limit {limit}); potrzebna zgoda Danaco Official")
    raise storage.AgentError(
        f"Odmowa: w ostatnich {window:g} s ta sesja uruchomiła już {in_window} agentów w tle (limit {limit} w jednej chwili). "
        "Nie ponawiaj i nie szukaj obejścia. Zapytaj Danaco Official (AskUserQuestion albo wiadomość), czy zezwala na więcej, "
        "i poproś go o wpisanie /zespol-zgoda-on <liczba> [minuty] (np. /zespol-zgoda-on 20). Możesz też poczekać "
        f"ok. {max(1, int(window))} s od najstarszego startu i uruchamiać agentów stopniowo.")

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
