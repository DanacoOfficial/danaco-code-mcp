#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Punkt wejścia usługi zdalnej programów Danaco: ustawia ścieżki pakietów repozytorium i uruchamia `danaco_remote.__main__`.

Użycie: `python3 danaco_remote.py --config /etc/danaco-code-mcp/remote.toml` z katalogu `build` repozytorium.
"""
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
PACKAGES = ("core", "programs", "vm", "remote")


def setup_path() -> None:
    """Dodaje katalogi pakietów repozytorium na początek ścieżki importu."""
    for entry in reversed(PACKAGES):
        path = os.path.join(ROOT, entry)
        if path not in sys.path:
            sys.path.insert(0, path)


if __name__ == "__main__":
    setup_path()
    from danaco_remote.__main__ import main

    sys.exit(main())
