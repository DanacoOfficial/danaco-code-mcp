# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/scheduler.py
# Responsibility:   Runs the units of a pass in parallel threads with a limit, stop on request, requeue after a new commit and results in plan order.
# Dependencies:     danaco_git_test/follow.py, danaco_git_test/finding.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Harmonogram jednostek przebiegu. Najwyżej `jobs` obszarów działa naraz w wątkach (programy kontroli są osobnymi procesami, więc wątki
nie ograniczają równoległości), a każdy wątek dostaje kopię zmiennych kontekstu przebiegu (katalog tymczasowy, plik zdarzeń testów, pamięć
podręczna). Zapis przebiegu (`Recorder`) i podążanie za commitami działają wyłącznie w wątku wywołującym. Prośba o zatrzymanie wstrzymuje
uruchamianie nowych jednostek, a jednostki w toku kończą się normalnie albo zgłaszają UnitInterrupted i zostają niewykonane. Wyniki są ułożone
w kolejności planu niezależnie od kolejności zakończenia."""
from __future__ import annotations

import contextvars
from collections.abc import Callable
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from typing import TYPE_CHECKING

from danaco_git_test import follow
from danaco_git_test.finding import AreaResult

if TYPE_CHECKING:
    from danaco_git_test.recorder import Recorder

RunOne = Callable[[object], list[AreaResult]]


class UnitInterrupted(Exception):
    """Wyjątek UnitInterrupted zgłasza jednostka przerwana na prośbę o zatrzymanie (na przykład anulowany przebieg workflow); jednostka zostaje niewykonana."""


def requeue(done: list, queue: list, results: list[AreaResult], changed: list[str], recorder: Recorder | None) -> None:
    """Funkcja przenosi do kolejki wykonane obszary, których wejście obejmuje zmienione pliki nowego commita, i usuwa ich dotychczasowe wyniki."""
    again = [area for area in done if follow.affected(area, changed)]
    identifiers = {area.id for area in again}
    results[:] = [result for result in results if result.area not in identifiers]
    done[:] = [area for area in done if area.id not in identifiers]
    queue.extend(area for area in again if area not in queue)
    if recorder is not None:
        recorder.requeue(sorted(identifiers), changed)


class Scheduler:
    """Klasa Scheduler wykonuje kolejkę obszarów z limitem równoległości i dopisuje ich wyniki do listy wyników przebiegu."""

    def __init__(self, run_one: RunOne, results: list[AreaResult], recorder: Recorder | None, advance: Callable[[], list[str] | None] | None, jobs: int) -> None:
        """Tworzy harmonogram: `run_one` wykonuje obszar w wątku, `advance` zwraca pliki nowego commita, `jobs` ogranicza liczbę jednostek naraz."""
        self.run_one, self.results, self.recorder, self.advance = run_one, results, recorder, advance
        self.jobs = max(1, jobs)
        self.queue: list = []
        self.done: list = []
        self.running: dict[Future, object] = {}

    def stopped(self) -> bool:
        """Zwraca prawdę, gdy zapis przebiegu ma prośbę o zatrzymanie."""
        return self.recorder is not None and self.recorder.stop_requested()

    def _submit(self, pool: ThreadPoolExecutor) -> None:
        """Uruchamia kolejne obszary z kolejki, dopóki jest wolne miejsce i nie ma prośby o zatrzymanie."""
        while self.queue and len(self.running) < self.jobs and not self.stopped():
            area = self.queue.pop(0)
            if self.recorder is not None:
                self.recorder.unit_start(area.id)
            self.running[pool.submit(contextvars.copy_context().run, self.run_one, area)] = area

    def _finish(self, future: Future) -> None:
        """Zapisuje wynik zakończonej jednostki i po nowym commicie przenosi do kolejki obszary dotknięte zmianą."""
        area = self.running.pop(future)
        try:
            unit_results = future.result()
        except UnitInterrupted as interrupted:
            if self.recorder is not None:
                self.recorder.unit_interrupted(area.id, str(interrupted))
            return
        if self.recorder is not None:
            unit_results = self.recorder.unit_end(area.id, unit_results)
        self.results.extend(unit_results)
        self.done.append(area)
        changed = self.advance() if self.advance is not None else None
        if changed:
            requeue(self.done, self.queue, self.results, changed, self.recorder)

    def run(self, selected: list) -> None:
        """Wykonuje obszary `selected` i układa wyniki w kolejności planu (wyniki spoza planu na końcu)."""
        order = {area.id: index for index, area in enumerate(selected)}
        self.queue = list(selected)
        with ThreadPoolExecutor(max_workers=self.jobs, thread_name_prefix="danaco-git-test-unit") as pool:
            self._submit(pool)
            while self.running:
                finished, _pending = wait(self.running, return_when=FIRST_COMPLETED)
                for future in sorted(finished, key=lambda item: order.get(self.running[item].id, len(order))):
                    self._finish(future)
                self._submit(pool)
        self.results.sort(key=lambda result: order.get(result.area, len(order)))

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
