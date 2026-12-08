# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/runs.py
# Responsibility:   Run log storage: the run directory with events, state, findings and report files, listing, retention and the stop request.
# Dependencies:     danaco_git_test/settings.py, danaco_git_test/finding.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Dziennik przebiegu: katalog `<RUNS_DIR>/<id>/` z plikami `events.jsonl` (zdarzenia w kolejności), `state.json` (stan bieżący: jednostki, ustalenia,
krok, czas), `findings.jsonl` (ustalenia w chwili wykrycia), `report.json` (raport końcowy albo częściowy) i `stop` (prośba o zatrzymanie).

Pliki są zapisywane tak, żeby drugi proces mógł je czytać w trakcie przebiegu: wiersze JSONL są dopisywane w całości, a `state.json` i `report.json`
podmieniane atomowo. Identyfikator przebiegu ma postać `RRRRMMDD-GGMMSSmmm-xxxx` (czas UTC z milisekundami i cztery znaki losowe)."""
from __future__ import annotations

import json
import os
import secrets
import shutil
import time
from datetime import datetime, timezone

from danaco_git_test import settings
from danaco_git_test.finding import AreaResult, Finding

EVENTS, STATE, FINDINGS, REPORT, STOP = "events.jsonl", "state.json", "findings.jsonl", "report.json", "stop"
FINISHED = ("passed", "failed", "stopped", "error")
DEFAULT_KEEP = 20


class RunError(ValueError):
    """Wyjątek RunError oznacza nieznany identyfikator przebiegu albo uszkodzony dziennik; komunikat podaje identyfikator i katalog dzienników."""


def now() -> str:
    """Funkcja zwraca bieżący czas UTC w formacie ISO 8601 z dokładnością do milisekund."""
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def new_id() -> str:
    """Funkcja zwraca nowy identyfikator przebiegu: czas UTC z milisekundami i cztery znaki szesnastkowe; kolejność nazw jest kolejnością startu."""
    moment = datetime.now(timezone.utc)
    return moment.strftime("%Y%m%d-%H%M%S") + f"{moment.microsecond // 1000:03d}-" + secrets.token_hex(2)


def _write_atomic(path: str, text: str) -> None:
    """Zapisuje tekst do pliku przez plik tymczasowy w tym samym katalogu i podmianę nazwy."""
    temporary = f"{path}.{os.getpid()}.tmp"
    with open(temporary, "w", encoding="utf-8") as stream:
        stream.write(text)
    os.replace(temporary, path)


def result_to_dict(result: AreaResult) -> dict:
    """Funkcja zwraca wynik obszaru jako słownik z ustaleniami w postaci `Finding.to_dict`."""
    return {"area": result.area, "name": result.name, "status": result.status, "seconds": round(result.seconds, 3), "detail": list(result.detail),
            "findings": [item.to_dict() for item in result.findings]}


def result_from_dict(data: dict) -> AreaResult:
    """Funkcja odtwarza wynik obszaru ze słownika zapisanego przez `result_to_dict`."""
    findings = [Finding(**{**item, "stack": tuple(item.get("stack", ()))}) for item in data.get("findings", [])]
    return AreaResult(data["area"], data["name"], data["status"], float(data.get("seconds", 0.0)), list(data.get("detail", [])), findings)


class RunLog:
    """Klasa RunLog daje dostęp do katalogu jednego przebiegu: dopisywanie zdarzeń i ustaleń, zapis i odczyt stanu, raportu i prośby o zatrzymanie."""

    def __init__(self, directory: str) -> None:
        """Tworzy obiekt dla istniejącego katalogu przebiegu `directory`; identyfikatorem jest nazwa katalogu."""
        self.directory = directory
        self.id = os.path.basename(directory)

    def path(self, name: str) -> str:
        """Zwraca ścieżkę pliku dziennika o nazwie `name`."""
        return os.path.join(self.directory, name)

    @classmethod
    def create(cls, base: str | None = None, keep: int | None = None) -> RunLog:
        """Zakłada katalog nowego przebiegu w `base` (domyślnie katalog z ustawień) i usuwa najstarsze dzienniki ponad limit `keep`."""
        base = base or settings.runs_directory()
        os.makedirs(base, exist_ok=True)
        prune(base, (keep or settings.integer("RUNS_KEEP", DEFAULT_KEEP, 1, 10000)) - 1)
        directory = os.path.join(base, new_id())
        os.makedirs(directory)
        return cls(directory)

    @classmethod
    def open(cls, run_id: str, base: str | None = None) -> RunLog:
        """Otwiera dziennik przebiegu `run_id`; pusty identyfikator oznacza najnowszy przebieg, a brak dziennika to RunError."""
        base = base or settings.runs_directory()
        if not run_id:
            listed = list_ids(base)
            if not listed:
                raise RunError(f"brak przebiegów w katalogu {base}")
            run_id = listed[0]
        directory = os.path.join(base, os.path.basename(run_id))
        if not os.path.isfile(os.path.join(directory, STATE)):
            raise RunError(f"przebieg {run_id} nie istnieje w katalogu {base}")
        return cls(directory)

    def append(self, name: str, record: dict) -> None:
        """Dopisuje rekord JSON jako jeden wiersz pliku `name`."""
        with open(self.path(name), "a", encoding="utf-8") as stream:
            stream.write(json.dumps(record, ensure_ascii=False) + "\n")

    def event(self, kind: str, **data: object) -> dict:
        """Dopisuje zdarzenie rodzaju `kind` z czasem i danymi do `events.jsonl` i zwraca zapisany rekord."""
        record = {"time": now(), "kind": kind, **data}
        self.append(EVENTS, record)
        return record

    def finding(self, unit: str, item: Finding) -> None:
        """Dopisuje ustalenie jednostki `unit` do `findings.jsonl`."""
        self.append(FINDINGS, {"time": now(), "unit": unit, **item.to_dict()})

    def write_state(self, state: dict) -> None:
        """Zapisuje stan przebiegu atomowo z polem `updated`."""
        _write_atomic(self.path(STATE), json.dumps({**state, "updated": now()}, ensure_ascii=False, indent=2))

    def write_report(self, report: dict) -> None:
        """Zapisuje raport przebiegu (końcowy albo częściowy) atomowo."""
        _write_atomic(self.path(REPORT), json.dumps(report, ensure_ascii=False, indent=2))

    def _read_json(self, name: str) -> dict:
        """Zwraca zawartość pliku JSON dziennika; brak pliku daje pusty słownik, a plik uszkodzony RunError."""
        try:
            with open(self.path(name), encoding="utf-8") as stream:
                return json.load(stream)
        except FileNotFoundError:
            return {}
        except ValueError as error:
            raise RunError(f"plik {self.path(name)} jest uszkodzony: {error}") from None

    def state(self) -> dict:
        """Zwraca stan przebiegu z `state.json`."""
        return self._read_json(STATE)

    def report(self) -> dict:
        """Zwraca raport przebiegu z `report.json` (pusty słownik, gdy raportu jeszcze nie ma)."""
        return self._read_json(REPORT)

    def _lines(self, name: str) -> list[dict]:
        """Zwraca rekordy pliku JSONL; niepełny ostatni wiersz (zapis w toku) jest pomijany."""
        try:
            with open(self.path(name), encoding="utf-8") as stream:
                rows = stream.read().splitlines()
        except FileNotFoundError:
            return []
        records = []
        for row in rows:
            try:
                records.append(json.loads(row))
            except ValueError:
                continue
        return records

    def events(self) -> list[dict]:
        """Zwraca zdarzenia przebiegu w kolejności zapisu."""
        return self._lines(EVENTS)

    def findings(self) -> list[dict]:
        """Zwraca ustalenia przebiegu w kolejności wykrycia."""
        return self._lines(FINDINGS)

    def request_stop(self) -> None:
        """Zapisuje prośbę o zatrzymanie; przebieg kończy bieżącą jednostkę i zapisuje punkt kontrolny."""
        _write_atomic(self.path(STOP), now() + "\n")

    def stop_requested(self) -> bool:
        """Zwraca prawdę, gdy istnieje prośba o zatrzymanie."""
        return os.path.exists(self.path(STOP))

    def clear_stop(self) -> None:
        """Usuwa prośbę o zatrzymanie przed wznowieniem przebiegu."""
        if self.stop_requested():
            os.remove(self.path(STOP))


def list_ids(base: str | None = None) -> list[str]:
    """Funkcja zwraca identyfikatory przebiegów od najnowszego (kolejność nazw, bo nazwa zaczyna się od czasu UTC)."""
    base = base or settings.runs_directory()
    if not os.path.isdir(base):
        return []
    return sorted((name for name in os.listdir(base) if os.path.isfile(os.path.join(base, name, STATE))), reverse=True)


def prune(base: str, keep: int) -> list[str]:
    """Funkcja usuwa dzienniki zakończonych przebiegów ponad `keep` najnowszych i zwraca usunięte identyfikatory; przebiegi w toku zostają."""
    removed = []
    for run_id in list_ids(base)[max(keep, 0):]:
        log = RunLog(os.path.join(base, run_id))
        try:
            finished = log.state().get("status") in FINISHED or not alive(log.state())
        except RunError:
            finished = True
        if finished:
            shutil.rmtree(log.directory, ignore_errors=True)
            removed.append(run_id)
    return removed


def alive(state: dict) -> bool:
    """Funkcja zwraca prawdę, gdy proces przebiegu zapisany w stanie (`pid` na tym samym hoście) nadal działa."""
    pid = state.get("pid")
    if not isinstance(pid, int) or state.get("host") != os.uname().nodename:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def summary(state: dict) -> dict:
    """Funkcja zwraca skrót stanu do wykazu przebiegów: identyfikator, status, poziom, commit, jednostki, ustalenia i czas trwania."""
    units = state.get("units", {})
    status = state.get("status", "")
    if status == "running" and not alive(state):
        status = "lost"
    return {"id": state.get("id", ""), "status": status, "label": state.get("label", ""), "root": state.get("root", ""), "commit": state.get("commit", "")[:12],
            "units": f"{units.get('done', 0)}/{units.get('total', 0)}", "findings": state.get("findings", {}).get("total", 0),
            "started": state.get("started", ""), "elapsed": state.get("elapsed", 0.0)}


def elapsed_since(started: float) -> float:
    """Funkcja zwraca sekundy od chwili `started` (time.monotonic) zaokrąglone do dziesiątych."""
    return round(time.monotonic() - started, 1)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
