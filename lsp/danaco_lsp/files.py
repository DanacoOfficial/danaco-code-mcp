# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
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
