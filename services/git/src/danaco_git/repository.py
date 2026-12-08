# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git/src/danaco_git/repository.py
# Responsibility:   Przebieg narzędzia GitRepository.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Przebieg narzędzia GitRepository: kontrole, drzewo katalogów, repozytorium zdalne, szablon, push, wpis w katalogu, weryfikacja."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable

from danaco_core import mcp_environment, mcp_guard

from danaco_git import policy, repository_banner, repository_catalog, repository_remote, repository_scaffold, repository_security
from danaco_git.repo import GitError

TOOL = "GitRepository"
GENERATOR = f"{TOOL} (danaco-git)"
COMMIT_SUBJECT = "chore(repository): create the repository from the Danaco project template"
GIT_TIMEOUT_SECONDS = 300
DIRECTORY_MODE_PATTERN = r"^[0-7]{3,4}$"
REMOTE_PROTOCOLS = ("ssh", "https")
VISIBILITIES = ("private", "public")
#: Wartość właściwości organizacji `visibility-policy` zależy od widoczności repozytorium.
VISIBILITY_POLICY = {"private": "private", "public": "public-distribution"}
REQUIRED_SCOPES = ("repo",)


@dataclass
class CreateOptions:
    """CreateOptions przechowuje parametry wywołania narzędzia po sprawdzeniu typów."""

    name: str
    parent_directory: str
    owner: str
    description: str
    profile: str
    visibility: str = "private"
    title: str = ""
    tagline: str = ""
    homepage: str = ""
    topics: list[str] = field(default_factory=list)
    code_owners: tuple[str, ...] = ("@DanacoGroup",)
    custom_properties: dict[str, str] = field(default_factory=dict)
    account_directories: tuple[str, ...] = ()
    directory_mode: str = ""
    catalog: repository_catalog.CatalogTarget | None = None
    remote_protocol: str = "ssh"
    token_file: str = ""
    standard_mode: str = "block"
    host_independent: bool | None = None
    local_only: bool = False
    dry_run: bool = False
    keep_on_failure: bool = False


class Journal:
    """Dziennik kroków do cofnięcia: po niepowodzeniu cofa wyłącznie to, co utworzyło bieżące wywołanie."""

    def __init__(self) -> None:
        self.entries: list[tuple[str, Callable[[], None]]] = []

    def add(self, description: str, undo: Callable[[], None]) -> None:
        self.entries.append((description, undo))

    def rollback(self) -> tuple[list[str], list[str]]:
        """Cofa kroki od ostatniego i zwraca listę cofniętych oraz listę niecofniętych (z powodem)."""
        undone: list[str] = []
        failed: list[str] = []
        for description, undo in reversed(self.entries):
            try:
                undo()
                undone.append(description)
            except (OSError, repository_remote.GitHubError) as error:
                failed.append(f"{description}: {error}")
        self.entries.clear()
        return undone, failed


def _all_match(pattern: re.Pattern[str], values: Iterable[str]) -> bool:
    """Zwraca True, gdy każda wartość pasuje do wzorca od początku napisu (pusta lista też daje True)."""
    return all(pattern.match(value) for value in values)


