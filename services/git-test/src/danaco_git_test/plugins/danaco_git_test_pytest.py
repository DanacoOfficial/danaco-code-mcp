# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/plugins/danaco_git_test_pytest.py
# Responsibility:   The pytest plugin that writes the number of collected tests and the result of every test to the tests.jsonl file of the run.
# Dependencies:     pytest (loaded by the program under test), python3 (standard library only)
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Plugin pytest zapisuje liczbę zebranych testów i wynik każdego testu do pliku wskazanego zmienną `DANACO_CODE_MCP_GIT_TEST_TEST_EVENTS_FILE`.

Moduł nie importuje pakietu `danaco_git_test`, bo działa w środowisku Pythona testowanego projektu. Przy pytest-xdist wyniki zapisuje tylko
proces nadrzędny, a liczbę testów podaje zakończenie zbierania w procesach roboczych (licznik bierze największą wartość źródła)."""
from __future__ import annotations

import json
import os

import pytest

VARIABLE = "DANACO_CODE_MCP_GIT_TEST_TEST_EVENTS_FILE"
SOURCE = f"pytest:{os.getpid()}"
_PROCESS = {"worker": False}


def _write(record: dict) -> None:
    """Funkcja dopisuje rekord do pliku zdarzeń testów; bez zmiennej środowiska nic nie robi."""
    path = os.environ.get(VARIABLE, "")
    if path:
        with open(path, "a", encoding="utf-8") as stream:
            stream.write(json.dumps({"source": SOURCE, **record}, ensure_ascii=False) + "\n")


def _worker(config: pytest.Config) -> bool:
    """Funkcja zwraca prawdę w procesie roboczym pytest-xdist."""
    return hasattr(config, "workerinput")


def pytest_configure(config: pytest.Config) -> None:
    """Hak zapamiętuje, czy proces jest procesem roboczym pytest-xdist."""
    _PROCESS["worker"] = _worker(config)


def pytest_collection_finish(session: pytest.Session) -> None:
    """Hak zapisuje liczbę zebranych testów w przebiegu bez pytest-xdist."""
    if not _PROCESS["worker"]:
        _write({"kind": "planned", "count": len(session.items)})


@pytest.hookimpl(optionalhook=True)
def pytest_xdist_node_collection_finished(node: object, ids: list[str]) -> None:
    """Hak procesu nadrzędnego pytest-xdist zapisuje liczbę testów zebranych przez proces roboczy."""
    _write({"kind": "planned", "count": len(ids)})


def pytest_runtest_logreport(report: pytest.TestReport) -> None:
    """Hak zapisuje wynik testu: wywołanie testu albo przygotowanie zakończone błędem lub pominięciem."""
    if _PROCESS["worker"]:
        return
    if report.when == "call" or (report.when == "setup" and not report.passed):
        _write({"kind": "result", "test": report.nodeid, "outcome": report.outcome})

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
