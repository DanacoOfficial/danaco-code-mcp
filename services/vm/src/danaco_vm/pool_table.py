# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/vm/src/danaco_vm/pool_table.py
# Responsibility:   Pool table of the Vm program: pools, systems, operations per pool, tool names and the input schema builder.
# Dependencies:     danaco_core, danaco_vm/legacy_names.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Tabela pul programu Vm: pule, systemy, operacje każdej puli, nazwy narzędzi `Vm<Pula><Operacja>` i budowa schematu wejścia."""
from __future__ import annotations

import re

from danaco_core import mcp_core as core, naming
from danaco_vm import legacy_names as legacy

POOLS = tuple(legacy.POOL_SKILLS)
GUI_POOLS = ("windows", "windows-arm", "android", "design-studio")
WINDOWS_POOLS = ("windows", "windows-arm")  # Pule Windows wykonują PowerShell przez ssh w C:\praca i przyjmują opcję desktop polecenia.
RESULT_LIMIT = 10000  # Stała ogranicza liczbę znaków wyniku narzędzia; reszta trafia do pliku.
IMAGE_LIMIT = 3_000_000  # Stała ogranicza liczbę bajtów zrzutu dołączanego jako obraz.
SUMMARY_CHARS = 160  # Stała ogranicza liczbę znaków opisu zdarzenia podglądu.
PREVIEW_OPERATIONS = ("status", "start", "stop", "screenshot", "sheet", "preview")
URL_PATTERN = re.compile(r"https?://[^\s\"'<>]+")
SCREENSHOT_PATTERN = re.compile(r"^zrzut: (.+)$", re.MULTILINE)
SYSTEMS = {"windows": "Windows 11", "windows-arm": "Windows 11 ARM64", "android": "Android 15", "linux": "Debian 13", "design-studio": "sandbox projektowy"}
OPERATIONS = {
    "windows": ("info", "status", "start", "stop", "exec", "upload", "get", "screenshot", "input"),
    "windows-arm": ("info", "status", "start", "stop", "exec", "upload", "get", "screenshot", "input"),
    "android": ("info", "status", "start", "stop", "exec", "upload", "get", "screenshot", "input", "install", "run", "ui", "logcat"),
    "linux": ("info", "status", "start", "stop", "exec", "upload", "get"),
    "design-studio": ("info", "status", "start", "stop", "exec", "upload", "get", "screenshot", "input", "sheet", "render", "preview",
                      "profile"),
}
RENDER_FORMATS = ("png", "exr", "mp4", "webm", "mov")
RENDER_QUALITY = ("draft", "looks", "delivery")
VNC_ACTIONS = ("move", "click", "type", "paste", "key", "pause")
TOUCH_ACTIONS = ("tap", "swipe", "type", "key")
EXEC_VERBS = {"windows": legacy.OP_WINDOWS_EXEC, "windows-arm": legacy.OP_WINDOWS_EXEC, "android": legacy.OP_SHELL_EXEC, "linux": legacy.OP_SHELL_EXEC,
              "design-studio": legacy.OP_SHELL_EXEC}
VERSION = "1.1.0"


def tool_name(pool: str, operation: str) -> str:
    """Zwraca nazwę narzędzia po zbudowaniu: `Vm` + pula + operacja (na przykład `VmDesignStudioStart`)."""
    return naming.build_name(f"Vm {pool} {operation}")


def names_of(pool: str) -> dict[str, str]:
    return {operation: tool_name(pool, operation) for operation in OPERATIONS[pool]}


def ref(pool: str, operation: str) -> str:
    return f"`{tool_name(pool, operation)}`"


ArgumentError = core.ArgumentError


def schema(properties: dict, required: list[str] | None = None) -> dict:
    """Buduje schemat wejścia narzędzia: jeden płaski obiekt bez pól spoza `properties`."""
    return core.schema(properties, required, required_first=False)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