#: Reguły parametrów wywołania: każda para zawiera warunek naruszenia i komunikat błędu parametru.
PARAMETER_RULES: tuple[tuple[Callable[[CreateOptions], bool], str], ...] = (
    (lambda options: not repository_scaffold.NAME_PATTERN.match(options.name) or len(options.name) > repository_scaffold.NAME_MAX_LENGTH,
     f"name: małe litery, cyfry i myślniki, do {repository_scaffold.NAME_MAX_LENGTH} znaków"),
    (lambda options: not repository_scaffold.OWNER_PATTERN.match(options.owner), "owner: niepoprawna nazwa właściciela GitHub"),
    (lambda options: options.profile not in repository_scaffold.PROFILES, f"profile: dozwolone {', '.join(repository_scaffold.PROFILES)}"),
    (lambda options: not repository_scaffold.DESCRIPTION_MIN_LENGTH <= len(options.description) <= repository_scaffold.DESCRIPTION_MAX_LENGTH,
     f"description: od {repository_scaffold.DESCRIPTION_MIN_LENGTH} do {repository_scaffold.DESCRIPTION_MAX_LENGTH} znaków"),
    (lambda options: options.visibility not in VISIBILITIES, "visibility: dozwolone private albo public"),
    (lambda options: not options.parent_directory.startswith("/") or ".." in options.parent_directory.split("/"),
     "parent_directory: wymagana ścieżka bezwzględna bez członu .."),
    (lambda options: not _all_match(repository_scaffold.TOPIC_PATTERN, options.topics), "topics: małe litery, cyfry i myślniki, do 50 znaków"),
    (lambda options: not options.code_owners or not _all_match(repository_scaffold.CODE_OWNER_PATTERN, options.code_owners),
     "code_owners: lista identyfikatorów w postaci @użytkownik albo @organizacja/zespół"),
    (lambda options: not _all_match(repository_scaffold.NAME_PATTERN, options.account_directories),
     "account_directories: nazwy katalogów (małe litery, cyfry, myślniki)"),
    (lambda options: bool(options.directory_mode) and not re.match(DIRECTORY_MODE_PATTERN, options.directory_mode),
     "directory_mode: zapis ósemkowy, na przykład 775 albo 2775"),
    (lambda options: options.standard_mode not in ("report", "block"), "standard_mode: dozwolone report albo block"),
    (lambda options: options.remote_protocol not in REMOTE_PROTOCOLS, "remote_protocol: dozwolone ssh albo https"),
    (lambda options: bool(options.token_file) and not options.token_file.startswith("/"), "token_file: wymagana ścieżka bezwzględna"),
)


def validate(options: CreateOptions) -> None:
    """Sprawdza parametry regułami `PARAMETER_RULES` i zgłasza GitError z kodem invalid_argument, gdy którakolwiek reguła jest naruszona."""
    problems = [message for violated, message in PARAMETER_RULES if violated(options)]
    if problems:
        raise GitError("invalid_argument", "; ".join(problems), "Popraw wskazane parametry; podgląd daje dry_run=true.")


def project_paths(options: CreateOptions) -> dict[str, str]:
    """Zwraca ścieżki projektu: katalog, README.md, repository/main/ (klon), repository/worktree/ oraz katalogi z account_directories pod kluczami `account:<nazwa>`."""
    base = os.path.join(options.parent_directory, options.name)
    paths = {"project": base, "readme": os.path.join(base, "README.md"), "repository": os.path.join(base, "repository", "main"),
             "worktrees": os.path.join(base, "repository", "worktree")}
    for name in options.account_directories:
        paths[f"account:{name}"] = os.path.join(base, name)
    return paths


def _git(arguments: list[str], cwd: str, env: dict[str, str], error_code: str = "internal") -> str:
    """Uruchamia git w katalogu `cwd` i zwraca wyjście bez białych znaków na końcach; błąd uruchomienia albo kod różny od 0 daje GitError z kodem `error_code`."""
    try:
        done = subprocess.run(["git", *arguments], cwd=cwd, capture_output=True, text=True, timeout=GIT_TIMEOUT_SECONDS, check=False, env=env)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise GitError(error_code, f"git {arguments[0]}: {error}") from None
    if done.returncode != 0:
        raise GitError(error_code, f"git {arguments[0]}: {(done.stderr or done.stdout).strip()}")
    return done.stdout.strip()


def identity_available(env: dict[str, str]) -> bool:
    """Zwraca True, gdy konfiguracja git konta uruchamiającego serwer ma niepuste user.name i user.email."""
    def value(key: str) -> str:
        """Zwraca wartość klucza konfiguracji git albo pusty napis, gdy klucz nie istnieje."""
        done = subprocess.run(["git", "config", "--get", key], capture_output=True, text=True, check=False, env=env)
        return done.stdout.strip()
    return bool(value("user.name") and value("user.email"))


