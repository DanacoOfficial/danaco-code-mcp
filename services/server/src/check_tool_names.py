#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/server/src/check_tool_names.py
# Responsibility:   Kontrola reguł i unikalności nazw narzędzi serwera Danaco (taksonomia nazw, sekcja „Gwarancja globalnej unikalności”) bez uruchamiania pętli stdio.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Kontrola reguł i unikalności nazw narzędzi serwera Danaco (taksonomia nazw, sekcja „Gwarancja globalnej unikalności”) bez uruchamiania pętli stdio.

Użycie: `python3 services/server/src/check_tool_names.py [--list] [--json]`. Kod wyjścia 0 = nazwy poprawne, 1 = naruszenia (wypisane na stderr).
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import mcp_server  # noqa: E402


def main(argv: list[str]) -> int:
    mcp_server.setup_path()
    mcp_server.load_programs()
    from danaco_core import naming, registry
    by_program = registry.names_by_program()
    found = naming.check(by_program)
    if "--json" in argv:
        print(json.dumps(by_program, ensure_ascii=False, indent=1))
    elif "--list" in argv:
        for program, names in by_program.items():
            for name in names:
                print(f"{program}\t{naming.full_name(name)}")
    total = sum(len(names) for names in by_program.values())
    if found:
        print("\n".join(found), file=sys.stderr)
        return 1
    print(f"OK: {total} narzędzi w {len(by_program)} programach, nazwy zgodne z regułami nazewnictwa.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
