# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/vm/src/danaco_vm/preview_events.py
# Responsibility:   Preview events of the Vm tools: session state, screenshot path, preview address and sheet file for the operator panel.
# Dependencies:     danaco_core, danaco_vm/arguments.py, danaco_vm/catalog.py, danaco_vm/pool_table.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Zdarzenia panelu maszyn podglądu operatora dla narzędzi Vm: stan sesji, ścieżka zrzutu ekranu, adres podglądu i plik arkusza."""
from __future__ import annotations

from danaco_core import preview
from danaco_vm import catalog
from danaco_vm.arguments import job_id, text_arg
from danaco_vm.pool_table import SCREENSHOT_PATTERN, SUMMARY_CHARS, URL_PATTERN, tool_name


def summary_text(text: str) -> str:
    """Zwraca opis zdarzenia podglądu skrócony do `SUMMARY_CHARS` znaków."""
    return catalog.clip(text, SUMMARY_CHARS)


def emit_preview(pool: str, operation: str, arg: dict, state: str, summary: str, **extra) -> None:
    """Zgłasza zdarzenie panelu maszyn podglądu: narzędzie Vm<Pula><Operacja>, cel `pula/zadanie`."""
    job = job_id(arg)
    preview.emit("vm", tool_name(pool, operation), state=state, target=f"{pool}/{job}" if job else pool, summary=summary, **extra)


def finish_preview(pool: str, operation: str, arg: dict, result, failed: bool) -> None:
    """Zgłasza zdarzenie po wykonaniu operacji: stan (error, stopped po Stop, inaczej ok), opis, ścieżka zrzutu, adres podglądu i plik arkusza."""
    text = result if isinstance(result, str) else result[0]["text"]
    extra: dict = {}
    if operation == "screenshot":
        found = SCREENSHOT_PATTERN.search(text)
        extra["screenshot"] = found.group(1).strip() if found else text_arg(arg, "path", high=4096)
    elif operation == "preview":
        found = URL_PATTERN.search(text)
        extra["url"] = found.group(0).rstrip(".,;)") if found else ""
    elif operation == "sheet":
        extra["sheet"] = text_arg(arg, "target", high=4096)
    state = "error" if failed else ("stopped" if operation == "stop" else "ok")
    emit_preview(pool, operation, arg, state, summary_text(text), **extra)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
