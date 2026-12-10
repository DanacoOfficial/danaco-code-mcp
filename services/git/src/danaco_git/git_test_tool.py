# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           git/danaco_git/git_test_tool.py
# Responsibility:   MCP tool GitTest: runs the verification engine from agent sessions.
# Dependencies:     danaco_git_test (engine), danaco_core
# Author:           Danaco Official
# Version:          1.1.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Narzędzie GitTest: weryfikacja projektu biblioteką danaco_git_test (ta sama biblioteka co polecenie danaco-git-test): ustalenia z plikiem i wierszem, wyjaśnieniem i statusem poprawki."""
from __future__ import annotations

import os
import sys
from typing import Any

from danaco_core import mcp_core as core
from danaco_core import preview

_SERVICES = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__)))))
_ENGINE = os.path.join(_SERVICES, "git-test", "src")
if os.path.isdir(_ENGINE) and _ENGINE not in sys.path:
    sys.path.insert(0, _ENGINE)

from danaco_git_test import engine, registry, runs, settings, tool_actions  # noqa: E402
from danaco_git_test.area import SCOPES  # noqa: E402

NAME = "GitTest"
ANNOTATIONS = {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True}

DESCRIPTION = """Testuje projekt Danaco programem danaco-git-test: znajduje błędy w kodzie, testach, konfiguracji, dokumentacji i strukturze, podaje miejsce (plik, wiersz, kolumna), wyjaśnienie i oczekiwaną wartość, a w trybie fix stosuje poprawki bezpieczne, każdą pokazuje z różnicą i powodem i cofa poprawkę z regresją. Każdy przebieg ma dziennik z postępem, który można śledzić, zatrzymać i wznowić.

# Instrukcje
- action: run (domyślnie) uruchamia przebieg; status, results, stop i resume działają na przebiegu run_id (status i results bez run_id: najnowszy); list zwraca przebiegi od najnowszego.
- variant: vm (domyślnie; sesje testowe brokera maszyn dla platform z pola platforms pliku .github/git-test.json: linux, windows-x64, windows-arm64, android) albo github (uruchomienia workflow .github/workflows/git-test.yml na maszynach GitHub; instalacja: danaco-git-test github install). vm i github działają zawsze w tle, tylko w trybie check i zakresach full i release; ustalenia mają pole machine. Bez gniazda brokera vm zwraca błąd unavailable, a github bez workflow w commicie HEAD, włączonych GitHub Actions albo wypchniętego commita.
- background=true uruchamia przebieg w tle i od razu zwraca run_id; postęp daje action=status (jednostki wykonane z wszystkich, niezaliczone, ustalenia według reguł, bieżący krok, czas bez postępu), ustalenia na bieżąco action=results.
- follow_commits=true (z background) testuje migawkę commita; po nowym commicie obszary ze zmienionymi plikami wracają do kolejki bez zaczynania od nowa.
- Obszary zakresów full i release obejmują także: properties (fuzzing Go, Rust i TypeScript), race (Rust pod ThreadSanitizer i Miri), design (tokeny, kontrast, komponenty, księga znaku), performance (budżety paczek, regresja benchmarków, lintery) oraz staging (tylko release: wydania w stagingu i testy dymne); progi ustawia sekcja areas.<obszar> pliku .github/git-test.json.
- action=stop kończy bieżącą jednostkę i zapisuje raport częściowy; action=resume wykonuje tylko jednostki niewykonane, gdy commit i zmiany się nie zmieniły, a inaczej wszystkie.
- path wskazuje katalog w repozytorium git (także podkatalog); bez path działa katalog roboczy serwera.
- mode=check (domyślnie) tylko sprawdza i nie zmienia plików; mode=fix zapisuje poprawki obszarów, które je mają, i oznacza ustalenia fix_applied=true. Każda zmiana pliku trafia od razu do podglądu i dziennika (zdarzenie fix-applied z różnicą i powodem), przechodzi weryfikację (składnia, ponowna kontrola obszaru, a po wszystkich obszarach testy porównane z treścią sprzed poprawek) i zostaje tylko bez regresji; inaczej wraca do treści sprzed poprawki z ustaleniem fix.reverted. Zmiana pliku bez ustalenia z poprawką daje fix.unexplained-change, a cofnięcie pliku zmienionego po poprawce fix.revert-conflict. Wynik ma pole fixes: plik, rodzaj zmiany, powód, status (verified, reverted, conflict, unexplained) i różnica; klucz fix.verify_tests pliku .github/git-test.json wyłącza krok testów.
- scope: staged (pliki z indeksu, szybki), changed (pliki zmienione względem gałęzi bazowej; przed wypchnięciem), full (wszystkie pliki; przed scaleniem), release (pełny z obszarami wydania).
- areas zawęża obszary (identyfikatory); bez areas działają wszystkie obszary zakresu. Wykaz obszarów zwraca wywołanie z areas=["list"].
- results stronicuje offset i limit (domyślnie 0 i 100); wynik podaje total, next_offset, katalog dziennika (run_directory) i zestawienie wszystkich ustaleń (summary: liczby według poziomu ważności, obszaru i reguły). Pola rule (przedrostek reguły), area i severity (blocker, error, warning, style, environment; kilka po przecinku) zawężają ustalenia; ustalenia są uporządkowane od blokujących wydanie.
- Każde ustalenie ma poziom severity: blocker (blokuje wydanie: niezaliczony test, awaria fuzzingu, podatność, konflikt), error, warning, style albo environment (kontrola niewykonana).
- Programy zewnętrzne program bierze z PATH i katalogów ze zmiennej DANACO_CODE_MCP_GIT_TEST_PROGRAMS_DIR albo z serwera zdalnego (DANACO_CODE_MCP_GIT_TEST_REMOTE_URL i DANACO_CODE_MCP_GIT_TEST_REMOTE_TOKEN_FILE). Brak programu w obu źródłach to jawny błąd z instrukcją (status missing), nigdy zaliczenie.

NIE należy używać do uruchamiania testów jednego projektu poleceniem projektu ani do commitów; służą do tego Nurt i GitCommit.

Przykład: path „/var/projects/acme/repository”, scope „full”, background true; potem action „status” z run_id z wyniku."""

