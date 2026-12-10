# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/areas/repository.py
# Responsibility:   Areas of the whole repository: whitespace, commits, dead code, shell tests, test quality, tests touched by a change, property and contract tests.
# Dependencies:     danaco_git_test/area.py, danaco_git_test/registry.py, danaco_git_test/techniques/languages/ecosystems.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Obszary całego repozytorium: białe znaki i końce wierszy (`git diff --check`), commity (Conventional Commits i DCO skryptem `tools/ci/check-commits.sh`),
martwy kod Pythona (vulture), testy powłoki repozytorium (`tests/run-all.sh`), jakość testów (pokrycie i wynik mutacji programem danaco-quality-check),
testy dotknięte zmianą (zakres changed, hak pre-push) oraz testy właściwości i kontraktowe (pytest z Hypothesis, katalogi kontraktów, Schemathesis).

Składniki repozytorium wyznaczają manifesty (`pyproject.toml`, `requirements.txt`, `package.json`, `go.mod`, `Cargo.toml`) albo pole `components` pliku
`.github/git-test.json` (lista obiektów z polami `path` i `stack`)."""
from __future__ import annotations

import json
import os
import re
import time

from danaco_git_test.area import Area, AreaContext
from danaco_git_test.finding import FAIL, MISSING, OK, SKIPPED, AreaResult, Finding
from danaco_git_test.providers import ProgramMissing, ProviderError
from danaco_git_test.registry import register
from danaco_git_test.settings import read
from danaco_git_test.techniques.languages.ecosystems import is_excluded

MANIFESTS = {"pyproject.toml": "python", "requirements.txt": "python", "package.json": "node", "go.mod": "go", "Cargo.toml": "rust"}
SKIPPED_DIRECTORIES = ("node_modules", "vendor", "target", "dist", "build", ".venv")
OUTPUT_TAIL_LINES = 25
LOCATED_LINE = re.compile(r"^(?P<path>[^:\n]+):(?P<line>\d+): (?P<message>.+)$")
COMMIT_LINE = re.compile(r"^commit (?P<commit>[0-9a-f]{7,40}): (?P<message>.+)$")
COMMITS_SCRIPT = "tools/ci/check-commits.sh"
SHELL_TESTS_SCRIPT = "tests/run-all.sh"
SHELL_STEPS_VARIABLE = "DANACO_CODE_MCP_GIT_TEST_SHELL_STEPS_FILE"
SHELL_STEP_FAILED = ("fail", "failed", "error")
NO_TESTS_EXIT_CODE = 5


def find_components(files: list[str], config: dict) -> list[dict]:
    """Zwraca składniki repozytorium (katalog i stos) z manifestów, z pominięciem katalogów zależności i wyników budowy; pole `components` konfiguracji ma pierwszeństwo."""
    if config.get("components"):
        return list(config["components"])
    found: dict[tuple[str, str], dict] = {}
    for name in files:
        base = os.path.basename(name)
        if base not in MANIFESTS or any(part in SKIPPED_DIRECTORIES for part in name.split("/")):
            continue
        directory = os.path.dirname(name) or "."
        found.setdefault((directory, MANIFESTS[base]), {"path": directory, "stack": MANIFESTS[base]})
    return sorted(found.values(), key=lambda item: (item["path"], item["stack"]))


def inside(component: dict, name: str) -> bool:
    """Zwraca prawdę, gdy plik leży w katalogu składnika."""
    return component["path"] == "." or name.startswith(component["path"] + "/")


def relative_to(component: dict, name: str) -> str:
    """Zwraca ścieżkę pliku względem katalogu składnika."""
    return name if component["path"] == "." else name[len(component["path"]) + 1:]


def in_repository(component: dict, name: str) -> str:
    """Zwraca ścieżkę względem korzenia repozytorium dla ścieżki podanej względem katalogu składnika."""
    name = os.path.normpath(name)
    return name if component["path"] == "." else os.path.normpath(os.path.join(component["path"], name))


def tail(text: str) -> list[str]:
    """Zwraca ostatnie niepuste wiersze wyjścia programu."""
    return [line for line in text.strip().splitlines() if line.strip()][-OUTPUT_TAIL_LINES:]


@register
class Whitespace(Area):
    """Klasa Whitespace zgłasza błędy białych znaków i końców wierszy wykryte przez `git diff --check`: w indeksie (staged), w zmianach względem bazy (changed) albo w całym drzewie HEAD."""

    id = "whitespace"
    title = "białe znaki i końce wierszy"
    scopes = ("staged", "full", "release")
    programs = ("git",)

    def analyze(self, ctx: AreaContext) -> list[Finding]:
        """Zwraca jedno ustalenie na wiersz z błędem białych znaków; korpusy błędów i narzędzia weryfikacji są pomijane."""
        if ctx.scope == "staged":
            arguments = ["diff", "--cached", "--check"]
        elif ctx.scope == "changed":
            arguments = ["diff", "--check", f"{ctx.settings.base}...HEAD"]
        else:
            empty_tree = ctx.git("hash-object", "-t", "tree", "/dev/null").strip()
            arguments = ["diff", "--check", empty_tree, "HEAD"]
        found = []
        for line in ctx.git(*arguments).splitlines():
            match = LOCATED_LINE.match(line)
            if match and not is_excluded(match["path"]):
                found.append(Finding("whitespace.diff-check", match["path"], int(match["line"]), 1, match["message"].rstrip("."),
                                     "Usuń białe znaki na końcu wiersza i mieszane wcięcia; końce wierszy zgodne z .gitattributes.", self.id))
        return found


@register
class Commits(Area):
    """Klasa Commits sprawdza commity od gałęzi bazowej skryptem `tools/ci/check-commits.sh` (Conventional Commits 1.0.0 i podpis DCO)."""

    id = "commits"
    title = "commity (Conventional Commits i DCO)"
    scopes = ("changed", "full", "release")
    programs = ("bash",)

    def analyze(self, ctx: AreaContext) -> list[Finding]:
        """Zwraca ustalenie na każdy wiersz zgłoszenia skryptu; brak skryptu albo nieznana gałąź bazowa oznacza brak kontroli commitów w repozytorium."""
        if not os.path.exists(ctx.path(COMMITS_SCRIPT)) or not ctx.git("rev-parse", "--verify", "--quiet", ctx.settings.base).strip():
            return []
        done = ctx.run_program("bash", [ctx.path(COMMITS_SCRIPT), ctx.settings.base, "HEAD"])
        if done.code == 0:
            return []
        found = []
        for line in tail(done.stdout + "\n" + done.stderr):
            match = COMMIT_LINE.match(line)
            message = f"commit {match['commit'][:12]}: {match['message']}" if match else line
            found.append(Finding("commits.convention", COMMITS_SCRIPT, 1, 1, message,
                                 "Popraw temat (typ(zakres): opis, do 72 znaków) i dodaj Signed-off-by (git commit -s); historię gałęzi popraw przez git rebase -i.", self.id))
        return found or [Finding("commits.convention", COMMITS_SCRIPT, 1, 1, f"skrypt zakończył się kodem {done.code} bez opisu", "Uruchom skrypt ręcznie i popraw zgłoszone commity.", self.id)]


@register
class DeadCode(Area):
    """Klasa DeadCode wykrywa martwy kod Pythona programem vulture (pewność co najmniej 80 procent) w każdym składniku Pythona."""

    id = "dead-code"
    title = "martwy kod"
    scopes = ("staged", "full", "release")
    programs = ("vulture",)

    def analyze(self, ctx: AreaContext) -> list[Finding]:
        """Zwraca ustalenia vulture: w zakresach staged i changed tylko dla zmienionych plików Pythona składnika, w pozostałych dla całego składnika."""
        found = []
        confidence = str(ctx.area_config(self.id).get("min_confidence", 80))
        for component in find_components(ctx.all_files, ctx.config):
            if component["stack"] != "python":
                continue
            if ctx.limited:
                targets = [relative_to(component, name) for name in ctx.files if name.endswith(".py") and inside(component, name) and not is_excluded(name)]
                if not targets:
                    continue
            else:
                targets = ["."]
            done = ctx.run_program("vulture", [*targets, "--min-confidence", confidence], cwd=ctx.path(component["path"]))
            for line in done.stdout.splitlines():
                match = LOCATED_LINE.match(line)
                if match and not is_excluded(in_repository(component, match["path"])):
                    found.append(Finding("dead-code.unused", in_repository(component, match["path"]), int(match["line"]), 1, match["message"],
                                         "Usuń nieużywany kod albo dopisz jego użycie; świadome wyjątki zapisz w liście dozwolonych vulture.", self.id, "python"))
        return found


@register
class ShellTests(Area):
    """Klasa ShellTests uruchamia testy powłoki repozytorium skryptem `tests/run-all.sh`, jeśli skrypt istnieje."""

    id = "shell-tests"
    title = "testy repozytorium (tests/run-all.sh)"
    scopes = ("changed", "full", "release")
    programs = ("bash",)

    def analyze(self, ctx: AreaContext) -> list[Finding]:
        """Zwraca ustalenie dla każdego niezaliczonego kroku z pliku kroków skryptu, a bez pliku kroków jedno ustalenie z końcówką wyjścia.

        Skrypt dostaje w zmiennej `DANACO_CODE_MCP_GIT_TEST_SHELL_STEPS_FILE` ścieżkę pliku JSON Lines; każdy wiersz opisuje krok polami
        `step`, `status` (`ok`, `fail`, `skip`), `seconds`, `path`, `line` i `detail`. Kod wyjścia różny od zera bez niezaliczonego kroku daje
        ustalenie z końcówką wyjścia.
        """
        if not os.path.exists(ctx.path(SHELL_TESTS_SCRIPT)):
            return []
        steps_file = os.path.join(ctx.workdir, f"shell-steps-{os.getpid()}-{time.monotonic_ns()}.jsonl")
        done = ctx.run_program("bash", [ctx.path(SHELL_TESTS_SCRIPT)], env={SHELL_STEPS_VARIABLE: steps_file})
        found = shell_step_findings(read_shell_steps(steps_file), ctx.all_files or ctx.files, self.id)
        if found or done.code == 0:
            return found
        detail = " | ".join(tail(done.stdout + "\n" + done.stderr)[-5:])
        return [Finding("tests.shell-failed", SHELL_TESTS_SCRIPT, 1, 1, f"testy powłoki zakończyły się kodem {done.code}: {detail}", "Uruchom tests/run-all.sh i popraw zgłoszone testy.", self.id)]


def read_shell_steps(path: str) -> list[dict]:
    """Funkcja zwraca kroki zapisane przez skrypt testów powłoki (obiekty JSON z pliku JSON Lines); brak pliku i wiersze niepoprawne pomija."""
    if not os.path.exists(path):
        return []
    steps = []
    with open(path, encoding="utf-8", errors="replace") as stream:
        for line in stream:
            try:
                item = json.loads(line)
            except ValueError:
                continue
            if isinstance(item, dict) and item.get("step"):
                steps.append(item)
    return steps


def shell_step_findings(steps: list[dict], files: list[str], area: str) -> list[Finding]:
    """Funkcja zwraca ustalenie `tests.shell-failed` dla każdego kroku o stanie `fail`, `failed` albo `error`, z plikiem kroku, gdy należy do repozytorium."""
    found = []
    for step in steps:
        if str(step.get("status", "")).lower() not in SHELL_STEP_FAILED:
            continue
        path = str(step.get("path") or "")
        line = step.get("line") if isinstance(step.get("line"), int) and step["line"] > 0 else 1
        if path not in files:
            path, line = SHELL_TESTS_SCRIPT, 1
        seconds = step.get("seconds")
        timing = f" po {seconds:g} s" if isinstance(seconds, (int, float)) else ""
        detail = str(step.get("detail") or "").strip()
        message = f"krok {step['step']} testów powłoki nie przeszedł{timing}" + (f": {detail}" if detail else "")
        found.append(Finding("tests.shell-failed", path, line, 1, message, f"Popraw krok {step['step']} skryptu tests/run-all.sh.", area,
                             reproduction=f"bash {SHELL_TESTS_SCRIPT}"))
    return found


def quality_findings(code: int, output: str, errors: str, area: str) -> list[Finding]:
    """Ocenia wynik JSON programu danaco-quality-check: pole `ok`, przyczyny w `reasons` i niezaliczone kroki języków; wyjście bez JSON ocenia kod wyjścia."""
    try:
        data = json.loads(output)
    except ValueError:
        if code == 0:
            return []
        return [Finding("quality.failed", ".", 1, 1, line, "Popraw testy tak, aby program jakości zakończył się kodem 0.", area) for line in tail(output + "\n" + errors)]
    if not isinstance(data, dict):
        data = {}
    if data.get("ok") and code == 0:
        return []
    found = [Finding("quality.threshold", ".", 1, 1, f"przyczyna: {reason}", "Uzupełnij testy zmienionych wierszy i zabij przeżywające mutanty.", area) for reason in data.get("reasons", [])]
    for language in data.get("languages", []):
        for step in language.get("steps", []):
            if not step.get("ok", True):
                found.append(Finding("quality.step", ".", 1, 1, f"{language.get('language', '?')}:{step.get('name', '?')}: {step.get('description', '')}".strip(),
                                     "Popraw krok wskazany przez program jakości.", area))
    return found or [Finding("quality.failed", ".", 1, 1, "program jakości zakończył się niepowodzeniem", "Uruchom danaco-quality-check --quality i popraw zgłoszone kroki.", area)]


@register
class Quality(Area):
    """Klasa Quality ocenia jakość testów programem danaco-quality-check: pokrycie zmienionych wierszy i wynik mutacji względem gałęzi bazowej."""

    id = "quality"
    title = "jakość testów (pokrycie i mutacje)"
    programs = ("danaco-quality-check",)

    def analyze(self, ctx: AreaContext) -> list[Finding]:
        """Uruchamia program z progami z pola `quality` konfiguracji (domyślnie pokrycie 100 i mutacje 90 procent) i zwraca ustalenia z jego werdyktu."""
        limits = {**ctx.config.get("quality", {}), **ctx.area_config(self.id)}
        arguments = ["--quality", "--json", "--base", ctx.settings.base, "--coverage-min", str(limits.get("coverage", 100)), "--mutation-score-min", str(limits.get("mutation", 90))]
        done = ctx.run_program("danaco-quality-check", arguments)
        return quality_findings(done.code, done.stdout, done.stderr, self.id)


@register
class ChangedTests(Area):
    """Klasa ChangedTests uruchamia testy dotknięte zmianą względem gałęzi bazowej programem danaco-quality-check (zakres changed, hak pre-push)."""

    id = "changed-tests"
    title = "testy dotknięte zmianą"
    scopes = ("changed",)
    programs = ("danaco-quality-check",)

    def analyze(self, ctx: AreaContext) -> list[Finding]:
        """Zwraca ustalenie z końcówką wyjścia, gdy testy dotknięte zmianą nie przechodzą."""
        done = ctx.run_program("danaco-quality-check", ["--base", ctx.settings.base])
        if done.code == 0:
            return []
        detail = " | ".join(tail(done.stdout + "\n" + done.stderr)[-5:])
        return [Finding("tests.changed-failed", ".", 1, 1, f"testy dotknięte zmianą zakończyły się kodem {done.code}: {detail}", "Uruchom danaco-quality-check --base i popraw zgłoszone testy.", self.id)]


@register
class PropertyTests(Area):
    """Klasa PropertyTests uruchamia testy właściwości (pytest z markerem, Hypothesis), testy kontraktowe z katalogów kontraktów i Schemathesis wobec schematu OpenAPI."""

    id = "property-tests"
    title = "testy właściwości i kontraktowe"

    def step(self, ctx: AreaContext, name: str, program: str, arguments: list[str], cwd: str) -> AreaResult | None:
        """Wykonuje jeden krok programem dostawcy; brak testów do uruchomienia (kod 5 pytest, wszystkie testy odfiltrowane) daje None."""
        started = time.perf_counter()
        try:
            done = ctx.run_program(program, arguments, cwd=ctx.path(cwd))
        except ProgramMissing as error:
            return AreaResult(self.id, name, MISSING, time.perf_counter() - started, [f"błąd: {error}"])
        except ProviderError as error:
            return AreaResult(self.id, name, FAIL, time.perf_counter() - started, [f"program kontroli nie wykonał pracy: {error}"])
        output = done.stdout + "\n" + done.stderr
        if program == "pytest" and (done.code == NO_TESTS_EXIT_CODE or (done.code and ("no tests ran" in output or "deselected" in output))):
            return None
        if done.code == 0:
            return AreaResult(self.id, name, OK, time.perf_counter() - started, [])
        finding = Finding("tests.property-failed", cwd, 1, 1, f"{name}: kod wyjścia {done.code}", "Popraw kod albo test wskazany w wyjściu programu.", self.id)
        return AreaResult(self.id, name, FAIL, time.perf_counter() - started, tail(output), [finding])

    def run(self, ctx: AreaContext) -> list[AreaResult]:
        """Zwraca kroki testów właściwości każdego składnika Pythona, katalogów kontraktów i Schemathesis; bez testów do uruchomienia jeden krok `skipped`."""
        configuration = {**ctx.config, **ctx.area_config(self.id)}
        marker = str(configuration.get("property_marker", "property"))
        planned: list[AreaResult | None] = []
        for component in find_components(ctx.all_files, ctx.config):
            if component["stack"] == "python":
                planned.append(self.step(ctx, f"testy właściwości {component['path']}", "pytest", ["-q", "-p", "no:cacheprovider", "-n", "auto", "-m", marker, "--hypothesis-seed=random"], component["path"]))
        contract = configuration.get("contract", {})
        for directory in contract.get("directories", ["contracts"]):
            if any(name.startswith(directory + "/") and "test" in os.path.basename(name) for name in ctx.all_files):
                planned.append(self.step(ctx, f"kontrakty {directory}", "pytest", ["-q", "-p", "no:cacheprovider", "."], directory))
        schema, url_variable = contract.get("openapi"), contract.get("base_url_variable")
        if schema and url_variable:
            base_url = read(url_variable, "") or ""
            if base_url:
                planned.append(self.step(ctx, "Schemathesis", "schemathesis", ["run", schema, "--url", base_url], "."))
            else:
                planned.append(AreaResult(self.id, "Schemathesis", SKIPPED, 0.0, [f"zmienna {url_variable} nie wskazuje działającej aplikacji"]))
        results = [item for item in planned if item is not None]
        return results or [AreaResult(self.id, self.title, SKIPPED, 0.0, ["brak testów oznaczonych jako właściwości ani katalogu kontraktów"])]

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
