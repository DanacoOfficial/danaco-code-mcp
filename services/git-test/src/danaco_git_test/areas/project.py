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
        found += [Finding("config.exceptions", EXCEPTIONS_FILE, 1, 1, error, "Popraw wiersz wyjątku: reguła, wzorzec ścieżki, wzorzec treści i uzasadnienie.", self.id) for error in errors]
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
        """Uruchamia osv-scanner offline; niezerowy kod to ustalenie z końcówką wyjścia."""
        done = ctx.run_program("osv-scanner", ["scan", "source", "--offline", "-r", "."])
        if done.code == 0:
            return []
        return [Finding("audit.vulnerable-dependency", ".", 1, 1, "osv-scanner zgłosił podatne zależności: " + (done.stdout.strip().splitlines() or [""])[-1][:200], "Zaktualizuj zależności do wersji bez znanych podatności.", self.id)]

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
