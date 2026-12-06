# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git/src/danaco_git/repository_tool.py
# Responsibility:   Narzędzie GitRepositoryCreate.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Narzędzie GitRepositoryCreate: opis, schemat parametrów, obsługa wywołania i postać wyniku."""
from __future__ import annotations

from typing import Any

from danaco_core import mcp_core as core
from danaco_core import preview

from danaco_git import repository_catalog, repository_create
from danaco_git.repo import GitError
from danaco_git.repository_scaffold import PROFILES, ScaffoldError

NAME = "GitRepositoryCreate"
WRITE_COMMON = ["verbosity", "format", "meta"]
ANNOTATIONS = {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": True}

DESCRIPTION = """Zakłada nowy projekt: drzewo katalogów pod podaną lokalizacją, repozytorium git z szablonu Danaco i repozytorium GitHub ze wszystkimi ustawieniami; jest jedyną drogą zakładania projektu.

# Instrukcje
- Użyj przy każdym nowym projekcie (nowy produkt, nowe repozytorium). Najpierw wywołaj z dry_run=true: narzędzie sprawdzi parametry, katalog, istnienie repozytorium i logowanie GitHub, nie zmieni nic i zwróci plan oraz listę plików szablonu.
- Lokalnie powstają: katalog <parent_directory>/<name> z README.md i pełnym układem katalogu projektu według standardu 2.2: repository/, worktrees/, releases/, environments/{previews,staging,production}, build/, data/{staging,production,previews}, logs/ (deployments.tsv, staging, production), requests/{inbox,outbox,state}, danaco-official/ i .deployments.lock (oraz katalogi z account_directories); w repository/ szablon wybrany profilem (README z banerem jasnym i ciemnym, LICENSE, NOTICE, CHANGELOG, SECURITY, CONTRIBUTING, CODE_OF_CONDUCT, CODEOWNERS, szablony zgłoszeń i PR, pełna weryfikacja lokalna `tools/verify`, kontrola standardu `tools/standard`, .editorconfig, .gitattributes, .gitignore, docs/conventions, haki .githooks, katalogi profilu); każdy plik ma nagłówek producenta, a README stopkę; jeden commit z podpisem DCO i stopką autorstwa; core.hooksPath=.githooks.
- Profile (profile): aplikacja, usluga, wieloskladnikowy, biblioteka, konfiguracja, archiwum; profil wyznacza katalogi wymagane w repozytorium i wartość właściwości profil.
- Na GitHubie powstaje repozytorium owner/name (private albo public): opis, strona, tematy, tylko merge commit, kolejka scalania i usuwanie gałęzi po scaleniu (organizacja), podpis DCO przy edycji w sieci, ujednolicony zestaw 12 etykiet, właściwości organizacji (profil, visibility-policy oraz custom_properties, gdy istnieją w schemacie), konfiguracja bezpieczeństwa organizacji domyślna dla widoczności repozytorium (na koncie osobistym i w organizacji bez takiej konfiguracji te same funkcje przez API repozytorium): alerty i aktualizacje zabezpieczeń Dependabot, w repozytorium publicznym także skanowanie sekretów z push protection i prywatne zgłaszanie podatności, bez CodeQL (stan faktyczny i różnice od standardu w wyniku), wyłączone GitHub Actions (stan sprawdzany po zmianie), zestaw reguł gałęzi main bez wymaganych statusów commitów: „Kolejka scalania” (organizacja: kolejka scalania merge commit; zakaz usunięcia i force-push tylko wtedy, gdy nie daje go zestaw organizacji ani przedsiębiorstwa) albo „Ochrona gałęzi domyślnej” (konto osobiste, gdzie kolejka scalania nie istnieje: zakaz usunięcia i force-push), oraz push gałęzi main z pierwszym commitem. Funkcje wymuszone polityką właściciela trafiają do skipped i nie przerywają pracy; narzędzie nie zmienia rozliczeń ani licencji.
- Po stronie GitHub nie wykonuje się żaden test ani analiza kodu: repozytorium nie ma workflow ani pliku konfiguracji Dependabot (aktualizacje wersji), a GitHub Actions i CodeQL są wyłączone; Dependabot daje wyłącznie alerty i aktualizacje zabezpieczeń. Testy i kontrole działają wyłącznie lokalnie: pull request trafia do kolejki scalania, gdy `tools/verify/verify.py --level full` kończy się kodem 0.
- Kroki serwerowe są opcjonalne i działają wyłącznie przy podanych parametrach: account_directories (dodatkowe katalogi w drzewie projektu), directory_mode (tryb katalogów, na przykład 2775) i catalog (gałąź i PR z wierszem projektu w dokumencie katalogu projektów: repository, file, section_pattern, entry_template z polami {name}, {description}, {repository}; PR nie jest scalany).
- Token GitHub: konto gh serwera; gdy brak zalogowania albo zakresu repo, token_file wskazuje plik środowiska z GH_TOKEN (ścieżka bezwzględna). Wartość tokenu nie trafia do wyniku.
- local_only=true pomija GitHub i wpis w katalogu. remote_protocol: ssh (domyślnie) albo https. Po błędzie narzędzie cofa to, co utworzyło (katalog, repozytorium, PR); keep_on_failure=true zostawia stan do oględzin.
- Każdy projekt dostaje warstwę 1 kontroli standardu projektu: `tools/standard/check-project-standard.py` (hak pre-commit w podzbiorze, pre-push i pełna weryfikacja lokalna w całości), `.github/project-standard.json` (profil, standard_mode, host_independent) i `.github/standard-exceptions.tsv`; repozytorium przechodzi własną kontrolę przy założeniu.
- Wynik zawiera: project_directory, created_paths, repository (owner, name, visibility, default_branch, commit, url, files), github (topics, properties, labels, security, actions, ruleset), catalog, skipped, verification i plan (dry_run). Błędy: invalid_argument (parametry), exists (katalog albo repozytorium istnieje), not_found (brak katalogu nadrzędnego albo właściciela), permission (brak zapisu albo uprawnień GitHub), unavailable (brak git, rsvg-convert, logowania gh, błąd GitHub, błąd wpisu w katalogu), protected_path (ścieżka chroniona), internal (krok lokalny albo weryfikacja).

NIE należy używać dla istniejącego repozytorium ani do samego klonowania; służą do tego polecenia git w Nurt. NIE należy zakładać projektu ręcznie (katalog, repozytorium, ustawienia). NIE należy zmieniać ustawień istniejącego repozytorium tym narzędziem.

Przykład: name „acme-portal”, parent_directory „/srv/projects”, owner „AcmeOrg”, profile „usluga”, description „Portal klienta Acme: usługa API i panel administracyjny.”, topics [„acme”, „portal”], dry_run true."""

PROPERTIES = {
    "name": {"type": "string", "description": "Nazwa projektu i repozytorium: małe litery, cyfry i myślniki, do 60 znaków. Domyślnie brak (wymagane)."},
    "parent_directory": {"type": "string", "description": "Bezwzględna ścieżka istniejącego katalogu nadrzędnego; drzewo projektu powstaje w <parent_directory>/<name>. Domyślnie brak (wymagane)."},
    "owner": {"type": "string", "description": "Właściciel repozytorium GitHub: organizacja albo konto użytkownika. Domyślnie brak (wymagane)."},
    "description": {"type": "string", "description": "Opis projektu i repozytorium, 20–340 znaków. Domyślnie brak (wymagane)."},
    "profile": {"type": "string", "enum": list(PROFILES), "description": "Profil projektu wyznaczający katalogi wymagane w repozytorium. Domyślnie brak (wymagane)."},
    "visibility": {"type": "string", "enum": ["private", "public"], "description": "Widoczność repozytorium. Domyślnie private."},
    "title": {"type": "string", "description": "Tytuł w README i na banerach. Domyślnie z nazwy."},
    "tagline": {"type": "string", "description": "Opis na banerze. Domyślnie opis projektu."},
    "homepage": {"type": "string", "description": "Adres strony projektu (pole Website repozytorium). Domyślnie brak."},
    "topics": {"type": "array", "items": {"type": "string"}, "description": "Tematy GitHub (małe litery, cyfry, myślniki). Domyślnie danaco i rodzaj profilu."},
    "code_owners": {"type": "array", "items": {"type": "string"}, "description": "Właściciele kodu w CODEOWNERS (@użytkownik albo @organizacja/zespół). Domyślnie [„@DanacoGroup”]."},
    "custom_properties": {"type": "object", "additionalProperties": {"type": "string"}, "description": "Dodatkowe właściwości organizacji (nazwa → wartość); ustawiane tylko te, które istnieją w schemacie. Domyślnie brak."},
    "account_directories": {"type": "array", "items": {"type": "string"}, "description": "Dodatkowe katalogi w drzewie projektu (krok serwerowy, opcjonalny). Domyślnie brak."},
    "directory_mode": {"type": "string", "description": "Tryb ósemkowy katalogów projektu, na przykład 2775. Domyślnie tryb dziedziczony z katalogu nadrzędnego i umask."},
    "catalog": {"type": "object", "properties": {
        "repository": {"type": "string"}, "file": {"type": "string"}, "section_pattern": {"type": "string"},
        "entry_template": {"type": "string"}, "branch_prefix": {"type": "string"}, "base_branch": {"type": "string"}},
        "required": ["repository", "file", "section_pattern", "entry_template"],
        "description": "Wpis w dokumencie katalogu projektów: repozytorium (owner/name), plik, wyrażenie regularne nagłówka sekcji, szablon wiersza z polami {name}, {description}, {repository}, opcjonalnie branch_prefix (domyślnie feat/project-) i base_branch (domyślnie main). Domyślnie brak (krok pomijany)."},
    "remote_protocol": {"type": "string", "enum": ["ssh", "https"], "description": "Protokół zdalny repozytorium. Domyślnie ssh."},
    "standard_mode": {"type": "string", "enum": ["report", "block"], "description": "Tryb kontroli standardu projektu w repozytorium (plik .github/project-standard.json): report wypisuje naruszenia, block je odrzuca. Domyślnie block."},
    "host_independent": {"type": "boolean", "description": "Repozytorium globalne: kontrola zakazuje w nim ścieżek serwera, nazw hostów i katalogów kont. Domyślnie true dla repozytorium publicznego, false dla prywatnego."},
    "token_file": {"type": "string", "description": "Bezwzględna ścieżka pliku środowiska z GH_TOKEN, używana, gdy konto gh nie ma zakresu repo. Domyślnie brak."},
    "local_only": {"type": "boolean", "description": "Tylko drzewo katalogów i repozytorium lokalne, bez GitHub i wpisu w katalogu. Domyślnie false."},
    "dry_run": {"type": "boolean", "description": "Podgląd bez zmian: kontrole, plan i lista plików. Domyślnie false."},
    "keep_on_failure": {"type": "boolean", "description": "Nie cofa kroków po błędzie. Domyślnie false."},
}
RESULT_PROPERTIES = {
    "dry_run": {"type": "boolean"}, "project_directory": {"type": "string"}, "created_paths": {"type": "array"},
    "repository": {"type": ["object", "null"]}, "github": {"type": "object"}, "catalog": {"type": ["object", "null"]},
    "skipped": {"type": "array"}, "verification": {"type": "object"}, "plan": {"type": "array"}, "planned_files": {"type": "array"},
}


def _strings(arg: dict[str, Any], name: str) -> list[str]:
    """Zwraca listę napisów pola `name` bez białych znaków na końcach (pusta, gdy pola brak); inna wartość daje ArgumentError."""
    value = arg.get(name)
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(item, str) and item.strip() for item in value):
        raise core.ArgumentError(f"Pole {name} musi być listą niepustych napisów.")
    return [item.strip() for item in value]


