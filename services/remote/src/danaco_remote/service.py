# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/remote/src/danaco_remote/service.py
# Responsibility:   Złożenie usługi zdalnej.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Złożenie usługi zdalnej: konfiguracja, rejestr transferów, księga zużycia, narzędzia i punkt MCP w jednym obiekcie."""
from __future__ import annotations

from dataclasses import dataclass

from danaco_remote import program_modules
from danaco_remote.auth import Authenticator
from danaco_remote.config import Settings, validate
from danaco_remote.machine import MachineTools
from danaco_remote.mcp import McpEndpoint
from danaco_remote.tools import ToolRegistry
from danaco_remote.transfers import TransferStore
from danaco_remote.usage import RunGate, UsageLedger


@dataclass
class Service:
    """Klasa grupuje składniki usługi zdalnej potrzebne warstwie HTTP."""

    settings: Settings
    authenticator: Authenticator
    store: TransferStore
    ledger: UsageLedger
    gate: RunGate
    registry: ToolRegistry
    endpoint: McpEndpoint


def create_service(settings: Settings) -> Service:
    """Sprawdza konfigurację, przygotowuje środowisko procesu, ładuje programy i buduje składniki usługi."""
    validate(settings)
    program_modules.prepare_environment(settings)
    modules = program_modules.load_modules()
    program_modules.configure_presentation(modules, settings.result_limit_chars)
    store = TransferStore(settings)
    ledger = UsageLedger(settings.state_dir, settings.daily_run_seconds_per_user)
    gate = RunGate(settings.max_concurrent_runs_per_user)
    registry = ToolRegistry(settings, modules, MachineTools(settings, modules, store, ledger, gate))
    return Service(settings, Authenticator(settings), store, ledger, gate, registry, McpEndpoint(registry))

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
