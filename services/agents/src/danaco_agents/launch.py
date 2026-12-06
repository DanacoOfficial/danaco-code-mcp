# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/agents/src/danaco_agents/launch.py
# Responsibility:   Starts a background agent: resolves role, type, model, effort, turns, budget, write scope and worktree, applies session limits under the session lock and starts the background process.
# Dependencies:     services/agents/src/danaco_agents/workspace.py, services/agents/src/danaco_agents/messages.py, services/agents/src/danaco_agents/policy.py, services/agents/src/danaco_agents/processes.py, services/agents/src/danaco_agents/storage.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Uruchomienie agenta w tle.

Parametry zespołu są opcjonalne: `role` (wartości domyślne z `roles.json`), `effort`, `max_turns`, `budget_usd` (łącznie ze wznowieniami),
`write_scope` (katalogi zapisu egzekwowane hookiem w sesji agenta przez `DANACO_WRITE_SCOPE`; nakładanie na zakres pracującego agenta sesji
oznacza odmowę) i `worktree` (własne drzewo robocze git w $TMPDIR na osobnej gałęzi; scala koordynator)."""
from __future__ import annotations

import fcntl
import os
import time
import uuid
from dataclasses import dataclass, field
from typing import cast

from danaco_agents import messages, policy, processes, registry, settings, storage, workspace


@dataclass
class Order:
    """Klasa opisuje zlecenie startu agenta po zastosowaniu roli i zasad konta."""

    session: str
    kind: str
    task: str
    description: str
    profile: str
    model: str
    workdir: str
    role: str = ""
    role_entry: dict = field(default_factory=dict)
    effort: str = ""
    max_turns: int = 0
    budget_usd: float = 0.0
    scope: list[str] = field(default_factory=list)
    worktree: bool = False
    worktree_base: str = ""
    notify: str = ""
    depth: int = 0

    @property
    def role_name(self) -> str:
        """Zwraca nazwę roli do komunikatów: etykietę roli, identyfikator roli albo rodzaj agenta."""
        return str(self.role_entry.get("label") or self.role or self.kind)


def resolve_role(role: str) -> tuple[str, dict]:
    """Zwraca parę (identyfikator roli, wpis roli); rola bez rodzaju agenta oznacza sesję główną i daje odmowę."""
    roles = workspace.roles_config()["roles"]
    found = workspace.role_id(role, roles)
    entry = roles.get(found, {}) if found else {}
    if found and not entry.get("type"):
        raise storage.AgentError(f"Rola {entry.get('label') or found} to sesja główna (koordynator), nie agent w tle.")
    return found, entry


def resolve_model(agents_config: dict, kind: str, model: str, role_entry: dict) -> str:
    """Zwraca model agenta: z wywołania, roli, konta, typu albo pierwszy z listy; model spoza listy albo inny niż wymuszony to odmowa."""
    chosen = workspace.full_model(agents_config, model or role_entry.get("model") or "")
    chosen = (chosen or workspace.full_model(agents_config, agents_config.get("model_domyslny_konta") or "")
              or agents_config["model_domyslny"].get(kind) or agents_config["modele"][0])
    if chosen not in agents_config["modele"]:
        raise storage.AgentError(f"Model {chosen!r} niedozwolony; dostępne: {', '.join(agents_config['modele'])}.")
    forced = agents_config.get("model_wymuszony", {}).get(kind)
    if forced and chosen != forced:
        raise storage.AgentError(f"Typ {kind} pracuje wyłącznie na modelu {forced}; podano {chosen!r}.")
    return chosen


def resolve_limits(effort: str, max_turns: object, budget_usd: object, role_entry: dict) -> tuple[str, int, float]:
    """Zwraca trójkę (wysiłek, limit tur, budżet) z wywołania, roli i zasad konta; wartości spoza zakresów dają odmowę."""
    effort = policy.effort(str(effort or role_entry.get("effort") or "").strip().lower())
    if effort and effort not in settings.EFFORT_LEVELS:
        raise storage.AgentError(f"effort {effort!r} niedozwolony; dostępne: {', '.join(settings.EFFORT_LEVELS)}.")
    try:
        turns = int(cast("int | str", max_turns or role_entry.get("max_turns") or 0))
        budget = round(float(cast("float | str", budget_usd or role_entry.get("budget_usd") or 0)), 2)
    except (TypeError, ValueError):
        raise storage.AgentError("max_turns musi być liczbą całkowitą, a budget_usd liczbą (USD).") from None
    turns, budget = policy.turns(turns), policy.budget(budget)
    if not 0 <= turns <= policy.MAX_TURNS:
        raise storage.AgentError(f"max_turns poza zakresem 0–{policy.MAX_TURNS}.")
    if not 0 <= budget <= policy.MAX_BUDGET_USD:
        raise storage.AgentError(f"budget_usd poza zakresem 0–{policy.MAX_BUDGET_USD:g} USD.")
    return effort, turns, budget


def prepare_order(agents_config: dict, session: str, kind: str, task: str, description: str, model: str, workdir: str,
                  options: dict) -> Order:
    """Zwraca zlecenie po zastosowaniu roli i zasad konta (bez blokady sesji); niezgodność z zasadami daje odmowę."""
    depth = policy.check_depth(agents_config)
    task = (task or "").strip()
    if not task:
        raise storage.AgentError("Zadanie jest puste: podaj pełny zakres, zakazy i oczekiwany wynik (agent w tle nie widzi rozmowy).")
    role, role_entry = resolve_role(options.get("role") or "")
    kind = str(kind or role_entry.get("type") or policy.default_type())
    profile = workspace.profile_for(agents_config, kind)
    policy.check_type_and_role(kind, role)
    chosen_model = resolve_model(agents_config, kind, model, role_entry)
    effort, turns, budget = resolve_limits(options.get("effort") or "", options.get("max_turns"), options.get("budget_usd"), role_entry)
    requested_tree = options.get("worktree")
    tree = policy.worktree(kind, bool(role_entry.get("worktree")) if requested_tree is None else bool(requested_tree))
    workdir = workdir or os.getcwd()
    scope = workspace.normalize_scope(options.get("write_scope"), workdir)
    policy.check_task(task, description)
    policy.check_scope(kind, scope, tree, bool(role_entry.get("write_scope")))
    policy.check_workdir(workdir)
    return Order(session=session, kind=kind, task=task, description=description, profile=profile, model=chosen_model, workdir=workdir,
                 role=role, role_entry=role_entry, effort=effort, max_turns=turns, budget_usd=budget, scope=scope, worktree=tree,
                 worktree_base=options.get("worktree_base") or "", notify=options.get("notify") or "", depth=depth)


def check_limits(order: Order, agents_config: dict) -> None:
    """Sprawdza pod blokadą sesji limity startu: pracujący agenci sesji, zasady konta, rozłączność zakresów, budżet zespołu i pułap serwera."""
    agents = storage.session_agents(order.session)
    working = [agent for agent in agents if agent["stan"] in storage.WORKING_STATES]
    limit = policy.running_limit(agents_config, order.depth)
    if len(working) >= limit:
        raise storage.AgentError(f"Limit {limit} jednocześnie pracujących agentów w tle w sesji; "
                                 "poczekaj na wynik (AgentResult) albo zatrzymaj jednego (AgentStop).")
    policy.check_session(order.kind, agents)
    collision = workspace.scope_collision(order.scope, agents)
    if collision:
        raise storage.AgentError(f"Odmowa: write_scope nakłada się na zakres pracującego agenta ({collision}). Agenci jednej sesji "
                                 "piszą w rozłącznych katalogach: przydziel inny katalog albo poczekaj na koniec tamtego agenta.")
    if order.role and order.budget_usd:
        taken = sum(float(agent.get("budget_usd") or 0) for agent in agents if agent.get("rola"))
        team_limit = workspace.team_budget(order.session)
        if taken + order.budget_usd > team_limit + 1e-9:
            raise storage.AgentError(f"Odmowa: budżet zespołu {team_limit:g} USD; przydzielono już {taken:g} USD, a rola "
                                     f"{order.role_name} prosi o {order.budget_usd:g} USD. Zmniejsz budget_usd albo zatrzymaj agenta.")
    policy.check_start_burst(order.session, agents_config, order.kind if policy.consent_required(order.kind) else "")
    running = registry.running_count()
    if running >= registry.TOTAL_LIMIT:
        raise processes.total_limit_error(registry.TotalLimitReachedError(running, registry.TOTAL_LIMIT))


def role_scope(order: Order, number: int) -> list[str]:
    """Zwraca domyślne katalogi zapisu roli w katalogu pracy zespołu (zakładane przy starcie)."""
    if not order.role:
        return []
    work = workspace.team_dir(order.session)
    result = []
    for pattern in order.role_entry.get("write_scope") or []:
        path = str(pattern).format(work_dir=work, nr=f"{number:03d}", role=order.role_name)
        if make_scope_dir(path):
            result.append(os.path.realpath(path))
    return result


def make_scope_dir(path: str) -> bool:
    """Zakłada katalog zakresu zapisu roli (prawa 0700) i zwraca prawdę; katalogu, którego nie da się założyć, nie ma w zakresie agenta."""
    try:
        os.makedirs(path, mode=0o700, exist_ok=True)
    except OSError:
        return False
    return True


def effective_scope(order: Order, tree: dict | None, defaults: list[str]) -> list[str]:
    """Zwraca zakres zapisu procesu agenta: katalogi repozytorium przeniesione do drzewa agenta albo całe drzewo i zakres jawny."""
    if tree and order.scope:
        repository = os.path.realpath(tree["repo"])
        actual = [os.path.normpath(os.path.join(tree["path"], os.path.relpath(path, repository)))
                  if workspace.overlap(path, repository) else path for path in order.scope]
    else:
        actual = [*([tree["path"]] if tree else []), *order.scope]
    return list(dict.fromkeys([*actual, *defaults]))


def agent_record(order: Order, number: int, agents_config: dict, tree: dict | None, scope: list[str]) -> dict:
    """Zwraca początkowy stan agenta zapisywany w `agent.json` (pola wspólne z hookiem trybów pracy)."""
    locks, locks_source = workspace.agent_locks(order.session)
    return {"nr": number, "id": str(uuid.uuid4()), "sesja": order.session, "typ": order.kind, "miejsce": order.profile, "model": order.model,
            "opis": storage.truncate(order.description or order.task, 120), "zadanie": order.task, "stan": "uruchamianie",
            "start": storage.now_iso(), "koniec": None, "konto_systemowe": storage.system_account(), "uid": os.getuid(), "konto_modelu": None,
            "srodowisko_orkiestratora": settings.orchestrator_environment() if order.kind == "orkiestrator" else {},
            "konto_modelu_sesji": workspace.session_model_account(), "katalog_roboczy": tree["path"] if tree else order.workdir,
            "start_ts": time.time(), "blokady": locks, "blokady_zrodlo": locks_source, "stan_zlecajacej": workspace.ordering_state_dir(),
            "ostatni_krok": "", "wynik": "", "blad": "", "channel_key": messages.new_channel_key(), "tur": 0, "pid_runnera": None,
            "pid_procesu": None, "rola": order.role, "rola_nazwa": order.role_name if order.role else "", "effort": order.effort,
            "max_turns": order.max_turns, "budget_usd": order.budget_usd, "write_scope": scope, "write_scope_logical": order.scope,
            "worktree": tree, "koszt_laczny_usd": 0.0, "depth": order.depth + 1, "max_depth": policy.max_depth(agents_config),
            **policy.process_parameters(), **({"notify": order.notify} if order.notify else {})}


def start_process(directory: str, data: dict) -> None:
    """Rezerwuje pozycję w pułapie łącznym, zapisuje stan i zadanie startowe, uruchamia proces w tle i dopisuje jego pid."""
    try:
        processes.reserve_slot(data)
    except storage.AgentError:
        os.rmdir(directory)
        raise
    try:
        storage.write_json(os.path.join(directory, "agent.json"), data)
        messages.append_message(directory, messages.MAIN_AGENT, data["zadanie"])
        pid = processes.launch_runner(directory)
    except OSError as error:
        registry.release(storage.registry_key(data))
        raise storage.AgentError(f"Uruchomienie procesu w tle nie powiodło się ({error.__class__.__name__}: {error}).") from None
    current = storage.read_dict(os.path.join(directory, "agent.json")) or data
    current["pid_runnera"] = current.get("pid_runnera") or pid
    storage.write_json(os.path.join(directory, "agent.json"), current)
    registry.sync(storage.registry_key(current), current)


def create_agent(order: Order, agents_config: dict) -> int:
    """Zakłada agenta pod blokadą sesji: limity, numer, katalog, drzewo robocze, zakres zapisu i proces w tle; zwraca numer agenta."""
    with open(os.path.join(storage.session_dir(order.session), ".blokada"), "a", encoding="utf-8") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        check_limits(order, agents_config)
        number = (storage.numbers(order.session) or [0])[-1] + 1
        directory = storage.agent_dir(order.session, number)
        storage.make_dir(directory)
        tree = None
        if order.worktree:
            try:
                tree = workspace.create_worktree(order.workdir, order.session, number, order.role_name,
                                       str(order.role_entry.get("branch_prefix") or "zespol"), order.worktree_base)
            except storage.AgentError:
                os.rmdir(directory)
                raise
        scope = effective_scope(order, tree, role_scope(order, number))
        start_process(directory, agent_record(order, number, agents_config, tree, scope))
    return number


def launch(session: str, kind: str, task: str, description: str = "", model: str = "", workdir: str = "", *, wait_s: float = 2,
           **options: object) -> dict:
    """Uruchamia agenta w tle i zwraca jego stan po krótkim oczekiwaniu na wybór konta modelu.

    Opcje: `role`, `effort`, `max_turns`, `budget_usd`, `write_scope`, `worktree`, `worktree_base` i `notify`."""
    agents_config = policy.load_config()
    order = prepare_order(agents_config, session, kind, task, description, model, workdir, options)
    storage.make_dir(storage.base_dir())
    workspace.ensure_directory_description()
    storage.make_dir(storage.session_dir(session))
    number = create_agent(order, agents_config)
    return messages.wait_for_model_account(session, number, wait_s)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
