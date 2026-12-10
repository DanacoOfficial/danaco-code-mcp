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
    "CLAUDE_CODE_MCP_AUTO_BACKGROUND_MS": "czas w milisekundach, po którym Code CLI przenosi wywołanie narzędzia MCP w tło i dostarcza wynik powiadomieniem",
    "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS": "wyłączenie zadań w tle Code CLI",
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

#: Rejestr zmiennych serwera: rodzaj, wartość domyślna kodu (obowiązuje, gdy zmienna nie jest ustawiona), wartości dopuszczalne i opis działania.
#: Wartości domyślne powtarzają stałe modułów, które czytają zmienną; plik `.env.example` jest generowany z tego rejestru.
VARIABLES: tuple[Variable, ...] = (
    Variable('ACCOUNT', 'str', default=None, description='nazwa konta serwera w dziennikach i katalogach wymiany; bez wartości nazwa użytkownika procesu'),
    Variable('ASSIGNMENT', 'str', default=None, description='ścieżka pliku JSON z przydziałem programów, kategorii i maszyn profilu; plik składa launcher Code CLI z sekcji `programs` pliku `tools.json`'),
    Variable('CATALOG', 'str', default=None, description='katalog programów Danaco (rejestr, skille, kategorie); bez wartości `<katalog programów>/catalog` w trybie `local` albo kopia w `$XDG_CACHE_HOME/danaco-programs/catalog` w trybie `remote`'),
    Variable('CONFIG_ROOT', 'str', default=None, description='korzeń repozytorium konfiguracji platformy (guardy, hooki, ustawienia agentów); bez wartości `/<host>/danaco-config`'),
    Variable('CORE_ACTIVITY_KEEP_DAYS', 'int', default=14, minimum=1, description='liczba dni przechowywania plików dziennika aktywności; starsze pliki usuwa pierwsze wywołanie w procesie'),
    Variable('CORE_ACTIVITY_LEVEL', 'str', default='all', choices=('off', 'mutations', 'all'), description='zakres dziennika aktywności: `off` wyłącza dziennik, `mutations` zapisuje wyłącznie zmiany i wykonania, `all` zapisuje każde wywołanie'),
    Variable('CORE_ACTIVITY_VIEW', 'bool', default=True, description='zapis czytelnego widoku dziennika aktywności `activity.md` obok pliku `activity.jsonl`'),
    Variable('CORE_ACTIVITY_VIEW_BLOCK', 'bool', default=False, description='dołączanie wiersza aktywności do wyniku narzędzia jako bloku przeznaczonego dla użytkownika'),
    Variable('CORE_ACTIVITY_VIEW_BLOCK_ON', 'str', default='all', choices=('all', 'errors', 'mutations'), description='zdarzenia, które dołączają blok aktywności: każde, wyłącznie błędy, odmowy i limity albo wyłącznie zmiany i wykonania'),
    Variable('CORE_ACTIVITY_VIEW_DETAIL_LINES', 'int', default=3, minimum=0, description='najwyższa liczba wierszy przyczyny pod wierszem aktywności zakończonej błędem, odmową albo limitem'),
    Variable('CORE_ACTIVITY_VIEW_START_AFTER_MS', 'int', default=2000, minimum=0, description='czas w milisekundach, po którym długie wykonanie albo pobieranie dostaje wiersz aktywności „w toku”; 0 wyłącza wiersz'),
    Variable('CORE_ACTIVITY_VIEW_TARGET_MAX', 'int', default=120, minimum=1, description='najwyższa liczba znaków celu operacji w wierszu aktywności'),
    Variable('CORE_AUDIT_FILE', 'str', default=None, description='plik dziennika bezpieczeństwa (JSON Lines: odmowy dostępu, maskowanie, nieczytelne ustawienia); bez wartości `$TMPDIR/danaco-tools/audit.jsonl`'),
    Variable('CORE_CACHE_DIR', 'str', default=None, description='katalog dyskowej pamięci podręcznej treści; bez wartości `$TMPDIR/danaco-tools/cache`'),
    Variable('CORE_CACHE_MAX_MB', 'int', default=64, minimum=0, description='najwyższy rozmiar dyskowej pamięci podręcznej w megabajtach; po przekroczeniu usuwane są najdawniej używane wpisy'),
    Variable('CORE_CHARS_PER_TOKEN', 'float', default=2.0, description='przelicznik znaków na token przy wyznaczaniu limitu wyniku z `MAX_MCP_OUTPUT_TOKENS`'),
    Variable('CORE_CLEAN_STRICT', 'bool', default=True, description='usuwanie z danych wyniku pól, które powtarzają argumenty wywołania; wartość 0 razem z `CORE_ECHO_INPUT=1` zostawia te pola'),
    Variable('CORE_CURSOR_MAX', 'int', default=32, minimum=1, description='najwyższa liczba migawek stronicowania (`cursor`) przechowywanych przez proces'),
    Variable('CORE_CURSOR_TTL_S', 'int', default=300, minimum=1, description='czas ważności migawki stronicowania w sekundach'),
    Variable('CORE_DEDUPE', 'str', default='explicit', choices=('off', 'explicit', 'auto'), description='odpowiedź „bez zmian” zamiast treści: `explicit` na żądanie polem `unchanged_since`, `auto` także dla powtórzonego wywołania w oknie czasu, `off` nigdy'),
    Variable('CORE_DEDUPE_WINDOW_S', 'int', default=600, minimum=0, description='okno czasu w sekundach, w którym tryb `auto` rozpoznaje powtórzone wywołanie z identycznymi argumentami'),
    Variable('CORE_DETACH_AFTER_S', 'float', default=3, minimum=0, description='czas w sekundach, po którym wywołanie narzędzia przechodzi w tło jako zadanie `job-N`; 0 wyłącza przenoszenie; bez zmiennej klient z `CLAUDE_CODE_MCP_AUTO_BACKGROUND_MS` przenosi wywołania sam, a serwer ich nie przenosi'),
    Variable('CORE_DIGEST_MAX_CHARS', 'int', default=280, minimum=1, description='najwyższa liczba znaków jednozdaniowego streszczenia wyniku w dzienniku aktywności'),
    Variable('CORE_ECHO_INPUT', 'bool', default=False, description='pozostawienie w danych wyniku pól, które powtarzają argumenty wywołania; działa przy `CORE_CLEAN_STRICT=0`'),
    Variable('CORE_ERRORS', 'str', default='compact', choices=('compact', 'verbose'), description='postać błędu w wyniku: `compact` bez nazwy klasy wyjątku, `verbose` z nazwą klasy wyjątku'),
    Variable('CORE_ETAG_LEN', 'int', default=12, minimum=4, description='liczba znaków skrótu SHA-256 treści używanego jako `etag` (zakres 4–64)'),
    Variable('CORE_GROUPS', 'bool', default=True, description='tryb pozycji startowych: `tools/list` zawiera grupy narzędzi ładowane na żądanie; 0 daje pełną, płaską listę narzędzi'),
    Variable('CORE_GUARDS_DIR', 'str', default='', description='katalog modułu `secrets_guard` z wykazem ścieżek chronionych; bez wartości `<CONFIG_ROOT>/danaco-server-config/guards`'),
    Variable('CORE_LOG_NOTIFY_LEVEL', 'str', default='warning', choices=('off', 'error', 'warning', 'notice', 'info'), description='najniższy poziom powiadomień `notifications/message` wysyłanych do klienta; poziom z `logging/setLevel` ma pierwszeństwo'),
    Variable('CORE_MASK_RESULTS', 'bool', default=True, description='maskowanie poświadczeń w treści wyników narzędzi'),
    Variable('CORE_PREVIEW_ENABLED', 'bool', default=True, description='zapis zdarzeń podglądu operatora do katalogu `preview` sesji'),
    Variable('CORE_PROGRESS', 'bool', default=True, description='wysyłanie powiadomień `notifications/progress` dla wywołań z `progressToken`'),
    Variable('CORE_PROGRESS_AFTER_MS', 'int', default=1000, minimum=0, description='czas w milisekundach od początku wywołania do pierwszego powiadomienia o postępie'),
    Variable('CORE_PROGRESS_INTERVAL_MS', 'int', default=1000, description='najkrótszy odstęp między powiadomieniami o postępie w milisekundach'),
    Variable('CORE_READ_TOOL', 'str', default='mcp__Danaco__Read', description='pełna nazwa narzędzia odczytu plików, którą komunikaty wskazują do odczytu pliku z nadwyżką wyniku'),
    Variable('CORE_REPORT_AUTOSAVE', 'bool', default=True, description='zapis raportu sesji na dysk po każdym dopisaniu wpisu narzędziem `Report`'),
    Variable('CORE_REPORT_ENABLED', 'bool', default=True, description='udostępnienie narzędzia `Report`'),
    Variable('CORE_REPORT_EXPORT_FORMAT', 'str', default='md', choices=('md', 'html', 'json'), description='format pliku raportu sesji w akcji `export` narzędzia `Report`'),
    Variable('CORE_REPORT_MAX_LINES', 'int', default=40, minimum=1, description='najwyższa liczba wierszy raportu sesji zwracanych w wyniku narzędzia'),
    Variable('CORE_RESOURCES', 'bool', default=True, description='udostępnianie zasobów MCP sesji (`resources/*`, zdolność `resources` w `initialize`)'),
    Variable('CORE_RESOURCES_MAX_BYTES', 'int', default=1048576, minimum=1024, description='najwyższy rozmiar treści jednego zasobu MCP w bajtach'),
    Variable('CORE_RESULTS_DIR', 'str', default=None, description='katalog wyników narzędzi i dziennika aktywności; bez wartości `$TMPDIR/danaco-tools/activity`'),
    Variable('CORE_RESULT_LINKS', 'bool', default=True, description='dołączanie do wyniku bloków `resource_link` z odnośnikami do plików wyniku'),
    Variable('CORE_RESULT_LINKS_MAX', 'int', default=20, minimum=0, description='najwyższa liczba bloków `resource_link` w jednym wyniku'),
    Variable('CORE_RESULT_MARGIN_PCT', 'int', default=20, minimum=0, description='zapas w procentach odejmowany od limitu wyniku wyznaczonego z `MAX_MCP_OUTPUT_TOKENS`'),
    Variable('CORE_RESULT_MAX_CHARS', 'int', default=10000, minimum=1, description='najwyższa liczba znaków wyniku w odpowiedzi; nadwyżka trafia do pliku, a wynik podaje jego ścieżkę'),
    Variable('CORE_SAVE_PREVIEW_LINES', 'int', default=10, minimum=0, description='liczba pierwszych wierszy podglądu w odpowiedzi po zapisie wyniku polem `save_to`'),
    Variable('CORE_SAVE_TO_OVERWRITE', 'bool', default=False, description='nadpisywanie istniejącego pliku przy zapisie `save_to`; bez tego kolizja nazwy daje przyrostek `-2`, `-3`'),
    Variable('CORE_SAVE_TO_ROOTS', 'str', default='', description='dodatkowe katalogi dozwolone dla ścieżek bezwzględnych `save_to`, rozdzielone dwukropkami; katalog wyników jest dozwolony zawsze'),
    Variable('CORE_SAVINGS_STATS', 'bool', default=True, description='szacunek liczby tokenów zaoszczędzonych przez skrócenie wyniku w metadanych odpowiedzi'),
    Variable('CORE_SCHEMA_COMPACT', 'bool', default=True, description='krótkie opisy pól wspólnych w schematach narzędzi; 0 dołącza opisy rozszerzone'),
    Variable('CORE_SCHEMA_LEVEL', 'str', default='standard', choices=('basic', 'standard', 'full'), description='zestaw pól wspólnych dołączanych do schematów narzędzi'),
    Variable('CORE_SESSION_SUMMARY', 'bool', default=True, description='zapis pulpitu sesji `session.json` po zmianach stanu'),
    Variable('CORE_STATUS_ENABLED', 'bool', default=True, description='udostępnienie narzędzia `Status`'),
    Variable('CORE_STRUCTURED_OUTPUT', 'bool', default=False, description='dołączanie `structuredContent` i `outputSchema` do odpowiedzi; klient Code CLI pokazuje wtedy modelowi wyłącznie dane strukturalne'),
    Variable('CORE_TEXT_MODE', 'str', default='render', choices=('render', 'summary'), description='postać tekstu wyniku: pełny tekst albo samo streszczenie'),
    Variable('CRON_MAX_JOBS', 'int', default=50, minimum=1, description='najwyższa liczba zaplanowanych zadań w sesji'),
    Variable('CRON_TICK_S', 'float', default=1.0, description='odstęp w sekundach między sprawdzeniami terminów zaplanowanych zadań'),
    Variable('CRON_TIMEOUT_S', 'int', default=900, minimum=1, description='domyślny limit czasu jednego uruchomienia polecenia zaplanowanego w sekundach'),
    Variable('ENVIRONMENT_FILTERED', 'str', default=None, description='znacznik procesu ustawiany przez serwer po ponownym uruchomieniu z przefiltrowanym środowiskiem; nie należy go ustawiać ręcznie'),
    Variable('EXCHANGE_DIR', 'str', default=None, description='katalog wymiany zadań `ProgramsRun` na hoście programów; bez wartości `/<host programów>/danaco-cache/system/programs-jobs`'),
    Variable('FILES_BACKUP', 'bool', default=False, description='kopia zapasowa pliku przed każdym zapisem narzędziami `Write`, `Edit` i `NotebookEdit`; pole `backup` wywołania ma pierwszeństwo'),
    Variable('FILES_BACKUP_DIR', 'str', default='', description='katalog kopii zapasowych; bez wartości podkatalog `backups` katalogu stanu'),
    Variable('FILES_EDIT_BATCH', 'bool', default=True, description='udostępnienie pola `edits` narzędzia `Edit` (seria zmian wykonywana transakcyjnie)'),
    Variable('FILES_EDIT_CONTEXT_LINES', 'int', default=0, minimum=0, description='domyślna liczba wierszy kontekstu wokół zmiany w wyniku narzędzia `Edit`'),
    Variable('FILES_EDIT_UNDO_KEEP', 'int', default=20, minimum=0, description='liczba migawek cofania zmian narzędzia `Edit` przechowywanych na sesję; 0 wyłącza cofanie'),
    Variable('FILES_EDIT_VALIDATE', 'str', default='warn', choices=('off', 'warn', 'reject'), description='domyślna kontrola składni plików JSON, TOML, XML i Python po edycji'),
    Variable('FILES_EDIT_WHITESPACE', 'str', default='exact', choices=('exact', 'trailing', 'indent', 'normalize'), description='domyślna tolerancja białych znaków przy dopasowaniu fragmentu w narzędziu `Edit`'),
    Variable('FILES_GLOB_EXCLUDE_DEFAULT', 'str', default='vcs', description='domyślne zestawy wykluczeń narzędzia `SearchFile`, rozdzielone przecinkami (`vcs`, `deps`, `build`, `cache`, `none`)'),
    Variable('FILES_GLOB_TIMEOUT_S', 'int', default=30, minimum=1, description='limit czasu wyszukiwania plików narzędziem `SearchFile` w sekundach'),
    Variable('FILES_GREP_BACKEND', 'str', default='rg', description='program wyszukiwania treści narzędzia `SearchContent`'),
    Variable('FILES_GREP_MAX_FILESIZE', 'str', default='10M', description='największy rozmiar przeszukiwanego pliku w zapisie programu ripgrep (na przykład `10M`)'),
    Variable('FILES_GREP_TIMEOUT_S', 'int', default=60, minimum=1, description='limit czasu wyszukiwania treści narzędziem `SearchContent` w sekundach'),
    Variable('FILES_MAX_BYTES', 'int', default=10485760, minimum=1, description='najwyższy rozmiar pliku w bajtach dla narzędzi `Write`, `Edit` i `NotebookEdit`'),
    Variable('FILES_NOTEBOOK_OUTPUTS', 'str', default='summary', choices=('summary', 'full', 'none'), description='domyślna postać wyjść komórek przy odczycie notebooka Jupyter'),
    Variable('FILES_NOTEBOOK_SOURCE_MAX_CHARS', 'int', default=2000, minimum=0, description='najwyższa liczba znaków źródła jednej komórki notebooka w wyniku odczytu'),
    Variable('FILES_NOTEBOOK_SYNTAX_CHECK', 'bool', default=False, description='kontrola składni komórek Python po zmianie notebooka narzędziem `NotebookEdit`'),
    Variable('FILES_PATHS_PROTECTED', 'str', default='', description='dodatkowe ścieżki chronione przed odczytem i zapisem, rozdzielone dwukropkami; uzupełniają wykaz modułu `secrets_guard`'),
    Variable('FILES_READ_ENCODING_FALLBACK', 'list', default=['utf-8', 'cp1250', 'iso-8859-2'], description='kodowania próbowane kolejno przy odczycie pliku, który nie jest poprawnym UTF-8'),
    Variable('FILES_READ_IMAGE_MAX_BYTES', 'int', default=3500000, minimum=1, description='najwyższy rozmiar obrazu w bajtach przekazywanego w wyniku odczytu; większy obraz jest zmniejszany'),
    Variable('FILES_READ_IMAGE_MODE', 'str', default='block', choices=('block', 'describe'), description='postać obrazu w wyniku odczytu: blok obrazu albo sam opis wymiarów i typu'),
    Variable('FILES_READ_NUMBERS', 'bool', default=True, description='numery wierszy w wyniku narzędzia `Read`'),
    Variable('FILES_ROOTS_ALLOWED', 'list', default=None, description='katalogi, w których narzędzia zapisu mogą zmieniać pliki; bez wartości zapis ogranicza wyłącznie polityka ścieżek chronionych'),
    Variable('FILES_STALE_CHECK', 'bool', default=True, description='odmowa zapisu pliku, który zmienił się od ostatniego odczytu w sesji albo nie był odczytany'),
    Variable('FILES_STATE_DIR', 'str', default='', description='katalog stanu odczytów plików w sesji; bez wartości `$TMPDIR/danaco-tools/files-state`'),
    Variable('FILES_WRITE_SKIP_IDENTICAL', 'bool', default=True, description='pominięcie zapisu, gdy nowa treść jest identyczna z treścią pliku'),
    Variable('FILES_WRITE_VALIDATE', 'str', default='warn', choices=('off', 'warn', 'reject'), description='domyślna kontrola składni plików JSON, TOML, XML i Python po zapisie narzędziem `Write`'),
    Variable('GIT_CONVENTIONAL_COMMITS', 'bool', default=True, description='wymóg formatu Conventional Commits dla komunikatów narzędzia `GitCommit`'),
    Variable('GIT_PROTECTED_BRANCHES', 'list', default=['main', 'master', 'release/*'], description='gałęzie, na których narzędzie `GitCommit` nie tworzy rewizji (wzorce glob)'),
    Variable('GIT_TIMEOUT_S', 'int', default=30, minimum=1, description='limit czasu jednego polecenia git w sekundach'),
    Variable('LSP_IDLE_S', 'int', default=300, minimum=1, description='czas bezczynności w sekundach, po którym serwer języka jest zatrzymywany'),
    Variable('LSP_MAX_SERVERS', 'int', default=4, minimum=1, description='najwyższa liczba serwerów języków działających jednocześnie'),
    Variable('LSP_SERVERS', 'str', default='auto', choices=('auto', 'off'), description='uruchamianie serwerów języków: `auto` uruchamia serwer dostępny na hoście, `off` zostawia wyłącznie analizę lokalną'),
    Variable('NEXUS_HOST', 'str', default=None, description='nazwa hosta programów Danaco dla trybu `remote` (ssh i rsync); bez wartości programy działają na tym hoście'),
    Variable('PROGRAMS_ROOT', 'str', default=None, description='katalog instalacji programów Danaco z podkatalogami `bin`, `catalog` i `agents`; bez wartości `/<host>/danaco-programs`'),
    Variable('PROGRAMS_ASSIGNMENT_RELOAD', 'bool', default=False, description='ponowne wczytanie przydziału po zmianie pliku `ASSIGNMENT` z powiadomieniem `notifications/tools/list_changed`'),
    Variable('PROGRAMS_MODE', 'str', default=None, choices=('local', 'remote'), description='tryb programu `programs`: `local` uruchamia programy na tym hoście, `remote` na hoście `NEXUS_HOST`; bez wartości `remote`, gdy `NEXUS_HOST` wskazuje inny host'),
    Variable('PROGRAMS_PROMPTS', 'bool', default=True, description='udostępnienie skilli programów jako promptów MCP (`prompts/list`, `prompts/get`)'),
    Variable('PROGRAMS_PROMPTS_MAX', 'int', default=100, minimum=1, description='najwyższa liczba promptów MCP w wykazie'),
    Variable('PROGRAMS_RUN_PREVIEW_IMAGES', 'bool', default=False, description='dołączenie pierwszego obrazu wyniku `ProgramsRun` jako bloku `image`'),
    Variable('PROGRAMS_SUBCATEGORIES_FILE', 'str', default=None, description='plik podkategorii katalogu programów; bez wartości plik dołączony do programu `programs`'),
    Variable('SHELL_ENV_ALLOWED', 'list', default=['DANACO_SESSION', 'TMPDIR'], description='nazwy zmiennych procesu serwera przekazywanych poleceniom `Bash` i `PowerShell` obok zestawu systemowego'),
    Variable('SHELL_FOLLOW', 'bool', default=False, description='trzymanie wywołania do końca zadania w tle zamiast zwrotu numeru zadania po 3 sekundach; trzymane wywołanie blokuje model'),
    Variable('SHELL_BASH', 'bool', default=False, description='wystawienie narzędzia `Bash`; bez wartości 1 narzędzie jest ukryte, a powłoką agentów jest `Nurt` (PowerShell zostaje)'),
    Variable('SHELL_FOREGROUND', 'bool', default=True, description='dopuszczenie poleceń na pierwszym planie; 0 wymaga `background=true` w każdym wywołaniu'),
    Variable('SHELL_JOBS_DIR', 'str', default=None, description='katalog zadań w tle; bez wartości `$TMPDIR/danaco-tools/shell-jobs`'),
    Variable('SHELL_JOBS_KEEP_DAYS', 'int', default=2, minimum=0, description='liczba dni przechowywania zakończonych zadań w tle'),
    Variable('SHELL_JOBS_MAX', 'int', default=8, minimum=1, description='najwyższa liczba zadań w tle działających jednocześnie w sesji'),
    Variable('SHELL_JOBS_NOTIFY', 'str', default='exit', choices=('none', 'error', 'exit'), description='powiadomienie o końcu zadania w tle: brak, wyłącznie po błędzie albo po każdym zakończeniu; pole `notify` wywołania ma pierwszeństwo'),
    Variable('SHELL_JOBS_WAIT_MAX_S', 'int', default=3, minimum=0, description='najdłuższe czekanie jednego wywołania `Jobs` albo `Monitor` w sekundach; zmienna może limit 3 sekund wyłącznie skrócić'),
    Variable('SHELL_JOB_PROGRESS', 'str', default=None, description='ścieżka pliku postępu przekazywana procesowi zadania w tle; ustawia ją program `shell`'),
    Variable('SHELL_NURT_PATH', 'str', default='', description='plik programu nurt dla narzędzia `Nurt`; bez wartości program jest szukany w PATH, a potem w katalogu programów Danaco'),
    Variable('SHELL_NURT_HOST_WAIT_S', 'int', default=600, minimum=0, description='czas pierwszego planu etapu `run` narzędzia `Nurt` (`NURT_RUN_WAIT`) przy kliencie, który sam przenosi wywołania w tło (`CLAUDE_CODE_MCP_AUTO_BACKGROUND_MS`); 0 zostawia czas Nurt (3 s)'),
    Variable('SHELL_POWERSHELL_PATH', 'str', default=None, description='plik programu PowerShell dla narzędzia `PowerShell`; bez wartości `pwsh` z PATH, a potem z katalogu `bin` programów Danaco'),
    Variable('SHELL_PROGRESS_REGEX', 'str', default=None, description='domyślne wyrażenie regularne z liczbową grupą 1, które odczytuje procent postępu z wyjścia zadania w tle'),
    Variable('SHELL_TIMEOUT_MAX_S', 'int', default=86400, minimum=1, description='najwyższy dopuszczalny limit czasu zadania w tle w sekundach'),
    Variable('TASKS_AUTO_UNBLOCK', 'bool', default=True, description='zgłaszanie w wyniku zadań odblokowanych przez zamknięcie zadania blokującego'),
    Variable('TASKS_BOARD_SYNC', 'bool', default=True, description='zapis tablicy zadań `tasks.md` i kopii stanu dla klienta po każdej zmianie zadań'),
    Variable('TASKS_DEDUPE', 'bool', default=False, description='zwrot istniejącego otwartego zadania o tym samym temacie zamiast tworzenia kopii; pole `dedupe` wywołania ma pierwszeństwo'),
    Variable('TASKS_DIR', 'str', default=None, description='katalog stanu zadań; bez wartości `$DANACO_SESSION/tasks`, a przy katalogu sesji bez prawa zapisu `$TMPDIR/danaco-tools/tasks`'),
    Variable('TASKS_HISTORY_KEEP', 'int', default=50, minimum=0, description='liczba wpisów historii zmian przechowywanych dla jednego zadania'),
    Variable('TASKS_LIST_DONE_DAYS', 'int', default=7, minimum=0, description='liczba dni, przez które zadania ukończone pozostają w wykazie zadań'),
    Variable('TASKS_LIST_FORMAT', 'str', default='compact', choices=('text', 'compact', 'markdown'), description='domyślna postać wykazu zadań'),
    Variable('TASKS_MAX', 'int', default=500, minimum=1, description='najwyższa liczba zadań w sesji'),
    Variable('TASKS_NATIVE_DIR', 'str', default=None, description='katalog list zadań klienta Code CLI; bez wartości `$CLAUDE_CONFIG_DIR/tasks`'),
    Variable('TASKS_NATIVE_SYNC', 'bool', default=True, description='kopiowanie stanu zadań do listy zadań klienta Code CLI'),
    Variable('TASKS_PROGRESS_BAR', 'bool', default=True, description='pasek postępu przy zadaniach z polem `progress` w widokach i tablicy `tasks.md`'),
    Variable('WEB_FETCH_BATCH', 'bool', default=False, description='udostępnienie pobierania kilku adresów w jednym wywołaniu narzędzia `Fetch` (pole `urls`)'),
    Variable('WEB_FETCH_BATCH_MAX', 'int', default=8, minimum=1, description='najwyższa liczba adresów w jednym wywołaniu wsadowym'),
    Variable('WEB_FETCH_CACHE_TTL_S', 'int', default=900, minimum=0, description='czas ważności pobranej strony w pamięci podręcznej w sekundach; 0 wyłącza pamięć podręczną'),
    Variable('WEB_FETCH_COMPRESSION', 'bool', default=True, description='żądanie odpowiedzi skompresowanej gzip albo deflate (nagłówek `Accept-Encoding`)'),
    Variable('WEB_FETCH_IMAGES', 'str', default='alt', choices=('drop', 'alt'), description='postać obrazów w treści strony: pominięcie albo tekst alternatywny'),
    Variable('WEB_FETCH_LINKS', 'str', default='inline', choices=('inline', 'list', 'none'), description='postać odnośników w treści strony: w tekście, jako wykaz na końcu albo pominięte'),
    Variable('WEB_FETCH_MAIN_ONLY', 'bool', default=True, description='wybór głównej treści strony z pominięciem nawigacji, nagłówków i stopek'),
    Variable('WEB_FETCH_MAX_BYTES', 'int', default=2097152, minimum=1, description='najwyższa liczba bajtów pobieranych z jednego adresu po dekompresji'),
    Variable('WEB_FETCH_OUTLINE_THRESHOLD', 'int', default=0, minimum=0, description='liczba znaków treści, od której wywołanie z polem `outline_first` zwraca zarys strony zamiast treści; 0 wyłącza zarys'),
    Variable('WEB_FETCH_PAGE_BYTES', 'int', default=9500, minimum=1, description='liczba bajtów treści na jedną stronę wyniku stronicowanego'),
    Variable('WEB_FETCH_RETRIES', 'int', default=1, minimum=0, description='liczba ponowień żądania po błędzie sieci, odpowiedzi 429 albo 5xx; pole `retries` wywołania ma pierwszeństwo'),
    Variable('WEB_FETCH_REVALIDATE', 'bool', default=True, description='warunkowe odświeżenie wpisu pamięci podręcznej nagłówkami `If-None-Match` i `If-Modified-Since`'),
    Variable('WEB_FETCH_TIMEOUT_S', 'float', default=30.0, description='limit czasu jednego żądania HTTP w sekundach'),
    Variable('WEB_FETCH_USER_AGENT', 'str', default=None, description='nagłówek `User-Agent` żądań; bez wartości nagłówek domyślny programu `web`'),
    Variable('WEB_HOSTS_DENIED', 'str', default='', description='hosty zabronione dla narzędzi sieciowych: nazwy, domeny, adresy i sieci CIDR rozdzielone przecinkami'),
    Variable('WEB_LOCAL_ALLOWED', 'bool', default=False, description='dopuszczenie adresów lokalnych i prywatnych; domyślnie takie adresy są odrzucane jako ochrona przed SSRF'),
    Variable('WEB_PROGRESS_MIN_BYTES', 'int', default=262144, minimum=0, description='rozmiar odpowiedzi w bajtach, od którego pobieranie wysyła powiadomienia o postępie'),
    Variable('WEB_SEARCH_ENABLED', 'bool', default=True, description='udostępnienie narzędzia `SearchWeb`'),
    Variable('WEB_SEARCH_URL', 'str', default=None, description='adres usługi wyszukiwania narzędzia `SearchWeb`; bez wartości adres domyślny programu `web`'),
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
