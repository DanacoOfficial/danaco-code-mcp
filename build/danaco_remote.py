#!/usr/bin/env python3
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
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