AREAS_LIST = "list"
PROPERTIES = {
    "action": {"type": "string", "enum": list(tool_actions.ACTIONS), "description": "run, status, results, stop, resume albo list. Domyślnie run."},
    "variant": {"type": "string", "enum": list(tool_actions.VARIANTS), "description": "vm (maszyny wirtualne) albo github (maszyny GitHub). Kompilacje, budowy i testy zostawiające artefakty nie działają na hoście serwera. Domyślnie vm."},
    "run_id": {"type": "string", "description": "Identyfikator przebiegu dla status, results, stop i resume. Domyślnie najnowszy przebieg (status, results)."},
    "background": {"type": "boolean", "description": "Uruchamia przebieg (run, resume) w tle i od razu zwraca run_id. Domyślnie false."},
    "follow_commits": {"type": "boolean", "description": "Przebieg w tle testuje migawkę commita i podąża za nowymi commitami. Domyślnie false."},
    "offset": {"type": "integer", "minimum": 0, "description": "Początek strony ustaleń dla results. Domyślnie 0."},
    "limit": {"type": "integer", "minimum": 1, "maximum": 1000, "description": "Rozmiar strony ustaleń dla results. Domyślnie 100."},
    "path": {"type": "string", "description": "Katalog w repozytorium git (także podkatalog). Domyślnie katalog roboczy serwera."},
    "mode": {"type": "string", "enum": list(engine.MODES), "description": "check: tylko sprawdza; fix: stosuje poprawki bezpieczne, każdą zmianę pokazuje w podglądzie z różnicą i powodem, weryfikuje ją (składnia, ponowna kontrola, testy) i cofa poprawkę z regresją. Domyślnie check."},
    "scope": {"type": "string", "enum": list(SCOPES), "description": "Zakres: staged (indeks), changed (zmiany względem gałęzi bazowej), full (wszystkie pliki), release (pełny z obszarami wydania). Domyślnie full."},
    "areas": {"type": "array", "items": {"type": "string"}, "description": "Identyfikatory obszarów; [\"list\"] zwraca wykaz obszarów. Domyślnie wszystkie obszary zakresu."},
    "format": {"type": "string", "enum": ["text", "json"], "description": "Postać tekstu wyniku: text albo json. Domyślnie text."},
    "rule": {"type": "string", "description": "Przedrostek reguły zawężający ustalenia results (np. test. albo headers.comment-language). Domyślnie wszystkie reguły."},
    "area": {"type": "string", "description": "Obszar zawężający ustalenia results. Domyślnie wszystkie obszary."},
    "severity": {"type": "string", "description": "Poziom ważności zawężający ustalenia results: blocker, error, warning, style, environment albo kilka po przecinku. Domyślnie wszystkie."},
}
RESULT_PROPERTIES = {"passed": {"type": "boolean"}, "scope": {"type": "string"}, "mode": {"type": "string"}, "findings_total": {"type": "integer"}, "fixed_total": {"type": "integer"},
                     "by_rule": {"type": "object"}, "results": {"type": "array"}, "areas": {"type": "array"}, "run_id": {"type": "string"}, "status": {"type": "string"},
                     "blocking_total": {"type": "integer"}, "by_severity": {"type": "object"}, "by_area": {"type": "object"}, "summary": {"type": "object"},
                     "run_directory": {"type": "string"}}


