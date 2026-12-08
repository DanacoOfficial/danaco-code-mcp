# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/host_checks.py
# Responsibility:   Checks of the runtime state of a systemd host: executables, directories and configuration paths referenced by units, and references to the old project layout.
# Dependencies:     danaco_git_test/finding.py, danaco_git_test/techniques/host_units.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Reguły `runtime-host.*`: pliki wykonywane przez jednostki, katalogi i warunki jednostek, ścieżki w plikach konfiguracji oraz odwołania do starego układu projektu.
Kontrole sprawdzają wyłącznie istnienie ścieżek; wartości sekretów nie są czytane ani zapisywane w ustaleniach."""
from __future__ import annotations

import os
import re

from danaco_git_test.finding import Finding
from danaco_git_test.techniques.host_units import SECRET_KEY, Directive, Host, Unit, Unreadable, expand, inline_environment, read_lines

EXEC_KEYS = ("ExecStartPre", "ExecStart", "ExecStartPost", "ExecReload", "ExecStop", "ExecStopPost")
PATH_KEYS = ("WorkingDirectory", "RootDirectory", "ReadWritePaths", "ReadOnlyPaths", "InaccessiblePaths", "BindPaths", "BindReadOnlyPaths", "ConditionPathExists", "ConditionPathIsDirectory", "AssertPathExists")
SINGLE_KEYS = ("WorkingDirectory", "RootDirectory")
DEFAULT_UNIT_DIRECTORIES = ("/etc/systemd/system", "/run/systemd/system")
DEFAULT_STALE_LAYOUT = (r"(?:^|/)environments/[^/\s'\"]+/[^/\s'\"]+/data(?:/|\b)",)
CONFIG_NAME = re.compile(r"(?:^Caddyfile$|\.(?:conf|cfg|ini|php|ya?ml|toml|json|properties)$)")
PATH_TOKEN = re.compile(r"(?<![\w:/.~$@%{}*-])(/[\w.@+-]+(?:/[\w.@+-]+)*)")
CREATED_AT_RUNTIME = re.compile(r"\.(?:log|pid|sock|socket|lock|tmp)$")
IGNORED_ROOTS = ("proc", "sys", "dev", "run", "tmp")
IGNORED_PREFIXES = ("/var/run/", "/var/tmp/")
EXEC_PREFIX = "@-+!:"


class HostInspector:
    """Klasa HostInspector sprawdza jednostki hosta i zbiera ustalenia; ścieżki w ustaleniach są względne wobec korzenia repozytorium, a poza nim bezwzględne."""

    def __init__(self, host: Host, project_root: str, options: dict) -> None:
        self.host = host
        self.project_root = os.path.realpath(project_root)
        self.options = options
        self.stale = [re.compile(pattern) for pattern in options.get("stale_layout", DEFAULT_STALE_LAYOUT)]
        self.found: list[Finding] = []
        self.seen: set[tuple] = set()
        self.scanned: set[str] = set()
        self.unreadable: list[str] = []

    def inspect(self) -> list[Finding]:
        """Sprawdza wszystkie jednostki i dodatkowe pliki konfiguracji z opcji `config_files`; zwraca ustalenia bez powtórzeń."""
        directories = self.options.get("unit_dirs", DEFAULT_UNIT_DIRECTORIES)
        for unit in self.host.units(directories, self.options.get("units", ["*"])):
            self.unit(unit)
        for path in self.options.get("config_files", []):
            real = self.host.find(path)
            if real is not None and os.path.isfile(real):
                self.scan_config(real)
        return self.found + self.unverified()

    def locate(self, path: str) -> tuple[str | None, bool]:
        """Zwraca ścieżkę na dysku obiektu hosta (None, gdy nie istnieje) i znacznik, czy dało się to ustalić; brak uprawnień do katalogu na ścieżce daje znacznik fałszu."""
        try:
            return self.host.resolve(path), True
        except Unreadable as error:
            self.unreadable.append(str(error))
            return None, False

    def exists_or_unknown(self, path: str) -> bool:
        """Zwraca prawdę, gdy obiekt istnieje albo nie da się tego ustalić z powodu braku uprawnień; ustalenia o braku obiektu wymagają pewności."""
        real, readable = self.locate(path)
        return real is not None or not readable

    def unverified(self) -> list[Finding]:
        """Zwraca ustalenie środowiskowe `environment.host-unreadable`, gdy brak uprawnień uniemożliwił ustalenie istnienia części ścieżek; obszar jest wtedy niesprawdzony w tej części, a nie błędny."""
        if not self.unreadable:
            return []
        paths = sorted(set(self.unreadable))
        message = f"nie ustalono istnienia {len(paths)} ścieżek hosta z powodu braku uprawnień do katalogu (na przykład `{self.host.host_path(paths[0])}`)"
        return [Finding("environment.host-unreadable", ".", 1, 1, message, "Uruchom kontrolę jako użytkownik z prawem przeglądania katalogów hosta, na przykład root.")]

    def shown(self, real: str) -> str:
        """Zwraca ścieżkę do ustalenia: względną wobec korzenia repozytorium albo bezwzględną ścieżkę hosta."""
        if real == self.project_root or real.startswith(self.project_root + os.sep):
            return os.path.relpath(real, self.project_root).replace(os.sep, "/")
        return self.host.host_path(real)

    def add(self, finding: Finding) -> None:
        """Dodaje ustalenie, jeśli ta sama reguła nie zgłosiła go już w tym samym miejscu z tym samym opisem."""
        key = (finding.rule, finding.path, finding.line, finding.message)
        if key not in self.seen:
            self.seen.add(key)
            self.found.append(finding)

    def unit(self, unit: Unit) -> None:
        """Sprawdza jedną jednostkę: pliki środowiska, polecenia, katalogi i warunki, pliki konfiguracji z argumentów poleceń oraz odwołania do starego układu."""
        variables = inline_environment(unit.directives)
        self.environment_files(unit, variables)
        for key in EXEC_KEYS:
            for item in unit.values(key):
                self.executable(item, variables)
        for key in PATH_KEYS:
            self.directories(unit, key, variables)
        self.stale_in_directives(unit.directives)

    def environment_files(self, unit: Unit, variables: dict[str, str]) -> None:
        """Sprawdza pliki `EnvironmentFile`: brak pliku nieopcjonalnego, ścieżki w wartościach zachowanych kluczy i odwołania do starego układu; uzupełnia słownik zmiennych."""
        for item in unit.values("EnvironmentFile"):
            optional = item.value.startswith("-")
            expanded = expand(item.value.lstrip("-"), variables)
            if expanded is None or not expanded.startswith("/"):
                continue
            real, readable = self.locate(expanded)
            if not readable:
                continue
            if real is None or not os.path.isfile(real):
                if not optional:
                    self.add(Finding("runtime-host.config-path-missing", self.shown(item.file), item.line, 1, f"plik środowiska `{expanded}` wskazany przez EnvironmentFile nie istnieje",
                                     "Utwórz plik środowiska albo popraw ścieżkę w jednostce; wartości sekretów nie są czytane."))
                continue
            self.environment_entries(real, variables)

    def environment_entries(self, real: str, variables: dict[str, str]) -> None:
        """Sprawdza zachowane wpisy pliku środowiska: istnienie ścieżek, odwołania do starego układu i pliki konfiguracji wskazane przez wartości."""
        for entry in self.host.environment(real):
            variables[entry.key] = entry.value
            path = self.shown(real)
            self.check_config_path(path, entry.line, entry.value, f"zmienna `{entry.key}` pliku środowiska")
            self.stale_in_text(path, entry.line, entry.value)
            target = self.host.find(entry.value)
            if target is not None and os.path.isfile(target) and CONFIG_NAME.search(target):
                self.scan_config(target)

    def executable(self, item: Directive, variables: dict[str, str]) -> None:
        """Sprawdza plik wykonywany przez polecenie: istnienie, rodzaj pliku i prawo wykonywania; przedrostek `-` oznacza dopuszczony brak pliku; skanuje też pliki konfiguracji z argumentów."""
        stripped = item.value.lstrip(EXEC_PREFIX)
        optional = "-" in item.value[: len(item.value) - len(stripped)]
        tokens = stripped.split()
        if not tokens:
            return
        program = expand(tokens[0], variables)
        if program is not None and program.startswith("/"):
            self.executable_file(item, program, optional)
        for token in tokens[1:]:
            argument = expand(token, variables)
            if argument is not None:
                self.argument_config(argument)

    def executable_file(self, item: Directive, path: str, optional: bool) -> None:
        """Zgłasza regułę `unit-exec-missing`, gdy plik polecenia nie istnieje (chyba że opcjonalny), jest katalogiem albo nie ma prawa wykonywania."""
        real, readable = self.locate(path)
        place = self.shown(item.file)
        if not readable:
            return
        if real is None:
            if not optional:
                self.add(Finding("runtime-host.unit-exec-missing", place, item.line, 1, f"{item.key} wskazuje plik `{path}`, który nie istnieje (jednostka kończy się statusem 203/EXEC)",
                                 "Wdróż plik w wydaniu albo popraw ścieżkę w jednostce."))
        elif not os.path.isfile(real):
            self.add(Finding("runtime-host.unit-exec-missing", place, item.line, 1, f"{item.key} wskazuje `{path}`, który nie jest plikiem zwykłym", "Wskaż plik wykonywalny."))
        elif not os.stat(real).st_mode & 0o111:
            self.add(Finding("runtime-host.unit-exec-missing", place, item.line, 1, f"{item.key} wskazuje plik `{path}` bez prawa wykonywania", "Nadaj plikowi prawo wykonywania."))

    def argument_config(self, token: str) -> None:
        """Dodaje do skanu plik konfiguracji podany jako argument polecenia (`--config=/ścieżka`, `/ścieżka/Caddyfile`), gdy istnieje i ma nazwę pliku konfiguracji."""
        candidate = token.split("=", 1)[1] if token.startswith("-") and "=" in token else token
        if not candidate.startswith("/") or not CONFIG_NAME.search(os.path.basename(candidate)):
            return
        real = self.host.find(candidate)
        if real is not None and os.path.isfile(real):
            self.scan_config(real)

    def directories(self, unit: Unit, key: str, variables: dict[str, str]) -> None:
        """Zgłasza regułę `unit-workdir-missing` dla ścieżek klucza (WorkingDirectory, ReadWritePaths i pozostałych), które nie istnieją; przedrostek `-` oznacza ścieżkę opcjonalną."""
        items = unit.values(key)
        for item in items[-1:] if key in SINGLE_KEYS else items:
            for raw in item.value.split():
                path = self.directory_path(key, raw, variables)
                if path is None or self.exists_or_unknown(path):
                    continue
                self.add(Finding("runtime-host.unit-workdir-missing", self.shown(item.file), item.line, 1, f"{key} wskazuje `{path}`, który nie istnieje ({self.consequence(key)})",
                                 "Utwórz katalog, przenieś dane z powrotem albo popraw ścieżkę w jednostce."))

    @staticmethod
    def consequence(key: str) -> str:
        """Zwraca skutek braku ścieżki dla klucza jednostki."""
        if key.startswith(("Condition",)):
            return "jednostka zostanie po cichu pominięta"
        if key == "WorkingDirectory":
            return "jednostka kończy się statusem 200/CHDIR"
        return "jednostka kończy się statusem 226/NAMESPACE"

    def directory_path(self, key: str, raw: str, variables: dict[str, str]) -> str | None:
        """Zwraca ścieżkę do sprawdzenia albo None, gdy wpis jest opcjonalny, zanegowany, względny albo zawiera specyfikator, którego nie da się rozwinąć."""
        if key.startswith(("Condition", "Assert")):
            if raw.startswith(("!", "|")):
                return None
        elif raw.startswith("-"):
            return None
        raw = raw.lstrip("-+")
        if key.startswith("Bind"):
            raw = raw.split(":", 1)[0]
        expanded = expand(raw, variables)
        return expanded if expanded is not None and expanded.startswith("/") else None

    def scan_config(self, real: str) -> None:
        """Skanuje plik konfiguracji wiersz po wierszu: istnienie ścieżek bezwzględnych (reguła `config-path-missing`) i odwołania do starego układu; pomija komentarze i wiersze z wyglądem sekretu."""
        if real in self.scanned:
            return
        self.scanned.add(real)
        place = self.shown(real)
        for number, line in enumerate(read_lines(real), 1):
            text = line.strip()
            if not text or text.startswith(("#", ";", "//")) or SECRET_KEY.search(text):
                continue
            self.stale_in_text(place, number, text)
            for match in PATH_TOKEN.finditer(text):
                following = text[match.end(): match.end() + 1]
                if following and following in "*{$%":
                    continue
                self.check_config_path(place, number, match.group(1).rstrip(".,;:"), "plik konfiguracji")

    def check_config_path(self, place: str, number: int, path: str, source: str) -> None:
        """Zgłasza regułę `config-path-missing`, gdy ścieżka istnieje w katalogu głównym hosta tylko z nazwy, a sama nie istnieje; ścieżki tworzone w czasie pracy (dzienniki, gniazda) wymagają katalogu nadrzędnego."""
        parts = [part for part in path.split("/") if part]
        if len(parts) < 2 or parts[0] in IGNORED_ROOTS or path.startswith(IGNORED_PREFIXES) or not self.host.is_directory("/" + parts[0]):
            return
        target = os.path.dirname(path) if CREATED_AT_RUNTIME.search(path) else path
        if not self.exists_or_unknown(target):
            self.add(Finding("runtime-host.config-path-missing", place, number, 1, f"{source} wskazuje ścieżkę `{target}`, która nie istnieje",
                             "Popraw ścieżkę na istniejącą w bieżącym układzie albo utwórz brakujący katalog."))

    def stale_in_directives(self, directives: list[Directive]) -> None:
        """Szuka odwołań do starego układu w przypisaniach jednostki."""
        for item in directives:
            self.stale_in_text(self.shown(item.file), item.line, item.key + "=" + item.value)

    def stale_in_text(self, place: str, number: int, text: str) -> None:
        """Zgłasza regułę `stale-layout-reference` dla każdego wzorca starego układu znalezionego w tekście."""
        for pattern in self.stale:
            match = pattern.search(text)
            if match is not None:
                self.add(Finding("runtime-host.stale-layout-reference", place, number, 1, f"odwołanie do ścieżki starego układu projektu: `{match.group(0).strip('/')}`",
                                 "Zastąp ścieżkę odpowiednikiem z bieżącego układu projektu."))

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
