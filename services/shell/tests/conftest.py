# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/shell/tests/conftest.py
# Responsibility:   Testy programu shell.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy programu shell: domyślnie bez czekania wywołania na koniec zadania w tle (DANACO_CODE_MCP_SHELL_FOLLOW=0), aby testy
przejścia w tło widziały wynik `BG job-N` po 3 s; zachowanie z czekaniem sprawdza `test_follow.py`."""
import os

os.environ.setdefault("DANACO_CODE_MCP_SHELL_FOLLOW", "0")

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