def _catalog(arg: dict[str, Any]) -> repository_catalog.CatalogTarget | None:
    """Zwraca cel wpisu w katalogu projektów z pola catalog albo None, gdy pola brak; brak wymaganego klucza daje ArgumentError."""
    value = arg.get("catalog")
    if value is None:
        return None
    if not isinstance(value, dict):
        raise core.ArgumentError("Pole catalog musi być obiektem.")
    for key in ("repository", "file", "section_pattern", "entry_template"):
        if not isinstance(value.get(key), str) or not value[key].strip():
            raise core.ArgumentError(f"Pole catalog.{key} jest wymagane i musi być niepustym napisem.")
    return repository_catalog.CatalogTarget(
        repository=value["repository"].strip(), file=value["file"].strip(), section_pattern=value["section_pattern"],
        entry_template=value["entry_template"], branch_prefix=str(value.get("branch_prefix") or "feat/project-"),
        base_branch=str(value.get("base_branch") or "main"))


def _properties(arg: dict[str, Any]) -> dict[str, str]:
    """Zwraca właściwości z pola custom_properties (pusty słownik, gdy pola brak); wartość inna niż obiekt napisów daje ArgumentError."""
    value = arg.get("custom_properties")
    if value is None:
        return {}
    if not isinstance(value, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in value.items()):
        raise core.ArgumentError("Pole custom_properties musi być obiektem napisów.")
    return dict(value)


