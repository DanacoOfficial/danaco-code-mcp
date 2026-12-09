# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           tests/test_state.py
# Responsibility:   Plik przypadku python-flaky-test-second (wariant bug) korpusu obszaru flaky programu GitTest.
# Dependencies:     brak
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
import os
import tempfile


def test_first_run_only() -> None:  # BUG
    marker = os.path.join(tempfile.gettempdir(), "flaky-corpus-second")
    first = not os.path.exists(marker)
    with open(marker, "a", encoding="utf-8") as stream:
        stream.write("x")
    assert first

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