def _summary_lines(summary: dict, rules: int = 15) -> list[str]:
    """Zwraca wiersze zestawienia ustaleń: liczby według poziomu ważności, obszaru i najczęstszych reguł."""
    if not summary.get("total"):
        return ["ustalenia: brak"]
    lines = [f"ustalenia {summary['total']}, blokujących wydanie {summary['blocking']}; poziomy: " + ", ".join(f"{key}={value}" for key, value in summary["by_severity"].items()),
             "obszary: " + ", ".join(f"{key}={value}" for key, value in summary["by_area"].items())]
    top = list(summary["by_rule"].items())
    lines.append("reguły: " + ", ".join(f"{key}={value}" for key, value in top[:rules]) + (f" … oraz {len(top) - rules} kolejnych" if len(top) > rules else ""))
    return lines


def _emit(root: str, line: str, state: str = "run") -> None:
    """Wysyła wiersz postępu do panelu podglądu; wyjątek podglądu nie zmienia wyniku narzędzia."""
    try:
        preview.emit("git", NAME, state, root, line)
    except Exception:  # noqa: BLE001 — podgląd jest dodatkiem; jego wyjątek nie może zmienić wyniku w błąd
        pass


def _status(run_id: str) -> core.ToolResult:
    """Zwraca stan przebiegu z bieżącym krokiem, katalogiem dziennika, zestawieniem ustaleń i ostatnimi ustaleniami."""
    data = tool_actions.status(run_id)
    lines = [f"{data['run_id']}: {data['status']}, jednostki {data['units']}, niezaliczone {data['failed_units']}, ustalenia {data['findings']}",
             f"krok: {data['current'].get('unit', '-')}" + (f", bez postępu {data['current']['idle']:.0f} s" if data['current'].get('idle') else ""),
             f"dziennik: {data['run_directory']}", *_summary_lines(data["summary"]), *data["recent"]]
    return core.ToolResult(data=data, text="\n".join(lines), target=data["root"])


def _results(run_id: str, arg: dict[str, Any]) -> core.ToolResult:
    """Zwraca stronę ustaleń przebiegu zawężoną polami rule, area i severity, z zestawieniem wszystkich ustaleń i katalogiem dziennika."""
    page = tool_actions.results(run_id, int(arg.get("offset") or 0), int(arg.get("limit") or 100), rule=core.text_argument(arg, "rule", high=200) or "",
                                area=core.text_argument(arg, "area", high=200) or "", severity=core.text_argument(arg, "severity", high=200) or "")
    text = "\n".join(f"{item.get('severity', '')} [{item['rule']}] {item['path']}:{item['line']}:{item['column']}" + (f" (maszyna {item['machine']})" if item.get("machine") else "")
                     + f": {item['message']}" for item in page["findings"]) or "brak ustaleń"
    text = "\n".join([*_summary_lines(page["summary"]), f"dziennik: {page['run_directory']}; pokazane {page['offset']}–{page['offset'] + len(page['findings'])} z {page['total']}", text])
    return core.ToolResult(data=page, text=text + (f"\n… kolejna strona: offset {page['next_offset']}" if page["next_offset"] is not None else ""), allow_save=True)


def _control(action: str, arg: dict[str, Any]) -> core.ToolResult:
    """Wykonuje akcje status, results, stop i list na dzienniku przebiegu."""
    run_id = core.text_argument(arg, "run_id", high=64) or ""
    if action == "list":
        rows = tool_actions.listing()
        return core.ToolResult(data={"runs": rows}, text="\n".join(f"{row['id']}  {row['status']}  {row['label']}  jednostki {row['units']}, ustalenia {row['findings']}"
                                                                    for row in rows) or "brak przebiegów")
    if action == "status":
        return _status(run_id)
    if action == "results":
        return _results(run_id, arg)
    data = tool_actions.stop(run_id)
    return core.ToolResult(data=data, text=f"przebieg {data['run_id']}: {data['status']}")


