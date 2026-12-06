# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/agents/src/danaco_agents/registry.py
# Responsibility:   Keeps the registry of background agents of all sessions and accounts: the total limit of working agents and the preview data for the desktop application.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Rejestr agentów w tle: wszystkie sesje i konta serwera, pułap łączny oraz dane podglądu dla aplikacji desktop.

Rejestr leży w `/<serwer>/danaco-cache/system/background-agents/` (katalog 1777: każde konto zapisuje wyłącznie własne wpisy; zakłada go
systemd-tmpfiles, a brakujący katalog zakłada pierwszy zapis z prawami 1777):
  <konto>.<sesja>.<numer>.json   wpis agenta (stan, cel, zużycie); dane publiczne, bez tokenów i bez treści zadania
  preview.json                   drzewo sesji dla aplikacji desktop (0640); zapisuje je wyłącznie proces publikujący (`publish`, usługa
                                 `danaco-agents-preview`), nie serwer MCP sesji
  .lock                          blokada rezerwacji pozycji w pułapie łącznym
Zużycie i konto z puli bramy dla sesji dopisuje widok sesji bramy API (`/run/danaco-api-gateway/sessions.json`, 0640, grupa
`danaco-agents-users-access`). Czyta go tylko proces publikujący, którego konto należy do tej grupy; serwery MCP działają pod kontem sesji i grupy
nie mają, więc nie widzą danych bramy. Pułap łączny TOTAL_LIMIT dotyczy agentów pracujących (stan `starting` albo `working` i żywy proces)
we wszystkich sesjach. Stany w rejestrze i w podglądzie są angielskie; stan wewnętrzny `agent.json` tłumaczy STATE_NAMES. Moduł nie importuje
rdzenia serwera: czyta go pulpit sesji (`read_state`) i usługa podglądu uruchamiana poleceniem `services/agents/bin/danaco-agents-registry`."""
from __future__ import annotations

import fcntl
import grp
import json
import os
import socket
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from datetime import datetime, timezone

SCHEMA_VERSION = 1
TOTAL_LIMIT = 1000
RUNNING_STATES = ("starting", "working")
STATE_NAMES = {"uruchamianie": "starting", "pracuje": "working", "gotowy": "ready", "zakonczony": "finished", "blad": "error", "zatrzymany": "stopped"}
NOTIFY_VALUES = ("none", "finish", "error")
FINAL_KEEP_S = 86400
SUBAGENT_PROJECT_DIR = "subagent"
ORCHESTRATOR_PROJECT_DIR = "orchestrator"
PUBLISH_INTERVAL_S = 2.0
PREVIEW_GROUP = "danaco-official"
PREVIEW_FILE = "preview.json"
GATEWAY_SESSIONS = "/run/danaco-api-gateway/sessions.json"
LOCK_FILE = ".lock"
USAGE = "Użycie: danaco-agents-registry preview | publish [sekundy] [--once]"


class TotalLimitReachedError(Exception):
    """Wyjątek zgłasza osiągnięcie pułapu łącznego pracujących agentów w tle."""

    def __init__(self, running: int, limit: int) -> None:
        """Zapisuje liczbę pracujących agentów i pułap."""
        super().__init__(f"{running} agentów w tle pracuje, pułap łączny {limit}")
        self.running, self.limit = running, limit


def registry_dir() -> str:
    """Zwraca katalog rejestru `/<serwer>/danaco-cache/system/background-agents` (serwer z nazwy hosta)."""
    return os.path.join("/" + socket.gethostname().split(".")[0], "danaco-cache", "system", "background-agents")


def ensure_dir() -> str:
    """Zakłada brakujący katalog rejestru z prawami 1777 i zwraca jego ścieżkę."""
    directory = registry_dir()
    if not os.path.isdir(directory):
        os.makedirs(directory, mode=0o1777, exist_ok=True)
        try:
            os.chmod(directory, 0o1777)
        except OSError:
            print(f"danaco-agents: brak prawa zmiany uprawnień katalogu {directory}", file=sys.stderr)
    return directory


def now_iso() -> str:
    """Zwraca bieżący czas UTC w formacie ISO 8601 z dokładnością do sekundy."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def process_alive(pid: object) -> bool:
    """Zwraca prawdę dla żywego procesu `pid` (proces zombie nie jest żywy)."""
    try:
        with open(f"/proc/{int(pid)}/stat", encoding="utf-8") as stream:  # type: ignore[call-overload]
            return stream.read().rsplit(")", 1)[1].split()[0] != "Z"
    except (OSError, TypeError, ValueError, IndexError):
        return False


