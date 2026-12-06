# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/agents/src/danaco_agents/events.py
# Responsibility:   Collects events of background agents for the main agent (end of turn, request for a decision), delivers each event once and wakes an idle main session.
# Dependencies:     services/agents/src/danaco_agents/display.py, services/agents/src/danaco_agents/messages.py, services/agents/src/danaco_agents/policy.py, services/agents/src/danaco_agents/storage.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Zdarzenia agentów w tle dla agenta głównego: koniec tury agenta i prośba agenta o decyzję.

Zdarzenie dociera do agenta głównego jedną z dwóch dróg, zawsze raz (znacznik zajmowany atomowo):
- przy najbliższym kroku trwającej tury: hook trybów pracy (`notifications`, zdarzenia PreToolUse i UserPromptSubmit);
- w bezczynnej sesji: czuwanie (`watch`) uruchamiane przez hook Stop z `asyncRewake`; proces hooka kończy się kodem 2 z jednowierszowymi
  komunikatami, a Danaco Code CLI zaczyna nową turę.
Wybudzenie nie tworzy zdarzeń, więc nie wywołuje kolejnych wybudzeń; zdarzenia z okna zbierania łączą się w jedno wybudzenie."""
from __future__ import annotations

import fcntl
import os
import re
import time
from collections.abc import Callable
from typing import IO

from danaco_agents import display, messages, policy, settings, storage
from danaco_core import config

REQUESTS_DIR = "prosby"
REQUEST_MAX = 300
COLLECT_SECONDS = 1.0
WATCH_PERIOD_SECONDS = 0.5
WAKEUP_MARKER = ".ostatnie-wybudzenie"
WATCH_LOCK = ".czuwanie"


def claim_marker(path: str) -> bool:
    """Zajmuje znacznik atomowo (O_EXCL) i zwraca prawdę wyłącznie dla jednego z równoległych odbiorców."""
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return False
    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
        stream.write(storage.now_iso())
    return True


def pending_requests(directory: str) -> list[str]:
    """Zwraca ścieżki próśb agenta jeszcze niedostarczonych agentowi głównemu, w kolejności zgłoszenia."""
    path = os.path.join(directory, REQUESTS_DIR)
    try:
        return [os.path.join(path, name) for name in sorted(os.listdir(path)) if name.endswith(".json")]
    except OSError:
        return []


def ends_turn(data: dict, session: str, number: int, directory: str) -> bool:
    """Zwraca, czy koniec tury agenta czeka na dostarczenie: stan końcowy, brak znacznika i brak nieodebranej wiadomości."""
    return (data.get("stan") in storage.FINAL_STATES and not os.path.exists(os.path.join(directory, "powiadomiono"))
            and not messages.has_pending_message(session, number))


class WatchMemory:
    """Klasa zapamiętuje agentów bez zmian od ostatniego sprawdzenia, więc czuwanie nie czyta ponownie ich `agent.json`."""

    def __init__(self) -> None:
        """Tworzy pustą pamięć kluczy agentów."""
        self.keys: dict[int, tuple] = {}

    @staticmethod
    def key(directory: str) -> tuple:
        """Zwraca klucz zmian katalogu agenta: czas zmiany i rozmiar plików stanu, próśb, skrzynki i znacznika powiadomienia."""
        result: list[tuple[int, int] | None] = []
        for name in ("agent.json", REQUESTS_DIR, "skrzynka", "powiadomiono"):
            try:
                info = os.stat(os.path.join(directory, name))
                result.append((info.st_mtime_ns, info.st_size))
            except OSError:
                result.append(None)
        return tuple(result)


def agent_events(session: str, number: int, data: dict, directory: str) -> list[dict]:
    """Zwraca zdarzenia jednego agenta czekające na dostarczenie: prośby i koniec tury."""
    events = [{"rodzaj": "prosba", "nr": number, "dane": data, "sciezka": path, "tekst": (storage.read_dict(path) or {}).get("tekst", "")}
              for path in pending_requests(directory)]
    if ends_turn(data, session, number, directory):
        events.append({"rodzaj": "koniec", "nr": number, "dane": data, "sciezka": os.path.join(directory, "powiadomiono")})
    return events


def pending_events(session: str, memory: WatchMemory | None = None) -> list[dict]:
    """Zwraca zdarzenia sesji czekające na dostarczenie, bez ich zajmowania (rodzaj `koniec` albo `prosba`)."""
    result: list[dict] = []
    for number in storage.numbers(session):
        directory = storage.agent_dir(session, number)
        key = WatchMemory.key(directory) if memory is not None else None
        if memory is not None and memory.keys.get(number) == key:
            continue
        data = storage.read_json(os.path.join(directory, "agent.json"))
        if not isinstance(data, dict) or not data:
            continue
        data = storage.refresh(data, directory)
        events = agent_events(session, number, data, directory)
        result += events
        if memory is None:
            continue
        if not events and data.get("stan") not in storage.WORKING_STATES:
            memory.keys[number] = key  # type: ignore[assignment]
        else:
            memory.keys.pop(number, None)
    return result


def receive_events(session: str) -> list[dict]:
    """Zajmuje zdarzenia sesji do dostarczenia i zwraca je; każde zdarzenie dostaje jeden odbiorca (hook przy kroku albo czuwanie)."""
    received = []
    for event in pending_events(session):
        if event["rodzaj"] == "koniec":
            if claim_marker(event["sciezka"]):
                received.append(event)
            continue
        if claim_request(event["sciezka"]):
            received.append(event)
    return received


def claim_request(path: str) -> bool:
    """Zajmuje prośbę zmianą nazwy pliku na `.dostarczone`; zwraca fałsz, gdy prośbę zajął wcześniej inny odbiorca."""
    try:
        os.rename(path, path[: -len(".json")] + ".dostarczone")
    except OSError:
        return False
    return True


def first_sentence(text: object, limit: int) -> str:
    """Zwraca pierwsze zdanie pierwszego niepustego wiersza bez znaczników Markdown na początku, najwyżej `limit` znaków."""
    line = next((stripped for raw in str(text or "").splitlines() if (stripped := raw.strip().lstrip("#*-> `").strip())), "")
    return storage.truncate(re.split(r"(?<=[.!?])\s", line, maxsplit=1)[0], limit)


def goal(data: dict) -> str:
    """Zwraca skrócony cel agenta do komunikatów zdarzeń."""
    return display.shorten(data.get("opis") or data.get("zadanie"), display.LIST_GOAL_LIMIT)


def wakeup_line(event: dict) -> str:
    """Zwraca jednowierszowy komunikat wybudzenia (zdarzenie systemowe, nie wiadomość Danaco Official)."""
    data, number = event["dane"], event["nr"]
    if event["rodzaj"] == "prosba":
        return (f"[danaco-agent] #{number} {goal(data)} potrzebuje: "
                f"{storage.truncate(storage.without_signature(event['tekst']), policy.notification_limit())} — odpowiedz AgentSend {number}")
    state = {"blad": " z błędem", "zatrzymany": " (zatrzymany)"}.get(data.get("stan"), "")
    return f"[danaco-agent] #{number} {goal(data)} zakończył{state} — odbierz AgentResult {number}"


def notification_line(event: dict) -> str:
    """Zwraca wiersz powiadomienia agenta głównego o jednym zdarzeniu (prośba albo koniec tury z pierwszym zdaniem wyniku)."""
    data, number = event["dane"], event["nr"]
    if event["rodzaj"] == "prosba":
        return (f"Agent #{number} — {goal(data)} — potrzebuje decyzji: "
                f"{storage.truncate(storage.without_signature(event['tekst']), REQUEST_MAX)}; odpowiedź: AgentSend nr {number}")
    content = storage.without_signature(data.get("wynik") or data.get("blad") or "(brak treści wyniku)")
    state = "" if data["stan"] in ("gotowy", "zakonczony") else f" ({storage.STATE_LABELS.get(data['stan'], data['stan'])})"
    return (f"Agent #{number} — {goal(data)} — zakończył{state}: {first_sentence(content, policy.notification_limit())}; "
            f"wynik: AgentResult nr {number}")


def notifications(session: str) -> str:
    """Zwraca wiadomość dla agenta głównego o agentach, którzy zakończyli pracę albo zgłosili prośbę (każde zdarzenie raz).

    Hook trybów pracy podaje ją przy najbliższym kroku; wyłączone powiadomienia w pliku konta dają pusty tekst."""
    if not policy.notifications_enabled():
        return ""
    return "\n".join(notification_line(event) for event in receive_events(session))


def requests_enabled() -> bool:
    """Zwraca, czy agent w tle może zgłaszać prośby; zasadę czyta proces agenta pod nazwą przekazaną przez serwer."""
    value = (config.raw(settings.BACKGROUND_HOOK_NAMES["BACKGROUND_REQUESTS_ENABLED"]) or "").strip()
    return value != "0"


def requests_limit() -> int:
    """Zwraca limit próśb agenta w tle (0 oznacza brak limitu); zasadę czyta proces agenta pod nazwą przekazaną przez serwer."""
    value = (config.raw(settings.BACKGROUND_HOOK_NAMES["BACKGROUND_REQUESTS_MAX"]) or "").strip()
    return int(value) if value.isdigit() and 1 <= int(value) <= 1000 else 0


def report(text: str, session: str | None = None, number: int | str | None = None) -> str:
    """Zapisuje prośbę agenta w tle do agenta głównego w katalogu `prosby/` i zwraca potwierdzenie.

    Sesję i numer daje środowisko procesu agenta (`DANACO_PARENT_SESSION`, `DANACO_SUBAGENT_NUMBER`); prośba budzi bezczynną sesję
    główną albo trafia do niej przy najbliższym kroku."""
    text = (text or "").strip()
    session = session or config.raw("DANACO_PARENT_SESSION") or ""
    number = number or config.raw("DANACO_SUBAGENT_NUMBER") or ""
    if config.raw("DANACO_SUBAGENT") != "1" or not session or not str(number).isdigit():
        raise storage.AgentError("Zgłoszenie do agenta głównego jest tylko dla agenta w tle (brak DANACO_PARENT_SESSION albo DANACO_SUBAGENT_NUMBER).")
    if not text:
        raise storage.AgentError("Treść zgłoszenia jest pusta.")
    directory = storage.agent_dir(session, int(number))
    if not os.path.isfile(os.path.join(directory, "agent.json")):
        raise storage.AgentError(f"Agent #{number} sesji {session} nie istnieje.")
    if not requests_enabled():
        raise storage.AgentError("Zgłoszenia do agenta głównego są wyłączone w pliku konta Danaco Official "
                                 f"({settings.name('BACKGROUND_REQUESTS_ENABLED')}=0); dokończ pracę w zakresie zlecenia, a pytanie opisz w raporcie.")
    limit = requests_limit()
    requests = os.path.join(directory, REQUESTS_DIR)
    storage.make_dir(requests)
    with open(os.path.join(directory, ".blokada"), "a", encoding="utf-8") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if limit and len(os.listdir(requests)) >= limit:
            raise storage.AgentError(f"Limit {limit} zgłoszeń do agenta głównego wyczerpany (plik konta, {settings.name('BACKGROUND_REQUESTS_MAX')}); "
                                     "dokończ pracę w zakresie zlecenia, a pytanie opisz w raporcie.")
        request_number = len(os.listdir(requests)) + 1
        storage.write_json(os.path.join(requests, f"{request_number:04d}.json"),
                           {"od": f"agent w tle #{number}", "czas": storage.now_iso(), "czas_ts": time.time(), "tekst": storage.truncate(text, 2000)})
    return (f"Zgłoszenie #{request_number} przekazane agentowi głównemu (sesja główna zostanie wybudzona). Odpowiedź przyjdzie jako "
            "wiadomość „od agent główny”; do tego czasu pracuj dalej w zakresie zlecenia albo zakończ turę z pytaniem.")


def last_request(data: dict) -> dict | None:
    """Zwraca ostatnią prośbę agenta do agenta głównego (dostarczoną albo nie) do komunikatów AgentResult i AgentSend."""
    try:
        directory = os.path.join(storage.agent_dir(data["sesja"], data["nr"]), REQUESTS_DIR)
        names = sorted(name for name in os.listdir(directory) if name.endswith((".json", ".dostarczone")))
    except (OSError, KeyError, TypeError, ValueError):
        return None
    found = storage.read_json(os.path.join(directory, names[-1])) if names else None
    return found if isinstance(found, dict) else None


def event_time(event: dict) -> float | None:
    """Zwraca chwilę zdarzenia w sekundach uniksowych: koniec tury agenta albo zgłoszenie prośby."""
    if event["rodzaj"] == "prosba":
        delivered = storage.read_json(event["sciezka"][: -len(".json")] + ".dostarczone")
        return delivered.get("czas_ts") if isinstance(delivered, dict) else None
    try:
        return float(event["dane"].get("koniec_tury_ts") or 0) or storage.seconds(event["dane"].get("koniec"))
    except (TypeError, ValueError):
        return None


def acquire_watch_lock(stream: IO[str], alive: Callable[[], bool], period_s: float) -> bool:
    """Zajmuje blokadę jedynego czuwania sesji; czeka krótko na zwolnienie blokady przez czuwanie zmarłego klienta."""
    deadline = time.time() + 4 * period_s + 0.5
    while True:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except BlockingIOError:
            if time.time() > deadline or not alive():
                return False
            time.sleep(period_s / 2)


def last_wakeup(marker: str) -> float:
    """Zwraca czas ostatniego wybudzenia sesji z czasu zmiany znacznika (0 bez znacznika)."""
    try:
        return os.stat(marker).st_mtime
    except OSError:
        return 0.0


def wakeup_text(session: str, marker: str, events: list[dict]) -> str:
    """Zapisuje znacznik wybudzenia, dopisuje wpis do dziennika sesji i zwraca komunikat wybudzenia ze zdarzeń."""
    with open(marker, "w", encoding="utf-8") as stream:
        stream.write(storage.now_iso())
    delays = [time.time() - moment for moment in (event_time(event) for event in events) if moment]
    storage.hook_log(session, "agenci-wybudzenie", f"{len(events)} zdarzeń (#" + ", #".join(str(event["nr"]) for event in events) + ")"
                     + (f"; od zdarzenia {max(delays):.2f} s" if delays else ""))
    return "\n".join(wakeup_line(event) for event in events)


def watch(session: str, alive: Callable[[], bool] = lambda: True, limit_s: float = 86400.0, period_s: float = WATCH_PERIOD_SECONDS,
          collect_s: float = COLLECT_SECONDS, interval_s: float | None = None) -> str:
    """Czeka na zdarzenia agentów sesji i zwraca komunikat wybudzenia.

    Pusty tekst oznacza brak powodu do czekania, inne czuwanie tej sesji, koniec sesji albo upływ limitu. Zdarzenia z okna `collect_s` łączą
    się w jedno wybudzenie, a dwa wybudzenia dzieli co najmniej `interval_s`."""
    interval_s = policy.wakeup_interval() if interval_s is None else interval_s
    directory = storage.session_dir(session)
    if not os.path.isdir(directory) or not policy.wakeups_enabled():
        return ""
    with open(os.path.join(directory, WATCH_LOCK), "a", encoding="utf-8") as lock:
        if not acquire_watch_lock(lock, alive, period_s):
            return ""
        memory, marker = WatchMemory(), os.path.join(directory, WAKEUP_MARKER)
        border = time.time() + limit_s
        while time.time() < border and alive():
            if pending_events(session, memory):
                deadline = max(time.time() + collect_s, last_wakeup(marker) + interval_s)
                while time.time() < deadline and alive():
                    time.sleep(min(period_s, max(deadline - time.time(), 0.01)))
                if not alive():
                    return ""
                events = receive_events(session)
                if events:
                    return wakeup_text(session, marker, events)
                memory = WatchMemory()
            time.sleep(period_s)
    return ""

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
