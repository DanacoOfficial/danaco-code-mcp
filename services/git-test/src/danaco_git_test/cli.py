# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/cli.py
# Responsibility:   Command danaco-git-test: runs the engine from hooks, releases and other hosts, with hook levels and the commit status.
# Dependencies:     danaco_git_test/engine.py, danaco_git_test/registry.py, danaco_git_test/settings.py, danaco_git_test/status.py
# Author:           Danaco Official
# Version:          1.1.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Polecenie danaco-git-test: ta sama biblioteka co narzędzie MCP GitTest, do haków, wydań i skryptu `tools/git-test/git-test.py` repozytoriów Danaco;
konfiguracja wyłącznie ze zmiennych DANACO_CODE_MCP_GIT_TEST_* i pliku `.github/git-test.json` repozytorium.

Poziomy haków: `pre-commit` (zakres staged), `pre-push` (zakres changed), `full` i `release`. Tryb wyniku `report` kończy się kodem 0 mimo ustaleń, tryb `block`
kodem 1; brak programu jest niepowodzeniem tylko w trybie `block` zakresów full i release. Kody wyjścia: 0 zaliczone albo tryb report, 1 niezaliczone,
2 błąd wywołania, konfiguracji albo zgłoszenia statusu commita, 3 przebieg zatrzymany na prośbę.

