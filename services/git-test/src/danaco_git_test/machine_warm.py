# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/machine_warm.py
# Responsibility:   The warm memory command: builds the warm layer of the project for every machine of the plan through the machine broker.
# Dependencies:     danaco_git_test/machines.py, danaco_git_test/engine.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Polecenie `danaco-git-test warm [--path P] [--commit C]`: buduje ciepłą pamięć projektu (zależności i kompilacja) w strefie każdej platformy z pola `platforms`.

Broker wykonuje skrypt ciepłej pamięci przepisu pakietu testowego na drzewie commita i zapisuje warstwę projektu; kolejne przebiegi wariantu vm startują
z tej warstwy. Budowa wymaga pustej strefy brokera (bez sesji), a zakres ciepłej pamięci wyznacza pole `platforms` pliku `.github/git-test.json`."""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from collections.abc import Callable
from typing import Any

from danaco_git_test import engine, machines, settings

WARM_SECONDS = 7200.0


def commit_of(root: str, revision: str) -> str:
    """Funkcja zwraca pełny skrót commita `revision` repozytorium `root`; nieznana rewizja to GitTestError."""
    done = subprocess.run(["git", "-C", root, "rev-parse", "--verify", f"{revision}^{{commit}}"], capture_output=True, text=True, check=False, env=settings.child_environment())
    if done.returncode != 0:
        raise engine.GitTestError(f"nieznana rewizja {revision}: {done.stderr.strip()[-200:]}")
    return done.stdout.strip()


def warm_machines(root: str, commit: str, config: dict, client_factory: Callable[..., Any] | None = None) -> list[tuple[str, str]]:
    """Funkcja buduje ciepłą pamięć kolejno w strefach planu i zwraca pary (platforma, wynik albo błąd); błąd jednej strefy nie przerywa pozostałych."""
    project, outcome, factory = machines.project_name(root), [], client_factory or machines.BrokerClient
    for machine in machines.plan(config):
        client = factory(machines.socket_path(), f"git-test-warm-{os.getpid()}-{machine.id}", WARM_SECONDS)
        header = {"op": "test-kit", "strefa": machine.pool, "dzialanie": "warm", "project": project, "commit": commit, "source": os.path.realpath(root)}
        try:
            outcome.append((machine.id, str(client.request(header))))
        except machines.BrokerError as error:
            outcome.append((machine.id, f"błąd: {error}"))
    return outcome


def main(argv: list[str]) -> int:
    """Funkcja wykonuje polecenie warm i zwraca kod wyjścia: 0 gdy każda strefa zbudowała warstwę, 1 gdy któraś zawiodła, 2 przy błędzie wywołania."""
    parser = argparse.ArgumentParser(prog="danaco-git-test warm", description="Ciepła pamięć projektu w maszynach wariantu vm.")
    parser.add_argument("--path", default=".", help="katalog w repozytorium (domyślnie bieżący)")
    parser.add_argument("--commit", default="HEAD", help="rewizja, dla której powstaje warstwa (domyślnie HEAD)")
    arguments = parser.parse_args(argv)
    try:
        root = engine.repository_root(arguments.path)
        outcome = warm_machines(root, commit_of(root, arguments.commit), engine.load_config(root))
    except (engine.GitTestError, ValueError) as error:
        print(f"danaco-git-test: {error}", file=sys.stderr)
        return 2
    for name, text in outcome:
        print(f"{name}: {text}")
    return 1 if any(text.startswith("błąd:") for _, text in outcome) else 0

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