def is_running(entry: dict) -> bool:
    """Zwraca prawdę dla wpisu w stanie pracy z żywym procesem."""
    return entry.get("state") in RUNNING_STATES and process_alive(entry.get("pid"))


@contextmanager
def global_lock() -> Iterator[None]:
    """Blokuje rezerwację pozycji w pułapie łącznym (plik `.lock` w katalogu rejestru, prawa 0666)."""
    path = os.path.join(ensure_dir(), LOCK_FILE)
    try:
        descriptor = os.open(path, os.O_RDWR | os.O_CREAT | os.O_EXCL, 0o666)
        os.chmod(path, 0o666)
    except FileExistsError:
        descriptor = os.open(path, os.O_RDWR)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        yield
    finally:
        os.close(descriptor)


def read_entries() -> list[dict]:
    """Zwraca czytelne wpisy rejestru (bez pliku podglądu); brak katalogu daje pustą listę."""
    entries = []
    try:
        names = [name for name in os.listdir(registry_dir()) if name.endswith(".json") and name != PREVIEW_FILE]
    except OSError:
        return []
    for name in names:
        data = read_entry(os.path.join(registry_dir(), name))
        if data is not None and data.get("key"):
            entries.append(data)
    return entries


def read_entry(path: str) -> dict | None:
    """Zwraca wpis rejestru z pliku albo None, gdy plik zniknął (prune innego konta) albo jest w trakcie podmiany."""
    try:
        with open(path, encoding="utf-8") as stream:
            data = json.load(stream)
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def read_state(session: str) -> list[dict]:
    """Zwraca agentów w tle jednej sesji z wpisów rejestru (bez treści zadania), posortowanych według numeru.

    Pola wiersza: number, state, type, model, started_at, cost_usd, turns, last_step (najwyżej 120 znaków); czyta je pulpit sesji."""
    rows = []
    for entry in read_entries():
        if entry.get("session") != session:
            continue
        usage = entry.get("usage")
        usage = usage if isinstance(usage, dict) else {}
        rows.append({"number": entry.get("number"), "state": entry.get("state"), "type": entry.get("type"), "model": entry.get("model"),
                     "started_at": entry.get("started_at"), "cost_usd": usage.get("cost_usd", 0), "turns": usage.get("turns", 0),
                     "last_step": str(entry.get("last_step") or "")[:120]})
    return sorted(rows, key=lambda row: (not isinstance(row["number"], int), row["number"] if isinstance(row["number"], int) else 0))


#: Specyfikacja pulpitu sesji nazywa funkcję odczytu sekcji `agents` nazwą `read_session_agents`.
read_session_agents = read_state


def running_count() -> int:
    """Zwraca liczbę pracujących agentów w tle na serwerze."""
    return sum(1 for entry in read_entries() if is_running(entry))


def write_json_atomic(path: str, data: dict, mode: int = 0o644) -> None:
    """Zapisuje JSON przez plik tymczasowy i podmianę (prawa `mode`)."""
    temporary = f"{path}.{os.getpid()}.tmp"
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
        json.dump(data, stream, ensure_ascii=False, indent=1)
    os.chmod(temporary, mode)
    os.replace(temporary, path)


def usage_of(agent: dict) -> dict:
    """Zwraca zużycie agenta z `agent.json`: koszt łączny w USD, liczbę tur i tokeny."""
    raw = agent.get("uzycie")
    raw = raw if isinstance(raw, dict) else {}
    try:
        cost = float(agent.get("koszt_laczny_usd") or agent.get("koszt_usd") or 0)
    except (TypeError, ValueError):
        cost = 0.0
    return {"cost_usd": round(cost, 6), "turns": int(agent.get("tur") or 0),
            "input_tokens": int(raw.get("input_tokens") or 0), "output_tokens": int(raw.get("output_tokens") or 0),
            "cache_read_tokens": int(raw.get("cache_read_input_tokens") or 0),
            "cache_write_tokens": int(raw.get("cache_creation_input_tokens") or 0)}