Każdy przebieg (bez `--no-run-log`) ma dziennik w katalogu `DANACO_CODE_MCP_GIT_TEST_RUNS_DIR`: postęp, zawieszenie, ustalenia na bieżąco, zatrzymanie
i wznowienie obsługują polecenia `runs`, `status`, `watch`, `results`, `stop` i `resume` (moduł run_commands). Polecenie `github install [--force]`
zapisuje workflow wariantu github w repozytorium (moduł github_workflow)."""
from __future__ import annotations

import argparse
import dataclasses
import json
import sys
import time
from collections.abc import Callable, Iterable

from danaco_git_test import (VERSION, budget, engine, follow, github_runner, github_workflow, machine_warm, machines, registry, run_commands,
                             run_session, runs, settings, status)
from danaco_git_test.area import SCOPES
from danaco_git_test.recorder import Recorder
from danaco_git_test.report import Report

LEVELS = {"pre-commit": "staged", "pre-push": "changed", "full": "full", "release": "release"}
STRICT_SCOPES = ("full", "release")
RESULT_MODES = ("report", "block")
DEFAULT_RESULT_MODE = "block"
STOPPED_EXIT_CODE = 3
VARIANTS = ("vm", "github")
LOCAL = "local"
REMOTE_VARIANTS = {"vm": machines.run_all, "github": github_runner.run_all}
#: Nazwy etapów skryptu weryfikacji wzorca repozytorium wskazują obszary biblioteki, więc dotychczasowe wywołania `--only` działają bez zmian.
STAGE_ALIASES = {
    "static": ("conflicts", "whitespace", "commits", "dead-code"),
    "deep": ("static-deep",),
    "rules": ("rules-length", "rules-versions", "rules-comments", "rules-duplicates", "rules-directories", "rules-graph", "rules-documentation"),
    "tests": ("tests", "changed-tests", "shell-tests"),
    "property": ("property-tests",),
    "web": ("runtime", "seo"),
}
#: Etapy każdego poziomu haka według skryptu wzorca repozytorium; poziom bez `--only` i `--areas` uruchamia obszary tych etapów, a nie wszystkie obszary zakresu.
LEVEL_STAGES = {
    "pre-commit": ("static", "rules", "hollow", "config", "standard", "secrets"),
    "pre-push": ("static", "ecosystems", "rules", "deep", "hollow", "tests", "config", "standard", "secrets"),
    "full": ("static", "ecosystems", "rules", "deep", "tests", "race", "quality", "hollow", "mutation", "migrations", "dependencies", "names",
             "headers", "contracts", "properties", "property", "web", "design", "performance", "config", "standard", "secrets"),
    "release": ("static", "ecosystems", "rules", "deep", "tests", "race", "quality", "hollow", "mutation", "flaky", "migrations", "dependencies",
                "names", "headers", "contracts", "properties", "property", "web", "design", "performance", "config", "standard", "secrets", "audit", "staging"),
}
STAGE_NUMBERS = {
    "1": ("static", "ecosystems", "rules", "deep", "names", "headers"),
    "2": ("tests", "race"),
    "3": ("quality", "hollow", "mutation", "flaky"),
    "4": ("migrations", "dependencies", "contracts", "properties", "property", "web", "seo", "design", "performance"),
    "5": ("config",),
    "6": ("standard", "secrets"),
    "7": ("audit", "staging"),
}


def build_parser() -> argparse.ArgumentParser:
    """Buduje parser argumentów polecenia; opcje skryptu `tools/git-test/git-test.py` wzorca repozytorium są przyjmowane bez zmian."""
    parser = argparse.ArgumentParser(prog="danaco-git-test", description="Weryfikacja projektu Danaco (biblioteka danaco_git_test).")
    parser.add_argument("--path", "--root", dest="path", default=".", help="katalog w repozytorium (domyślnie bieżący)")
    where = parser.add_mutually_exclusive_group()
    where.add_argument("--level", choices=tuple(LEVELS), help="poziom haka: pre-commit (zakres staged), pre-push (changed), full, release")
    where.add_argument("--scope", choices=SCOPES, help="zakres: staged (indeks), changed (zmiany względem bazy), full, release (domyślnie full)")
    parser.add_argument("--mode", choices=(*engine.MODES, *RESULT_MODES), default="",
                        help="check: tylko sprawdza; fix: stosuje poprawki; report albo block: tryb wyniku (domyślnie pole mode z .github/git-test.json, inaczej block)")
    work = parser.add_mutually_exclusive_group()
    work.add_argument("--fix", action="store_true", help="stosuje poprawki obszarów (to samo co --mode fix)")
    work.add_argument("--check", action="store_true", help="tylko sprawdza, nie zmienia plików (zachowanie domyślne)")
    parser.add_argument("--areas", default="", help="obszary po przecinku uruchamiane niezależnie od zakresu (nazwy etapów wzorca są przyjmowane jako aliasy)")
    parser.add_argument("--only", default="", help="obszary, etapy wzorca albo numery etapów 1-7 po przecinku; zawęża obszary poziomu albo zakresu")
    parser.add_argument("--base", default="", help="gałąź bazowa porównań (domyślnie DANACO_CODE_MCP_GIT_TEST_BASE, pole base z .github/git-test.json, origin/main)")
    parser.add_argument("--mutation-scope", choices=("changed", "all"), default="", help="zakres mutacji zakresu full: pliki zmienione względem bazy albo całe repozytorium")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    parser.add_argument("--json", action="store_true", help="wynik w formacie JSON (to samo co --format json)")
    parser.add_argument("--post-status", action="store_true", help="zgłasza wynik jako status commita danaco/git-test (tylko full i release bez --only i --areas, czyste drzewo)")
    parser.add_argument("--target-url", default="", help="adres raportu w statusie commita")
    parser.add_argument("--list-areas", action="store_true", help="wypisuje obszary i zmienne konfiguracji, bez uruchamiania")
    parser.add_argument("--progress", action="store_true", help="wiersz postępu na stderr: jednostki wykonane z wszystkich, niezaliczone, ustalenia, krok, czas")
    parser.add_argument("--no-run-log", action="store_true", help="bez dziennika przebiegu (bez status, watch, stop i resume dla tego przebiegu)")
    parser.add_argument("--snapshot", action="store_true", help="testuje migawkę commita HEAD w drzewie roboczym dziennika; edycja plików w trakcie nie zmienia wyniku")
    parser.add_argument("--follow-commits", action="store_true", help="migawka podąża za nowymi commitami: wykonane obszary ze zmienionymi plikami wracają do kolejki")
    parser.add_argument("--variant", choices=VARIANTS, default="",
                        help="miejsce wykonania: vm (sesje testowe brokera maszyn, domyślnie) albo github (workflow git-test.yml na maszynach GitHub); "
                             "oba testują platformy z pola platforms; github tylko w zakresie full albo release. W maszynie przebieg działa lokalnie")
    parser.add_argument("--run-id", default="", help="identyfikator dziennika przebiegu założonego wcześniej (uruchomienie w tle przez narzędzie GitTest)")
    parser.add_argument("--version", action="version", version=f"danaco-git-test {VERSION}")
    return parser


def split(text: str) -> list[str]:
    """Zwraca niepuste pozycje listy rozdzielonej przecinkami."""
    return [item.strip() for item in text.split(",") if item.strip()]


def expand(names: Iterable[str], prefer_stages: bool) -> list[str]:
    """Zamienia numery i nazwy etapów wzorca na obszary; `prefer_stages` rozstrzyga nazwę będącą jednocześnie etapem i obszarem (na przykład `tests`)."""
    known = registry.areas()
    expanded: list[str] = []
    for name in names:
        if name in STAGE_NUMBERS:
            expanded.extend(expand(STAGE_NUMBERS[name], prefer_stages=True))
        elif name in STAGE_ALIASES and (prefer_stages or name not in known):
            expanded.extend(STAGE_ALIASES[name])
        else:
            expanded.append(name)
    return list(dict.fromkeys(expanded))


def selected_areas(arguments: argparse.Namespace, scope: str) -> list[str] | None:
    """Zwraca obszary przebiegu: jawną listę `--areas`, obszary zakresu zawężone przez `--only`, obszary etapów poziomu haka (`--level` bez `--only`)
    albo None (wszystkie obszary zakresu)."""
    explicit = expand(split(arguments.areas), prefer_stages=False)
    if explicit:
        return explicit
    narrowed = expand(split(arguments.only), prefer_stages=True)
    if not narrowed and arguments.level:
        narrowed = expand(LEVEL_STAGES[arguments.level], prefer_stages=True)
    if not narrowed:
        return None
    known = registry.areas()
    unknown = [name for name in narrowed if name not in known]
    if unknown:
        raise registry.RegistryError(f"nieznane obszary albo etapy {unknown}; dostępne {sorted(known)} oraz etapy {sorted(STAGE_ALIASES)} i numery 1-7")
    return [name for name, area in known.items() if name in narrowed and area.runs_in(scope)]


def work_mode(arguments: argparse.Namespace) -> str:
    """Zwraca tryb pracy obszarów: fix z opcji --fix albo --mode fix, w pozostałych przypadkach check."""
    return "fix" if arguments.fix or arguments.mode == "fix" else "check"


def result_mode(arguments: argparse.Namespace, config: dict) -> str:
    """Zwraca tryb wyniku: --mode report albo block, pole mode pliku .github/git-test.json albo block; wartość spoza listy to GitTestError."""
    chosen = arguments.mode if arguments.mode in RESULT_MODES else str(config.get("mode") or DEFAULT_RESULT_MODE)
    if chosen not in RESULT_MODES:
        raise engine.GitTestError(f"pole mode w {engine.CONFIG_FILE} ma wartość {chosen!r} spoza {list(RESULT_MODES)}")
    return chosen


def base_branch(arguments: argparse.Namespace, config: dict, current: settings.Settings) -> str:
    """Zwraca gałąź bazową: opcja --base, zmienna DANACO_CODE_MCP_GIT_TEST_BASE, pole base pliku .github/git-test.json, wartość domyślna ustawień."""
    if arguments.base:
        return arguments.base
    if settings.read(settings.PREFIX + "BASE"):
        return current.base
    return str(config.get("base") or current.base)


def step_timeout(config: dict, current: settings.Settings) -> int:
    """Zwraca limit czasu kroku: zmienna DANACO_CODE_MCP_GIT_TEST_STEP_TIMEOUT, pole step_timeout pliku .github/git-test.json, wartość domyślna ustawień."""
    if settings.read(settings.PREFIX + "STEP_TIMEOUT") or "step_timeout" not in config:
        return current.step_timeout
    value = config["step_timeout"]
    if not isinstance(value, int) or isinstance(value, bool) or value < 1:
        raise engine.GitTestError(f"pole step_timeout w {engine.CONFIG_FILE} musi być dodatnią liczbą całkowitą sekund; podano {value!r}")
    return value


def list_areas() -> int:
    """Wypisuje obszary z zakresami, nazwy etapów wzorca i zmienne konfiguracji."""
    for area in registry.areas().values():
        print(f"{area.id}\t{','.join(area.scopes)}\t{area.title}")
    for stage, names in STAGE_ALIASES.items():
        print(f"etap {stage}\t{','.join(names)}")
    for name, meaning, default in settings.DESCRIPTION:
        print(f"{settings.PREFIX}{name}\t{meaning} (domyślnie: {default})")
    return 0


def render(report: Report, arguments: argparse.Namespace, level: str, mode: str, passed: bool, strict: bool) -> str:
    """Zwraca raport tekstowy z wierszem wyniku albo JSON z polami poziomu, trybu wyniku i wyniku zgodnego z kodem wyjścia."""
    if arguments.json or arguments.format == "json":
        data = report.to_dict()
        data.update({"level": level, "result_mode": mode, "strict_missing": strict, "passed": passed})
        return json.dumps(data, ensure_ascii=False, indent=2)
    verdict = "zaliczona" if passed else "niezaliczona"
    return report.render_text() + f"\nwynik: {verdict} (poziom {level or '-'}, zakres {report.scope}, tryb wyniku {mode})"


def execute(arguments: argparse.Namespace, root: str, scope: str, areas: list[str] | None, current: settings.Settings, recorder: Recorder | None = None,
            advance: Callable[[], list[str] | None] | None = None) -> Report:
    """Uruchamia wybrane obszary z zakresem mutacji z opcji `--mutation-scope`; pusta lista obszarów daje pusty raport bez wywołania `engine.run`.

    Przy wznowieniu obszary przeniesione z poprzedniego przebiegu (pole `carried` zapisu) nie są wykonywane ponownie, a ich wyniki poprzedzają wyniki nowe."""
    if arguments.variant in REMOTE_VARIANTS:
        return machine_report(arguments, root, scope, areas, recorder)
    if recorder is not None and recorder.carried:
        areas = [area.id for area in registry.select(areas, scope) if area.id not in recorder.carried]
    if areas == []:
        if recorder is not None:
            recorder.plan([])
        report = Report(root, scope, work_mode(arguments), [], 0.0)
    else:
        overrides = {settings.AREA_PREFIX + "MUTATION_MUTATION_SCOPE": arguments.mutation_scope} if arguments.mutation_scope else {}
        with settings.override(overrides):
            report = engine.run(root, mode=work_mode(arguments), scope=scope, areas=areas, settings=current, recorder=recorder, advance=advance)
    if recorder is not None:
        report.results[:0] = run_session.carried_results(recorder)
    return report


def machine_report(arguments: argparse.Namespace, root: str, scope: str, areas: list[str] | None, recorder: Recorder | None) -> Report:
    """Funkcja wykonuje wariant vm albo github i zwraca raport z wynikami wszystkich maszyn planu.

    Wariant vm wykonuje moduł machines, a github moduł github_runner; wyniki przeniesione przy wznowieniu poprzedzają wyniki nowe."""
    started = time.monotonic()
    run_all = REMOTE_VARIANTS[arguments.variant]
    try:
        results = run_all(root, scope, areas, engine.load_config(root), recorder, arguments.run_id or (recorder.log.id if recorder else ""))
    except ValueError as error:
        raise engine.GitTestError(str(error)) from None
    if recorder is not None:
        results[:0] = run_session.carried_results(recorder)
    return Report(root, scope, "check", results, time.monotonic() - started)


def execute_logged(arguments: argparse.Namespace, root: str, label: str, scope: str, areas: list[str] | None, current: settings.Settings,
                   resume: runs.RunLog | None) -> tuple[Report, Recorder | None]:
    """Wykonuje przebieg z dziennikiem (chyba że `--no-run-log`); wyjątek w trakcie przebiegu kończy dziennik statusem `error` i przechodzi dalej."""
    if arguments.no_run_log and resume is None:
        if arguments.snapshot or arguments.follow_commits:
            raise engine.GitTestError("opcje --snapshot i --follow-commits wymagają dziennika przebiegu (bez --no-run-log)")
        return execute(arguments, root, scope, areas, current), None
    recorder = run_session.open_session(root, label, scope, arguments.argv, arguments.progress, resume, arguments.run_id)
    print(f"danaco-git-test: przebieg {recorder.log.id} (dziennik {recorder.log.directory})", file=sys.stderr)
    snapshot = None
    try:
        if arguments.snapshot or arguments.follow_commits:
            snapshot = follow.Snapshot(root, recorder.log.path("tree"))
            recorder.log.event("snapshot", commit=snapshot.commit, directory=snapshot.directory, follow=arguments.follow_commits)
        target = snapshot.directory if snapshot is not None else root
        with settings.collect_test_events(recorder.log.path("tests.jsonl")):
            report = execute(arguments, target, scope, areas, current, recorder, commit_follower(recorder, snapshot) if arguments.follow_commits else None)
        recorder.poll_tests()
        return report, recorder
    except BaseException as error:
        run_session.fail_session(recorder, error)
        raise
    finally:
        if snapshot is not None:
            snapshot.close()


def commit_follower(recorder: Recorder, snapshot: follow.Snapshot) -> Callable[[], list[str] | None]:
    """Funkcja zwraca krok podążania za commitami: przestawia migawkę na nowy commit, zapisuje go w stanie przebiegu i zwraca zmienione pliki."""
    def advance() -> list[str] | None:
        """Zwraca pliki zmienione przez nowy commit albo None, gdy HEAD się nie zmienił."""
        changed = snapshot.advance()
        if changed is not None:
            recorder.state["commit"] = snapshot.commit
        return changed
    return advance


def publish_status(arguments: argparse.Namespace, root: str, label: str, report: Report, passed: bool) -> bool:
    """Zgłasza wynik jako status commita, gdy podano `--post-status`; zwraca False, gdy zgłoszenie się nie powiodło."""
    if not arguments.post_status:
        return True
    try:
        message = status.post_status(root, "success" if passed else "failure", f"{label}: {report.summary()}", arguments.target_url)
    except status.StatusError as error:
        print(f"danaco-git-test: status commita nie został zgłoszony: {error}", file=sys.stderr)
        return False
    print(f"danaco-git-test: {message}", file=sys.stderr)
    return True


def add_budget_step(level: str, report: Report) -> None:
    """Dopisuje do raportu krok informacyjny `engine.budget-exceeded`, gdy przebieg przekroczył budżet czasu poziomu (moduł budget)."""
    step = budget.check(level, report)
    if step is not None:
        report.results.append(step)
        print(f"danaco-git-test: ostrzeżenie: {step.findings[0].message}", file=sys.stderr)


def finish_log(recorder: Recorder | None, report: Report, level: str, mode: str, passed: bool) -> bool:
    """Kończy dziennik przebiegu i zwraca prawdę, gdy przebieg zatrzymano na prośbę (raport częściowy, polecenie wznowienia na stderr)."""
    if recorder is None:
        return False
    status = run_session.close_session(recorder, report, passed, {"level": level, "result_mode": mode, "passed": passed})
    if status == "stopped":
        print(f"danaco-git-test: przebieg {recorder.log.id} zatrzymany; wznowienie: danaco-git-test resume {recorder.log.id}", file=sys.stderr)
    return status == "stopped"


def status_conflict(arguments: argparse.Namespace, scope: str) -> bool:
    """Funkcja zwraca prawdę i wypisuje powód, gdy opcje przebiegu się wykluczają.

    Wykluczają się `--post-status` z zakresem innym niż full i release albo z opcją `--only` lub `--areas` oraz warianty vm i github z opcją
    `--fix`, `--snapshot` albo `--follow-commits`."""
    if arguments.post_status and (scope not in STRICT_SCOPES or arguments.only or arguments.areas):
        print("danaco-git-test: status commita wymaga poziomu full albo release bez opcji --only i --areas", file=sys.stderr)
        return True
    if arguments.variant in REMOTE_VARIANTS and (work_mode(arguments) == "fix" or arguments.snapshot or arguments.follow_commits):
        print(f"danaco-git-test: wariant {arguments.variant} testuje commit HEAD na maszynach, więc nie przyjmuje opcji --fix, --snapshot ani --follow-commits",
              file=sys.stderr)
        return True
    return False


def outcome(arguments: argparse.Namespace, root: str, report: Report, recorder: Recorder | None, level: str, mode: str) -> int:
    """Funkcja wypisuje raport, kończy dziennik, zgłasza status commita i zwraca kod wyjścia przebiegu."""
    strict = mode == "block" and (report.scope in STRICT_SCOPES or arguments.variant in REMOTE_VARIANTS)
    add_budget_step(level, report)
    passed = report.succeeded(strict)
    print(render(report, arguments, level, mode, passed, strict))
    if finish_log(recorder, report, level, mode, passed):
        return STOPPED_EXIT_CODE
    if not publish_status(arguments, root, level or report.scope, report, passed):
        return 2
    return 0 if passed or mode == "report" else 1


def run(arguments: argparse.Namespace, resume: runs.RunLog | None = None) -> int:
    """Funkcja wykonuje przebieg według argumentów i zwraca kod wyjścia; błędy wywołania i konfiguracji przechodzą jako wyjątki do main.

    Przebieg zatrzymany na prośbę (`danaco-git-test stop ID`) kończy się kodem 3 bez zgłoszenia statusu commita."""
    current = settings.Settings.from_environment()
    registry.discover(current.plugins)
    if arguments.list_areas:
        return list_areas()
    level = arguments.level or ""
    scope = LEVELS[level] if level else (arguments.scope or "full")
    root = engine.repository_root(arguments.path)
    config = engine.load_config(root)
    mode = result_mode(arguments, config)
    current = dataclasses.replace(current, base=base_branch(arguments, config, current), step_timeout=step_timeout(config, current))
    areas = selected_areas(arguments, scope)
    if status_conflict(arguments, scope):
        return 2
    report, recorder = execute_logged(arguments, root, level or scope, scope, areas, current, resume)
    return outcome(arguments, root, report, recorder, level, mode)


def github_command(argv: list[str]) -> int:
    """Funkcja wykonuje polecenie `github install [--path P] [--force]`: zapisuje workflow wariantu github w repozytorium i wypisuje dalsze kroki."""
    parser = argparse.ArgumentParser(prog="danaco-git-test github", description="Workflow wariantu github programu danaco-git-test.")
    parser.add_argument("action", choices=("install",))
    parser.add_argument("--path", default=".", help="katalog w repozytorium (domyślnie bieżący)")
    parser.add_argument("--force", action="store_true", help="nadpisuje istniejący plik workflow o innej treści")
    arguments = parser.parse_args(argv)
    try:
        path = github_workflow.install(engine.repository_root(arguments.path), arguments.force)
    except (engine.GitTestError, github_workflow.WorkflowError) as error:
        print(f"danaco-git-test: {error}", file=sys.stderr)
        return 2
    print(f"workflow zapisany: {path}\ndalej: commit i wypchnięcie pliku, włączenie GitHub Actions w repozytorium oraz sekret {github_workflow.TOKEN_SECRET} "
          f"z dostępem do odczytu {github_workflow.CODE_REPOSITORY}; uruchomienie: danaco-git-test --variant github --scope full")
    return 0


def resolve_variant(arguments: argparse.Namespace) -> str:
    """Funkcja zwraca podany wariant, a bez niego `local` (miejsce wykonania ustawione albo zakres staged lub changed hooków) albo `vm`; host blokuje `host_guard`."""
    scope = LEVELS[arguments.level] if arguments.level else (arguments.scope or "full")
    return arguments.variant or (LOCAL if settings.execution_place() or scope in ("staged", "changed") else "vm")


def main(argv: list[str] | None = None, resume: runs.RunLog | None = None) -> int:
    """Funkcja main jest punktem wejścia polecenia i zwraca kod wyjścia.

    Kod 0 oznacza przebieg zaliczony albo tryb report, 1 przebieg niezaliczony, 2 błąd wywołania, konfiguracji lub statusu, a 3 przebieg
    zatrzymany na prośbę. Pierwszy argument `runs`, `status`, `watch`, `results`, `stop` albo `resume` wybiera polecenie sterowania, a `github`
    polecenie instalacji workflow, a `warm` budowę ciepłej pamięci."""
    argv = list(sys.argv[1:] if argv is None else argv)
    if resume is None and argv and argv[0] in run_commands.COMMANDS:
        return run_commands.main(argv)
    if resume is None and argv[:1] in (["github"], ["warm"]):
        return (github_command if argv[0] == "github" else machine_warm.main)(argv[1:])
    arguments = build_parser().parse_args(argv)
    arguments.argv = argv
    arguments.variant = resolve_variant(arguments)
    try:
        return run(arguments, resume)
    except (engine.GitTestError, registry.RegistryError, settings.SettingsError, runs.RunError, follow.SnapshotError) as error:
        print(f"danaco-git-test: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
