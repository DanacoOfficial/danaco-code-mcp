# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/lsp/src/danaco_lsp/files.py
# Responsibility:   Odczyt plików źródłowych tylko ze zwykłych plików w granicy rozmiaru.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Odczyt plików źródłowych tylko ze zwykłych plików w granicy rozmiaru."""
from __future__ import annotations

import os
import stat


def is_regular(path: str, limit: int) -> bool:
    """Zwykły plik (po rozwiązaniu dowiązań) nie większy niż `limit` bajtów."""
    try:
        info = os.stat(path)
    except OSError:
        return False
    return stat.S_ISREG(info.st_mode) and info.st_size <= limit


def read_text(path: str, limit: int) -> str | None:
    """Treść zwykłego pliku albo None; nie blokuje się na potoku i czyta najwyżej `limit + 1` bajtów."""
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOCTTY | getattr(os, "O_CLOEXEC", 0))
    except OSError:
        return None
    try:
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            return None
        with os.fdopen(descriptor, "rb", closefd=False) as handle:
            data = handle.read(limit + 1)
    except OSError:
        return None
    finally:
        os.close(descriptor)
    return None if len(data) > limit else data.decode("utf-8", "replace")

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
