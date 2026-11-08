# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Deklaracja programu Vm dla serwera zagregowanego Danaco."""
from __future__ import annotations

from danaco_core import registry
from danaco_vm import catalog, pools


def program() -> registry.ProgramInfo:
    return registry.ProgramInfo(key="vm", title="Danaco Vm", server=pools.SERVER, setup=catalog.register_resources)
