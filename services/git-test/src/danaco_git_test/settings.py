# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/settings.py
# Responsibility:   Typed configuration of the engine from DANACO_CODE_MCP_GIT_TEST_* environment variables with defaults and validation.
# Dependencies:     python3 (standard library only)
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Konfiguracja biblioteki wyłącznie ze zmiennych środowiska DANACO_CODE_MCP_GIT_TEST_<NAZWA>: typ, wartość domyślna i walidacja w jednym miejscu; kod nie zna ścieżek żadnego hosta.

Moduł jest jedynym miejscem pakietu, które czyta i zmienia środowisko procesu (`read`, `process_environment`, `child_environment`, `override`,
`run_temporary_directory`).
Wykaz zmiennych na końcu modułu obejmuje każdą zmienną pakietu, a `known_name` rozpoznaje nazwy z wykazu i z rodzin nazw (wiersze z `<`).
"""
from __future__ import annotations

import contextlib
import contextvars
import json
import os
import tempfile
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field

PREFIX = "DANACO_CODE_MCP_GIT_TEST_"
AREA_PREFIX = PREFIX + "AREA_"
TEMPORARY_VARIABLES = ("TMPDIR", "TEMP", "TMP")

TEST_EVENTS_VARIABLE = PREFIX + "TEST_EVENTS_FILE"

_RUN_TEMPORARY: contextvars.ContextVar[str] = contextvars.ContextVar("danaco_git_test_run_temporary", default="")
_TEST_EVENTS: contextvars.ContextVar[str] = contextvars.ContextVar("danaco_git_test_test_events", default="")


def read(name: str, default: str | None = None) -> str | None:
    """Funkcja zwraca tekst zmiennej środowiska `name` albo `default`, gdy zmienna nie jest ustawiona."""
    value = os.environ.get(name)
    return default if value is None else value


EXECUTION_PLACE_VARIABLE = PREFIX + "EXECUTION_PLACE"


def execution_place() -> str:
    """Funkcja zwraca miejsce wykonania przebiegu: `machine` (sesja testowa brokera), `github` (maszyna GitHub) albo pusty napis na hoście serwera."""
    return (read(EXECUTION_PLACE_VARIABLE, "") or "").strip().lower()


def process_environment() -> dict[str, str]:
    """Funkcja zwraca kopię środowiska procesu."""
    return dict(os.environ)


def child_environment() -> dict[str, str]:
    """Funkcja zwraca środowisko programów potomnych: kopię środowiska procesu bez zmiennych `GIT_*` (z wyjątkiem `GIT_INDEX_FILE`).

    W bloku `run_temporary_directory` zmienne TMPDIR, TEMP i TMP wskazują katalog przebiegu testów, a środowisko procesu pozostaje bez zmian."""
    environment = {name: value for name, value in os.environ.items() if not name.startswith("GIT_") or name == "GIT_INDEX_FILE"}
    directory = _RUN_TEMPORARY.get()
    if directory:
        environment.update(dict.fromkeys(TEMPORARY_VARIABLES, directory))
    if _TEST_EVENTS.get():
        environment[TEST_EVENTS_VARIABLE] = _TEST_EVENTS.get()
    return environment


def test_events_file() -> str:
    """Funkcja zwraca plik zdarzeń testów bieżącego przebiegu albo pusty napis poza blokiem `collect_test_events`."""
    return _TEST_EVENTS.get()


@contextlib.contextmanager
def collect_test_events(path: str) -> Iterator[None]:
    """Menedżer kontekstu przekazuje programom potomnym plik zdarzeń testów `path` na czas bloku; wartość dotyczy tylko bieżącego kontekstu wykonania."""
    token = _TEST_EVENTS.set(path)
    try:
        yield
    finally:
        _TEST_EVENTS.reset(token)


@contextlib.contextmanager
def run_temporary_directory(directory: str) -> Iterator[None]:
    """Menedżer kontekstu kieruje katalog tymczasowy programów potomnych do `directory` na czas bloku; wartość dotyczy tylko bieżącego kontekstu wykonania."""
    token = _RUN_TEMPORARY.set(directory)
    try:
        yield
    finally:
        _RUN_TEMPORARY.reset(token)


@contextlib.contextmanager
def override(values: Mapping[str, str]) -> Iterator[None]:
    """Menedżer kontekstu ustawia zmienne `values` na czas bloku i przywraca poprzedni stan (także usuwa zmienne, których wcześniej nie było)."""
    saved = {name: os.environ.get(name) for name in values}
    os.environ.update(values)
    try:
        yield
    finally:
        for name, value in saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


class SettingsError(ValueError):
    """Wyjątek SettingsError oznacza niepoprawną wartość zmiennej środowiska; komunikat podaje nazwę zmiennej i oczekiwaną postać."""


def _integer(env: Mapping[str, str], name: str, default: int, low: int, high: int) -> int:
    """Zwraca liczbę całkowitą zmiennej `PREFIX + name` z przedziału `low`–`high`, a bez wartości `default`."""
    raw = env.get(PREFIX + name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        raise SettingsError(f"{PREFIX}{name} musi być liczbą całkowitą z zakresu {low}..{high}; podano {raw!r}.") from None
    if not low <= value <= high:
        raise SettingsError(f"{PREFIX}{name} musi być liczbą całkowitą z zakresu {low}..{high}; podano {value}.")
    return value


def integer(name: str, default: int, low: int, high: int) -> int:
    """Funkcja zwraca liczbę całkowitą zmiennej `DANACO_CODE_MCP_GIT_TEST_<name>` środowiska procesu z przedziału `low`–`high`; wartość spoza przedziału to SettingsError."""
    return _integer(process_environment(), name, default, low, high)


def runs_directory() -> str:
    """Funkcja zwraca katalog dzienników przebiegów.

    Katalogiem jest zmienna `DANACO_CODE_MCP_GIT_TEST_RUNS_DIR`, a bez niej `$XDG_STATE_HOME/danaco-git-test/runs` (bez XDG_STATE_HOME katalog
    `.local/state/danaco-git-test/runs` w katalogu domowym)."""
    configured = (read(PREFIX + "RUNS_DIR") or "").strip()
    if configured:
        return configured
    state = (read("XDG_STATE_HOME") or "").strip() or os.path.join(os.path.expanduser("~"), ".local", "state")
    return os.path.join(state, "danaco-git-test", "runs")


def _list(env: Mapping[str, str], name: str, separator: str) -> tuple[str, ...]:
    """Zwraca niepuste pozycje zmiennej `PREFIX + name` rozdzielone znakiem `separator`."""
    return tuple(item.strip() for item in env.get(PREFIX + name, "").split(separator) if item.strip())


def area_environment(area: str, env: Mapping[str, str] | None = None) -> dict:
    """Funkcja zwraca nadpisania progów obszaru ze zmiennych `DANACO_CODE_MCP_GIT_TEST_AREA_<ID>_<KLUCZ>` (ID wielkimi literami, myślniki jako podkreślenia, klucz małymi literami).

    Wartość jest JSON-em (liczba, lista, napis w cudzysłowie) albo zwykłym napisem; zmienna ma pierwszeństwo przed sekcją areas.<id> pliku .github/git-test.json."""
    env = process_environment() if env is None else env
    prefix = AREA_PREFIX + area.upper().replace("-", "_") + "_"
    found: dict = {}
    for name, value in env.items():
        if name.startswith(prefix) and len(name) > len(prefix):
            try:
                found[name[len(prefix):].lower()] = json.loads(value)
            except ValueError:
                found[name[len(prefix):].lower()] = value
    return found


@dataclass(frozen=True)
class Settings:
    """Klasa Settings zbiera ustawienia biblioteki; pola odpowiadają zmiennym DANACO_CODE_MCP_GIT_TEST_<NAZWA> (wielkimi literami)."""

    programs_dir: tuple[str, ...] = field(default_factory=tuple)
    remote_url: str = ""
    remote_token_file: str = ""
    remote_tool: str = "ProgramsRun"
    remote_timeout: int = 900
    step_timeout: int = 900
    plugins: tuple[str, ...] = field(default_factory=tuple)
    workdir: str = ""
    base: str = "origin/main"
    node_modules: str = ""
    browsers_path: str = ""
    axe_path: str = ""

    @classmethod
    def from_environment(cls, env: Mapping[str, str] | None = None) -> Settings:
        """Czyta ustawienia ze zmiennych środowiska (domyślnie środowisko procesu); niepoprawna wartość to SettingsError."""
        env = process_environment() if env is None else env
        url = env.get(PREFIX + "REMOTE_URL", "").strip()
        if url and not url.startswith("https://"):
            raise SettingsError(f"{PREFIX}REMOTE_URL musi zaczynać się od https://; podano {url!r}.")
        token = env.get(PREFIX + "REMOTE_TOKEN_FILE", "").strip()
        if url and not token:
            raise SettingsError(f"{PREFIX}REMOTE_URL wymaga {PREFIX}REMOTE_TOKEN_FILE (bezwzględna ścieżka pliku z tokenem).")
        if token and not os.path.isabs(token):
            raise SettingsError(f"{PREFIX}REMOTE_TOKEN_FILE musi być ścieżką bezwzględną; podano {token!r}.")
        return cls(programs_dir=_list(env, "PROGRAMS_DIR", os.pathsep), remote_url=url, remote_token_file=token,
                   remote_tool=env.get(PREFIX + "REMOTE_TOOL", "").strip() or "ProgramsRun", remote_timeout=_integer(env, "REMOTE_TIMEOUT", 900, 5, 86400),
                   step_timeout=_integer(env, "STEP_TIMEOUT", 900, 5, 86400), plugins=_list(env, "PLUGINS", ","),
                   workdir=env.get(PREFIX + "WORKDIR", "").strip() or tempfile.gettempdir(), base=env.get(PREFIX + "BASE", "").strip() or "origin/main",
                     node_modules=env.get(PREFIX + "NODE_MODULES", "").strip(), browsers_path=env.get(PREFIX + "BROWSERS_PATH", "").strip(), axe_path=env.get(PREFIX + "AXE_PATH", "").strip())


DESCRIPTION = [
    ("PROGRAMS_DIR", "katalogi z programami zewnętrznymi (rozdzielone separatorem ścieżek systemu), przeszukiwane przed PATH", "brak"),
    ("REMOTE_URL", "adres HTTPS serwera MCP Danaco dostarczającego programy (odpowiednik ProgramsRun)", "brak (tylko źródło lokalne)"),
    ("REMOTE_TOKEN_FILE", "bezwzględna ścieżka pliku z tokenem serwera; wymagana z REMOTE_URL; wartość tokenu nie trafia do wyników", "brak"),
    ("REMOTE_TOOL", "nazwa narzędzia serwera uruchamiającego programy", "ProgramsRun"),
    ("REMOTE_TIMEOUT", "limit czasu jednego wywołania zdalnego w sekundach (5..86400)", "900"),
    ("STEP_TIMEOUT", "limit czasu jednego programu lokalnego w sekundach (5..86400)", "900"),
    ("PLUGINS", "moduły Pythona z dodatkowymi obszarami (rozdzielone przecinkami), importowane przy starcie", "brak"),
    ("WORKDIR", "katalog nadrzędny katalogów roboczych przebiegu", "katalog tymczasowy systemu"),
    ("BASE", "gałąź bazowa porównań zmian", "origin/main"),
    ("RUNS_DIR", "katalog dzienników przebiegów (events.jsonl, state.json, findings.jsonl, report.json w podkatalogu przebiegu)", "$XDG_STATE_HOME/danaco-git-test/runs"),
    ("RUNS_KEEP", "liczba zachowanych dzienników przebiegów (1..10000); starsze są usuwane przy starcie przebiegu", "20"),
    ("STALL_SECONDS", "sekundy bez zdarzenia i bez przyrostu czasu procesora programów przebiegu, po których dziennik zapisuje zdarzenie stall (5..86400)", "120"),
    ("JOBS", "liczba obszarów wykonywanych naraz (1..1024); tryb fix zawsze wykonuje jeden obszar naraz", "liczba rdzeni procesora"),
    ("CACHE_DIR", "katalog trwałej pamięci podręcznej kompilacji (Cargo, Go, mypy) z podkatalogiem na repozytorium", "<projekt>/build/git-test, gdy projekt ma katalog build/, inaczej $XDG_CACHE_HOME/danaco-git-test/<repozytorium>"),
    ("BUDGET_<POZIOM>_SECONDS", "budżet czasu poziomu haka w sekundach (PRE_COMMIT, PRE_PUSH, FULL, RELEASE; 0 wyłącza); przekroczenie daje informacyjne ustalenie engine.budget-exceeded", "PRE_COMMIT 30, PRE_PUSH 180, FULL 900, RELEASE 2700"),
    ("CACHE_MAX_GB", "limit rozmiaru pamięci podręcznej repozytorium w GB (1..100000), z pierwszeństwem przed polem cache_max_gb pliku .github/git-test.json; po przebiegu usuwane są najdawniej używane jednostki (podkatalogi narzędzi, a w katalogach Cargo jednostki kompilacji)", "40"),
    ("TEST_EVENTS_FILE", "plik zdarzeń testów przebiegu (tests.jsonl); ustawia go biblioteka dla programów potomnych, które zapisują wynik każdego testu (plugin pytest, reporter vitest)", "brak (ustawia biblioteka)"),
    ("SHELL_STEPS_FILE", "plik JSON Lines, do którego skrypt tests/run-all.sh zapisuje kroki (step, status, seconds, path, line, detail); ustawia go biblioteka dla skryptu", "brak (ustawia biblioteka)"),
    ("EXECUTION_PLACE", "miejsce wykonania przebiegu: machine (sesja testowa brokera) albo github; ustawia je polecenie wariantu vm i zadanie wariantu github. Bez niej na hoście kompilatory i narzędzia budowy (cargo, go, node, dotnet, mvn i pokrewne) kończą się błędem z zaleceniem przebiegu w maszynie", "brak (host serwera)"),
    ("BROKER_SOCKET", "gniazdo brokera maszyn wariantu vm (sesje testowe stref linux, windows, windows-arm i android)", "/run/danaco-vm-broker/api.sock"),
    ("GITHUB_CODE_REF", "tag danaco-code-mcp z pakietem danaco_git_test dla workflow wariantu github (wejście code_ref)", "najnowsze wydanie DanacoOfficial/danaco-code-mcp"),
    ("STALL_KILL_SECONDS", "sekundy zawieszenia, po których programy bieżącej jednostki dostają SIGTERM, a jednostka ustalenie engine.step-stalled (10..86400)", "600"),
    ("AREA_<OBSZAR>_<KLUCZ>", "nadpisanie progu albo ścieżki obszaru (na przykład AREA_RULES_LENGTH_MAX_COMPLEXITY=12, AREA_TESTS_TEST_TIMEOUT=900); wartość to JSON albo napis; ma pierwszeństwo przed sekcją areas.<obszar> pliku .github/git-test.json", "wartości z pliku konfiguracji repozytorium albo wartości domyślne obszaru"),
    ("NODE_MODULES", "katalog globalnych modułów node z Playwrightem (NODE_PATH sondy przeglądarki)", "wynik `npm root -g`"),
    ("BROWSERS_PATH", "katalog silników przeglądarek Playwrighta", "katalog wskazany przez `playwright install --dry-run`"),
    ("AXE_PATH", "plik axe.min.js wstrzykiwany do stron", "axe-core z katalogu modułów node"),
    ("ANDROID_SDK", "katalog Android SDK dla kontroli projektów Androida", "brak (kontrola pominięta)"),
    ("CONTRACTS_CHECK_STATUS", "reguła kodów odpowiedzi w obszarze kontraktów (0, false, no albo nie ją wyłącza)", "pole check_status konfiguracji, domyślnie włączona"),
    ("CONTRACTS_MAX_FILE_BYTES", "największy rozmiar pliku czytanego przez kontrolę kontraktów w bajtach", "pole max_file_bytes konfiguracji, domyślnie 2000000"),
    ("DEPENDENCIES_IGNORE", "nazwy pakietów pomijanych w kontroli zależności (rozdzielone przecinkami)", "pole ignore konfiguracji"),
    ("DEPENDENCIES_MAX_FILE_BYTES", "największy rozmiar pliku czytanego przez kontrolę zależności w bajtach", "pole max_file_bytes konfiguracji, domyślnie 2000000"),
    ("HEADERS_ALLOW_DATE", "dopuszczenie daty w polu Version nagłówka pliku (1, true, yes albo tak ją dopuszcza)", "pole allow_date konfiguracji, domyślnie dopuszczona"),
    ("HEADERS_COMMENT_LANGUAGE", "język zgodności komentarzy formalnych funkcji i klas: pl albo en; inna wartość daje ustalenie headers.config-invalid", "pole comment_language konfiguracji, domyślnie pl"),
    ("NAMES_MEMBERS", "ścieżka wykazu członów nazw słownika nazw", "pole members konfiguracji"),
    ("NAMES_TRANSLATIONS", "ścieżka wykazu tłumaczeń słownika nazw", "pole translations konfiguracji"),
    ("NAMES_EXCEPTIONS", "ścieżka wykazu wyjątków słownika nazw", "pole exceptions konfiguracji"),
    ("PROPERTIES_<NAZWA>", "liczbowe ustawienie obszaru testów właściwości (MAX_EXAMPLES, CALL_SECONDS, FILE_TIMEOUT, MAX_FILES)", "pole konfiguracji albo wartość domyślna obszaru"),
    ("MIGRATIONS_<NAZWA>", "ustawienie obszaru migracji; listy rozdzielone przecinkami", "pole konfiguracji albo wartość domyślna obszaru"),
]


def known_name(name: str) -> bool:
    """Funkcja odpowiada, czy `name` jest zmienną pakietu: wiersz wykazu `DESCRIPTION` albo nazwa z rodziny opisanej wierszem z `<`."""
    if not name.startswith(PREFIX):
        return False
    tail = name[len(PREFIX):]
    for suffix, _meaning, _default in DESCRIPTION:
        family = suffix.split("<", 1)[0]
        if tail == suffix or ("<" in suffix and tail.startswith(family) and len(tail) > len(family)):
            return True
    return False

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
