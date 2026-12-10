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
Zmienne grupy działają wyłącznie wtedy, gdy przełącznik grupy (zmienna `…_ENABLED` wskazana w opisie) ma wartość `1`.
Wartość domyślna `None` oznacza brak ograniczenia albo zachowanie domyślne programu Agents."""
from __future__ import annotations

#: Krotka wymienia wpisy zmiennych obszaru AGENTS: przyrostek, rodzaj, wartość domyślna i opis.
ENTRIES: tuple[tuple[str, str, object, str], ...] = (
    ('ALLOWED_MODELS', 'list', None, 'Modele dozwolone agentom w tle, rozdzielone przecinkami.'),
    ('BACKGROUND_FILE_TYPES_PROTECTED', 'list', None, 'Rodzaje plików chronionych przed zapisem w procesie agenta; proces otrzymuje wartość jako DANACO_BACKGROUND_AGENT_FILE_TYPES_PROTECTED.'),
    ('BACKGROUND_FILE_TYPES_PROTECT_ENABLED', 'bool', None, 'Ochrona rodzajów plików w procesie agenta; proces otrzymuje wartość jako DANACO_CODE_CLI_BACKGROUND_AGENT_FILE_TYPES_PROTECT_ENABLED.'),
    ('BACKGROUND_LOCKS_FORCED', 'list', None, 'Blokady trybu pracy wymuszone w procesie agenta; proces otrzymuje wartość jako DANACO_BACKGROUND_AGENT_LOCKS_FORCED.'),
    ('BACKGROUND_LOCKS_FORCE_ENABLED', 'bool', None, 'Wymuszanie blokad w procesie agenta; proces otrzymuje wartość jako DANACO_CODE_CLI_BACKGROUND_AGENT_LOCKS_FORCE_ENABLED.'),
    ('BACKGROUND_MCP_SERVERS_DENIED', 'list', None, 'Serwery MCP zabronione w procesie agenta; proces otrzymuje wartość jako DANACO_BACKGROUND_AGENT_MCP_SERVERS_DENIED.'),
    ('BACKGROUND_MCP_SERVERS_DENY_ENABLED', 'bool', None, 'Zakaz serwerów MCP w procesie agenta; proces otrzymuje wartość jako DANACO_CODE_CLI_BACKGROUND_AGENT_MCP_SERVERS_DENY_ENABLED.'),
    ('BACKGROUND_REQUESTS_ENABLED', 'bool', None, 'Prośby agenta do agenta głównego; wartość 0 je wyłącza; proces otrzymuje wartość jako DANACO_CODE_CLI_BACKGROUND_AGENT_REQUESTS_ENABLED.'),
    ('BACKGROUND_REQUESTS_MAX', 'int', None, 'Najwyższa liczba próśb jednego agenta; proces otrzymuje wartość jako DANACO_BACKGROUND_AGENT_REQUESTS_MAX.'),
    ('BACKGROUND_SHELL_PROGRAMS_DENIED', 'list', None, 'Programy powłoki zabronione w procesie agenta; proces otrzymuje wartość jako DANACO_BACKGROUND_AGENT_SHELL_PROGRAMS_DENIED.'),
    ('BACKGROUND_SHELL_PROGRAMS_DENY_ENABLED', 'bool', None, 'Zakaz programów powłoki w procesie agenta; proces otrzymuje wartość jako DANACO_CODE_CLI_BACKGROUND_AGENT_SHELL_PROGRAMS_DENY_ENABLED.'),
    ('BACKGROUND_TOOLS_DENIED', 'list', None, 'Narzędzia zabronione w procesie agenta; proces otrzymuje wartość jako DANACO_BACKGROUND_AGENT_TOOLS_DENIED.'),
    ('BACKGROUND_TOOLS_DENY_ENABLED', 'bool', None, 'Zakaz narzędzi w procesie agenta; proces otrzymuje wartość jako DANACO_CODE_CLI_BACKGROUND_AGENT_TOOLS_DENY_ENABLED.'),
    ('BUDGET_DEFAULT_USD', 'int', None, 'Budżet agenta w USD dla zlecenia bez budżetu (grupa BUDGET_LIMIT_ENABLED).'),
    ('BUDGET_LIMIT_ENABLED', 'bool', False, 'Przełącznik grupy budżetu agenta.'),
    ('BUDGET_MAX_USD', 'int', None, 'Najwyższy budżet agenta w USD; bez BUDGET_DEFAULT_USD zlecenie bez budżetu otrzymuje tę wartość (grupa BUDGET_LIMIT_ENABLED).'),
    ('BUDGET_REQUIRED', 'bool', False, 'Zlecenie agenta musi podawać budżet (grupa BUDGET_LIMIT_ENABLED).'),
    ('CONSENT_REQUIRED_ENABLED', 'bool', False, 'Przełącznik grupy zgody Danaco Official na start agenta.'),
    ('CONSENT_TYPES', 'list', None, 'Rodzaje agentów, których start wymaga zgody (grupa CONSENT_REQUIRED_ENABLED).'),
    ('DEFAULT_MODEL', 'str', None, 'Model agenta dla zlecenia bez modelu.'),
    ('DEFAULT_TYPE', 'str', None, 'Rodzaj agenta dla zlecenia bez rodzaju i roli (grupa TYPES_FILTER_ENABLED).'),
    ('DESCRIPTION_REQUIRED', 'bool', False, 'Zlecenie agenta musi podawać opis celu (grupa TASK_SIZE_LIMIT_ENABLED).'),
    ('EFFORT_DEFAULT', 'str', None, 'Poziom wysiłku agenta dla zlecenia bez poziomu: low, medium, high, xhigh albo max (grupa EFFORT_LIMIT_ENABLED).'),
    ('EFFORT_LIMIT_ENABLED', 'bool', False, 'Przełącznik grupy poziomu wysiłku agenta.'),
    ('EFFORT_MAX', 'str', None, 'Najwyższy dozwolony poziom wysiłku agenta (grupa EFFORT_LIMIT_ENABLED).'),
    ('EXECUTOR_RUNNING_MAX', 'int', None, 'Najwyższa liczba pracujących agentów rodzaju wykonawca (grupa TYPE_LIMITS_ENABLED).'),
    ('FOLLOW', 'bool', False, 'AgentStart czeka na koniec tury uruchomionego agenta; w czasie oczekiwania model nie wykonuje innych działań.'),
    ('GENERAL_RUNNING_MAX', 'int', None, 'Najwyższa liczba pracujących agentów rodzaju ogolny (grupa TYPE_LIMITS_ENABLED).'),
    ('IDLE_CLOSE_SECONDS', 'int', None, 'Czas bezczynności w sekundach, po którym wejście agenta zostaje zamknięte, od 5 do 3600 (grupa RUNTIME_LIMIT_ENABLED).'),
    ('LAUNCH_ENABLED', 'bool', False, 'Uruchamianie agentów w tle na koncie; wartość 1 je włącza.'),
    ('MESSAGES_MAX', 'int', None, 'Najwyższa liczba wiadomości agenta głównego do jednego agenta (grupa RESUME_LIMIT_ENABLED).'),
    ('MODEL_ACCOUNTS_ALLOWED', 'list', None, 'Konta modelu dozwolone agentom, od account-1 do account-5 (grupa MODEL_ACCOUNTS_FILTER_ENABLED).'),
    ('MODEL_ACCOUNTS_FILTER_ENABLED', 'bool', False, 'Przełącznik grupy kont modelu.'),
    ('NOTIFICATIONS_ENABLED', 'bool', True, 'Powiadomienia agenta głównego i wybudzanie sesji; wartość 0 je wyłącza.'),
    ('NOTIFICATION_MAX_CHARS', 'int', 160, 'Najwyższa długość jednowierszowego powiadomienia w znakach, od 40 do 2000.'),
    ('NOTIFY', 'str', None, 'Zdarzenia agenta zgłaszane powiadomieniem: finish, error albo none.'),
    ('ORCHESTRATION_ENABLED', 'bool', False, 'Agent rodzaju orkiestrator; wartość 1 go dopuszcza.'),
    ('ORCHESTRATOR_HELPERS_LIMIT', 'int', 20, 'Najwyższa liczba podagentów i agentów przepływu pracy jednego orkiestratora.'),
    ('ORCHESTRATOR_HELPERS_MODEL', 'str', None, 'Model podagentów orkiestratora (grupa ORCHESTRATOR_HELPERS_MODEL_FORCE_ENABLED).'),
    ('ORCHESTRATOR_HELPERS_MODEL_FORCE_ENABLED', 'bool', False, 'Przełącznik wymuszenia modelu podagentów orkiestratora.'),
    ('ORCHESTRATOR_HELPERS_SHELL_PROGRAMS_DENIED', 'list', None, 'Programy powłoki zabronione podagentom orkiestratora; proces otrzymuje wartość jako DANACO_WORKFLOW_HELPERS_SHELL_PROGRAMS_DENIED.'),
    ('ORCHESTRATOR_HELPERS_TOOLS_DENIED', 'list', None, 'Narzędzia zabronione podagentom orkiestratora; proces otrzymuje wartość jako DANACO_WORKFLOW_HELPERS_TOOLS_DENIED.'),
    ('ORCHESTRATOR_HELPERS_TOOLS_DENY_ENABLED', 'bool', None, 'Zakaz narzędzi i programów powłoki podagentów orkiestratora; proces otrzymuje wartość jako DANACO_CODE_CLI_WORKFLOW_HELPERS_TOOLS_DENY_ENABLED.'),
    ('ORCHESTRATOR_MESSAGES_ENABLED', 'bool', None, 'Wiadomości orkiestratora do agenta głównego; proces otrzymuje wartość jako DANACO_CODE_CLI_WORKFLOW_ORCHESTRATOR_MESSAGES_ENABLED.'),
    ('ORCHESTRATOR_RUNNING_MAX', 'int', None, 'Najwyższa liczba pracujących agentów rodzaju orkiestrator (grupa TYPE_LIMITS_ENABLED).'),
    ('ORCHESTRATOR_TOOLS', 'list', None, 'Narzędzia dostępne orkiestratorowi; proces otrzymuje wartość jako DANACO_CODE_CLI_WORKFLOW_ORCHESTRATOR_TOOLS.'),
    ('ORCHESTRATOR_WORKFLOWS_ENABLED', 'bool', None, 'Narzędzie Workflow w procesie orkiestratora; wartość 1 je włącza, wartość 0 wyłącza.'),
    ('PLANNING_RUNNING_MAX', 'int', None, 'Najwyższa liczba pracujących agentów rodzaju planowanie (grupa TYPE_LIMITS_ENABLED).'),
    ('PREVIEW_DETAIL_ENABLED', 'bool', False, 'Przełącznik grupy szczegółowości podglądu przebiegu agenta.'),
    ('PREVIEW_STEPS', 'int', None, 'Liczba kroków w podglądzie przebiegu agenta, od 1 do 500 (grupa PREVIEW_DETAIL_ENABLED).'),
    ('PREVIEW_STEP_CHARS', 'int', 300, 'Długość jednego kroku podglądu w znakach, od 50 do 5000 (grupa PREVIEW_DETAIL_ENABLED).'),
    ('RESEARCH_RUNNING_MAX', 'int', None, 'Najwyższa liczba pracujących agentów rodzaju rozpoznanie (grupa TYPE_LIMITS_ENABLED).'),
    ('RESULT_FULL_ALLOWED', 'bool', True, 'AgentResult może zwrócić pełny wynik agenta (grupa RESULT_SIZE_LIMIT_ENABLED).'),
    ('RESULT_MAX_CHARS', 'int', 4000, 'Najwyższa liczba znaków skróconego wyniku AgentResult, od 100 do 1000000 (grupa RESULT_SIZE_LIMIT_ENABLED).'),
    ('RESULT_MAX_LINES', 'int', 40, 'Najwyższa liczba wierszy skróconego wyniku AgentResult, od 1 do 10000 (grupa RESULT_SIZE_LIMIT_ENABLED).'),
    ('RESULT_SIZE_LIMIT_ENABLED', 'bool', False, 'Przełącznik grupy rozmiaru wyniku agenta.'),
    ('RESUME_LIMIT_ENABLED', 'bool', False, 'Przełącznik grupy wiadomości i wznowień agenta.'),
    ('RESUME_MAX', 'int', None, 'Najwyższa liczba wznowień jednego agenta, od 0 do 1000 (grupa RESUME_LIMIT_ENABLED).'),
    ('ROLES_ALLOWED', 'list', None, 'Dozwolone role zespołu: researcher, executor, controller, debugger (grupa ROLES_FILTER_ENABLED).'),
    ('ROLES_FILTER_ENABLED', 'bool', False, 'Przełącznik grupy ról zespołu.'),
    ('ROLE_REQUIRED', 'bool', False, 'Zlecenie agenta musi podawać rolę zespołu (grupa ROLES_FILTER_ENABLED).'),
    ('RUNNING_LIMIT', 'int', None, 'Najwyższa liczba jednocześnie pracujących agentów konta.'),
    ('RUNTIME_LIMIT_ENABLED', 'bool', False, 'Przełącznik grupy czasu pracy agenta.'),
    ('RUNTIME_SECONDS', 'int', None, 'Najdłuższy czas pracy agenta w sekundach, od 60 do 86400 (grupa RUNTIME_LIMIT_ENABLED).'),
    ('SESSION_ACCOUNT_SHARED', 'bool', False, 'Sesja i jej agenci korzystają z tego samego konta modelu (grupa MODEL_ACCOUNTS_FILTER_ENABLED).'),
    ('SESSION_COST_LIMIT_ENABLED', 'bool', False, 'Przełącznik grupy kosztu agentów sesji.'),
    ('SESSION_COST_MAX_USD', 'int', None, 'Najwyższy łączny koszt agentów sesji w USD (grupa SESSION_COST_LIMIT_ENABLED).'),
    ('SESSION_TOTAL_LIMIT_ENABLED', 'bool', False, 'Przełącznik grupy łącznej liczby agentów sesji.'),
    ('SESSION_TOTAL_MAX', 'int', None, 'Najwyższa łączna liczba agentów uruchomionych w sesji (grupa SESSION_TOTAL_LIMIT_ENABLED).'),
    ('START_BURST_LIMIT', 'int', None, 'Najwyższa liczba startów agentów sesji w oknie START_BURST_WINDOW_SECONDS.'),
    ('START_BURST_WINDOW_SECONDS', 'int', 60, 'Długość okna liczenia startów w sekundach, od 1 do 3600.'),
    ('TASK_MAX_CHARS', 'int', None, 'Najwyższa długość treści zadania agenta w znakach (grupa TASK_SIZE_LIMIT_ENABLED).'),
    ('TASK_MIN_CHARS', 'int', None, 'Najmniejsza długość treści zadania agenta w znakach (grupa TASK_SIZE_LIMIT_ENABLED).'),
    ('TASK_SIZE_LIMIT_ENABLED', 'bool', False, 'Przełącznik grupy rozmiaru zadania agenta.'),
    ('TEAM_BUDGET_ENABLED', 'bool', False, 'Przełącznik grupy budżetu zespołu.'),
    ('TEAM_BUDGET_USD', 'int', None, 'Budżet zespołu agentów sesji w USD, od 1 do 10000 (grupa TEAM_BUDGET_ENABLED).'),
    ('TURNS_DEFAULT', 'int', None, 'Limit tur agenta dla zlecenia bez limitu (grupa TURNS_LIMIT_ENABLED).'),
    ('TURNS_LIMIT_ENABLED', 'bool', False, 'Przełącznik grupy limitu tur agenta.'),
    ('TURNS_MAX', 'int', None, 'Najwyższy dozwolony limit tur agenta; bez TURNS_DEFAULT zlecenie bez limitu otrzymuje tę wartość (grupa TURNS_LIMIT_ENABLED).'),
    ('TYPES_ALLOWED', 'list', None, 'Dozwolone rodzaje agentów: ogolny, rozpoznanie, wykonawca, planowanie, weryfikator, orkiestrator (grupa TYPES_FILTER_ENABLED).'),
    ('TYPES_FILTER_ENABLED', 'bool', False, 'Przełącznik grupy rodzajów agentów.'),
    ('TYPE_LIMITS_ENABLED', 'bool', False, 'Przełącznik grupy limitów pracujących agentów według rodzaju.'),
    ('VERIFIER_RUNNING_MAX', 'int', None, 'Najwyższa liczba pracujących agentów rodzaju weryfikator (grupa TYPE_LIMITS_ENABLED).'),
    ('WAKEUP_ENABLED', 'bool', True, 'Zdarzenia agentów wybudzają bezczynną sesję główną.'),
    ('WAKEUP_INTERVAL_SECONDS', 'int', 5, 'Najmniejszy odstęp między wybudzeniami sesji w sekundach, od 5 do 3600.'),
    ('WORKDIR_CONFINE_ENABLED', 'bool', False, 'Katalog roboczy agenta musi leżeć w katalogu sesji zlecającej.'),
    ('WORKTREE_FORBIDDEN', 'bool', False, 'Agent nie może pracować we własnym drzewie roboczym git (grupa WORKTREE_POLICY_ENABLED).'),
    ('WORKTREE_FORCED_TYPES', 'list', None, 'Rodzaje agentów, które zawsze pracują we własnym drzewie roboczym git (grupa WORKTREE_POLICY_ENABLED).'),
    ('WORKTREE_POLICY_ENABLED', 'bool', False, 'Przełącznik grupy drzew roboczych git.'),
    ('WRITE_SCOPE_EXEMPT_TYPES', 'list', None, 'Rodzaje agentów zwolnione z obowiązku podania zakresu zapisu (grupa WRITE_SCOPE_REQUIRED_ENABLED).'),
    ('WRITE_SCOPE_MAX_PATHS', 'int', None, 'Najwyższa liczba ścieżek zakresu zapisu, od 1 do 10 (grupa WRITE_SCOPE_REQUIRED_ENABLED).'),
    ('WRITE_SCOPE_REQUIRED_ENABLED', 'bool', False, 'Przełącznik grupy obowiązkowego zakresu zapisu.'),
)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
