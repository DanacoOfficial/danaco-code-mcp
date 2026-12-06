# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/agents/src/danaco_agents/runner.py
# Responsibility:   Runs the background process of an agent: starts Danaco Code CLI of the agent profile through the launcher, passes mailbox messages, records the run and the state, stops on budget, runtime or the stop marker.
# Dependencies:     services/agents/src/danaco_agents/workspace.py, services/agents/src/danaco_agents/messages.py, services/agents/src/danaco_agents/storage.py, services/agents/src/danaco_agents/views.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Proces w tle agenta (`danaco-agents runner <katalog agenta>`).

Jedyna droga do modelu to launcher Danaco Code CLI (profil agenta, brama API, rola background z zakresu procesu); moduł `gateway_runner`
hooka trybów pracy buduje wiersz polecenia i środowisko launchera. Proces w tle jest jedynym pisarzem `agent.json` w czasie pracy agenta."""
from __future__ import annotations

import contextlib
import fcntl
import glob
import json
import os
import subprocess
import sys
import threading
import time
import types

from danaco_agents import events, messages, policy, registry, settings, storage, views, workspace

READ_INTERVAL_S = 0.4
EXIT_WAIT_S = 20
LAST_MESSAGE_WAIT_S = 0.7


class AgentRun:
    """Klasa prowadzi jedno uruchomienie procesu Danaco Code CLI agenta z wiadomościami ze skrzynki."""

    def __init__(self, directory: str, data: dict, agents_config: dict) -> None:
        """Zapisuje katalog, stan i konfigurację agenta oraz zeruje liczniki przebiegu."""
        self.directory, self.data, self.agents_config = directory, data, agents_config
        self.last_event = time.time()
        self.turn_result: dict | None = None
        self.had_result = False
        self.events = 0
        self.stdin_closed = False
        self.stopped = False
        self.process: subprocess.Popen | None = None
        self.lock = threading.Lock()
        #: Pole przechowuje koszt poprzednich uruchomień, bo `total_cost_usd` Danaco Code CLI liczy tylko bieżący proces.
        self.base_cost = storage.agent_cost(data)

    def save(self, **changes: object) -> None:
        """Zmienia pola stanu agenta, zapisuje `agent.json` i odświeża wpis rejestru."""
        with self.lock:
            self.data.update(changes)
            storage.write_json(os.path.join(self.directory, "agent.json"), self.data)
            registry.sync(storage.registry_key(self.data), self.data)

    def mailbox_pending(self) -> bool:
        """Zwraca, czy w skrzynce leży nieprzekazana wiadomość."""
        return any(name.endswith(".json") for name in os.listdir(os.path.join(self.directory, "skrzynka")))

    def handle_event(self, event: dict) -> None:
        """Zapisuje skutek jednego zdarzenia strumienia: założenie sesji, ostatni krok albo wynik tury z kosztem."""
        kind = event.get("type")
        if kind == "system" and event.get("subtype") == "init":
            self.save(sesja_cli=event.get("session_id") or self.data.get("id"), sesja_zalozona=True)
        elif kind == "assistant":
            text = views.event_description(event, 200)
            if text:
                self.save(ostatni_krok=storage.truncate(text, 160), stan="pracuje")
        elif kind == "result":
            self.turn_result, self.had_result = event, True
            failed = bool(event.get("is_error"))
            self.save(wynik=str(event.get("result") or ""), tur=int(self.data.get("tur", 0)) + 1, koniec_tury_ts=time.time(),
                      stan="blad" if failed else "gotowy", blad=str(event.get("result") or "") if failed else "",
                      uzycie=event.get("usage"), koszt_usd=event.get("total_cost_usd"),
                      koszt_laczny_usd=round(self.base_cost + float(event.get("total_cost_usd") or 0), 6))

    def read_stream(self) -> None:
        """Czyta strumień stream-json procesu, dopisuje go do `przebieg.jsonl` i zapisuje skutki zdarzeń."""
        assert self.process is not None and self.process.stdout is not None
        with open(os.path.join(self.directory, "przebieg.jsonl"), "a", encoding="utf-8") as run_log:
            for line in self.process.stdout:
                run_log.write(line if line.endswith("\n") else line + "\n")
                run_log.flush()
                self.last_event = time.time()
                self.events += 1
                event = parse_event(line)
                if event is not None:
                    self.handle_event(event)

    def deliver_message(self, path: str, name: str) -> bool:
        """Przekazuje jedną wiadomość ze skrzynki na wejście procesu, zapisuje ją w przebiegu i oznacza jako odebraną."""
        message = storage.read_json(path)
        if not isinstance(message, dict) or not message:
            return False
        text = messages.message_text(self.data, message, name)
        payload = {"type": "user", "message": {"role": "user", "content": [{"type": "text", "text": text}]}}
        assert self.process is not None and self.process.stdin is not None
        self.process.stdin.write(json.dumps(payload, ensure_ascii=False) + "\n")
        self.process.stdin.flush()
        with open(os.path.join(self.directory, "przebieg.jsonl"), "a", encoding="utf-8") as run_log:
            run_log.write(json.dumps({**payload, "zrodlo": "skrzynka"}, ensure_ascii=False) + "\n")
        os.replace(path, path[: -len(".json")] + ".odebrane")
        return True

    def send_mailbox(self) -> int:
        """Przekazuje wiadomości ze skrzynki na wejście procesu i zwraca ich liczbę; nowa tura usuwa znacznik powiadomienia."""
        mailbox = os.path.join(self.directory, "skrzynka")
        delivered = 0
        for name in sorted(name for name in os.listdir(mailbox) if name.endswith(".json")):
            if self.deliver_message(os.path.join(mailbox, name), name):
                delivered += 1
                self.turn_result, self.last_event = None, time.time()
        if delivered:
            # Brak znacznika powiadomienia oznacza, że tura nie była jeszcze zgłoszona; nie ma czego usuwać.
            with contextlib.suppress(OSError):
                os.remove(os.path.join(self.directory, "powiadomiono"))
            self.save(stan="pracuje", koniec=None)
        return delivered

    def close_when_idle(self, idle_s: float) -> None:
        """Zamyka wejście procesu po zakończonej turze, bezczynności dłuższej niż `idle_s` i pustej skrzynce."""
        idle = time.time() - self.last_event > idle_s
        if self.had_result and self.turn_result is not None and idle and not self.mailbox_pending():
            self.stdin_closed = True
            assert self.process is not None and self.process.stdin is not None
            # Zamknięcie wejścia procesu, który już się zakończył, zgłasza błąd potoku; proces i tak nie czeka na dane.
            with contextlib.suppress(OSError):
                self.process.stdin.close()

    def supervise(self, deadline: float, idle_s: float) -> None:
        """Nadzoruje proces do jego końca: znacznik zatrzymania, limit czasu pracy, wiadomości ze skrzynki i zamknięcie po bezczynności."""
        assert self.process is not None
        stop_marker = os.path.join(self.directory, "zatrzymaj")
        while self.process.poll() is None:
            if os.path.exists(stop_marker) or time.time() > deadline:
                self.stopped = os.path.exists(stop_marker)
                self.process.terminate()
                return
            if not self.stdin_closed:
                try:
                    self.send_mailbox()
                except OSError:
                    return
                self.close_when_idle(idle_s)
            time.sleep(READ_INTERVAL_S)

    def run_process(self, command: list[str], environment: dict) -> tuple[int, str]:
        """Pracuje do zamknięcia wejścia przez bezczynność albo do zatrzymania i zwraca parę (kod wyjścia, stderr)."""
        errors_path = os.path.join(self.directory, "stderr.log")
        self.base_cost = storage.agent_cost(self.data)
        with open(errors_path, "w", encoding="utf-8") as errors:
            self.process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=errors, text=True, encoding="utf-8",
                                            errors="replace", env=environment, cwd=self.data.get("katalog_roboczy") or None, bufsize=1)
            self.save(pid_procesu=self.process.pid)
            reader = threading.Thread(target=self.read_stream, daemon=True)
            reader.start()
            deadline = time.time() + int(self.data.get("czas_pracy_s") or self.agents_config["czas_pracy_s"])
            idle_s = float(self.data.get("zamkniecie_po_bezczynnosci_s") or self.agents_config["zamkniecie_po_bezczynnosci_s"])
            self.supervise(deadline, idle_s)
            try:
                code = self.process.wait(timeout=EXIT_WAIT_S)
            except subprocess.TimeoutExpired:
                self.process.kill()
                code = self.process.wait()
            reader.join(timeout=5)
        with open(errors_path, encoding="utf-8", errors="replace") as errors:
            return code, errors.read()


def write_log(data: dict, **fields: object) -> None:
    """Dopisuje wiersz do dziennika uruchomień konta (bez tokenów) pod blokadą pliku."""
    path = os.path.join(storage.base_dir(), "dziennik.jsonl")
    line = {"czas": storage.now_iso(), "sesja": data["sesja"], "nr": data["nr"], "typ": data["typ"], "miejsce": data["miejsce"],
            "konto_systemowe": data["konto_systemowe"], "uid": data["uid"], "konto_modelu_sesji": data.get("konto_modelu_sesji"), **fields}
    with open(path, "a", encoding="utf-8") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        stream.write(json.dumps(line, ensure_ascii=False) + "\n")
    os.chmod(path, 0o600)


def budget_exhausted(run: AgentRun) -> bool:
    """Zatrzymuje agenta, którego koszt łączny osiągnął `budget_usd`, i zwraca, czy to nastąpiło (sprawdzenie przed każdym uruchomieniem)."""
    budget = float(run.data.get("budget_usd") or 0)
    spent = storage.agent_cost(run.data)
    if not budget or spent < budget:
        return False
    run.save(stan="zatrzymany", koniec=storage.now_iso(), powod_zatrzymania="budżet",
             blad=f"budżet: wydano {spent:.2f} z {budget:g} USD; agent zatrzymany przed wznowieniem")
    write_log(run.data, zdarzenie="budzet", koszt_usd=spent, budzet_usd=budget)
    return True


def team_command_line(command: list[str], data: dict) -> list[str]:
    """Zwraca wiersz polecenia z flagami parametrów agenta: wysiłek, limit tur i pozostały budżet tego uruchomienia."""
    flags = {**workspace.RUNNER_FLAGS, **(workspace.roles_config().get("runner_flags") or {})}
    command = list(command)
    if data.get("effort"):
        command = workspace.set_flag(command, flags.get("effort", ""), str(data["effort"]))
    if data.get("max_turns"):
        command = workspace.set_flag(command, flags.get("max_turns", ""), str(int(data["max_turns"])))
    if data.get("budget_usd"):
        remaining = max(float(data["budget_usd"]) - storage.agent_cost(data), 0.01)
        command = workspace.set_flag(command, flags.get("budget_usd", ""), f"{remaining:.2f}")
    return command


def account_variables(data: dict) -> dict[str, str]:
    """Zwraca zasady pliku konta dla procesu agenta: wyłącznie nazwy czytane przez hook w procesie agenta w tle."""
    snapshot = data.get("zmienne_konta") if isinstance(data.get("zmienne_konta"), dict) else {}
    allowed = set(settings.BACKGROUND_HOOK_NAMES.values())
    return {key: str(value) for key, value in (snapshot or {}).items() if key in allowed}


def background_environment(data: dict) -> dict[str, str]:
    """Zwraca zmienne procesu agenta przekazywane launcherowi.

    Zmienne obejmują zasady konta, numer, blokady, stan sesji zlecającej, głębokość, zakres zapisu, klucz kanału i zmienne orkiestracji."""
    depth = int(data.get("depth") or 1)
    environment = {**account_variables(data), "DANACO_SUBAGENT": "1", "DANACO_SUBAGENT_NUMBER": str(data["nr"]),
                   "DANACO_WORK_DEFAULT_LOCKS": data.get("blokady", ""), "DANACO_MODEL_ACCOUNT": "gateway",
                   "DANACO_PARENT_STATE": data.get("stan_zlecajacej") or "", policy.DEPTH_VARIABLE: str(depth),
                   policy.AGENTS_ALLOWED_VARIABLE: "1" if depth < int(data.get("max_depth") or policy.DEFAULT_MAX_DEPTH) else "0"}
    if data.get("typ") == "orkiestrator":
        environment.update(data.get("srodowisko_orkiestratora") or {})
    if data.get("write_scope"):
        environment["DANACO_WRITE_SCOPE"] = json.dumps(data["write_scope"], ensure_ascii=False)
    if data.get("channel_key"):
        environment["DANACO_SUBAGENT_CHANNEL_KEY"] = data["channel_key"]
    return {key: str(value) for key, value in environment.items()}


def parse_event(line: str) -> dict | None:
    """Zwraca zdarzenie stream-json z wiersza wyjścia procesu albo None dla wiersza, który nie jest obiektem JSON (komunikaty launchera)."""
    try:
        event = json.loads(line)
    except ValueError:
        return None
    return event if isinstance(event, dict) else None


def parent_agent(session: str) -> tuple[str, int] | None:
    """Zwraca parę (sesja zlecająca, numer) agenta w tle konta, którego sesją Danaco Code CLI jest `session`; None dla agenta głównego."""
    if not session:
        return None
    for path in glob.glob(os.path.join(storage.base_dir(), "*", "[0-9][0-9][0-9]", "agent.json")):
        data = storage.read_dict(path) or {}
        if session in (data.get("sesja_cli"), data.get("id")) and data.get("sesja") and data.get("nr"):
            return str(data["sesja"]), int(data["nr"])
    return None


def notify_parent(directory: str) -> None:
    """Wysyła zdarzenie końca tury do skrzynki agenta nadrzędnego (gdy agent ma rodzica); błąd nie zmienia stanu agenta."""
    try:
        data = storage.read_dict(os.path.join(directory, "agent.json")) or {}
        parent = parent_agent(str(data.get("sesja") or ""))
        if parent:
            text = events.wakeup_line({"dane": data, "nr": data["nr"], "rodzaj": "koniec"})
            messages.send(parent[0], parent[1], text, sender=f"agent w tle #{data['nr']}")
    except Exception as error:  # noqa: BLE001 - powiadomienie rodzica nie zmienia wyniku agenta
        print(f"powiadomienie agenta nadrzędnego nie powiodło się: {error!r}", file=sys.stderr)


def run_turn(run: AgentRun, gateway: types.ModuleType) -> None:
    """Wykonuje jedno uruchomienie Danaco Code CLI agenta (start albo wznowienie) i zgłasza RuntimeError, gdy launcher albo brama API zawiodą."""
    data = run.data
    resumed = bool(data.get("sesja_zalozona"))
    arguments = team_command_line(["--resume", data["sesja_cli"]] if resumed else ["--session-id", data["id"]], data)
    command = gateway.profile_command(data["miejsce"], run.agents_config, data["model"], arguments, background_environment=background_environment(data))
    run.save(konto_modelu="gateway", stan="pracuje")
    run.had_result, run.turn_result, run.stdin_closed = False, None, False
    code, errors = run.run_process(command, gateway.launcher_environment())
    write_log(data, zdarzenie="przebieg", konto_modelu="gateway", wyklucz=data.get("konto_modelu_sesji"), wznowienie=resumed,
              pid_procesu=data.get("pid_procesu"), kod=code, pid_runnera=os.getpid(), kolejnosc_prob=["gateway"])
    if run.stopped:
        return
    refused = gateway.launcher_refusal("" if not run.had_result and not run.events else "x", code, errors)
    if refused is not None:
        raise RuntimeError(f"launcher odmówił uruchomienia profilu {data['miejsce']}: {refused}")
    kind = gateway.error_kind(types.SimpleNamespace(returncode=code, stderr=errors, stdout=json.dumps(run.turn_result) if run.turn_result else ""))
    if kind is not None or not (code == 0 or run.had_result):
        raise RuntimeError(f"brama API nie obsłużyła żądania procesu w tle ({kind or f'kod {code}'})")


def run(directory: str) -> int:
    """Prowadzi agenta do końca tury: kolejne uruchomienia, dopóki skrzynka ma wiadomości; zwraca kod wyjścia procesu w tle."""
    agents_config = policy.load_config()
    data = storage.read_json(os.path.join(directory, "agent.json"))
    if not isinstance(data, dict) or not data:
        print(f"brak {directory}/agent.json", file=sys.stderr)
        return 2
    data["pid_runnera"] = os.getpid()
    agent_run = AgentRun(directory, data, agents_config)
    agent_run.save(stan="uruchamianie", koniec=None, blad="")
    if not data.get("channel_key"):
        agent_run.save(channel_key=messages.new_channel_key())
    try:
        gateway = storage.hook_module("gateway_runner")
        while agent_run.mailbox_pending():
            if budget_exhausted(agent_run):
                return 0
            run_turn(agent_run, gateway)
            if agent_run.stopped:
                agent_run.save(stan="zatrzymany", koniec=storage.now_iso())
                return 0
            if not agent_run.mailbox_pending():
                agent_run.save(koniec=storage.now_iso())
                time.sleep(LAST_MESSAGE_WAIT_S)
        notify_parent(directory)
        return 0
    except Exception as error:  # noqa: BLE001 - każdy błąd kończy agenta stanem „błąd” z przyczyną
        agent_run.save(stan="blad", blad=storage.truncate(f"{error.__class__.__name__}: {error}", 500), koniec=storage.now_iso())
        write_log(agent_run.data, zdarzenie="blad", blad=storage.truncate(str(error), 300))
        notify_parent(directory)
        return 1

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