def handler(arg: dict[str, Any], ctx: core.Context) -> core.ToolResult:
    """Wykonuje akcję przebiegu; błędy wywołania, konfiguracji i nieznany przebieg to ToolError z podpowiedzią, a niedostępny wariant ToolError unavailable."""
    action = core.choice_argument(arg, "action", tool_actions.ACTIONS, "run")
    variant = core.choice_argument(arg, "variant", tool_actions.VARIANTS, tool_actions.DEFAULT_VARIANT)
    try:
        if action in ("status", "results", "stop", "list"):
            return _control(action, arg)
        if not settings.execution_place() and arg.get("areas") != [AREAS_LIST]:
            tool_actions.require_variant(variant, core.text_argument(arg, "path", high=4096) or os.getcwd())
        return _run(action, arg, variant)
    except tool_actions.VariantUnavailable as error:
        raise core.ToolError("unavailable", str(error), "Użyj drugiego wariantu (vm albo github) albo spełnij warunek wariantu podany w komunikacie.") from None
    except runs.RunError as error:
        raise core.ToolError("not_found", str(error), "Sprawdź run_id; wykaz przebiegów zwraca action=list.") from None
    except (engine.GitTestError, registry.RegistryError, settings.SettingsError) as error:
        raise core.ToolError("invalid_argument", str(error), "Sprawdź path, scope, mode i areas oraz zmienne DANACO_CODE_MCP_GIT_TEST_*.") from None


def _areas_listing(path: str) -> core.ToolResult:
    """Zwraca wykaz obszarów: identyfikator, zakresy, tytuł, możliwość poprawki i programy."""
    listing = [{"id": area.id, "title": area.title, "scopes": list(area.scopes), "fixable": area.fixable, "programs": list(area.programs)} for area in registry.areas().values()]
    return core.ToolResult(data={"areas": listing}, text="\n".join(f"{item['id']}\t{','.join(item['scopes'])}\t{item['title']}" for item in listing), target=path)


def _background(action: str, arg: dict[str, Any], variant: str, path: str, mode: str, scope: str, names: list[str]) -> core.ToolResult:
    """Uruchamia przebieg (run) albo wznowienie (resume) w tle i od razu zwraca run_id; warianty vm i github dostają opcję `--variant`."""
    remote = variant in tool_actions.REMOTE_VARIANTS and not settings.execution_place()
    if remote and (mode == "fix" or arg.get("follow_commits") or scope not in ("full", "release")):
        raise engine.GitTestError(f"wariant {variant} działa w trybie check, w zakresach full i release i bez follow_commits (maszyny testują commit HEAD)")
    extra = ["--follow-commits"] if arg.get("follow_commits") else []
    extra += ["--variant", variant] if remote else []
    run_id = tool_actions.start_background(tool_actions.command_argv(engine.repository_root(path), mode, scope, names) + extra if action == "run" else [],
                                           resume=runs.RunLog.open(core.text_argument(arg, "run_id", high=64) or "").id if action == "resume" else "")
    _emit(path, f"przebieg {run_id} w tle")
    return core.ToolResult(data={"run_id": run_id, "status": "started"}, text=f"przebieg {run_id} uruchomiony w tle; postęp: action=status, run_id={run_id}", target=path)


def _run(action: str, arg: dict[str, Any], variant: str = tool_actions.DEFAULT_VARIANT) -> core.ToolResult:
    """Wykonuje akcje run i resume: w tle (od razu run_id; warianty vm i github zawsze), a wewnątrz maszyny albo zadania GitHub w procesie serwera z dziennikiem i raportem."""
    path = core.text_argument(arg, "path", high=4096) or os.getcwd()
    mode = core.choice_argument(arg, "mode", engine.MODES, "check")
    scope = core.choice_argument(arg, "scope", SCOPES, "full")
    names = [str(item) for item in (arg.get("areas") or [])]
    current = settings.Settings.from_environment()
    registry.discover(current.plugins)
    if names == [AREAS_LIST]:
        return _areas_listing(path)
    if action == "resume" or arg.get("background") or not settings.execution_place():
        return _background(action, arg, variant, path, mode, scope, names)
    fmt = core.choice_argument(arg, "format", ("text", "json"), "text")
    root = engine.repository_root(path)
    report, run_id = tool_actions.run_logged(root, mode, scope, names, current, lambda line: _emit(root, line))
    data = {**report.to_dict(), "run_id": run_id}
    summary = f"{report.root}: {'zaliczone' if report.passed else 'niezaliczone'}, ustaleń {data['findings_total']}, przebieg {run_id}"
    _emit(report.root, summary, "ok" if report.passed else "warn")
    return core.ToolResult(data=data, text=report.render(fmt), digest=f"{NAME}: {summary}.", target=report.root, allow_save=True)


def spec() -> core.ToolSpec:
    """Zwraca opis narzędzia dla rejestru narzędzi programu git."""
    return core.ToolSpec(NAME, handler, "Weryfikacja projektu Danaco", DESCRIPTION, PROPERTIES, [], dict(ANNOTATIONS), RESULT_PROPERTIES, "write", common=["verbosity", "meta"],
                         target=lambda arg: str(arg.get("path") or "-"), mask_output=True)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
