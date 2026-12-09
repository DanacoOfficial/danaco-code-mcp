# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git/src/danaco_git/tools.py
# Responsibility:   Narzędzia programu git.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Narzędzia programu git: GitStatus, GitDiff, GitLog, GitShow, GitBranch, GitCommit, GitRepository i GitTest (nazwy po zbudowaniu)."""
from __future__ import annotations

import functools
import os
from collections.abc import Callable
from typing import Any

from danaco_core import mcp_core as core
from danaco_core import mcp_guard, preview

from danaco_git import git_test_tool, history, policy, repo, repository_tool, status, writes

STATUS, DIFF, LOG, SHOW, BRANCH, COMMIT = "GitStatus", "GitDiff", "GitLog", "GitShow", "GitBranch", "GitCommit"
REPOSITORY = repository_tool.NAME
TEST = git_test_tool.NAME
READ_COMMON = ["verbosity", "fields", "format", "meta", "save_to"]
WRITE_COMMON = ["verbosity", "format", "meta"]
READ_ONLY = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}
WRITE = {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": False}
REPO_PROPERTY = {"type": "string", "description": "Katalog w repozytorium git (także podkatalog). Domyślnie katalog roboczy serwera."}
PATHS_PROPERTY = {"type": "array", "items": {"type": "string"}, "description": "Ścieżki zawężające wynik (względem repozytorium albo bezwzględne). Domyślnie całe repozytorium."}
FILE_PROPERTIES = {"files": {"type": "array", "items": {"type": "object"}}, "file_count": {"type": "integer"}, "added": {"type": "integer"},
                   "removed": {"type": "integer"}, "diff_ref": {"type": "string"}}

STATUS_DESCRIPTION = """Zwraca stan repozytorium git: gałąź, śledzenie zdalne (przód i tył), zmiany indeksowane, nieindeksowane, pliki nieśledzone i konflikty.

# Instrukcje
- Wynik zawiera liczbę zmian i listy plików z rodzajem zmiany (modified, added, deleted, renamed…); untracked=no pomija pliki nieśledzone, untracked=all rozwija katalogi.
- Stan trafia też do podglądu operatora (panel git) ze stanem gałęzi i liczbą zmian.
- Treść zmian pokazuje GitDiff, historię GitLog.

NIE należy używać do odczytu zawartości plików; służy do tego Read. NIE należy używać do poleceń zapisu git; służą do tego GitCommit i GitBranch.

Przykład: repo „/ścieżka/do/repozytorium”, untracked „normal”."""
DIFF_DESCRIPTION = """Zwraca diff w postaci unified (albo zestawienie stat) zmian roboczych, indeksowanych lub między rewizjami.

# Instrukcje
- Bez pól dodatkowych: zmiany robocze względem indeksu. staged=true: indeks względem HEAD. base: rewizja wyjściowa (z target: różnica base→target, bez target: base względem stanu roboczego albo indeksu przy staged).
- Pliki nieśledzone nie wchodzą do diffu; wykazuje je GitStatus. Pliki chronione polityką ścieżek są pomijane (hidden_by_policy), a base i target muszą wskazywać rewizje, nie pliki (bez postaci rewizja:ścieżka).
- stat=true zwraca samo zestawienie liczby zmienionych wierszy; context ustawia liczbę wierszy kontekstu (domyślnie 3).
- Pełny diff jest zapisywany jako plik .diff dla podglądu operatora (diff_ref); długi wynik jest ucinany, a pełna treść trafia do pliku wskazanego w wyniku.

NIE należy używać do historii rewizji; służy do tego GitLog. NIE należy używać do zawartości pojedynczej rewizji; służy do tego GitShow.

Przykład: staged true, paths [„/ścieżka/do/repozytorium/core/danaco_core/preview.py”]."""
LOG_DESCRIPTION = """Zwraca historię rewizji z filtrami: zakres, ścieżki, autor, daty i fragment komunikatu.

# Instrukcje
- Każda pozycja ma hash, skrót, autora, adres e-mail, datę ISO 8601, temat i odwołania (gałęzie, znaczniki).
- range przyjmuje rewizję lub zakres (np. main..feat/e3); max_count (domyślnie 30, najwyżej 500) i skip stronicują wynik; next_skip wskazuje kolejną stronę.
- since i until przyjmują daty w postaci przyjmowanej przez git (2026-11-01, „2 weeks ago”).

NIE należy używać do treści zmian; służą do tego GitShow i GitDiff.

Przykład: max_count 10, author „Danaco”, paths [„/ścieżka/do/repozytorium/cron”]."""
SHOW_DESCRIPTION = """Zwraca zawartość rewizji: metadane (hash, autor, data, temat, treść komunikatu) i diff zmian.

# Instrukcje
- rev domyślnie wskazuje HEAD i musi wskazywać rewizję (nie plik ani drzewo); paths zawęża diff do wybranych plików; stat=true pomija pełny diff i zwraca zestawienie. Pliki chronione polityką ścieżek są pomijane (hidden_by_policy).
- Pełny diff trafia do podglądu operatora jako plik .diff (diff_ref); długi wynik jest ucinany z odnośnikiem do pliku z pełną treścią.

NIE należy używać do wykazu wielu rewizji; służy do tego GitLog. NIE należy używać do zmian niezatwierdzonych; służy do tego GitDiff.

Przykład: rev „HEAD~1”, stat true."""
BRANCH_DESCRIPTION = """Wykazuje, tworzy i przełącza gałęzie repozytorium git; nie usuwa gałęzi.

# Instrukcje
- action=list (domyślnie) zwraca gałęzie lokalne z gałęzią bieżącą, rewizją, śledzeniem zdalnym i tematem ostatniej rewizji.
- action=create tworzy gałąź name z rewizji start_point (domyślnie HEAD); switch=true przełącza na nią od razu.
- action=switch przełącza na istniejącą gałąź lokalną; zmiany robocze kolidujące z celem blokuje git.
- Nazwa gałęzi jest sprawdzana regułami git; usuwanie, push i wymuszenia nie są dostępne.

NIE należy używać do rewizji zmian; służy do tego GitCommit. NIE należy używać do stanu plików; służy do tego GitStatus.

Przykład: action „create”, name „feat/e3-poprawki”, switch true."""
COMMIT_DESCRIPTION = """Tworzy rewizję z jawnej listy plików albo ze wszystkich zmian, z komunikatem zgodnym z Conventional Commits i stopką autorstwa Danaco Agent.

# Instrukcje
- Wymagane jest dokładnie jedno z pól: files (lista plików; rewizja obejmuje tylko je) albo all=true (wszystkie zmiany, także nieśledzone).
- message musi mieć nagłówek typ(zakres): opis (typy: feat, fix, docs, style, refactor, perf, test, build, ci, chore, revert); stopka „Co-Authored-By: Danaco Agent …” jest dopisywana, gdy jej brak.
- Polityka repozytoriów odmawia rewizji na gałęziach chronionych (main, master, release/*), plików z poświadczeniami (.env, *.pem, klucze prywatne) i ścieżek chronionych.
- Katalogi z files są rozwijane, a każdy plik rewizji przechodzi tę samą kontrolę; błąd przywraca indeks. Rewizja jest odrzucana przy odłączonym HEAD, w trakcie rebase, cherry-pick i revert oraz przy niescalonych konfliktach.
- Haki repozytorium są wykonywane (bez --no-verify); przekroczenie limitu czasu kończy cały proces z hakami. Push, force i przepisywanie historii nie są dostępne.
- Zmiany rewizji trafiają do podglądu operatora jako diff (diff_ref).

NIE należy używać do wysyłania zmian do repozytorium zdalnego; push wykonuje wyłącznie operator. NIE należy używać do tworzenia gałęzi; służy do tego GitBranch.

Przykład: message „fix(cron): popraw obliczanie terminu”, files [„/ścieżka/do/repozytorium/cron/danaco_cron/schedule.py”]."""


def guarded(handler: Callable[[dict[str, Any], core.Context], core.ToolResult]) -> Callable[[dict[str, Any], core.Context], core.ToolResult]:
    """Zamienia błędy git na błędy zwarte rdzenia."""
    @functools.wraps(handler)
    def wrapper(arg: dict[str, Any], ctx: core.Context) -> core.ToolResult:
        """Wywołuje obsługę narzędzia i zamienia GitError na ToolError z kodem, komunikatem i podpowiedzią."""
        try:
            return handler(arg, ctx)
        except repo.GitError as error:
            raise core.ToolError(error.code, error.message, error.hint) from None
    return wrapper


def _int(arg: dict[str, Any], name: str, default: int, low: int, high: int) -> int:
    """Zwraca argument całkowity z zakresu [low, high] albo wartość domyślną."""
    return core.integer_argument(arg, name, default, low, high)


def _paths(arg: dict[str, Any], root: str, tool: str) -> list[str]:
    """Zwraca ścieżki z pola `paths` względem repozytorium; pole niebedące listą napisów to ArgumentError."""
    value = arg.get("paths")
    if value is not None and (not isinstance(value, list) or not all(isinstance(item, str) for item in value)):
        raise core.ArgumentError("Pole paths musi być listą napisów.")
    return repo.relative_paths(root, value, tool=tool)


def _name(root: str) -> str:
    """Zwraca nazwę katalogu repozytorium do opisów wyniku."""
    return os.path.basename(root) or root


def _diff_text(header: str, patch: str) -> str:
    """Zwraca tekst wyniku: nagłówek i diff bez końcowych pustych wierszy."""
    return f"{header}\n{patch}".rstrip("\n")


def _store_diff(target: str, patch: str) -> str:
    """Zapisuje zamaskowany diff dla podglądu; błąd podglądu nie przerywa narzędzia (zwraca pusty odnośnik)."""
    try:
        return preview.store_diff(target, mcp_guard.mask_result(patch)[0])
    except Exception:  # noqa: BLE001 — podgląd jest dodatkiem; jego wyjątek (zapis, uprawnienia) nie może zmienić udanej operacji git w błąd
        return ""


def _emit(*args: Any, **fields: Any) -> None:
    """Zdarzenie podglądu operatora; wyjątek podglądu jest pomijany."""
    try:
        preview.emit(*args, **fields)
    except Exception:  # noqa: BLE001 — jak w _store_diff
        pass


@guarded
def status_handler(arg: dict[str, Any], ctx: core.Context) -> core.ToolResult:
    """Zwraca stan repozytorium (gałąź, śledzenie, zmiany, konflikty) i wysyła go do podglądu operatora."""
    root = repo.resolve(arg.get("repo"), tool=STATUS)
    mode = core.choice_argument(arg, "untracked", ("normal", "all", "no"), "normal")
    limit = _int(arg, "limit", 200, 1, 5000)
    state = status.read(root, mode)
    summary = f"{state['branch']}: {state['changes']} zmian"
    _emit("git", STATUS, "ok", root, summary, branch=state["branch"], upstream=state["upstream"], changes=state["changes"],
                 ahead=state["ahead"], behind=state["behind"], staged=len(state["staged"]), unstaged=len(state["unstaged"]),
                 untracked=len(state["untracked"]), conflicts=len(state["conflicts"]))
    return core.ToolResult(data=state, text=status.render(state, limit), digest=f"Stan repozytorium {_name(root)}: {summary}.",
                           target=root, verbatim=[])


@guarded
def diff_handler(arg: dict[str, Any], ctx: core.Context) -> core.ToolResult:
    """Zwraca diff zmian roboczych, indeksu albo między rewizjami; diff trafia do podglądu jako odnośnik."""
    root = repo.resolve(arg.get("repo"), tool=DIFF)
    result = history.diff(root, staged=core.boolean_argument(arg, "staged", False), base=core.text_argument(arg, "base"),
                          target=core.text_argument(arg, "target"), paths=_paths(arg, root, DIFF),
                          stat=core.boolean_argument(arg, "stat", False), context=_int(arg, "context", 3, 0, 200))
    reference = "" if result["empty"] else _store_diff(f"{_name(root)}-{result['mode']}", result["patch"])
    summary = "brak różnic" if result["empty"] else f"{result['file_count']} plików, +{result['added']} −{result['removed']}"
    _emit("git", DIFF, "ok", root, f"{result['mode']}: {summary}", diff_ref=reference, added=result["added"],
                 removed=result["removed"], files=result["file_count"], mode=result["mode"])
    data = {key: value for key, value in result.items() if key != "patch"}
    data["diff_ref"] = reference
    text = f"Brak różnic ({result['mode']})." if result["empty"] else _diff_text(f"{result['mode']} · {summary}", result["patch"])
    return core.ToolResult(data=data, text=text, digest=f"Diff {result['mode']}: {summary}.", target=root, verbatim=[result["patch"]])


@guarded
def log_handler(arg: dict[str, Any], ctx: core.Context) -> core.ToolResult:
    """Zwraca historię rewizji z filtrami zakresu, ścieżek, autora, dat i komunikatu oraz stronicowaniem."""
    root = repo.resolve(arg.get("repo"), tool=LOG)
    data = history.log(root, revision_range=core.text_argument(arg, "range"), paths=_paths(arg, root, LOG),
                       author=core.text_argument(arg, "author"), since=core.text_argument(arg, "since"),
                       until=core.text_argument(arg, "until"), grep=core.text_argument(arg, "grep"),
                       max_count=_int(arg, "max_count", 30, 1, 500), skip=_int(arg, "skip", 0, 0, 10**6))
    _emit("git", LOG, "ok", root, f"historia: {data['count']} rewizji", count=data["count"])
    return core.ToolResult(data=data, text=history.render_log(data), digest=f"Historia {_name(root)}: {data['count']} rewizji.", target=root)


@guarded
def show_handler(arg: dict[str, Any], ctx: core.Context) -> core.ToolResult:
    """Zwraca metadane i diff jednej rewizji; diff trafia do podglądu jako odnośnik."""
    root = repo.resolve(arg.get("repo"), tool=SHOW)
    result = history.show(root, rev=core.text_argument(arg, "rev") or "HEAD", paths=_paths(arg, root, SHOW),
                          stat=core.boolean_argument(arg, "stat", False), context=_int(arg, "context", 3, 0, 200))
    reference = _store_diff(f"{_name(root)}-{result['short']}", result["patch"]) if result["patch"].strip() else ""
    summary = f"{result['short']} {result['subject']}"
    _emit("git", SHOW, "ok", root, summary, diff_ref=reference, added=result["added"], removed=result["removed"],
                 files=result["file_count"])
    header = "\n".join(filter(None, [f"{result['hash']}", f"{result['author']} <{result['email']}> {result['date']}", result["subject"],
                                     result["body"]]))
    data = {key: value for key, value in result.items() if key != "patch"}
    data["diff_ref"] = reference
    return core.ToolResult(data=data, text=_diff_text(header, "\n" + result["patch"] if result["patch"].strip() else ""),
                           digest=f"Rewizja {summary}.", target=root, verbatim=[result["patch"]])


@guarded
def branch_handler(arg: dict[str, Any], ctx: core.Context) -> core.ToolResult:
    """Wypisuje gałęzie albo tworzy i przełącza gałąź; brak nazwy przy create i switch to ArgumentError."""
    action = core.choice_argument(arg, "action", ("list", "create", "switch"), "list")
    root = repo.resolve(arg.get("repo"), "read" if action == "list" else "write", tool=BRANCH)
    name = core.text_argument(arg, "name", required=action != "list")
    if action == "list":
        branches = writes.list_branches(root)
        current = next((item["name"] for item in branches if item["current"]), repo.current_branch(root))
        lines = [f"{'*' if item['current'] else ' '} {item['name']} {item['hash']} {item['subject']}"
                 + (f" [{item['upstream']}{', ' + item['track'] if item['track'] else ''}]" if item["upstream"] else "") for item in branches]
        data: dict[str, Any] = {"action": "list", "branches": branches, "count": len(branches), "current": current}
        text, digest = "\n".join(lines) or "Brak gałęzi.", f"Gałęzi: {len(branches)}."
    else:
        if action == "create":
            data = writes.create_branch(root, name, core.text_argument(arg, "start_point"), core.boolean_argument(arg, "switch", False))
        else:
            data = writes.switch_branch(root, name)
        text = digest = f"{'utworzono' if action == 'create' else 'przełączono'} {data['name']}; bieżąca gałąź: {data['current']}"
    _emit("git", BRANCH, "ok", root, f"gałąź {data.get('current', '')}: {action}", branch=data["current"], action=action)
    return core.ToolResult(data=data, text=text, digest=digest, target=root, allow_save=action == "list")


@guarded
def commit_handler(arg: dict[str, Any], ctx: core.Context) -> core.ToolResult:
    """Tworzy rewizję pod polityką repozytorium i zwraca jej skrót; pole files niebedące listą niepustych napisów to ArgumentError."""
    root = repo.resolve(arg.get("repo"), "write", tool=COMMIT)
    files = arg.get("files")
    if files is not None and (not isinstance(files, list) or not all(isinstance(item, str) and item.strip() for item in files)):
        raise core.ArgumentError("Pole files musi być listą niepustych napisów.")
    result = writes.commit(root, core.text_argument(arg, "message", required=True, high=20000), files or None,
                           core.boolean_argument(arg, "all", False))
    reference = _store_diff(f"{_name(root)}-{result['short']}", result["patch"])
    summary = f"{result['branch']} {result['short']}: {result['subject']}"
    _emit("git", COMMIT, "ok", root, summary, diff_ref=reference, branch=result["branch"], files=result["file_count"])
    data = {key: value for key, value in result.items() if key != "patch"}
    data["diff_ref"] = reference
    return core.ToolResult(data=data, text=f"{summary} ({result['stat'] or result['file_count']})", digest=f"Utworzono rewizję {summary}.",
                           confirm={"quiet": f"OK {result['short']}", "compact": f"OK {result['short']}"}, target=root, allow_save=False)


def _target(arg: dict[str, Any]) -> str:
    """Zwraca opis celu wywołania: ścieżkę repozytorium albo myślnik."""
    return str(arg.get("repo") or "-")


def read_tool_definitions() -> dict[str, core.ToolSpec]:
    """Zwraca specyfikacje narzędzi tylko do odczytu: GitStatus, GitDiff, GitLog i GitShow."""
    target = _target
    return {
        STATUS: core.ToolSpec(STATUS, status_handler, "Stan repozytorium git", STATUS_DESCRIPTION, {
            "repo": REPO_PROPERTY,
            "untracked": {"type": "string", "enum": ["normal", "all", "no"], "description": "Pliki nieśledzone: normal, all (rozwija katalogi) albo no. Domyślnie normal."},
            "limit": {"type": "integer", "minimum": 1, "maximum": 5000, "description": "Najwyżej tyle plików na grupę w tekście wyniku. Domyślnie 200."}},
            [], dict(READ_ONLY), {"branch": {"type": "string"}, "upstream": {"type": "string"}, "ahead": {"type": "integer"},
                                  "behind": {"type": "integer"}, "changes": {"type": "integer"}, "clean": {"type": "boolean"},
                                  "staged": {"type": "array"}, "unstaged": {"type": "array"}, "untracked": {"type": "array"},
                                  "conflicts": {"type": "array"}, "repo": {"type": "string"}, "detached": {"type": "boolean"},
                                  "initial": {"type": "boolean"}}, "read", common=READ_COMMON, target=target, mask_output=True),
        DIFF: core.ToolSpec(DIFF, diff_handler, "Diff repozytorium git", DIFF_DESCRIPTION, {
            "repo": REPO_PROPERTY, "paths": PATHS_PROPERTY,
            "staged": {"type": "boolean", "description": "Diff indeksu (zmiany zaindeksowane). Domyślnie false."},
            "base": {"type": "string", "description": "Rewizja wyjściowa. Domyślnie brak."},
            "target": {"type": "string", "description": "Rewizja docelowa (wymaga base). Domyślnie brak."},
            "stat": {"type": "boolean", "description": "Tylko zestawienie zmian zamiast pełnego diffu. Domyślnie false."},
            "context": {"type": "integer", "minimum": 0, "maximum": 200, "description": "Liczba wierszy kontekstu. Domyślnie 3."}},
            [], dict(READ_ONLY), {"mode": {"type": "string"}, "empty": {"type": "boolean"}, **FILE_PROPERTIES}, "read",
            common=READ_COMMON, target=target, mask_output=True),
        LOG: core.ToolSpec(LOG, log_handler, "Historia rewizji git", LOG_DESCRIPTION, {
            "repo": REPO_PROPERTY, "paths": PATHS_PROPERTY,
            "range": {"type": "string", "description": "Rewizja lub zakres (a..b). Domyślnie HEAD."},
            "author": {"type": "string", "description": "Filtr autora (wyrażenie regularne). Domyślnie brak."},
            "since": {"type": "string", "description": "Rewizje od daty. Domyślnie brak."},
            "until": {"type": "string", "description": "Rewizje do daty. Domyślnie brak."},
            "grep": {"type": "string", "description": "Filtr komunikatu (wyrażenie regularne). Domyślnie brak."},
            "max_count": {"type": "integer", "minimum": 1, "maximum": 500, "description": "Liczba rewizji. Domyślnie 30."},
            "skip": {"type": "integer", "minimum": 0, "description": "Liczba pomijanych rewizji (strona). Domyślnie 0."}},
            [], dict(READ_ONLY), {"commits": {"type": "array"}, "count": {"type": "integer"}, "next_skip": {"type": ["integer", "null"]}},
            "read", common=READ_COMMON, target=target, mask_output=True),
        SHOW: core.ToolSpec(SHOW, show_handler, "Zawartość rewizji git", SHOW_DESCRIPTION, {
            "repo": REPO_PROPERTY, "paths": PATHS_PROPERTY,
            "rev": {"type": "string", "description": "Rewizja do pokazania. Domyślnie HEAD."},
            "stat": {"type": "boolean", "description": "Tylko zestawienie zmian zamiast pełnego diffu. Domyślnie false."},
            "context": {"type": "integer", "minimum": 0, "maximum": 200, "description": "Liczba wierszy kontekstu. Domyślnie 3."}},
            [], dict(READ_ONLY), {"hash": {"type": "string"}, "short": {"type": "string"}, "author": {"type": "string"},
                                  "email": {"type": "string"}, "date": {"type": "string"}, "subject": {"type": "string"},
                                  "body": {"type": "string"}, **FILE_PROPERTIES}, "read", common=READ_COMMON, target=target, mask_output=True),
    }


def write_tool_definitions() -> dict[str, core.ToolSpec]:
    """Zwraca specyfikacje narzędzi zapisu: GitBranch, GitCommit, GitRepository i GitTest."""
    return {
        BRANCH: core.ToolSpec(BRANCH, branch_handler, "Gałęzie repozytorium git", BRANCH_DESCRIPTION, {
            "repo": REPO_PROPERTY,
            "action": {"type": "string", "enum": ["list", "create", "switch"], "description": "Operacja: list, create albo switch. Domyślnie list."},
            "name": {"type": "string", "description": "Nazwa gałęzi (create, switch). Domyślnie brak."},
            "start_point": {"type": "string", "description": "Rewizja początkowa nowej gałęzi. Domyślnie HEAD."},
            "switch": {"type": "boolean", "description": "Przy create: przełącza na nową gałąź. Domyślnie false."}},
            [], dict(WRITE), {"action": {"type": "string"}, "current": {"type": "string"}, "name": {"type": "string"},
                              "branches": {"type": "array"}, "count": {"type": "integer"}}, "write",
            common=WRITE_COMMON, target=lambda a: str(a.get("name") or a.get("action") or "list"), mask_output=True),
        COMMIT: core.ToolSpec(COMMIT, commit_handler, "Rewizja git", COMMIT_DESCRIPTION, {
            "repo": REPO_PROPERTY,
            "message": {"type": "string", "description": "Komunikat rewizji (Conventional Commits). Domyślnie brak (wymagane)."},
            "files": {"type": "array", "items": {"type": "string"}, "description": "Jawna lista plików rewizji; wyklucza all. Domyślnie brak."},
            "all": {"type": "boolean", "description": "Rewizja wszystkich zmian (także nieśledzonych); wyklucza files. Domyślnie false."}},
            ["message"], dict(WRITE), {"hash": {"type": "string"}, "short": {"type": "string"}, "branch": {"type": "string"},
                                       "subject": {"type": "string"}, "file_count": {"type": "integer"}, "stat": {"type": "string"},
                                       "diff_ref": {"type": "string"}}, "write", common=WRITE_COMMON,
            target=_target, mask_output=True),
        REPOSITORY: repository_tool.spec(),
        TEST: git_test_tool.spec(),
    }


def tool_definitions() -> dict[str, core.ToolSpec]:
    """Zwraca specyfikacje wszystkich narzędzi programu git według nazwy."""
    return {**read_tool_definitions(), **write_tool_definitions()}


def instructions() -> str:
    """Zwraca instrukcje programu git dołączane do wyniku otwarcia grupy DanacoGit."""
    return ("Repozytorium git w Danaco: GitStatus (stan), GitDiff (zmiany), GitLog (historia), GitShow (rewizja), GitBranch (gałęzie) "
            f"i GitCommit (rewizja pod polityką: bez gałęzi chronionych, bez poświadczeń, bez push i force). GitTest testuje i naprawia projekt (błędy z plikiem i wierszem; w trybie fix każda zmiana jest pokazana z różnicą i powodem, zweryfikowana i cofana przy regresji). GitRepository zakłada nowy projekt: drzewo katalogów, repozytorium z szablonu i repozytorium GitHub "
            f"z ustawieniami; to jedyna droga zakładania projektu. Stopka autorstwa: {policy.FOOTER}")

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