def entry_from_agent(key: str, agent: dict) -> dict:
    """Zwraca wpis rejestru z `agent.json`: cel, stan, zużycie i atrybucję (sesja nadrzędna, rola `background`).

    Komunikat błędu (najwyżej 160 znaków) trafia tylko do wpisu agenta w błędzie; tryb powiadomień `notify` tylko z wartością z NOTIFY_VALUES."""
    goal = " ".join(str(agent.get("opis") or agent.get("zadanie") or "").split())
    state = STATE_NAMES.get(agent.get("stan"), "error")  # type: ignore[arg-type]
    entry = {"schema_version": SCHEMA_VERSION, "key": key, "account": agent.get("konto_systemowe"),
             "session": agent.get("sesja"), "parent_session": agent.get("sesja"), "role": "background",
             "number": agent.get("nr"), "agent_id": agent.get("id"), "cli_session": agent.get("sesja_cli") or agent.get("id"),
             "type": agent.get("typ"), "project_dir": ORCHESTRATOR_PROJECT_DIR if agent.get("typ") == "orkiestrator" else SUBAGENT_PROJECT_DIR,
             "team_role": agent.get("rola_nazwa") or agent.get("rola") or "",
             "model": agent.get("model"), "goal": goal[:120], "state": state,
             "pid": agent.get("pid_runnera"), "started_at": agent.get("start"), "ended_at": agent.get("koniec"),
             "last_step": str(agent.get("ostatni_krok") or "")[:160], "model_account": agent.get("konto_modelu"),
             "usage": usage_of(agent), "updated_at": now_iso()}
    if agent.get("blad") and state == "error":
        entry["error"] = " ".join(str(agent.get("blad")).split())[:160]
    if agent.get("notify") in NOTIFY_VALUES:
        entry["notify"] = agent["notify"]
    return entry


def entry_path(key: str) -> str:
    """Zwraca ścieżkę pliku wpisu `key`."""
    return os.path.join(registry_dir(), f"{key}.json")


def reserve(key: str, agent: dict, limit: int | None = None) -> int:
    """Rezerwuje pozycję w pułapie łącznym i zapisuje wpis; zgłasza TotalLimitReachedError, gdy pracuje już `limit` agentów."""
    limit = TOTAL_LIMIT if limit is None else limit
    entry = entry_from_agent(key, agent)
    if entry["pid"] is None:
        entry["pid"] = os.getpid()
    with global_lock():
        running = sum(1 for other in read_entries() if other.get("key") != key and is_running(other))
        if running >= limit:
            raise TotalLimitReachedError(running, limit)
        write_json_atomic(entry_path(key), entry)
    prune()
    return running + 1


def sync(key: str, agent: dict) -> None:
    """Odświeża wpis agenta po zmianie jego `agent.json` (bez rezerwacji; błąd rejestru nie przerywa pracy agenta)."""
    try:
        ensure_dir()
        write_json_atomic(entry_path(key), entry_from_agent(key, agent))
    except OSError as error:
        print(f"danaco-agents: wpis rejestru {key} nie został zapisany ({error})", file=sys.stderr)


def release(key: str) -> None:
    """Usuwa wpis `key` z rejestru (brak wpisu nie jest błędem)."""
    try:
        os.remove(entry_path(key))
    except FileNotFoundError:
        return
    except OSError as error:
        print(f"danaco-agents: wpis rejestru {key} nie został usunięty ({error})", file=sys.stderr)


def prune() -> None:
    """Usuwa wpisy agentów zakończonych dawniej niż FINAL_KEEP_S (konto usuwa tylko własne wpisy, cudze zostają)."""
    limit = time.time() - FINAL_KEEP_S
    for entry in read_entries():
        if entry.get("state") in RUNNING_STATES:
            continue
        # Wpis cudzego konta jest tylko do odczytu, a wpis usunięty równolegle już nie istnieje; oba zostają bez zmian.
        with suppress(OSError):
            if os.stat(entry_path(entry["key"])).st_mtime < limit:
                os.remove(entry_path(entry["key"]))


def is_agent_session(cli_session: str) -> bool:
    """Zwraca prawdę, gdy identyfikator sesji Danaco Code CLI należy do agenta w tle (kontrola głębokości uruchamiania agentów)."""
    return bool(cli_session) and any(cli_session in (entry.get("cli_session"), entry.get("agent_id")) for entry in read_entries())


def gateway_sessions() -> dict[str, dict]:
    """Zwraca widok sesji bramy API (identyfikator sesji i wpis: konto z puli, liczniki żądań i tokenów); bez odczytu pusty słownik."""
    try:
        with open(GATEWAY_SESSIONS, encoding="utf-8") as stream:
            data = json.load(stream)
    except (OSError, ValueError):
        return {}
    sessions = data.get("sessions") if isinstance(data, dict) else None
    return sessions if isinstance(sessions, dict) else {}


def gateway_usage(entry: dict | None) -> dict | None:
    """Zwraca zużycie sesji z widoku bramy API albo None bez wpisu."""
    if not isinstance(entry, dict):
        return None
    return {"pool_account": entry.get("account"), "model": entry.get("model"), "requests": int(entry.get("requests") or 0),
            "errors": int(entry.get("errors") or 0), "input_tokens": int(entry.get("input_tokens") or 0),
            "output_tokens": int(entry.get("output_tokens") or 0),
            "cache_read_tokens": int(entry.get("cache_read_input_tokens") or 0),
            "cache_write_tokens": int(entry.get("cache_creation_input_tokens") or 0),
            "first_seen": entry.get("first_seen"), "last_seen": entry.get("last_seen"), "last_status": entry.get("last_status")}


