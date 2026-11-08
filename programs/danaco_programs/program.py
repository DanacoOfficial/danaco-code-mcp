# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Deklaracja programu Programs dla serwera zagregowanego Danaco."""
from __future__ import annotations

from danaco_core import registry
from danaco_programs import prompts, server


def program() -> registry.ProgramInfo:
    capabilities = {"prompts": {"listChanged": True}} if prompts.enabled() else {}
    return registry.ProgramInfo(key="programs", title="Danaco Programs", server=server.SERVER, setup=server.setup,
                                methods=prompts.METHODS, capabilities=capabilities)