def check_preconditions(options: CreateOptions, paths: dict[str, str], client: repository_remote.GitHubClient) -> str:
    """Wykonuje kontrole wstępne bez zmian i zwraca rodzaj właściciela GitHub (pusty przy local_only)."""
    parent = options.parent_directory
    try:
        mcp_guard.check_path("write", paths["project"], tool=TOOL)
    except mcp_guard.PolicyDenied as error:
        raise GitError("protected_path", str(error)) from None
    if not os.path.isdir(parent):
        raise GitError("not_found", f"Katalog nadrzędny nie istnieje: {parent}.", "Podaj istniejący katalog w parent_directory.")
    if not os.access(parent, os.W_OK):
        raise GitError("permission", f"Brak zapisu w katalogu {parent}.")
    if os.path.exists(paths["project"]):
        raise GitError("exists", f"Katalog {paths['project']} już istnieje.", "Wybierz inną nazwę albo katalog nadrzędny.")
    env = mcp_environment.command_environment()
    if not identity_available(env):
        raise GitError("unavailable", "git: brak user.name lub user.email.", "Ustaw tożsamość git konta uruchamiającego serwer.")
    if not repository_banner.renderer_available():
        raise GitError("unavailable", "Brak programu rsvg-convert (generowanie banerów).")
    if options.local_only:
        return ""
    try:
        client.prepare(REQUIRED_SCOPES)
        kind = repository_remote.owner_kind(client, options.owner)
        if repository_remote.repository_exists(client, options.owner, options.name):
            raise GitError("exists", f"Repozytorium {options.owner}/{options.name} już istnieje.")
    except repository_remote.GitHubError as error:
        raise github_error(error) from None
    return kind


def github_error(error: repository_remote.GitHubError) -> GitError:
    """Zamienia błąd GitHub na kod rdzenia: 401 i 403 to permission, 404 to not_found, brak logowania to unavailable."""
    if error.status in (401, 403):
        return GitError("permission", error.message)
    if error.status == 404:
        return GitError("not_found", error.message)
    return GitError("unavailable", error.message)


def plan(options: CreateOptions, paths: dict[str, str], kind: str) -> list[dict[str, str]]:
    """Zwraca wykaz kroków dla dry_run z opisem skutków."""
    steps = [{"step": "directories", "effect": f"pełne drzewo katalogów projektu {paths['project']} (standard 2.2): README.md, "
                                                 + ", ".join(f"{name}/" for name in repository_scaffold.PROJECT_DIRECTORIES) + ", logs/deployments.tsv, .deployments.lock"
                                                 + "".join(f", {name}/" for name in options.account_directories)}]
    if not options.local_only:
        steps.append({"step": "github_repository", "effect": f"repozytorium {options.owner}/{options.name} ({options.visibility}), "
                                                              f"właściciel typu {kind}: ustawienia scalania, tematy, etykiety, konfiguracja bezpieczeństwa organizacji "
                                                              f"(Dependabot, skanowanie sekretów w repozytorium publicznym, bez CodeQL), wyłączone GitHub Actions"})
    steps.append({"step": "template", "effect": f"szablon repozytorium (profil {options.profile}) z nagłówkami, stopkami i banerami w {paths['repository']}"})
    steps.append({"step": "first_commit", "effect": "pierwszy commit z podpisem DCO i stopką autorstwa; core.hooksPath=.githooks"})
    if not options.local_only:
        steps.append({"step": "push_and_ruleset", "effect": f"push gałęzi {repository_scaffold.DEFAULT_BRANCH} i zestaw reguł {repository_remote.ruleset_name(kind)} bez wymaganych statusów"})
        if options.catalog:
            steps.append({"step": "catalog_entry", "effect": f"gałąź i PR w {options.catalog.repository}, plik {options.catalog.file}"})
    steps.append({"step": "verification", "effect": "test układu repozytorium i porównanie ustawień GitHub"})
    return steps