def build_options(arg: dict[str, Any]) -> repository_create.CreateOptions:
    """Buduje opcje z argumentów wywołania; błąd typu to ArgumentError rdzenia."""
    options = repository_create.CreateOptions(
        name=core.text_argument(arg, "name", required=True, high=200), parent_directory=core.text_argument(arg, "parent_directory", required=True, high=4096),
        owner=core.text_argument(arg, "owner", required=True, high=200), description=core.text_argument(arg, "description", required=True, high=2000),
        profile=core.text_argument(arg, "profile", required=True, high=50))
    options.visibility = core.choice_argument(arg, "visibility", repository_create.VISIBILITIES, "private")
    options.title = core.text_argument(arg, "title", high=200)
    options.tagline = core.text_argument(arg, "tagline", high=1000)
    options.homepage = core.text_argument(arg, "homepage", high=500)
    options.topics = _strings(arg, "topics")
    options.code_owners = tuple(_strings(arg, "code_owners")) or options.code_owners
    options.custom_properties = _properties(arg)
    options.account_directories = tuple(_strings(arg, "account_directories"))
    options.directory_mode = core.text_argument(arg, "directory_mode", high=10)
    options.catalog = _catalog(arg)
    options.remote_protocol = core.choice_argument(arg, "remote_protocol", repository_create.REMOTE_PROTOCOLS, "ssh")
    options.token_file = core.text_argument(arg, "token_file", high=4096)
    options.standard_mode = core.choice_argument(arg, "standard_mode", ("report", "block"), "block")
    options.host_independent = core.boolean_argument(arg, "host_independent", None, allow_none=True)
    options.local_only = core.boolean_argument(arg, "local_only", False)
    options.dry_run = core.boolean_argument(arg, "dry_run", False)
    options.keep_on_failure = core.boolean_argument(arg, "keep_on_failure", False)
    return options


