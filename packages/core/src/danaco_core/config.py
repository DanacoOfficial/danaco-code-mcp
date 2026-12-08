# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           packages/core/src/danaco_core/config.py
# Responsibility:   Single configuration module: reads the process environment, holds the typed registry of DANACO_CODE_MCP variables and validates it.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Moduł konfiguracji serwera MCP Danaco: jedyne miejsce, które czyta i zapisuje środowisko procesu.

Zmienne serwera mają postać `DANACO_CODE_MCP_<OBSZAR>_<PARAMETR>` i leżą w rejestrze `VARIABLES` z typem, wartością domyślną, listą dopuszczalnych
wartości i opisem. Zmienne platformy (`EXTERNAL`) ustawia launcher albo system i nie mają przedrostka. Pozostałe moduły pobierają wartości przez
`raw`, `value`, `environment` i `put`; test `tests/integration/test_environment_access.py` pilnuje, że żaden inny moduł nie sięga do `os.environ`.
Zmienne `DANACO_CODE_MCP_GIT_TEST_*` należą do samodzielnej biblioteki weryfikacji (`danaco_git_test`), która ma własny wykaz i własny moduł odczytu
(`danaco_git_test/settings.py`), bo działa także poza serwerem; rejestr serwera uznaje je jak ustawienia usługi zdalnej.
Nazwy z dawnych przedrostków (`DANACO_TOOLS_`, `DANACO_CODE_CLI_`, `DCC_`) nie są rozpoznawane.
"""
from __future__ import annotations

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass

from .agent_variables import ENTRIES as AGENT_VARIABLES

PREFIX = "DANACO_CODE_MCP_"
TRUE_VALUES = ("1", "true", "yes", "on", "tak")
FALSE_VALUES = ("0", "false", "no", "off", "nie")
KINDS = ("str", "int", "float", "bool", "list")
AREAS = ("CORE", "SHELL", "FILES", "WEB", "TASKS", "SESSION", "AGENTS", "PROGRAMS", "VM", "CRON", "LSP", "GIT", "REMOTE")
AREA_SWITCHES = ("ENABLED", "TOOLS_FILTER_ENABLED", "TOOLS_ALLOWED")


@dataclass(frozen=True)
class Variable:
    """Klasa opisuje zmienną serwera: nazwa bez przedrostka, rodzaj, wartość domyślna, wartości dopuszczalne i opis."""

    suffix: str
    kind: str = "str"
    default: object = None
    choices: tuple[str, ...] | None = None
    required: bool = False
    minimum: float | None = None
    description: str = ""

    @property
    def name(self) -> str:
        """Zwraca pełną nazwę zmiennej środowiska."""
        return PREFIX + self.suffix


#: Zmienne platformy: ustawia je launcher Code CLI albo system; serwer tylko je czyta.
EXTERNAL: dict[str, str] = {
    "DANACO_SESSION": "katalog sesji ustawiany przez launcher Code CLI",
    "DANACO_CODE_CLI_SESSION_ID": "identyfikator sesji Code CLI (UUID)",
    "CLAUDE_CODE_SESSION_ID": "identyfikator sesji klienta",
    "CLAUDE_CONFIG_DIR": "katalog konfiguracji klienta",
    "CLAUDE_CODE_STOP_HOOK_BLOCK_CAP": "limit blokad haka zatrzymania",
    "CLAUDE_CODE_MAX_MCP_DESCRIPTION_LENGTH": "limit długości opisów narzędzi MCP",
    "MAX_MCP_OUTPUT_TOKENS": "limit tokenów wyniku narzędzia MCP",
    "HOME": "katalog domowy konta",
    "USER": "nazwa konta",
    "LOGNAME": "nazwa konta",
    "PATH": "ścieżki programów",
    "TMPDIR": "katalog tymczasowy",
    "LANG": "ustawienia językowe",
    "LANGUAGE": "ustawienia językowe",
    "LC_ALL": "ustawienia językowe",
    "TERM": "typ terminala",
    "TZ": "strefa czasowa",
    "SHELL": "powłoka konta",
    "XDG_CACHE_HOME": "katalog pamięci podręcznej konta",
    "XDG_RUNTIME_DIR": "katalog uruchomieniowy konta",
    "PYTHONDONTWRITEBYTECODE": "wyłączenie plików .pyc",
    "PYTHONPATH": "ścieżki modułów Pythona",
    "PYTHONIOENCODING": "kodowanie wejścia i wyjścia Pythona",
    "PYTHONUTF8": "tryb UTF-8 Pythona",
    "DANACO_SUBAGENT": "znacznik procesu agenta w tle (`1`), ustawia go proces w tle agenta",
    "DANACO_SUBAGENT_DEPTH": "głębokość sesji agenta w tle (0 agent główny), ustawia ją proces w tle agenta",
    "DANACO_SUBAGENT_NUMBER": "numer agenta w tle w sesji zlecającej, ustawia go proces w tle agenta",
    "DANACO_PARENT_SESSION": "identyfikator sesji zlecającej agenta w tle, ustawia go launcher Code CLI",
    "DANACO_MODEL_ACCOUNT": "konto modelu sesji ustawiane jawnie przez launcher Code CLI",
    "DANACO_WORK_STATE": "katalog stanu trybów pracy hooka sesji",
    "CLAUDE_PLUGIN_DATA": "katalog danych wtyczek klienta (stan trybów pracy hooka)",
    "DANACO_ACCOUNTS_CONFIG": "plik etykiet kont modelu bramy API",
    "DANACO_CODE_CLI_BACKGROUND_AGENT_REQUESTS_ENABLED": "zasada próśb agenta w tle w procesie agenta (przekazuje ją program Agents)",
    "DANACO_BACKGROUND_AGENT_REQUESTS_MAX": "limit próśb agenta w tle w procesie agenta (przekazuje go program Agents)",
}

#: Rejestr zmiennych serwera (generowany z wywołań w kodzie; wartości domyślne obowiązują, gdy zmienna nie jest ustawiona).
VARIABLES: tuple[Variable, ...] = (
    Variable('ACCOUNT', 'str', default=None, description='ustawienie serwera: account'),
    Variable('ASSIGNMENT', 'str', default=None, description='ustawienie serwera: assignment'),
    Variable('CATALOG', 'str', default=None, description='ustawienie serwera: catalog'),
    Variable('CONFIG_ROOT', 'str', default=None, description='ustawienie serwera: config root'),
    Variable('CORE_ACTIVITY_KEEP_DAYS', 'int', default=14, description='obszar core: activity keep days'),
    Variable('CORE_ACTIVITY_LEVEL', 'str', default='all', description='obszar core: activity level'),
    Variable('CORE_ACTIVITY_VIEW', 'bool', default=True, description='obszar core: activity view'),
    Variable('CORE_ACTIVITY_VIEW_BLOCK', 'bool', default=False, description='obszar core: activity view block'),
    Variable('CORE_ACTIVITY_VIEW_BLOCK_ON', 'str', default='all', description='obszar core: activity view block on'),
    Variable('CORE_ACTIVITY_VIEW_DETAIL_LINES', 'int', default=3, description='obszar core: activity view detail lines'),
    Variable('CORE_ACTIVITY_VIEW_START_AFTER_MS', 'int', default=2000, description='obszar core: activity view start after ms'),
    Variable('CORE_ACTIVITY_VIEW_TARGET_MAX', 'int', default=120, description='obszar core: activity view target max'),
    Variable('CORE_AUDIT_FILE', 'str', default=None, description='obszar core: audit file'),
    Variable('CORE_CACHE_DIR', 'str', default=None, description='obszar core: cache dir'),
    Variable('CORE_CACHE_MAX_MB', 'int', default=64, description='obszar core: cache max mb'),
    Variable('CORE_CHARS_PER_TOKEN', 'float', default=2.0, description='obszar core: chars per token'),
    Variable('CORE_CLEAN_STRICT', 'bool', default=True, description='obszar core: clean strict'),
    Variable('CORE_CURSOR_MAX', 'int', default=32, description='obszar core: cursor max'),
    Variable('CORE_CURSOR_TTL_S', 'int', default=300, description='obszar core: cursor ttl s'),
    Variable('CORE_DEDUPE', 'str', default='explicit', choices=('off', 'explicit', 'auto'), description='obszar core: dedupe'),
    Variable('CORE_DEDUPE_WINDOW_S', 'int', default=600, description='obszar core: dedupe window s'),
    Variable('CORE_DETACH_AFTER_S', 'float', default=3, description='obszar core: detach after s'),
    Variable('CORE_DIGEST_MAX_CHARS', 'int', default=280, description='obszar core: digest max chars'),
    Variable('CORE_ECHO_INPUT', 'bool', default=False, description='obszar core: echo input'),
    Variable('CORE_ENABLED', 'bool', default=True, description='obszar core: enabled'),
    Variable('CORE_ERRORS', 'str', default='compact', choices=('compact', 'verbose'), description='obszar core: errors'),
    Variable('CORE_ETAG_LEN', 'int', default=12, description='obszar core: etag len'),
    Variable('CORE_GROUPS', 'bool', default=True, description='obszar core: groups'),
    Variable('CORE_GUARDS_DIR', 'str', default='', description='obszar core: guards dir'),
    Variable('CORE_LOG_NOTIFY_LEVEL', 'str', default=None, description='obszar core: log notify level'),
    Variable('CORE_MASK_RESULTS', 'bool', default=True, description='obszar core: mask results'),
    Variable('CORE_PREVIEW_ENABLED', 'bool', default=True, description='wyłączenie kanału podglądu operatora (rdzeń)'),
    Variable('CORE_PROGRESS', 'bool', default=None, description='obszar core: progress'),
    Variable('CORE_PROGRESS_AFTER_MS', 'int', default=None, description='obszar core: progress after ms'),
    Variable('CORE_PROGRESS_INTERVAL_MS', 'int', default=None, description='obszar core: progress interval ms'),
    Variable('CORE_READ_TOOL', 'str', default='', description='obszar core: read tool'),
    Variable('CORE_REPORT_AUTOSAVE', 'bool', default=None, description='obszar core: report autosave'),
    Variable('CORE_REPORT_ENABLED', 'bool', default=None, description='obszar core: report enabled'),
    Variable('CORE_REPORT_EXPORT_FORMAT', 'str', default=None, description='obszar core: report export format'),
    Variable('CORE_REPORT_MAX_LINES', 'int', default=None, description='obszar core: report max lines'),
    Variable('CORE_RESOURCES', 'bool', default=True, description='obszar core: resources'),
    Variable('CORE_RESOURCES_MAX_BYTES', 'int', default=None, description='obszar core: resources max bytes'),
    Variable('CORE_RESULTS_DIR', 'str', default=None, description='obszar core: results dir'),
    Variable('CORE_RESULT_LINKS', 'bool', default=True, description='obszar core: result links'),
    Variable('CORE_RESULT_LINKS_MAX', 'int', default=20, description='obszar core: result links max'),
    Variable('CORE_RESULT_MARGIN_PCT', 'int', default=20, description='obszar core: result margin pct'),
    Variable('CORE_RESULT_MAX_CHARS', 'int', default=None, description='obszar core: result max chars'),
    Variable('CORE_SAVE_PREVIEW_LINES', 'int', default=10, description='obszar core: save preview lines'),
    Variable('CORE_SAVE_TO_OVERWRITE', 'bool', default=False, description='obszar core: save to overwrite'),
    Variable('CORE_SAVE_TO_ROOTS', 'str', default='', description='obszar core: save to roots'),
    Variable('CORE_SAVINGS_STATS', 'bool', default=True, description='obszar core: savings stats'),
    Variable('CORE_SCHEMA_COMPACT', 'bool', default=True, description='obszar core: schema compact'),
    Variable('CORE_SCHEMA_LEVEL', 'str', default='standard', choices=('basic', 'standard', 'full'), description='obszar core: schema level'),
    Variable('CORE_SESSION_SUMMARY', 'bool', default=True, description='obszar core: session summary'),
    Variable('CORE_SHELL', 'str', default=None, description='obszar core: shell'),
    Variable('CORE_STATUS_ENABLED', 'bool', default=True, description='obszar core: status enabled'),
    Variable('CORE_STRUCTURED_OUTPUT', 'bool', default=False, description='obszar core: structured output'),
    Variable('CORE_TASKS', 'str', default=None, description='obszar core: tasks'),
    Variable('CORE_TEXT_MODE', 'str', default='render', choices=('render', 'summary'), description='obszar core: text mode'),
    Variable('CRON_MAX_JOBS', 'int', default=None, description='obszar cron: max jobs'),
    Variable('CRON_TICK_S', 'float', default=None, description='obszar cron: tick s'),
    Variable('CRON_TIMEOUT_S', 'int', default=None, description='obszar cron: timeout s'),
    Variable('ENVIRONMENT_FILTERED', 'str', default=None, description='ustawienie serwera: environment filtered'),
    Variable('EXCHANGE_DIR', 'str', default=None, description='ustawienie serwera: exchange dir'),
    Variable('FILES_BACKUP', 'bool', default=False, description='obszar files: backup'),
    Variable('FILES_BACKUP_DIR', 'str', default='', description='obszar files: backup dir'),
    Variable('FILES_EDIT_BATCH', 'bool', default=True, description='obszar files: edit batch'),
    Variable('FILES_EDIT_CONTEXT_LINES', 'int', default=0, description='obszar files: edit context lines'),
    Variable('FILES_EDIT_UNDO_KEEP', 'int', default=20, description='obszar files: edit undo keep'),
    Variable('FILES_EDIT_VALIDATE', 'str', default='warn', choices=('off', 'warn', 'reject'), description='obszar files: edit validate'),
    Variable('FILES_EDIT_WHITESPACE', 'str', default='exact', choices=('exact', 'trailing', 'indent', 'normalize'), description='obszar files: edit whitespace'),
    Variable('FILES_GLOB_EXCLUDE_DEFAULT', 'str', default='vcs', description='obszar files: glob exclude default'),
    Variable('FILES_GLOB_TIMEOUT_S', 'int', default=30, description='obszar files: glob timeout s'),
    Variable('FILES_GREP_BACKEND', 'str', default='rg', description='obszar files: grep backend'),
    Variable('FILES_GREP_MAX_FILESIZE', 'str', default='10M', description='obszar files: grep max filesize'),
    Variable('FILES_GREP_TIMEOUT_S', 'int', default=60, description='obszar files: grep timeout s'),
    Variable('FILES_MAX_BYTES', 'int', default=None, description='obszar files: max bytes'),
    Variable('FILES_NOTEBOOK_OUTPUTS', 'str', default='summary', choices=('summary', 'full', 'none'), description='obszar files: notebook outputs'),
    Variable('FILES_NOTEBOOK_SOURCE_MAX_CHARS', 'int', default=2000, description='obszar files: notebook source max chars'),
    Variable('FILES_NOTEBOOK_SYNTAX_CHECK', 'bool', default=False, description='obszar files: notebook syntax check'),
    Variable('FILES_PATHS_PROTECTED', 'str', default='', description='obszar files: paths protected'),
    Variable('FILES_READ_ENCODING_FALLBACK', 'list', default=None, description='obszar files: read encoding fallback'),
    Variable('FILES_READ_IMAGE_MAX_BYTES', 'int', default=3500000, description='obszar files: read image max bytes'),
    Variable('FILES_READ_IMAGE_MODE', 'str', default='block', choices=('block', 'describe'), description='obszar files: read image mode'),
    Variable('FILES_READ_NUMBERS', 'bool', default=True, description='obszar files: read numbers'),
    Variable('FILES_ROOTS_ALLOWED', 'list', default=None, description='obszar files: roots allowed'),
    Variable('FILES_STALE_CHECK', 'bool', default=True, description='obszar files: stale check'),
    Variable('FILES_STATE_DIR', 'str', default='', description='obszar files: state dir'),
    Variable('FILES_WRITE_SKIP_IDENTICAL', 'bool', default=True, description='obszar files: write skip identical'),
    Variable('FILES_WRITE_VALIDATE', 'str', default='warn', choices=('off', 'warn', 'reject'), description='obszar files: write validate'),
    Variable('GIT_CONVENTIONAL_COMMITS', 'bool', default=None, description='obszar git: conventional commits'),
    Variable('GIT_PROTECTED_BRANCHES', 'list', default=None, description='obszar git: protected branches'),
    Variable('GIT_TIMEOUT_S', 'int', default=None, description='obszar git: timeout s'),
    Variable('LSP_IDLE_S', 'int', default=None, description='obszar lsp: idle s'),
    Variable('LSP_MAX_SERVERS', 'int', default=None, description='obszar lsp: max servers'),
    Variable('LSP_SERVERS', 'str', default=None, description='obszar lsp: servers'),
    Variable('NEXUS_HOST', 'str', default=None, description='ustawienie serwera: nexus host'),
    Variable('PROGRAMS_ASSIGNMENT_RELOAD', 'bool', default=False, description='przeładowanie przydziału po zmianie pliku, z powiadomieniami `list_changed`'),
    Variable('PROGRAMS_MODE', 'str', default=None, choices=('local', 'remote'), description='ustawienie serwera: programs mode'),
    Variable('PROGRAMS_PROMPTS', 'bool', default=True, description='obszar programs: prompts'),
    Variable('PROGRAMS_PROMPTS_MAX', 'int', default=None, description='obszar programs: prompts max'),
    Variable('PROGRAMS_RUN_PREVIEW_IMAGES', 'bool', default=False, description='dołączenie pierwszego obrazu wyniku ProgramsRun jako bloku `image`'),
    Variable('PROGRAMS_SUBCATEGORIES_FILE', 'str', default=None, description='obszar programs: subcategories file'),
    Variable('SHELL_ENV_ALLOWED', 'list', default=None, description='obszar shell: env allowed'),
    Variable('SHELL_FOLLOW', 'bool', default=None, description='obszar shell: follow'),
    Variable('SHELL_FOREGROUND', 'bool', default=None, description='obszar shell: foreground'),
    Variable('SHELL_JOBS_DIR', 'str', default=None, description='obszar shell: jobs dir'),
    Variable('SHELL_JOBS_KEEP_DAYS', 'int', default=None, description='obszar shell: jobs keep days'),
    Variable('SHELL_JOBS_MAX', 'int', default=None, description='obszar shell: jobs max'),
    Variable('SHELL_JOBS_NOTIFY', 'bool', default=None, description='obszar shell: jobs notify'),
    Variable('SHELL_JOBS_WAIT_MAX_S', 'int', default=None, description='obszar shell: jobs wait max s'),
    Variable('SHELL_JOB_PROGRESS', 'bool', default=None, description='obszar shell: job progress'),
    Variable('SHELL_NURT_PATH', 'str', default='', description='obszar shell: nurt path'),
    Variable('SHELL_POWERSHELL_PATH', 'str', default=None, description='obszar shell: powershell path'),
    Variable('SHELL_PROGRESS_REGEX', 'str', default=None, description='obszar shell: progress regex'),
    Variable('SHELL_TIMEOUT_MAX_S', 'int', default=None, description='obszar shell: timeout max s'),
    Variable('TASKS_AUTO_UNBLOCK', 'bool', default=None, description='obszar tasks: auto unblock'),
    Variable('TASKS_BOARD_SYNC', 'bool', default=None, description='obszar tasks: board sync'),
    Variable('TASKS_DEDUPE', 'bool', default=None, description='obszar tasks: dedupe'),
    Variable('TASKS_DIR', 'str', default=None, description='obszar tasks: dir'),
    Variable('TASKS_HISTORY_KEEP', 'int', default=None, description='obszar tasks: history keep'),
    Variable('TASKS_LIST_DONE_DAYS', 'int', default=None, description='obszar tasks: list done days'),
    Variable('TASKS_LIST_FORMAT', 'str', default=None, description='obszar tasks: list format'),
    Variable('TASKS_MAX', 'int', default=None, description='obszar tasks: max'),
    Variable('TASKS_NATIVE_DIR', 'str', default=None, description='obszar tasks: native dir'),
    Variable('TASKS_NATIVE_SYNC', 'bool', default=None, description='obszar tasks: native sync'),
    Variable('TASKS_PROGRESS_BAR', 'bool', default=True, description='obszar tasks: progress bar'),
    Variable('WEB_FETCH_BATCH', 'bool', default=None, description='obszar web: fetch batch'),
    Variable('WEB_FETCH_BATCH_MAX', 'int', default=None, description='obszar web: fetch batch max'),
    Variable('WEB_FETCH_CACHE_TTL_S', 'int', default=None, description='obszar web: fetch cache ttl s'),
    Variable('WEB_FETCH_COMPRESSION', 'bool', default=None, description='obszar web: fetch compression'),
    Variable('WEB_FETCH_IMAGES', 'str', default=None, description='obszar web: fetch images'),
    Variable('WEB_FETCH_LINKS', 'str', default=None, description='obszar web: fetch links'),
    Variable('WEB_FETCH_MAIN_ONLY', 'bool', default=None, description='obszar web: fetch main only'),
    Variable('WEB_FETCH_MAX_BYTES', 'int', default=None, description='obszar web: fetch max bytes'),
    Variable('WEB_FETCH_OUTLINE_THRESHOLD', 'int', default=None, description='obszar web: fetch outline threshold'),
    Variable('WEB_FETCH_PAGE_BYTES', 'int', default=None, description='obszar web: fetch page bytes'),
    Variable('WEB_FETCH_RETRIES', 'int', default=None, description='obszar web: fetch retries'),
    Variable('WEB_FETCH_REVALIDATE', 'bool', default=None, description='obszar web: fetch revalidate'),
    Variable('WEB_FETCH_TIMEOUT_S', 'float', default=None, description='obszar web: fetch timeout s'),
    Variable('WEB_FETCH_USER_AGENT', 'str', default=None, description='obszar web: fetch user agent'),
    Variable('WEB_HOSTS_DENIED', 'str', default=None, description='obszar web: hosts denied'),
    Variable('WEB_LOCAL_ALLOWED', 'bool', default=None, description='obszar web: local allowed'),
    Variable('WEB_PROGRESS_MIN_BYTES', 'int', default=None, description='obszar web: progress min bytes'),
    Variable('WEB_SEARCH_ENABLED', 'bool', default=None, description='obszar web: search enabled'),
    Variable('WEB_SEARCH_URL', 'str', default=None, description='obszar web: search url'),
) + tuple(Variable("AGENTS_" + suffix, kind, default=default, description=description)
        for suffix, kind, default, description in AGENT_VARIABLES)

_BY_NAME: dict[str, Variable] = {variable.name: variable for variable in VARIABLES}


def raw(name: str, default: str | None = None) -> str | None:
    """Zwraca tekst zmiennej środowiska albo `default`; jedyny odczyt `os.environ` w serwerze."""
    value = os.environ.get(name)
    return default if value is None else value


def environment() -> dict[str, str]:
    """Zwraca kopię środowiska procesu (do filtrowania i do procesów potomnych)."""
    return dict(os.environ)


def put(name: str, value: str) -> None:
    """Ustawia zmienną w środowisku procesu."""
    os.environ[name] = value


def remove(name: str) -> None:
    """Usuwa zmienną ze środowiska procesu, jeśli jest ustawiona."""
    os.environ.pop(name, None)


def replace_process(arguments: list[str], clean: Mapping[str, str]) -> None:
    """Zastępuje bieżący proces programem `arguments[0]` z czystym środowiskiem `clean`."""
    os.execve(arguments[0], arguments, dict(clean))


def parse(variable: Variable, text: str) -> object:
    """Zamienia tekst na wartość rodzaju zmiennej; błąd wartości zgłasza `ValueError` z nazwą zmiennej."""
    text = text.strip()
    try:
        if variable.kind == "int":
            result: object = int(text)
        elif variable.kind == "float":
            result = float(text)
        elif variable.kind == "bool":
            lowered = text.lower()
            if lowered not in TRUE_VALUES + FALSE_VALUES:
                raise ValueError(text)
            result = lowered in TRUE_VALUES
        elif variable.kind == "list":
            result = [item for item in re.split(r"[,:\s]+", text) if item]
        else:
            result = text
    except ValueError as error:
        raise ValueError(f"{variable.name}: wartość nie jest rodzaju {variable.kind}") from error
    if variable.choices and result not in variable.choices:
        raise ValueError(f"{variable.name}: wartość spoza {', '.join(variable.choices)}")
    if variable.minimum is not None and isinstance(result, (int, float)) and not isinstance(result, bool) and result < variable.minimum:
        raise ValueError(f"{variable.name}: wartość poniżej {variable.minimum}")
    return result


def find(name: str) -> Variable | None:
    """Zwraca zmienną z rejestru według pełnej nazwy albo `None`."""
    return _BY_NAME.get(name)


def value(suffix: str) -> object:
    """Wartość zmiennej `DANACO_CODE_MCP_<suffix>`: ustawiona (sprawdzona) albo domyślna z rejestru; brak wpisu w rejestrze to błąd kodu."""
    variable = _BY_NAME[PREFIX + suffix]
    text = raw(variable.name)
    if text is None or not text.strip():
        if variable.required:
            raise ValueError(f"{variable.name}: zmienna wymagana, brak wartości")
        return variable.default
    return parse(variable, text)


def known_name(name: str) -> bool:
    """Czy nazwa jest zmienną serwera: wpis rejestru, przełącznik obszaru, ustawienie usługi zdalnej albo zmienna biblioteki weryfikacji."""
    if name in _BY_NAME:
        return True
    if not name.startswith(PREFIX):
        return False
    tail = name[len(PREFIX):]
    if tail.startswith(("REMOTE_", "GIT_TEST_")):
        return True
    return any(tail == f"{area}_{switch}" for area in AREAS for switch in AREA_SWITCHES)


def validate(source: Mapping[str, str] | None = None) -> list[str]:
    """Sprawdza zmienne `DANACO_CODE_MCP_*` źródła (domyślnie środowisko): nieznane nazwy i wartości niezgodne z rodzajem; zwraca opisy problemów."""
    problems: list[str] = []
    env = environment() if source is None else dict(source)
    for name in sorted(env):
        if not name.startswith(PREFIX):
            continue
        if not known_name(name):
            problems.append(f"{name}: nieznana zmienna serwera")
            continue
        variable = _BY_NAME.get(name)
        if variable is not None and env[name].strip():
            try:
                parse(variable, env[name])
            except ValueError as error:
                problems.append(str(error))
    for variable in VARIABLES:
        if variable.required and not env.get(variable.name, "").strip():
            problems.append(f"{variable.name}: zmienna wymagana, brak wartości")
    return problems


# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