def create_layout(options: CreateOptions, paths: dict[str, str], journal: Journal) -> list[str]:
    """Zakłada pełny układ katalogu projektu i zwraca ścieżki z pierwszego poziomu (podkatalogi i dzienniki wynikają z układu standardu)."""
    created: list[str] = []
    try:
        os.mkdir(paths["project"])
        journal.add(f"katalog {paths['project']}", lambda: shutil.rmtree(paths["project"]))
        directories = [os.path.join(paths["project"], name) for name in repository_scaffold.PROJECT_DIRECTORIES]
        directories += [path for key, path in paths.items() if key.startswith("account:") and path not in directories]
        for path in directories:
            os.mkdir(path)
            created.append(path)
        if options.directory_mode:
            for path in [paths["project"], *created]:
                os.chmod(path, int(options.directory_mode, 8))
        for name, content in repository_scaffold.PROJECT_FILES:
            path = os.path.join(paths["project"], name)
            with open(path, "w", encoding="utf-8", newline="\n") as stream:
                stream.write(content)
            created.append(path)
    except OSError as error:
        raise GitError("internal", f"Utworzenie drzewa katalogów w {paths['project']}: {error}") from None
    return [paths["project"], *[path for path in created if os.path.dirname(path) == paths["project"]]]


def remote_url(options: CreateOptions) -> str:
    """Zwraca adres repozytorium GitHub dla protokołu z remote_protocol: https albo ssh."""
    if options.remote_protocol == "https":
        return f"https://github.com/{options.owner}/{options.name}.git"
    return f"git@github.com:{options.owner}/{options.name}.git"


def push_first_commit(options: CreateOptions, repository: str, client: repository_remote.GitHubClient) -> None:
    """Wypycha gałąź domyślną z pierwszym commitem (przy https z poświadczeniami gh); błąd git daje GitError z kodem unavailable."""
    arguments = ["push", "--quiet", "--set-upstream", "origin", repository_scaffold.DEFAULT_BRANCH]
    if options.remote_protocol == "https":
        arguments = ["-c", "credential.helper=", "-c", "credential.helper=!gh auth git-credential", *arguments]
    _git(arguments, repository, client.environment(), "unavailable")


def configure_remote(options: CreateOptions, kind: str, client: repository_remote.GitHubClient, journal: Journal,
                     github: dict[str, Any], skipped: list[dict[str, str]]) -> None:
    """Zakłada repozytorium zdalne i ustawia komplet ustawień: konfiguracja bezpieczeństwa organizacji i wyłączone GitHub Actions."""
    owner, name = options.owner, options.name
    repository_remote.create_repository(client, owner, kind, repository_remote.creation_body(name, options.description, options.homepage, options.visibility))
    journal.add(f"repozytorium {owner}/{name}", lambda: repository_remote.delete_repository(client, owner, name))
    topics = options.topics or ["danaco", repository_scaffold.PROFILE_TOPICS[options.profile]]
    repository_remote.set_topics(client, owner, name, topics)
    github["topics"] = topics
    if kind == "Organization":
        wanted = {"profil": options.profile, "visibility-policy": VISIBILITY_POLICY[options.visibility], **options.custom_properties}
        applied, missing = repository_remote.set_properties(client, owner, name, wanted)
        github["properties"] = applied
        if missing:
            skipped.append({"step": "custom_properties", "reason": f"brak w schemacie organizacji: {', '.join(missing)}"})
    else:
        skipped.append({"step": "custom_properties", "reason": "właściciel jest kontem osobistym (właściwości istnieją tylko w organizacji)"})
    github["labels"] = repository_remote.synchronize_labels(client, owner, name, repository_remote.load_labels())
    security, configuration = repository_security.apply_security(client, owner, name, kind, options.visibility)
    github["security"] = security
    github["security_configuration"] = configuration or None
    if kind == "Organization" and not configuration:
        skipped.append({"step": "security_configuration", "reason": f"organizacja nie ma konfiguracji bezpieczeństwa domyślnej dla repozytoriów "
                                                                f"{options.visibility}; funkcje włączone przez API repozytorium"})
    differences = repository_security.security_differences(security, options.visibility)
    if differences:
        skipped.append({"step": "security", "reason": "stan funkcji bezpieczeństwa różny od standardu: " + "; ".join(differences)})
    github["actions"] = repository_remote.disable_actions(client, owner, name)


