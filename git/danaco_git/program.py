# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Deklaracja programu git dla serwera zagregowanego Danaco (kontrakt programu v1)."""
from __future__ import annotations

from danaco_core import mcp_core as core
from danaco_core import registry

from danaco_git import tools

VERSION = "1.0.0"
AREA = "GIT"


def program() -> registry.ProgramInfo:
    server = core.Server("danaco-git", VERSION, tools.tool_definitions, tools.instructions, area=AREA)
    return registry.ProgramInfo(key="git", title="Danaco Git", server=server, area=AREA)
