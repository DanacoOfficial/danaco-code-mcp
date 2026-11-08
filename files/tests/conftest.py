# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Ścieżki importu testów programu Files: rdzeń, pakiet programu oraz wspólne testy rdzenia (`test_mcp_core`)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for entry in (ROOT / "core" / "tests", ROOT / "files", ROOT / "core", Path(__file__).resolve().parent):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))
