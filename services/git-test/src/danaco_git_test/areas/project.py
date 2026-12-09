# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/areas/project.py
# Responsibility:   Project areas: environment configuration, project standard layer 1, secrets scan and dependency audit.
# Dependencies:     danaco_git_test/techniques/configurability.py, danaco_git_test/area.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Obszary projektu: konfigurowalność (wartości środowiska w kodzie, `.env.example`), standard projektu (warstwa 1: skrypt `tools/standard/check-project-standard.py` repozytorium),
skan sekretów (gitleaks) i audyt zależności (osv-scanner, tylko release)."""
from __future__ import annotations

import json
import os
import re
import sys

from danaco_git_test.area import Area, AreaContext
from danaco_git_test.finding import Finding
from danaco_git_test.providers import ProgramMissing
from danaco_git_test.registry import register
from danaco_git_test.techniques import configurability

EXCEPTIONS_FILE = ".github/git-test-exceptions.tsv"
STANDARD_SCRIPT = "tools/standard/check-project-standard.py"


def environment_prefix(root: str, config: dict, git_output: str) -> str:
    """Zwraca przedrostek zmiennych środowiska projektu: DANACO_<PROJEKT>_ z nazwy repozytorium zdalnego (albo katalogu), chyba że config.env_prefix ustala inny."""
    explicit = config.get("env_prefix")
    if explicit is not None:
        return str(explicit)
    name = os.path.basename(git_output.strip().rstrip("/")).removesuffix(".git") if git_output.strip() else os.path.basename(root)
    if name in ("repository", ""):
        name = os.path.basename(os.path.dirname(root))
    project = name[len("danaco-"):] if name.startswith("danaco-") else name
    return "DANACO_" + re.sub(r"[^A-Z0-9]+", "_", project.upper()).strip("_") + "_"


@register
class Configurability(Area):
    """Klasa Configurability wykrywa wartości zależne od środowiska zapisane w kodzie i niezgodność `.env.example` z odczytami zmiennych."""

    id = "config"
    title = "konfigurowalność"
    scopes = ("staged", "full", "release")

    def analyze(self, ctx: AreaContext) -> list[Finding]:
        """Zwraca ustalenia testu konfigurowalności na plikach zakresu; `.env.example` jest porównywany tylko w zakresach pełnych."""
        contents = {name: ctx.read(name) for name in ctx.files if os.path.isfile(ctx.path(name))}
        env_path = ctx.path(".env.example")
        env_text = ctx.read(".env.example") if os.path.exists(env_path) and not ctx.limited else None
        exceptions = ctx.read(EXCEPTIONS_FILE) if os.path.exists(ctx.path(EXCEPTIONS_FILE)) else ""
        settings = dict(ctx.config.get("configurability", {}), **ctx.area_config(self.id))
        settings["env_prefix"] = environment_prefix(ctx.root, settings, ctx.git("config", "--get", "remote.origin.url"))
        raw, errors = configurability.scan(contents, env_text, settings, exceptions)
        found = [Finding(f"config.{item.rule}", item.path, item.line or 1, 1, item.text, item.hint, self.id) for item in raw]
        found += [Finding("config.exceptions", EXCEPTIONS_FILE, number, 1, error, "Popraw wiersz wyjątku: reguła, wzorzec ścieżki, wzorzec treści i uzasadnienie.", self.id) for number, error in errors]
        return found


@register
class ProjectStandard(Area):
    """Klasa ProjectStandard uruchamia kontrolę standardu projektu warstwy 1 skryptem repozytorium (w zakresie staged szybki podzbiór)."""

    id = "standard"
    title = "standard projektu"
    scopes = ("staged", "full", "release")
    programs = ("python3",)

    def analyze(self, ctx: AreaContext) -> list[Finding]:
        """Uruchamia skrypt warstwy 1 w formacie TSV (reguła, ścieżka, wiersz, opis, poprawka) i zwraca jego ustalenia; brak skryptu to ustalenie layout.missing."""
        if not os.path.exists(ctx.path(STANDARD_SCRIPT)):
            return [Finding("standard.script-missing", STANDARD_SCRIPT, 1, 1, f"brak {STANDARD_SCRIPT}", "Dodaj kontrolę standardu z szablonu repozytorium Danaco.", self.id)]
        done = ctx.run_program(sys.executable, ["-I", ctx.path(STANDARD_SCRIPT), "--root", ctx.root, "--staged" if ctx.scope == "staged" else "--full", "--format", "tsv"])
        found = []
        for line in done.stdout.splitlines():
            columns = line.split("\t")
            if len(columns) >= 4 and "." in columns[0]:
                number = int(columns[2]) if columns[2].isdigit() else 1
                found.append(Finding(columns[0], columns[1], number or 1, 1, columns[3], columns[4] if len(columns) > 4 else "", self.id))
        if done.code not in (0, 1) and not found:
            raise ProgramMissing("check-project-standard", [f"skrypt zakończył się kodem {done.code}: {done.stderr.strip()[-200:]}"])
        return found


@register
class Secrets(Area):
    """Klasa Secrets skanuje sekrety programem gitleaks (zmiany w indeksie albo zakres względem gałęzi bazowej); wartości sekretów nie trafiają do wyniku."""

    id = "secrets"
    title = "sekrety"
    scopes = ("staged", "full", "release")
    programs = ("gitleaks",)

    def analyze(self, ctx: AreaContext) -> list[Finding]:
        """Uruchamia gitleaks z redakcją i zwraca po jednym ustaleniu na wykryty sekret: plik, wiersz i reguła gitleaks, bez wartości."""
        arguments = ["git", "--pre-commit", "--staged"] if ctx.scope == "staged" else ["git", f"--log-opts={ctx.settings.base}..HEAD"]
        report = os.path.join(ctx.workdir, "gitleaks.json")
        done = ctx.run_program("gitleaks", [*arguments, "--no-banner", "--redact", "--report-format", "json", "--report-path", report, "."])
        found = []
        if os.path.exists(report):
            with open(report, encoding="utf-8") as stream:
                for item in json.load(stream) or []:
                    found.append(Finding(f"secrets.{item.get('RuleID', 'secret')}", item.get("File", ""), int(item.get("StartLine") or 1), int(item.get("StartColumn") or 1),
                                         f"wykryty sekret reguły {item.get('RuleID', 'secret')} (wartość ukryta)", "Usuń sekret z historii i unieważnij go; wartości trzymaj poza repozytorium.", self.id))
        elif done.code:
            found.append(Finding("secrets.detected", ".", 1, 1, "gitleaks wykrył sekrety (raport niedostępny)", "Uruchom gitleaks lokalnie z --report-path.", self.id))
        return found


@register
class Audit(Area):
    """Klasa Audit wykonuje audyt zależności osv-scanner z lokalnej bazy (tylko release)."""

    id = "audit"
    title = "audyt zależności"
    scopes = ("release",)
    programs = ("osv-scanner",)

    def analyze(self, ctx: AreaContext) -> list[Finding]:
        """Uruchamia osv-scanner offline z raportem JSON i zwraca jedno ustalenie na każdy podatny pakiet.

        Ustalenie podaje plik manifestu lub blokady z wierszem pakietu, pakiet, wersję, identyfikatory i opis podatności oraz wersję z poprawką.
        Kod 128 (brak manifestów) nie daje ustaleń, a inny kod bez raportu daje ustalenie środowiskowe z końcówką wyjścia."""
        done = ctx.run_program("osv-scanner", ["scan", "source", "--offline", "--format", "json", "-r", "."])
        if done.code in (0, 128):
            return []
        try:
            report = json.loads(done.stdout[done.stdout.find("{"):]) if "{" in done.stdout else {}
        except ValueError:
            report = {}
        found = audit_findings(ctx.root, report, self.id)
        if found:
            return found
        lines = [line.strip() for line in done.stdout.splitlines() if line.strip()]
        if done.code == 1 and lines:
            relevant = [line for line in lines if re.search(r"(?i)vulnerab|CVE-|GHSA-|PYSEC-|RUSTSEC-|GO-\d{4}-|affected", line) and not re.search(r"(?i)^0 vulnerabilit", line)]
            summary = "; ".join((relevant or lines)[:5])[:600]
            return [Finding("audit.vulnerable-dependency", ".", 1, 1, f"osv-scanner zgłosił podatne zależności (raport bez listy pakietów w formacie JSON): {summary}",
                            "Zaktualizuj zależności do wersji bez znanych podatności; listę pakietów podaje osv-scanner scan source --offline --format table -r .", self.id,
                            reproduction="osv-scanner scan source --offline -r .")]
        tail = " ".join((done.stderr.strip() or done.stdout.strip()).splitlines()[-3:])[:400]
        return [Finding("environment.audit-unavailable", ".", 1, 1, f"osv-scanner zakończył się kodem {done.code} bez listy podatnych pakietów: {tail}",
                        "Zaktualizuj lokalną bazę osv-scanner (osv-scanner scan --offline-vulnerabilities --download-offline-databases) i powtórz audyt.", self.id)]


def _fixed_versions(vulnerability: dict, package: str) -> list[str]:
    """Funkcja zwraca wersje z poprawką podatności dla pakietu (zdarzenia `fixed` zakresów sekcji affected)."""
    versions = []
    for affected in vulnerability.get("affected", []) or []:
        if (affected.get("package") or {}).get("name") != package:
            continue
        for entry in affected.get("ranges", []) or []:
            versions += [event["fixed"] for event in entry.get("events", []) if event.get("fixed")]
    return sorted(set(versions))


def _package_line(root: str, manifest: str, package: str) -> int:
    """Funkcja zwraca wiersz pierwszego wystąpienia nazwy pakietu w pliku manifestu albo blokady (1, gdy go nie ma)."""
    try:
        with open(os.path.join(root, manifest), encoding="utf-8", errors="replace") as stream:
            for number, line in enumerate(stream, 1):
                if re.search(rf"(?<![\w.-]){re.escape(package)}(?![\w.-])", line):
                    return number
    except OSError:
        pass
    return 1


def vulnerability_text(package: dict, groups: list[dict], vulnerabilities: list[dict]) -> str:
    """Funkcja zwraca opis podatnego pakietu: nazwa, wersja, ekosystem, identyfikatory podatności, najwyższa ocena CVSS i pierwszy opis podatności."""
    identifiers = [", ".join(group.get("ids", [])) for group in groups]
    severity = max((str(group.get("max_severity") or "") for group in groups), default="")
    summary = next((item.get("summary") for item in vulnerabilities if item.get("summary")), "")
    ecosystem = package.get("ecosystem", "")
    text = f"pakiet {package.get('name', '?')} {package.get('version', '?')}" + (f" ({ecosystem})" if ecosystem else "")
    text += f" ma {len(groups)} znanych podatności: {'; '.join(identifiers)}"
    return text + (f"; najwyższa ocena CVSS {severity}" if severity else "") + (f". {summary}" if summary else "")


def package_finding(root: str, manifest: str, entry: dict, area: str) -> Finding | None:
    """Funkcja zwraca ustalenie jednego pakietu raportu osv-scanner albo None, gdy pakiet nie ma podatności."""
    package = entry.get("package") or {}
    name = package.get("name", "?")
    vulnerabilities = entry.get("vulnerabilities", []) or []
    if not vulnerabilities:
        return None
    message = vulnerability_text(package, entry.get("groups") or [{"ids": [item.get("id", "?")]} for item in vulnerabilities], vulnerabilities)
    fixed = sorted({value for item in vulnerabilities for value in _fixed_versions(item, name)})
    expected = f"zaktualizuj {name} do wersji {fixed[-1]} lub nowszej" if fixed else f"zastąp pakiet {name} albo przypnij wersję bez podatności (baza nie podaje wersji z poprawką)"
    return Finding("audit.vulnerable-dependency", manifest, _package_line(root, manifest, name), 1, message, expected, area,
                   reproduction=f"osv-scanner scan source --offline -r {manifest}")


def audit_findings(root: str, report: dict, area: str = "audit") -> list[Finding]:
    """Funkcja zwraca ustalenia raportu JSON osv-scanner: jedno na podatny pakiet z miejscem w manifeście, wersją, identyfikatorami, opisem i wersją z poprawką."""
    found = []
    for result in report.get("results", []) or []:
        source = (result.get("source") or {}).get("path", "")
        manifest = os.path.relpath(source, root) if os.path.isabs(source) else (source or ".")
        found += [item for entry in result.get("packages", []) or [] for item in [package_finding(root, manifest, entry, area)] if item is not None]
    return found

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
