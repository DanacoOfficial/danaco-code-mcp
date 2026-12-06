# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           packages/core/src/danaco_core/agent_variables.py
# Responsibility:   Lists the account variables of background agents (DANACO_CODE_MCP_AGENTS_*) for the variable registry of the server.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Wpisy rejestru zmiennych serwera dla obszaru `AGENTS`: przyrostek po `DANACO_CODE_MCP_AGENTS_`, rodzaj, wartość domyślna i opis.

Rejestr `danaco_core.config.VARIABLES` dołącza te wpisy jako zmienne `DANACO_CODE_MCP_AGENTS_<PRZYROSTEK>`; moduł nie czyta środowiska.
Opis znaczenia zmiennych i tabela nazw dawnych: `services/agents/README.md`."""
from __future__ import annotations

#: Krotka wymienia wpisy zmiennych obszaru AGENTS: przyrostek, rodzaj, wartość domyślna i opis.
ENTRIES: tuple[tuple[str, str, object, str], ...] = (
    ('ALLOWED_MODELS', 'list', None, 'agenci w tle: dozwolone modele po przecinku'),
    ('BACKGROUND_FILE_TYPES_PROTECTED', 'list', None, 'agenci w tle: zasada przekazywana procesowi agenta w tle pod nazwą DANACO_BACKGROUND_AGENT_FILE_TYPES_PROTECTED'),
    ('BACKGROUND_FILE_TYPES_PROTECT_ENABLED', 'bool', None, 'agenci w tle: zasada przekazywana procesowi agenta w tle pod nazwą DANACO_CODE_CLI_BACKGROUND_AGENT_FILE_TYPES_PROTECT_ENABLED'),
    ('BACKGROUND_LOCKS_FORCED', 'list', None, 'agenci w tle: zasada przekazywana procesowi agenta w tle pod nazwą DANACO_BACKGROUND_AGENT_LOCKS_FORCED'),
    ('BACKGROUND_LOCKS_FORCE_ENABLED', 'bool', None, 'agenci w tle: zasada przekazywana procesowi agenta w tle pod nazwą DANACO_CODE_CLI_BACKGROUND_AGENT_LOCKS_FORCE_ENABLED'),
    ('BACKGROUND_MCP_SERVERS_DENIED', 'list', None, 'agenci w tle: zasada przekazywana procesowi agenta w tle pod nazwą DANACO_BACKGROUND_AGENT_MCP_SERVERS_DENIED'),
    ('BACKGROUND_MCP_SERVERS_DENY_ENABLED', 'bool', None, 'agenci w tle: zasada przekazywana procesowi agenta w tle pod nazwą DANACO_CODE_CLI_BACKGROUND_AGENT_MCP_SERVERS_DENY_ENABLED'),
    ('BACKGROUND_REQUESTS_ENABLED', 'bool', None, 'agenci w tle: zasada przekazywana procesowi agenta w tle pod nazwą DANACO_CODE_CLI_BACKGROUND_AGENT_REQUESTS_ENABLED'),
    ('BACKGROUND_REQUESTS_MAX', 'int', None, 'agenci w tle: zasada przekazywana procesowi agenta w tle pod nazwą DANACO_BACKGROUND_AGENT_REQUESTS_MAX'),
    ('BACKGROUND_SHELL_PROGRAMS_DENIED', 'list', None, 'agenci w tle: zasada przekazywana procesowi agenta w tle pod nazwą DANACO_BACKGROUND_AGENT_SHELL_PROGRAMS_DENIED'),
    ('BACKGROUND_SHELL_PROGRAMS_DENY_ENABLED', 'bool', None, 'agenci w tle: zasada przekazywana procesowi agenta w tle pod nazwą DANACO_CODE_CLI_BACKGROUND_AGENT_SHELL_PROGRAMS_DENY_ENABLED'),
    ('BACKGROUND_TOOLS_DENIED', 'list', None, 'agenci w tle: zasada przekazywana procesowi agenta w tle pod nazwą DANACO_BACKGROUND_AGENT_TOOLS_DENIED'),
    ('BACKGROUND_TOOLS_DENY_ENABLED', 'bool', None, 'agenci w tle: zasada przekazywana procesowi agenta w tle pod nazwą DANACO_CODE_CLI_BACKGROUND_AGENT_TOOLS_DENY_ENABLED'),
    ('BUDGET_DEFAULT_USD', 'int', None, 'agenci w tle: budżet domyślny agenta w USD (grupa BUDGET_LIMIT_ENABLED)'),
    ('BUDGET_LIMIT_ENABLED', 'bool', False, 'agenci w tle: głowa grupy budżetu agenta'),
    ('BUDGET_MAX_USD', 'int', None, 'agenci w tle: najwyższy budżet agenta w USD; zlecenie bez budżetu dostaje ten budżet'),
    ('BUDGET_REQUIRED', 'bool', False, 'agenci w tle: budżet agenta obowiązkowy'),
    ('CONSENT_REQUIRED_ENABLED', 'bool', False, 'agenci w tle: głowa grupy zgody Danaco Official na start agenta'),
    ('CONSENT_TYPES', 'list', None, 'agenci w tle: rodzaje agentów wymagające zgody na start'),
    ('DEFAULT_MODEL', 'str', None, 'agenci w tle: model domyślny agentów konta'),
    ('DEFAULT_TYPE', 'str', None, 'agenci w tle: rodzaj agenta dla zlecenia bez typu i roli (grupa TYPES_FILTER_ENABLED)'),
    ('DESCRIPTION_REQUIRED', 'bool', False, 'agenci w tle: opis celu agenta obowiązkowy (grupa TASK_SIZE_LIMIT_ENABLED)'),
    ('EFFORT_DEFAULT', 'str', None, 'agenci w tle: wysiłek domyślny agenta (low, medium, high, xhigh, max)'),
    ('EFFORT_LIMIT_ENABLED', 'bool', False, 'agenci w tle: głowa grupy wysiłku agenta'),
    ('EFFORT_MAX', 'str', None, 'agenci w tle: najwyższy dozwolony wysiłek agenta'),
    ('EXECUTOR_RUNNING_MAX', 'int', None, 'agenci w tle: limit pracujących agentów rodzaju wykonawca (grupa TYPE_LIMITS_ENABLED)'),
    ('FOLLOW', 'bool', False, 'obszar agents: follow'),
    ('GENERAL_RUNNING_MAX', 'int', None, 'agenci w tle: limit pracujących agentów rodzaju ogolny (grupa TYPE_LIMITS_ENABLED)'),
    ('IDLE_CLOSE_SECONDS', 'int', None, 'agenci w tle: zamknięcie wejścia agenta po bezczynności w sekundach, 5–3600 (grupa RUNTIME_LIMIT_ENABLED)'),
    ('LAUNCH_ENABLED', 'bool', False, 'agenci w tle: uruchamianie agentów na koncie (1 włącza)'),
    ('MESSAGES_MAX', 'int', None, 'agenci w tle: limit wiadomości agenta głównego do jednego agenta (grupa RESUME_LIMIT_ENABLED)'),
    ('MODEL_ACCOUNTS_ALLOWED', 'list', None, 'agenci w tle: konta modelu dozwolone agentom (account-1 do account-5)'),
    ('MODEL_ACCOUNTS_FILTER_ENABLED', 'bool', False, 'agenci w tle: głowa grupy kont modelu'),
    ('NOTIFICATIONS_ENABLED', 'bool', True, 'agenci w tle: powiadomienia agenta głównego i wybudzenia sesji (0 wyłącza)'),
    ('NOTIFICATION_MAX_CHARS', 'int', 160, 'agenci w tle: najwyższa długość jednowierszowego powiadomienia, 40–2000'),
    ('NOTIFY', 'str', None, 'agenci w tle: domyślny tryb powiadomień dziennika (finish, error, none)'),
    ('ORCHESTRATION_ENABLED', 'bool', False, 'agenci w tle: agent rodzaju orkiestrator (1 włącza)'),
    ('ORCHESTRATOR_HELPERS_LIMIT', 'int', 20, 'agenci w tle: limit podagentów i agentów przepływu pracy orkiestratora'),
    ('ORCHESTRATOR_HELPERS_MODEL', 'str', None, 'agenci w tle: model wymuszony podagentów orkiestratora'),
    ('ORCHESTRATOR_HELPERS_MODEL_FORCE_ENABLED', 'bool', False, 'agenci w tle: wymuszenie modelu podagentów orkiestratora'),
    ('ORCHESTRATOR_HELPERS_SHELL_PROGRAMS_DENIED', 'list', None, 'agenci w tle: zasada przekazywana procesowi orkiestratora pod nazwą DANACO_WORKFLOW_HELPERS_SHELL_PROGRAMS_DENIED'),
    ('ORCHESTRATOR_HELPERS_TOOLS_DENIED', 'list', None, 'agenci w tle: zasada przekazywana procesowi orkiestratora pod nazwą DANACO_WORKFLOW_HELPERS_TOOLS_DENIED'),
    ('ORCHESTRATOR_HELPERS_TOOLS_DENY_ENABLED', 'bool', None, 'agenci w tle: zasada przekazywana procesowi orkiestratora pod nazwą DANACO_CODE_CLI_WORKFLOW_HELPERS_TOOLS_DENY_ENABLED'),
    ('ORCHESTRATOR_MESSAGES_ENABLED', 'bool', None, 'agenci w tle: zasada przekazywana procesowi orkiestratora pod nazwą DANACO_CODE_CLI_WORKFLOW_ORCHESTRATOR_MESSAGES_ENABLED'),
    ('ORCHESTRATOR_RUNNING_MAX', 'int', None, 'agenci w tle: limit pracujących agentów rodzaju orkiestrator (grupa TYPE_LIMITS_ENABLED)'),
    ('ORCHESTRATOR_TOOLS', 'list', None, 'agenci w tle: zasada przekazywana procesowi orkiestratora pod nazwą DANACO_CODE_CLI_WORKFLOW_ORCHESTRATOR_TOOLS'),
    ('ORCHESTRATOR_WORKFLOWS_ENABLED', 'bool', None, 'agenci w tle: narzędzie Workflow w procesie orkiestratora (1 włącza, 0 wyłącza)'),
    ('PLANNING_RUNNING_MAX', 'int', None, 'agenci w tle: limit pracujących agentów rodzaju planowanie (grupa TYPE_LIMITS_ENABLED)'),
    ('PREVIEW_DETAIL_ENABLED', 'bool', False, 'agenci w tle: głowa grupy szczegółów podglądu przebiegu'),
    ('PREVIEW_STEPS', 'int', None, 'agenci w tle: liczba kroków podglądu /team-agents-preview, 1–500'),
    ('PREVIEW_STEP_CHARS', 'int', 300, 'agenci w tle: długość kroku podglądu, 50–5000'),
    ('RESEARCH_RUNNING_MAX', 'int', None, 'agenci w tle: limit pracujących agentów rodzaju rozpoznanie (grupa TYPE_LIMITS_ENABLED)'),
    ('RESULT_FULL_ALLOWED', 'bool', True, 'agenci w tle: pełny wynik agenta dla agenta głównego (grupa RESULT_SIZE_LIMIT_ENABLED)'),
    ('RESULT_MAX_CHARS', 'int', 4000, 'agenci w tle: znaki skróconego wyniku AgentResult, 100–1000000'),
    ('RESULT_MAX_LINES', 'int', 40, 'agenci w tle: wiersze skróconego wyniku AgentResult, 1–10000'),
    ('RESULT_SIZE_LIMIT_ENABLED', 'bool', False, 'agenci w tle: głowa grupy rozmiaru wyniku'),
    ('RESUME_LIMIT_ENABLED', 'bool', False, 'agenci w tle: głowa grupy wiadomości i wznowień'),
    ('RESUME_MAX', 'int', None, 'agenci w tle: limit wznowień jednego agenta, 0–1000'),
    ('ROLES_ALLOWED', 'list', None, 'agenci w tle: dozwolone role zespołu (researcher, executor, controller, debugger)'),
    ('ROLES_FILTER_ENABLED', 'bool', False, 'agenci w tle: głowa grupy ról zespołu'),
    ('ROLE_REQUIRED', 'bool', False, 'agenci w tle: rola zespołu obowiązkowa (grupa ROLES_FILTER_ENABLED)'),
    ('RUNNING_LIMIT', 'int', None, 'agenci w tle: limit jednocześnie pracujących agentów konta'),
    ('RUNTIME_LIMIT_ENABLED', 'bool', False, 'agenci w tle: głowa grupy czasu pracy agenta'),
    ('RUNTIME_SECONDS', 'int', None, 'agenci w tle: najdłuższy czas pracy agenta w sekundach, 60–86400'),
    ('SESSION_ACCOUNT_SHARED', 'bool', False, 'agenci w tle: wspólne konto modelu sesji i agentów (grupa MODEL_ACCOUNTS_FILTER_ENABLED)'),
    ('SESSION_COST_LIMIT_ENABLED', 'bool', False, 'agenci w tle: głowa grupy kosztu agentów sesji'),
    ('SESSION_COST_MAX_USD', 'int', None, 'agenci w tle: limit kosztu agentów sesji w USD'),
    ('SESSION_TOTAL_LIMIT_ENABLED', 'bool', False, 'agenci w tle: głowa grupy łącznej liczby agentów sesji'),
    ('SESSION_TOTAL_MAX', 'int', None, 'agenci w tle: limit łącznej liczby agentów uruchomionych w sesji'),
    ('START_BURST_LIMIT', 'int', None, 'agenci w tle: limit startów agentów sesji w oknie startów'),
    ('START_BURST_WINDOW_SECONDS', 'int', None, 'agenci w tle: okno startów w sekundach, 1–3600'),
    ('TASK_MAX_CHARS', 'int', None, 'agenci w tle: najdłuższe zadanie agenta w znakach'),
    ('TASK_MIN_CHARS', 'int', None, 'agenci w tle: najkrótsze zadanie agenta w znakach'),
    ('TASK_SIZE_LIMIT_ENABLED', 'bool', False, 'agenci w tle: głowa grupy rozmiaru zadania'),
    ('TEAM_BUDGET_ENABLED', 'bool', False, 'agenci w tle: głowa grupy budżetu zespołu'),
    ('TEAM_BUDGET_USD', 'int', None, 'agenci w tle: budżet zespołu sesji w USD'),
    ('TURNS_DEFAULT', 'int', None, 'agenci w tle: limit tur domyślny agenta'),
    ('TURNS_LIMIT_ENABLED', 'bool', False, 'agenci w tle: głowa grupy limitu tur'),
    ('TURNS_MAX', 'int', None, 'agenci w tle: najwyższy limit tur agenta'),
    ('TYPES_ALLOWED', 'list', None, 'agenci w tle: dozwolone rodzaje agentów (ogolny, rozpoznanie, wykonawca, planowanie, weryfikator, orkiestrator)'),
    ('TYPES_FILTER_ENABLED', 'bool', False, 'agenci w tle: głowa grupy rodzajów agentów'),
    ('TYPE_LIMITS_ENABLED', 'bool', False, 'agenci w tle: głowa grupy limitów pracujących agentów według rodzaju'),
    ('VERIFIER_RUNNING_MAX', 'int', None, 'agenci w tle: limit pracujących agentów rodzaju weryfikator (grupa TYPE_LIMITS_ENABLED)'),
    ('WAKEUP_ENABLED', 'bool', True, 'agenci w tle: wybudzanie bezczynnej sesji głównej zdarzeniami agentów'),
    ('WAKEUP_INTERVAL_SECONDS', 'int', 5, 'agenci w tle: najmniejszy odstęp wybudzeń sesji w sekundach, 5–3600'),
    ('WORKDIR_CONFINE_ENABLED', 'bool', False, 'agenci w tle: katalog roboczy agenta wyłącznie w katalogu sesji zlecającej'),
    ('WORKTREE_FORBIDDEN', 'bool', False, 'agenci w tle: zakaz własnego drzewa roboczego git (grupa WORKTREE_POLICY_ENABLED)'),
    ('WORKTREE_FORCED_TYPES', 'list', None, 'agenci w tle: rodzaje agentów z obowiązkowym drzewem roboczym git'),
    ('WORKTREE_POLICY_ENABLED', 'bool', False, 'agenci w tle: głowa grupy drzew roboczych git'),
    ('WRITE_SCOPE_EXEMPT_TYPES', 'list', None, 'agenci w tle: rodzaje agentów zwolnione z obowiązku zakresu zapisu'),
    ('WRITE_SCOPE_MAX_PATHS', 'int', None, 'agenci w tle: najwyższa liczba ścieżek zakresu zapisu, 1–10'),
    ('WRITE_SCOPE_REQUIRED_ENABLED', 'bool', False, 'agenci w tle: głowa grupy obowiązkowego zakresu zapisu'),
)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