def render(data: dict[str, Any]) -> str:
    """Buduje tekst wyniku: plan albo podsumowanie utworzonego projektu z pominiętymi krokami."""
    lines = [f"projekt: {data['project_directory']}"]
    if data["dry_run"]:
        lines.append("podgląd (dry_run): kontrole wstępne zakończone powodzeniem; plan:")
        lines.extend(f"- {item['step']}: {item['effect']}" for item in data["plan"])
        lines.append(f"plików szablonu: {len(data['planned_files'])}")
    else:
        repository = data["repository"] or {}
        lines.append(f"repozytorium: {repository.get('url') or 'lokalne'} (commit {repository.get('commit', '-')}, plików {len(repository.get('files', []))})")
        github = data["github"]
        if github:
            lines.append(f"github: tematy {', '.join(github.get('topics', []))}; etykiet {github.get('labels', 0)}; zestaw reguł {github.get('ruleset', '-')}; GitHub Actions {github.get('actions', '-')}")
            lines.append("bezpieczeństwo: " + ", ".join(f"{key}={value}" for key, value in github.get("security", {}).items()))
        if data["catalog"]:
            lines.append(f"PR katalogu: {data['catalog']['pull_request']}")
        lines.append(f"weryfikacja: {data['verification']}")
    lines.extend(f"pominięto {item['step']}: {item['reason']}" for item in data["skipped"])
    return "\n".join(lines)


def handler(arg: dict[str, Any], ctx: core.Context) -> core.ToolResult:
    """Obsługuje wywołanie narzędzia: zakłada projekt albo zwraca plan i zamienia błędy przebiegu na ToolError z kodem rdzenia."""
    options = build_options(arg)
    try:
        data = repository_create.execute(options)
    except GitError as error:
        raise core.ToolError(error.code, error.message, error.hint) from None
    except ScaffoldError as error:
        raise core.ToolError("internal", str(error)) from None
    summary = f"{data['project_directory']}: {'plan' if data['dry_run'] else 'utworzono'}"
    try:
        preview.emit("git", NAME, "ok", data["project_directory"], summary, dry_run=data["dry_run"], local_only=options.local_only)
    except Exception:  # noqa: BLE001 — podgląd jest dodatkiem; jego wyjątek nie może zmienić udanego wyniku w błąd
        pass
    return core.ToolResult(data=data, text=render(data), digest=f"{NAME}: {summary}.", target=data["project_directory"], allow_save=False)


def spec() -> core.ToolSpec:
    """Zwraca opis narzędzia GitRepositoryCreate dla rejestru serwera: nazwę, obsługę, schemat parametrów i wyniku."""
    return core.ToolSpec(NAME, handler, "Zakładanie projektu i repozytorium", DESCRIPTION, PROPERTIES,
                         ["name", "parent_directory", "owner", "description", "profile"], dict(ANNOTATIONS), RESULT_PROPERTIES, "write",
                         common=WRITE_COMMON, target=lambda a: str(a.get("name") or "-"), mask_output=True)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
