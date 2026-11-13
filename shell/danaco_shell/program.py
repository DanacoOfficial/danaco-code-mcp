# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Deklaracja programu Shell dla serwera Danaco (kontrakt `docs/contracts/program-v1.md`)."""
from __future__ import annotations

from danaco_core import registry
from danaco_shell import tools


def program() -> registry.ProgramInfo:
    return registry.ProgramInfo(key="shell", title="Danaco Shell", server=tools.SERVER, setup=tools.register_resources,
                                readers={"jobs": "danaco_shell.jobs"})
