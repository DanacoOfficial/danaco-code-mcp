# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/recorder.py
# Responsibility:   Records a running pass into its run log: plan, unit start and end, findings, live state, progress line and stall detection.
# Dependencies:     danaco_git_test/runs.py, danaco_git_test/finding.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Zapis przebiegu na bieżąco. Jednostką pracy jest obszar; zdarzenia `plan`, `unit-start`, `finding`, `unit-end`, `heartbeat`, `stall`, `stall-kill`,
`stop` i `run-end` trafiają do `events.jsonl`, a `state.json` podaje jednostki wykonane z wszystkich, ustalenia według reguły, bieżący krok i czas.
Plik `tests.jsonl` z wynikiem każdego testu (`test_events`) nadzorca czyta na bieżąco: pole `tests` stanu liczy testy zaplanowane i wykonane,
każdy niezaliczony test daje zdarzenie `test-result`, a nowe wyniki odnawiają aktywność jednostki.

Nadzorca w osobnym wątku co `heartbeat` sekund porównuje czas od ostatniego zdarzenia z przyrostem czasu procesora programów potomnych przebiegu
(odczyt `/proc`). Gdy przez `stall_seconds` nie ma ani zdarzenia, ani przyrostu, zapisuje zdarzenie `stall`; po `kill_seconds` wysyła SIGTERM programom
potomnym, a jednostka dostaje ustalenie `engine.step-stalled`. Poza Linuksem nadzorca opiera się tylko na zdarzeniach."""
from __future__ import annotations

import os
import signal
import sys
import threading
import time
from collections import Counter
from collections.abc import Callable

from danaco_git_test import runs, test_events
from danaco_git_test.finding import FAIL, AreaResult, Finding

HEARTBEAT_SECONDS = 5.0
STATE_INTERVAL_SECONDS = 2.0


def _process_table() -> dict[int, tuple[int, int]]:
    """Zwraca procesy systemu jako mapę pid na (pid rodzica, czas procesora w taktach); bez `/proc` zwraca pustą mapę."""
    table: dict[int, tuple[int, int]] = {}
    if not os.path.isdir("/proc"):
        return table
    for name in os.listdir("/proc"):
        if not name.isdigit():
            continue
        try:
            with open(f"/proc/{name}/stat", encoding="utf-8", errors="replace") as stream:
                fields = stream.read().rsplit(")", 1)[1].split()
        except (OSError, IndexError):
            continue
        table[int(name)] = (int(fields[1]), int(fields[11]) + int(fields[12]))
    return table


def descendants(root_pid: int, table: dict[int, tuple[int, int]] | None = None) -> dict[int, int]:
    """Funkcja zwraca programy potomne procesu `root_pid` (wszystkie pokolenia) z ich czasem procesora w taktach."""
    table = _process_table() if table is None else table
    children: dict[int, list[int]] = {}
    for pid, (parent, _ticks) in table.items():
        children.setdefault(parent, []).append(pid)
    found: dict[int, int] = {}
    pending = list(children.get(root_pid, []))
    while pending:
        pid = pending.pop()
        if pid in found or pid == root_pid:
            continue
        found[pid] = table[pid][1]
        pending.extend(children.get(pid, []))
    return found


class Recorder:
    """Klasa Recorder zapisuje przebieg do dziennika `RunLog`, prowadzi stan, wiersz postępu i nadzorcę zawieszenia."""

    def __init__(self, log: runs.RunLog, header: dict, *, stall_seconds: int = 120, kill_seconds: int = 600, progress: Callable[[str], None] | None = None,
                 heartbeat: float = HEARTBEAT_SECONDS, cpu: Callable[[], dict[int, int]] | None = None, clock: Callable[[], float] = time.monotonic) -> None:
        """Tworzy zapis dla dziennika `log` ze stałymi polami stanu `header` (korzeń, commit, poziom, argumenty); `cpu` i `clock` podmieniają testy."""
        self.log = log
        self.clock = clock
        self.cpu = cpu or (lambda: descendants(os.getpid()))
        self.stall_seconds, self.kill_seconds, self.heartbeat = stall_seconds, kill_seconds, heartbeat
        self.progress = progress
        self.lock = threading.RLock()
        self.started = clock()
        self.last_activity = self.started
        self.last_cpu = 0
        self.last_state = 0.0
        self.stalled = False
        self.running: dict[str, str] = {}  # Jednostki w toku z czasem startu; przy wykonaniu równoległym jest ich kilka naraz.
        self.killed: set[str] = set()
        self.stopping = threading.Event()
        self.thread: threading.Thread | None = None
        self.rules: Counter[str] = Counter()
        self.carried: dict[str, list[AreaResult]] = {}  # Wyniki jednostek przeniesionych z poprzedniego przebiegu ustawia wznowienie przed planem.
        self.tests = test_events.TestTally(log.path("tests.jsonl"), skip_existing=True)
        self.state = {**header, "id": log.id, "pid": os.getpid(), "host": os.uname().nodename, "status": "running", "started": runs.now(),
                      "units": {"total": 0, "done": 0, "failed": 0, "pending": []}, "done_units": [], "current": {}, "findings": {"total": 0, "by_rule": {}},
                      "results": {}, "elapsed": 0.0, "tests": self.tests.snapshot()}

    def start(self) -> Recorder:
        """Zapisuje stan początkowy i uruchamia wątek nadzorcy; zwraca siebie."""
        self._save(force=True)
        self.thread = threading.Thread(target=self._watch, name="danaco-git-test-watch", daemon=True)
        self.thread.start()
        return self

    def close(self) -> None:
        """Zatrzymuje wątek nadzorcy."""
        self.stopping.set()
        if self.thread is not None:
            self.thread.join(timeout=self.heartbeat + 1)

    def plan(self, units: list[str]) -> None:
        """Zapisuje plan przebiegu: jednostki do wykonania i jednostki przeniesione z poprzedniego przebiegu (pole `carried`, wznowienie) wraz z ich wynikami."""
        units = [unit for unit in units if unit not in self.carried]
        with self.lock:
            self.state["units"] = {"total": len(units) + len(self.carried), "done": 0, "failed": 0, "pending": list(units)}
            self.state["done_units"] = []
            self.log.event("plan", units=list(units), carried=sorted(self.carried))
            for unit, results in self.carried.items():
                self._finish_unit(unit, results, carried=True)
            self._touch()
            self._save(force=True)

    def _current(self) -> dict:
        """Zwraca opis bieżącego kroku: jednostki w toku (pole `unit` łączy ich nazwy) i najwcześniejszy czas startu; bez jednostek pusty słownik."""
        if not self.running:
            return {}
        return {"unit": ", ".join(self.running), "units": list(self.running), "since": min(self.running.values())}

    def unit_start(self, unit: str) -> None:
        """Zapisuje początek jednostki `unit` i dopisuje ją do bieżącego kroku."""
        with self.lock:
            self.running[unit] = runs.now()
            self.killed.discard(unit)
            self.state["current"] = self._current()
            self.log.event("unit-start", unit=unit)
            self._touch()
            self._save(force=True)

    def unit_end(self, unit: str, results: list[AreaResult]) -> list[AreaResult]:
        """Zapisuje koniec jednostki z jej ustaleniami; jednostka przerwana przez nadzorcę dostaje ustalenie `engine.step-stalled`. Zwraca wyniki jednostki."""
        with self.lock:
            self.poll_tests()
            if unit in self.killed:
                self.killed.discard(unit)
                finding = Finding("engine.step-stalled", ".", 1, 1, f"jednostka {unit} nie robiła postępu przez {self.kill_seconds} s i została przerwana",
                                  "sprawdź program jednostki (pętla, oczekiwanie na wejście, blokada) albo zwiększ DANACO_CODE_MCP_GIT_TEST_STALL_KILL_SECONDS", unit)
                results = [*results, AreaResult(unit, f"{unit}: zawieszenie", FAIL, 0.0, [finding.render()], [finding])]
            self._finish_unit(unit, results, carried=False)
            self.running.pop(unit, None)
            self.state["current"] = self._current()
            self._touch()
            self._save(force=True)
            return results

    def unit_interrupted(self, unit: str, reason: str) -> None:
        """Zapisuje jednostkę przerwaną na prośbę o zatrzymanie: jednostka zostaje niewykonana, więc wznowienie wykona ją ponownie."""
        with self.lock:
            self.running.pop(unit, None)
            self.state["current"] = self._current()
            self.log.event("unit-interrupted", unit=unit, reason=reason)
            self._touch()
            self._save(force=True)

    def _finish_unit(self, unit: str, results: list[AreaResult], carried: bool) -> None:
        """Dolicza jednostkę do wykonanych, zapisuje jej ustalenia i wyniki w stanie i dzienniku."""
        units = self.state["units"]
        if unit in units["pending"]:
            units["pending"].remove(unit)
        units["done"] += 1
        failed = any(result.failed() for result in results)
        units["failed"] += int(failed)
        self.state["done_units"].append(unit)
        self.state["results"][unit] = [runs.result_to_dict(result) for result in results]
        for result in results:
            for item in result.findings:
                self.rules[item.rule] += 1
                if not carried:
                    self.log.finding(unit, item)
        self.state["findings"] = {"total": sum(self.rules.values()), "by_rule": dict(self.rules.most_common())}
        self.log.event("unit-end", unit=unit, carried=carried, failed=failed, findings=sum(len(result.findings) for result in results),
                       statuses=[result.status for result in results])

    def requeue(self, units: list[str], changed: list[str]) -> None:
        """Zapisuje nowy commit w trakcie przebiegu: jednostki `units` wracają do niewykonanych, a ich wyniki i ustalenia przestają się liczyć."""
        with self.lock:
            state = self.state
            for unit in units:
                if unit in state["done_units"]:
                    state["done_units"].remove(unit)
                    state["units"]["done"] -= 1
                state["results"].pop(unit, None)
                if unit not in state["units"]["pending"]:
                    state["units"]["pending"].append(unit)
            self.rules = Counter(item["rule"] for entries in state["results"].values() for entry in entries for item in entry["findings"])
            state["units"]["failed"] = sum(1 for entries in state["results"].values() if any(entry["status"] in ("fail", "missing") for entry in entries))
            state["findings"] = {"total": sum(self.rules.values()), "by_rule": dict(self.rules.most_common())}
            self.log.event("commit", requeued=list(units), changed=changed[:200], changed_total=len(changed))
            self._touch()
            self._save(force=True)

    def stop_requested(self) -> bool:
        """Zwraca prawdę, gdy zapisano prośbę o zatrzymanie przebiegu."""
        return self.log.stop_requested()

    def finish(self, status: str, report: dict) -> None:
        """Zapisuje koniec przebiegu ze statusem (`passed`, `failed`, `stopped`, `error`) i raportem; przy zatrzymaniu raport jest częściowy."""
        self.close()
        with self.lock:
            self.state["status"] = status
            self.state["current"] = {}
            self.log.write_report({**report, "run_id": self.log.id, "partial": status == "stopped"})
            self.log.event("stop" if status == "stopped" else "run-end", status=status, pending=list(self.state["units"]["pending"]))
            self._save(force=True)

    def poll_tests(self) -> None:
        """Czyta nowe wyniki testów: niezaliczone zapisuje jako zdarzenia `test-result`, a każdy przyrost odnawia aktywność."""
        with self.lock:
            before = self.tests.offset
            for record in self.tests.poll():
                self.log.event("test-result", unit=self.state["current"].get("unit", ""), test=record.get("test", ""), outcome=record.get("outcome", ""))
            if self.tests.offset != before:
                self.state["tests"] = self.tests.snapshot()
                self._touch()

    def _touch(self) -> None:
        """Odnotowuje aktywność przebiegu (zdarzenie) i kasuje znacznik zawieszenia."""
        self.last_activity = self.clock()
        self.stalled = False

    def _save(self, force: bool = False) -> None:
        """Zapisuje stan (najczęściej co STATE_INTERVAL_SECONDS, chyba że `force`) i wypisuje wiersz postępu."""
        moment = self.clock()
        if not force and moment - self.last_state < STATE_INTERVAL_SECONDS:
            return
        self.last_state = moment
        self.state["elapsed"] = round(moment - self.started, 1)
        self.log.write_state(self.state)
        if self.progress is not None:
            self.progress(progress_line(self.state))

    def check(self) -> None:
        """Wykonuje jeden krok nadzorcy: przyrost czasu procesora albo zdarzenie odnawia aktywność; brak obu ponad progi daje `stall` i `stall-kill`."""
        with self.lock:
            self.poll_tests()
            if not self.state["current"]:
                self._touch()
                return
            ticks = self.cpu()
            total = sum(ticks.values())
            if total != self.last_cpu:
                self.last_cpu = total
                self._touch()
            idle = self.clock() - self.last_activity
            unit = self.state["current"].get("unit", "")
            if idle >= self.stall_seconds and not self.stalled:
                self.stalled = True
                self.log.event("stall", unit=unit, idle=round(idle, 1), pids=sorted(ticks))
            if idle >= self.kill_seconds and not self.running.keys() <= self.killed:
                self.killed.update(self.running)
                for pid in ticks:
                    try:
                        os.kill(pid, signal.SIGTERM)
                    except OSError:
                        continue
                self.log.event("stall-kill", unit=unit, idle=round(idle, 1), pids=sorted(ticks))
            self.state["current"]["idle"] = round(idle, 1)
            self.log.event("heartbeat", unit=unit, idle=round(idle, 1), cpu_ticks=total)
            self._save()

    def _watch(self) -> None:
        """Wątek nadzorcy wykonuje krok `check` co `heartbeat` sekund, dopóki przebieg go nie zatrzyma."""
        while not self.stopping.wait(self.heartbeat):
            try:
                self.check()
            except (OSError, runs.RunError) as error:
                print(f"danaco-git-test: nadzorca przebiegu: {error}", file=sys.stderr)


def progress_line(state: dict) -> str:
    """Funkcja zwraca jeden wiersz postępu: jednostki wykonane z wszystkich, niezaliczone, ustalenia, bieżący krok i czas."""
    units = state.get("units", {})
    current = state.get("current", {})
    step = current.get("unit", "-")
    if current.get("idle", 0) >= 30:
        step += f" (bez postępu {current['idle']:.0f} s)"
    tests = state.get("tests") or {}
    counted = f"testy {tests.get('done', 0)}/{tests.get('planned') or '?'} (niezaliczone {tests.get('failed', 0)}), " if tests.get("done") or tests.get("planned") else ""
    return (f"[{state.get('id', '')}] jednostki {units.get('done', 0)}/{units.get('total', 0)}, niezaliczone {units.get('failed', 0)}, {counted}"
            f"ustalenia {state.get('findings', {}).get('total', 0)}, krok {step}, czas {state.get('elapsed', 0.0):.0f} s")

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
