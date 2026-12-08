# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/vm/src/danaco_vm/actions.py
# Responsibility:   Screen input actions of the Vm tools: mouse and keyboard tokens for VNC and touch commands for Android.
# Dependencies:     danaco_vm/arguments.py, danaco_vm/pool_table.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Akcje wejścia ekranu narzędzi Vm: żetony myszy i klawiatury dla VNC oraz polecenia dotyku dla Androida."""
from __future__ import annotations

from danaco_vm import legacy_names as legacy
from danaco_vm.arguments import int_arg, text_arg
from danaco_vm.pool_table import TOUCH_ACTIONS, VNC_ACTIONS, ArgumentError


def vnc_tokens(actions: list) -> list[str]:
    """Zwraca żetony operacji vnc polecenia danaco-vm dla akcji myszy i klawiatury; akcja spoza `VNC_ACTIONS` albo złe pole to ArgumentError."""
    tokens: list[str] = []
    for item in actions:
        kind = item.get("action") if isinstance(item, dict) else None
        if kind not in VNC_ACTIONS:
            raise ArgumentError(f"Akcja musi mieć pole action z wartością: {', '.join(VNC_ACTIONS)}.")
        if kind == "move":
            tokens += ["move", str(int_arg(item, "x", None, 0, 10000)), str(int_arg(item, "y", None, 0, 10000))]
        elif kind == "click":
            tokens += ["click", str(int_arg(item, "button", 1, 1, 3))]
        elif kind in ("type", "paste"):
            tokens += [kind, text_arg(item, "text", required=True, high=5000)]
        elif kind == "key":
            tokens += ["key", text_arg(item, "key", required=True, high=60)]
        else:
            tokens += ["pause", str(int_arg(item, "seconds", 1, 0, 60))]
    return tokens


def touch_commands(actions: list) -> list[list[str]]:
    """Zwraca polecenia dotyku urządzenia Androida (dotknij, przesun, pisz, klawisz); akcja spoza `TOUCH_ACTIONS` albo złe pole to ArgumentError."""
    commands = []
    for item in actions:
        kind = item.get("action") if isinstance(item, dict) else None
        if kind not in TOUCH_ACTIONS:
            raise ArgumentError(f"Akcja musi mieć pole action z wartością: {', '.join(TOUCH_ACTIONS)}.")
        if kind == "tap":
            commands.append([legacy.OP_TAP, str(int_arg(item, "x", None, 0, 10000)), str(int_arg(item, "y", None, 0, 10000))])
        elif kind == "swipe":
            commands.append([legacy.OP_SWIPE] + [str(int_arg(item, k, None, 0, 10000)) for k in ("x", "y", "x2", "y2")])
        elif kind == "type":
            commands.append([legacy.OP_TYPE, text_arg(item, "text", required=True, high=2000)])
        else:
            commands.append([legacy.OP_KEY, text_arg(item, "key", required=True, high=60)])
    return commands

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
