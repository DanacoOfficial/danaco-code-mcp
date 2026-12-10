# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/test_events.py
# Responsibility:   Live results of single tests: the tests.jsonl channel, readers of go test -json, cargo test and cargo nextest lines, the pytest and vitest options and the counter.
# Dependencies:     danaco_git_test/settings.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Wynik każdego testu na żywo. Programy testów zapisują rekordy do pliku `tests.jsonl` przebiegu (zmienna `DANACO_CODE_MCP_GIT_TEST_TEST_EVENTS_FILE`):

- `{"kind": "planned", "source": S, "count": N}` — liczba testów znana po zebraniu (pytest, vitest, `running N tests` w cargo);
- `{"kind": "result", "source": S, "test": T, "outcome": "passed" | "failed" | "skipped"}` — wynik jednego testu (pytest, vitest, `go test -json`);
- `{"kind": "summary", "source": S, "passed": P, "failed": F, "skipped": K}` — wynik programu testów cargo (`test result:`).

pytest dostaje plugin `danaco_git_test_pytest` z katalogu `plugins`, vitest reporter `vitest_events.mjs`; wyjście `go test -json`, `cargo test`
i `cargo nextest run --message-format libtest-json-plus` przetwarzają czytniki wierszy tego modułu. `TestTally` czyta przyrost pliku i liczy testy zaplanowane, zaliczone, niezaliczone i pominięte."""
from __future__ import annotations

import json
import os
import re
from collections.abc import Callable

from danaco_git_test import settings

PLUGIN_DIRECTORY = os.path.join(os.path.dirname(os.path.abspath(__file__)), "plugins")
PYTEST_PLUGIN = "danaco_git_test_pytest"
VITEST_REPORTER = os.path.join(PLUGIN_DIRECTORY, "vitest_events.mjs")
OUTCOMES = ("passed", "failed", "skipped")
FAILED_NAMES_KEPT = 20
CARGO_RUNNING = re.compile(r"^running (\d+) tests?$")
CARGO_RESULT = re.compile(r"^test result: \w+\. (\d+) passed; (\d+) failed; (\d+) ignored")
GO_OUTCOMES = {"pass": "passed", "fail": "failed", "skip": "skipped"}
NEXTEST_OUTCOMES = {"ok": "passed", "failed": "failed", "ignored": "skipped"}


def write(path: str, record: dict) -> None:
    """Funkcja dopisuje rekord `record` jako jeden wiersz JSON do pliku zdarzeń `path`."""
    with open(path, "a", encoding="utf-8") as stream:
        stream.write(json.dumps(record, ensure_ascii=False) + "\n")


def emit(record: dict) -> None:
    """Funkcja dopisuje rekord do pliku zdarzeń bieżącego przebiegu; poza przebiegiem z dziennikiem nic nie robi."""
    path = settings.test_events_file()
    if path:
        write(path, record)


def pytest_environment(environment: dict[str, str]) -> list[str]:
    """Funkcja dokłada katalog pluginu do PYTHONPATH w `environment` i zwraca opcje pytest włączające plugin; poza przebiegiem z dziennikiem zwraca pustą listę."""
    if not settings.test_events_file():
        return []
    current = environment.get("PYTHONPATH") or settings.read("PYTHONPATH", "") or ""
    environment["PYTHONPATH"] = PLUGIN_DIRECTORY + (os.pathsep + current if current else "")
    return ["-p", PYTEST_PLUGIN]


def vitest_options() -> list[str]:
    """Funkcja zwraca opcję reportera zdarzeń vitest; poza przebiegiem z dziennikiem zwraca pustą listę."""
    return [f"--reporter={VITEST_REPORTER}"] if settings.test_events_file() else []


def go_reader(source: str) -> Callable[[str], None] | None:
    """Funkcja zwraca czytnik wierszy `go test -json`, który zapisuje wynik każdego testu najwyższego poziomu; poza przebiegiem z dziennikiem zwraca None."""
    if not settings.test_events_file():
        return None

    def read_line(line: str) -> None:
        try:
            item = json.loads(line)
        except ValueError:
            return
        test = item.get("Test", "") if isinstance(item, dict) else ""
        if test and "/" not in test and item.get("Action") in GO_OUTCOMES:
            emit({"kind": "result", "source": source, "test": f"{item.get('Package', '')}.{test}", "outcome": GO_OUTCOMES[item["Action"]]})
    return read_line


def cargo_reader(source: str) -> Callable[[str], None] | None:
    """Funkcja zwraca czytnik wierszy `cargo test`, który zapisuje liczbę testów programu (`running N tests`) i jego wynik (`test result:`)."""
    if not settings.test_events_file():
        return None
    binaries = [0]

    def read_line(line: str) -> None:
        text = line.strip()
        running = CARGO_RUNNING.match(text)
        if running:
            binaries[0] += 1
            emit({"kind": "planned", "source": f"{source}#{binaries[0]}", "count": int(running.group(1))})
            return
        result = CARGO_RESULT.match(text)
        if result:
            passed, failed, skipped = (int(group) for group in result.groups())
            emit({"kind": "summary", "source": f"{source}#{binaries[0]}", "passed": passed, "failed": failed, "skipped": skipped})
    return read_line


def json_object(line: str) -> dict:
    """Funkcja zwraca obiekt JSON wiersza albo pusty słownik, gdy wiersz nie jest obiektem JSON."""
    try:
        item = json.loads(line)
    except ValueError:
        return {}
    return item if isinstance(item, dict) else {}


def nextest_reader(source: str) -> Callable[[str], None] | None:
    """Funkcja zwraca czytnik wierszy JSON `cargo nextest run`: liczbę testów programu testowego i wynik każdego testu; poza przebiegiem z dziennikiem zwraca None."""
    if not settings.test_events_file():
        return None

    def read_line(line: str) -> None:
        item = json_object(line)
        if item.get("type") == "suite" and item.get("event") == "started":
            binary = (item.get("nextest") or {}).get("test_binary", "") if isinstance(item.get("nextest"), dict) else ""
            emit({"kind": "planned", "source": f"{source}#{binary}", "count": int(item.get("test_count") or 0)})
        elif item.get("type") == "test" and item.get("event") in NEXTEST_OUTCOMES:
            emit({"kind": "result", "source": source, "test": str(item.get("name", "")), "outcome": NEXTEST_OUTCOMES[item["event"]]})
    return read_line


class TestTally:
    """Klasa TestTally czyta przyrost pliku `tests.jsonl` i liczy testy zaplanowane i wykonane według wyniku."""

    __test__ = False  # Klasa nie jest testem, choć nazwa zaczyna się od Test (pytest jej nie zbiera).

    def __init__(self, path: str, skip_existing: bool = False) -> None:
        """Tworzy licznik pliku zdarzeń `path`; plik nie musi jeszcze istnieć, a `skip_existing` pomija rekordy zapisane wcześniej (wznowienie przebiegu)."""
        self.path = path
        self.offset = os.path.getsize(path) if skip_existing and os.path.exists(path) else 0
        self.planned: dict[str, int] = {}
        self.counts = dict.fromkeys(OUTCOMES, 0)
        self.failed_names: list[str] = []

    def poll(self) -> list[dict]:
        """Czyta pełne wiersze dopisane od poprzedniego odczytu, aktualizuje liczniki i zwraca nowe rekordy wyników niezaliczonych."""
        try:
            with open(self.path, "rb") as stream:
                stream.seek(self.offset)
                chunk = stream.read()
        except FileNotFoundError:
            return []
        end = chunk.rfind(b"\n") + 1
        self.offset += end
        failures = []
        for line in chunk[:end].decode("utf-8", errors="replace").splitlines():
            record = self._record(line)
            if record and self._count(record):
                failures.append(record)
        return failures

    @staticmethod
    def _record(line: str) -> dict | None:
        """Zwraca rekord z wiersza JSON albo None dla wiersza uszkodzonego."""
        try:
            record = json.loads(line)
        except ValueError:
            return None
        return record if isinstance(record, dict) else None

    def _count(self, record: dict) -> bool:
        """Dolicza rekord do liczników; zwraca prawdę dla wyniku niezaliczonego pojedynczego testu."""
        kind, source = record.get("kind"), str(record.get("source", ""))
        if kind == "planned":
            self.planned[source] = max(self.planned.get(source, 0), int(record.get("count", 0)))
        elif kind == "summary":
            for outcome in OUTCOMES:
                self.counts[outcome] += int(record.get(outcome, 0))
        elif kind == "result" and record.get("outcome") in OUTCOMES:
            self.counts[record["outcome"]] += 1
            if record["outcome"] == "failed":
                self.failed_names = [*self.failed_names, str(record.get("test", ""))][-FAILED_NAMES_KEPT:]
                return True
        return False

    def snapshot(self) -> dict:
        """Zwraca liczniki do stanu przebiegu: zaplanowane, wykonane, zaliczone, niezaliczone, pominięte i ostatnie niezaliczone testy."""
        return {"planned": sum(self.planned.values()), "done": sum(self.counts.values()), **self.counts, "failed_names": list(self.failed_names)}

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