def build_repository(options: CreateOptions, paths: dict[str, str], env: dict[str, str]) -> tuple[str, list[str]]:
    """Renderuje szablon i banery w repository/, inicjuje git i tworzy pierwszy commit; zwraca skrót commita i wykaz plików."""
    values = repository_scaffold.build_values(options.name, options.profile, options.description, options.tagline, options.title,
                                              options.owner, options.code_owners, paths["project"], options.standard_mode,
                                              options.visibility == "public" if options.host_independent is None else options.host_independent)
    written = repository_scaffold.render_repository(paths["repository"], values)
    banners = repository_banner.generate(os.path.join(paths["repository"], ".github", "assets"), values.title, values.tagline,
                                         f"github.com/{options.owner}/{options.name} · danaco-group.pl")
    written.extend(os.path.relpath(item, paths["repository"]) for item in banners)
    repository_scaffold.render_project_readme(paths["readme"], values, options.account_directories)
    _git(["init", "--quiet", "--initial-branch", repository_scaffold.DEFAULT_BRANCH], paths["repository"], env)
    _git(["add", "--all"], paths["repository"], env)
    body = (f"The repository {options.owner}/{options.name} was created with the profile {options.profile} by {GENERATOR}.\n\n{policy.FOOTER}")
    _git(["commit", "--quiet", "--signoff", "-m", COMMIT_SUBJECT, "-m", body], paths["repository"], env)
    return _git(["rev-parse", "--short", "HEAD"], paths["repository"], env), written


def layout_test(repository: str, env: dict[str, str]) -> str:
    """Uruchamia test układu repozytorium i zwraca jego wynik; profil bez testu daje opis pominięcia, a niezaliczony test daje GitError."""
    script = os.path.join("tests", "repository", "test-layout.sh")
    if not os.path.isfile(os.path.join(repository, script)):
        return "pominięty (profil archiwum nie ma testów)"
    done = subprocess.run(["bash", script], cwd=repository, capture_output=True, text=True, check=False, env=env, timeout=GIT_TIMEOUT_SECONDS)
    if done.returncode != 0:
        raise GitError("internal", f"Test układu repozytorium zawiódł: {(done.stdout + done.stderr).strip()}")
    return done.stdout.strip()


def execute(options: CreateOptions) -> dict[str, Any]:
    """Wykonuje tworzenie projektu i zwraca ustrukturyzowany wynik; po niepowodzeniu cofa kroki bieżącego wywołania (GitError)."""
    validate(options)
    paths = project_paths(options)
    client = repository_remote.GitHubClient(options.token_file)
    kind = check_preconditions(options, paths, client)
    data: dict[str, Any] = {"dry_run": options.dry_run, "project_directory": paths["project"], "created_paths": [], "skipped": [],
                            "repository": None, "github": {}, "catalog": None, "verification": {}}
    skipped: list[dict[str, str]] = data["skipped"]
    if options.local_only:
        skipped.append({"step": "github", "reason": "local_only=true"})
    if not options.catalog:
        skipped.append({"step": "catalog_entry", "reason": "nie podano catalog"})
    if not options.account_directories:
        skipped.append({"step": "account_directories", "reason": "nie podano account_directories"})
    if options.dry_run:
        data["plan"] = plan(options, paths, kind)
        data["planned_files"] = repository_scaffold.planned_files(options.profile)
        return data
    journal = Journal()
    try:
        run_steps(options, paths, kind, client, journal, data)
    except (GitError, repository_remote.GitHubError, repository_catalog.CatalogError, repository_banner.BannerError,
            repository_scaffold.ScaffoldError) as error:
        converted = convert(error)
        if not options.keep_on_failure:
            undone, failed = journal.rollback()
            converted.hint = "; ".join(filter(None, [converted.hint, "Cofnięto: " + ", ".join(undone) if undone else "",
                                                     "NIE cofnięto: " + ", ".join(failed) if failed else ""]))
        else:
            converted.hint = "keep_on_failure=true: stan po błędzie zachowany."
        raise converted from None
    return data