def preview_agent(entry: dict, state: str, gateway: dict) -> dict:
    """Zwraca pozycję agenta w drzewie podglądu."""
    return {"number": entry.get("number"), "agent_id": entry.get("agent_id"), "type": entry.get("type"), "project_dir": entry.get("project_dir"),
            "team_role": entry.get("team_role"), "model": entry.get("model"), "goal": entry.get("goal"),
            "state": state, "started_at": entry.get("started_at"), "ended_at": entry.get("ended_at"),
            "last_step": entry.get("last_step"), "model_account": entry.get("model_account"), "usage": entry.get("usage") or {},
            "gateway": gateway_usage(gateway.get(str(entry.get("cli_session"))) or gateway.get(str(entry.get("agent_id"))))}


def build_preview() -> dict:
    """Zwraca drzewo sesji dla aplikacji desktop: sesja nadrzędna, a w niej agenci w tle (cel, stan, zużycie)."""
    gateway = gateway_sessions()
    sessions: dict[tuple, dict] = {}
    totals = {"running": 0, "agents": 0, "cost_usd": 0.0}
    for entry in sorted(read_entries(), key=lambda item: (str(item.get("started_at")), str(item.get("key")))):
        state = str(entry.get("state"))
        if state in RUNNING_STATES and not process_alive(entry.get("pid")):
            state = "error"
        parent = str(entry.get("parent_session"))
        node = sessions.setdefault((entry.get("account"), entry.get("parent_session")), {
            "session": entry.get("parent_session"), "account": entry.get("account"), "role": "main", "agents": [],
            "gateway": gateway_usage(gateway.get(parent)), "profile": (gateway.get(parent) or {}).get("profile")})
        node["agents"].append(preview_agent(entry, state, gateway))
        totals["agents"] += 1
        totals["running"] += state in RUNNING_STATES
        totals["cost_usd"] = round(totals["cost_usd"] + float((entry.get("usage") or {}).get("cost_usd") or 0), 6)
    return {"schema_version": SCHEMA_VERSION, "generated_at": now_iso(), "total_limit": TOTAL_LIMIT, "totals": totals,
            "sessions": list(sessions.values())}


def write_preview() -> str:
    """Zapisuje `preview.json` (0640, grupa PREVIEW_GROUP, gdy konto procesu może ją ustawić); zwraca opis błędu albo pusty tekst."""
    path = os.path.join(registry_dir(), PREVIEW_FILE)
    try:
        ensure_dir()
        write_json_atomic(path, build_preview(), mode=0o640)
    except OSError as error:
        return f"{path}: {error}"
    try:
        os.chown(path, -1, grp.getgrnam(PREVIEW_GROUP).gr_gid)
    except (KeyError, OSError):
        return ""
    return ""


def publish(interval_s: float = PUBLISH_INTERVAL_S, once: bool = False) -> bool:
    """Odświeża `preview.json` co `interval_s` sekund (`once`: jeden zapis); zwraca, czy ostatni zapis się powiódł.

    Nieudany zapis i jego ustąpienie trafiają na stderr (dziennik usługi) raz na zmianę stanu."""
    reported = ""
    while True:
        error = write_preview()
        if error and error != reported:
            print(f"danaco-agents-registry: nie zapisano danych podglądu ({error}); katalog rejestru {registry_dir()} zakłada "
                  "systemd-tmpfiles (1777 root root).", file=sys.stderr, flush=True)
        elif not error and reported:
            print("danaco-agents-registry: zapis danych podglądu przywrócony.", file=sys.stderr, flush=True)
        reported = error
        if once:
            return not error
        time.sleep(interval_s)


def main(argv: list[str]) -> int:
    """Wykonuje polecenie `preview` (drzewo podglądu na stdout) albo `publish [sekundy] [--once]` (pętla usługi podglądu); zwraca kod wyjścia."""
    if argv[:1] == ["preview"]:
        print(json.dumps(build_preview(), ensure_ascii=False, indent=1))
        return 0
    if argv[:1] == ["publish"]:
        seconds = next((item for item in argv[1:] if not item.startswith("--")), str(PUBLISH_INTERVAL_S))
        try:
            interval = float(seconds)
        except ValueError:
            print(USAGE, file=sys.stderr)
            return 2
        return 0 if publish(interval, once="--once" in argv) else 1
    print(USAGE, file=sys.stderr)
    return 2

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
