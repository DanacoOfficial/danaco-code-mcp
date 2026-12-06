# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/agents/src/danaco_agents/background.py
# Responsibility:   Exposes the public interface of background agents for the MCP tools, the command line and the work-mode hook (start, message, stop, result, views, events).
# Dependencies:     services/agents/src/danaco_agents/events.py, services/agents/src/danaco_agents/launch.py, services/agents/src/danaco_agents/messages.py, services/agents/src/danaco_agents/storage.py, services/agents/src/danaco_agents/views.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Interfejs publiczny agentów w tle.

Z interfejsu korzystają narzędzia programu Agents, polecenie `danaco-agents` i hook trybów pracy (moduł zgodności `background_agents.py`
w katalogu programów serwera przekazuje dawne nazwy funkcji i argumentów do tego modułu). Logika leży w modułach: `launch` (uruchomienie),
`messages` (wiadomości, zatrzymanie, wynik), `events` (zdarzenia dla agenta głównego), `views` (teksty), `runner` (proces w tle)."""
from __future__ import annotations

from danaco_agents.events import notifications, report, watch
from danaco_agents.launch import launch
from danaco_agents.messages import MAIN_AGENT, OPERATOR, has_pending_message, list_wait_for_change, result, send, stop
from danaco_agents.storage import (
    FINAL_STATES,
    STATE_LABELS,
    WORKING_STATES,
    AgentError,
    agent_cost,
    agent_dir,
    duration,
    load,
    seconds,
    session_agents,
    session_dir,
    short_model,
    truncate,
    without_signature,
)
from danaco_agents.views import agent_description, list_text, preview_text
from danaco_agents.workspace import git, role_id, roles_config

__all__ = [
    "FINAL_STATES", "MAIN_AGENT", "OPERATOR", "STATE_LABELS", "WORKING_STATES", "AgentError", "agent_cost", "agent_description", "agent_dir",
    "duration", "git", "has_pending_message", "launch", "list_text", "list_wait_for_change", "load", "notifications", "preview_text", "report",
    "result", "role_id", "roles_config", "seconds", "send", "session_agents", "session_dir", "short_model", "stop", "truncate", "watch",
    "without_signature",
]

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