def convert(error: Exception) -> GitError:
    """Zamienia błędy kroków na GitError z kodem rdzenia (GitHub: permission, not_found, unavailable; pozostałe: internal)."""
    if isinstance(error, GitError):
        return error
    if isinstance(error, repository_remote.GitHubError):
        return github_error(error)
    if isinstance(error, repository_catalog.CatalogError):
        return GitError("unavailable", f"Wpis w katalogu projektów: {error}")
    return GitError("internal", str(error))


def run_steps(options: CreateOptions, paths: dict[str, str], kind: str, client: repository_remote.GitHubClient, journal: Journal,
              data: dict[str, Any]) -> None:
    """Wykonuje kroki zakładania projektu w kolejności planu i zapisuje wyniki w `data`; każdy błąd kroku przerywa przebieg wyjątkiem."""
    env = mcp_environment.command_environment()
    data["created_paths"] = create_layout(options, paths, journal)
    github: dict[str, Any] = data["github"]
    if not options.local_only:
        configure_remote(options, kind, client, journal, github, data["skipped"])
    commit, files = build_repository(options, paths, env)
    data["created_paths"].append(paths["readme"])
    data["repository"] = {"owner": options.owner, "name": options.name, "visibility": options.visibility, "profile": options.profile,
                          "default_branch": repository_scaffold.DEFAULT_BRANCH, "commit": commit, "files": files,
                          "url": None if options.local_only else f"https://github.com/{options.owner}/{options.name}"}
    if not options.local_only:
        _git(["remote", "add", "origin", remote_url(options)], paths["repository"], env)
        push_first_commit(options, paths["repository"], client)
        rules = repository_remote.create_ruleset(client, options.owner, options.name, kind, repository_scaffold.DEFAULT_BRANCH)
        github["ruleset"] = repository_remote.ruleset_name(kind)
        github["ruleset_rules"] = rules
    _git(["config", "core.hooksPath", ".githooks"], paths["repository"], env)
    if options.catalog and not options.local_only:
        result = repository_catalog.create_entry(client, options.catalog, options.name, options.description,
                                                 f"{options.owner}/{options.name}", GENERATOR)
        journal.add(f"PR {result.url}", lambda: repository_catalog.withdraw_entry(client, result))
        data["catalog"] = {"pull_request": result.url, "branch": result.branch}
    elif options.catalog:
        data["skipped"].append({"step": "catalog_entry", "reason": "local_only=true"})
    data["verification"]["layout_test"] = layout_test(paths["repository"], env)
    if not options.local_only:
        expected = {"description": options.description, "private": options.visibility == "private", "delete_branch_on_merge": True,
                    "allow_merge_commit": True, "allow_squash_merge": False, "allow_rebase_merge": False,
                    "default_branch": repository_scaffold.DEFAULT_BRANCH}
        problems = repository_remote.verify_repository(client, options.owner, options.name, kind, expected)
        data["verification"]["github_settings"] = "zgodne" if not problems else problems
        if problems:
            raise GitError("internal", "Ustawienia GitHub niezgodne: " + "; ".join(problems))

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
