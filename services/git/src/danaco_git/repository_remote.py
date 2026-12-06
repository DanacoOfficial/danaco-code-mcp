# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git/src/danaco_git/repository_remote.py
# Responsibility:   Zakładanie i konfiguracja repozytorium GitHub przez `gh`.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Zakładanie i konfiguracja repozytorium GitHub przez `gh`: ustawienia, tematy, właściwości, etykiety, bezpieczeństwo, GitHub Actions, zestaw reguł."""
from __future__ import annotations

import json
import os
import re
import subprocess
import time
import urllib.parse
from dataclasses import dataclass
from typing import Any, Sequence

from danaco_core import mcp_environment

from danaco_git.repository_scaffold import TEMPLATES_DIRECTORY

RULESET_NAME = "Kolejka scalania"
USER_RULESET_NAME = "Ochrona gałęzi domyślnej"
#: Reguła kolejki scalania scala merge commitem do 5 pull requestów naraz i nie czeka na kolejne pozycje.
MERGE_QUEUE_PARAMETERS = {
    "check_response_timeout_minutes": 360, "grouping_strategy": "ALLGREEN", "max_entries_to_build": 5, "max_entries_to_merge": 5,
    "merge_method": "MERGE", "min_entries_to_merge": 1, "min_entries_to_merge_wait_minutes": 0,
}
GITHUB_TIMEOUT_SECONDS = 120
LABEL_ATTEMPTS = 3
PAID_FEATURES = ("secret-scanning", "secret-scanning-push-protection", "code-security")
LABEL_DELAY_SECONDS = 2
STATUS_PATTERN = re.compile(r"HTTP (\d{3})")
SCOPES_PATTERN = re.compile(r"^x-oauth-scopes:\s*(.*)$", re.IGNORECASE | re.MULTILINE)
TOKEN_VARIABLE = "GH_TOKEN"


class GitHubError(Exception):
    """GitHubError oznacza błąd wywołania GitHub i niesie kod HTTP (0 dla błędu lokalnego) oraz komunikat bez wartości tokenu."""

    def __init__(self, status: int, message: str) -> None:
        """Zapisuje kod HTTP i komunikat błędu; komunikat jest też tekstem wyjątku."""
        super().__init__(message)
        self.status, self.message = status, message


@dataclass(frozen=True)
class ApiResult:
    """ApiResult przechowuje kod HTTP i odpowiedź wywołania GitHub API; dla kodu 204 odpowiedź ma wartość None."""

    status: int
    data: Any

    @property
    def ok(self) -> bool:
        return 200 <= self.status < 300


@dataclass(frozen=True)
class Label:
    """Label opisuje etykietę zestawu ujednoliconego: nazwę, kolor bez znaku # i opis."""

    name: str
    color: str
    description: str


def load_labels(directory: str = TEMPLATES_DIRECTORY) -> list[Label]:
    """Czyta labels.tsv: nazwa, kolor bez znaku #, opis; znak `#` otwiera komentarz."""
    labels: list[Label] = []
    with open(os.path.join(directory, "labels.tsv"), encoding="utf-8") as stream:
        for raw in stream:
            line = raw.rstrip("\n")
            if line.strip() and not line.startswith("#"):
                name, color, description = line.split("\t")
                labels.append(Label(name, color, description))
    return labels


def read_token_file(path: str) -> str | None:
    """Czyta wartość GH_TOKEN z pliku środowiska wskazanego przez zlecającego; wartość nie jest nigdzie wypisywana."""
    try:
        with open(path, encoding="utf-8") as stream:
            for raw in stream:
                line = raw.strip().removeprefix("export ")
                if line.startswith(f"{TOKEN_VARIABLE}="):
                    return line.split("=", 1)[1].strip().strip("'\"") or None
    except OSError:
        return None
    return None


class GitHubClient:
    """Klient GitHub oparty na `gh api`: źródłem tokenu jest konto gh, a przy braku zakresu plik podany przez zlecającego."""

    def __init__(self, token_file: str = "") -> None:
        """Zapisuje ścieżkę pliku z GH_TOKEN (pusta, gdy zlecający jej nie podał); token jest czytany dopiero w `prepare`."""
        self.token_file = token_file
        self._extra: dict[str, str] = {}

    def environment(self) -> dict[str, str]:
        return mcp_environment.command_environment(**self._extra)

    def run(self, arguments: Sequence[str], input_text: str | None = None, cwd: str | None = None,
            timeout: int = GITHUB_TIMEOUT_SECONDS) -> subprocess.CompletedProcess:
        """Uruchamia gh albo git bez powłoki; brak programu daje kod 127, a przekroczenie czasu kod 124."""
        try:
            return subprocess.run(list(arguments), input=input_text, cwd=cwd, capture_output=True, text=True, timeout=timeout,
                                  check=False, env=self.environment())
        except FileNotFoundError:
            return subprocess.CompletedProcess(list(arguments), 127, "", f"nie znaleziono programu {arguments[0]}")
        except subprocess.TimeoutExpired:
            return subprocess.CompletedProcess(list(arguments), 124, "", f"przekroczono czas {timeout} s")

    def scopes(self) -> list[str] | None:
        """Zwraca zakresy tokenu bieżącego źródła z nagłówka `X-OAuth-Scopes`; None, gdy gh nie jest zalogowany."""
        done = self.run(["gh", "api", "-i", "user"])
        if done.returncode != 0:
            return None
        match = SCOPES_PATTERN.search(done.stdout)
        return [item.strip() for item in match.group(1).split(",") if item.strip()] if match else []

    def prepare(self, required: Sequence[str]) -> None:
        """Wybiera źródło tokenu: konto gh, a gdy brak zalogowania albo zakresu, GH_TOKEN z pliku podanego przez zlecającego."""
        scopes = self.scopes()
        if scopes is not None and set(required) <= set(scopes):
            return
        token = read_token_file(self.token_file) if self.token_file else None
        if token:
            self._extra[TOKEN_VARIABLE] = token
            scopes = self.scopes()
            if scopes is not None and set(required) <= set(scopes):
                return
            self._extra.pop(TOKEN_VARIABLE, None)
        raise GitHubError(0, f"gh: brak zalogowania albo zakresów {', '.join(required)}"
                             + ("" if self.token_file else " (nie podano token_file)"))

    def api(self, method: str, path: str, body: Any = None) -> ApiResult:
        """Wywołuje GitHub REST API przez `gh api` i zwraca kod HTTP z odpowiedzią; błąd bez kodu HTTP w komunikacie daje kod 0."""
        arguments = ["gh", "api", "-X", method, path, "-H", "Accept: application/vnd.github+json",
                     "-H", "X-GitHub-Api-Version: 2022-11-28"]
        payload = None
        if body is not None:
            arguments += ["--input", "-"]
            payload = json.dumps(body)
        done = self.run(arguments, input_text=payload)
        if done.returncode == 0:
            return ApiResult(204 if not done.stdout.strip() else 200, _parse(done.stdout))
        match = STATUS_PATTERN.search(done.stderr)
        return ApiResult(int(match.group(1)) if match else 0, _parse(done.stdout) or {"message": done.stderr.strip()})

    def required(self, method: str, path: str, body: Any = None) -> Any:
        """Wywołuje GitHub REST API i zwraca odpowiedź; kod spoza zakresu 200–299 daje GitHubError z kodem i komunikatem GitHub."""
        result = self.api(method, path, body)
        if not result.ok:
            data = result.data if isinstance(result.data, dict) else {}
            raise GitHubError(result.status, f"{method} {path}: HTTP {result.status} {data.get('message', '')} {data.get('errors', '')}".strip())
        return result.data


def _parse(text: str) -> Any:
    """Zwraca dane JSON z tekstu odpowiedzi albo None dla pustego tekstu i tekstu, który nie jest JSON."""
    try:
        return json.loads(text) if text.strip() else None
    except json.JSONDecodeError:
        return None


def owner_kind(client: GitHubClient, owner: str) -> str:
    """Zwraca rodzaj właściciela GitHub: Organization albo User."""
    return str(client.required("GET", f"users/{owner}").get("type"))


def repository_path(owner: str, name: str) -> str:
    return f"repos/{owner}/{name}"


def repository_exists(client: GitHubClient, owner: str, name: str) -> bool:
    """Zwraca True, gdy repozytorium istnieje, i False dla kodu 404; inny kod błędu daje GitHubError."""
    result = client.api("GET", repository_path(owner, name))
    if result.status == 404:
        return False
    if not result.ok:
        raise GitHubError(result.status, f"sprawdzenie repozytorium {owner}/{name}: HTTP {result.status}")
    return True


def creation_body(name: str, description: str, homepage: str, visibility: str) -> dict:
    """Buduje ciało żądania zakładania repozytorium: merge commit z kolejką scalania, usuwanie gałęzi po scaleniu i podpis DCO przy edycji w sieci."""
    body = {
        "name": name, "description": description, "private": visibility == "private",
        "has_issues": True, "has_projects": False, "has_wiki": False, "auto_init": False,
        "allow_merge_commit": True, "allow_squash_merge": False, "allow_rebase_merge": False,
        "allow_auto_merge": True, "allow_update_branch": True, "delete_branch_on_merge": True,
        "merge_commit_title": "PR_TITLE", "merge_commit_message": "PR_BODY", "web_commit_signoff_required": True,
    }
    if homepage:
        body["homepage"] = homepage
    return body


def create_repository(client: GitHubClient, owner: str, kind: str, body: dict) -> None:
    """Zakłada repozytorium w organizacji albo na koncie osobistym zalogowanego użytkownika; błąd GitHub daje GitHubError."""
    path = f"orgs/{owner}/repos" if kind == "Organization" else "user/repos"
    client.required("POST", path, body)


def delete_repository(client: GitHubClient, owner: str, name: str) -> None:
    client.required("DELETE", repository_path(owner, name))


def set_topics(client: GitHubClient, owner: str, name: str, topics: list[str]) -> None:
    client.required("PUT", f"{repository_path(owner, name)}/topics", {"names": topics})


def set_properties(client: GitHubClient, owner: str, name: str, wanted: dict[str, str]) -> tuple[dict[str, str], list[str]]:
    """Ustawia właściwości zdefiniowane w schemacie organizacji; zwraca ustawione wartości i nazwy pominięte (brak w schemacie)."""
    schema = client.api("GET", f"orgs/{owner}/properties/schema")
    known = {item["property_name"] for item in schema.data} if schema.ok and isinstance(schema.data, list) else set()
    applied = {key: value for key, value in wanted.items() if key in known}
    if applied:
        properties = [{"property_name": key, "value": value} for key, value in applied.items()]
        client.required("PATCH", f"{repository_path(owner, name)}/properties/values", {"properties": properties})
    return applied, sorted(set(wanted) - set(applied))


def synchronize_labels(client: GitHubClient, owner: str, name: str, labels: list[Label]) -> int:
    """Ustawia ujednolicony zestaw etykiet, usuwa etykiety domyślne GitHub spoza zestawu i zwraca liczbę etykiet."""
    base = f"{repository_path(owner, name)}/labels"
    wanted = {label.name for label in labels}
    for label in labels:
        body = {"color": label.color, "description": label.description}
        created = client.api("POST", base, {"name": label.name, **body})
        if created.status == 422:
            client.required("PATCH", f"{base}/{urllib.parse.quote(label.name)}", body)
        elif not created.ok:
            raise GitHubError(created.status, f"POST {base}: HTTP {created.status}")
    # Etykiety domyślne GitHub powstają asynchronicznie, więc lista do usunięcia jest pobierana po utworzeniu zestawu.
    existing: set[str] = set()
    for _ in range(LABEL_ATTEMPTS):
        existing = {item["name"] for item in client.required("GET", f"{base}?per_page=100")}
        for stale in sorted(existing - wanted):
            client.required("DELETE", f"{base}/{urllib.parse.quote(stale)}")
        if len(existing) >= len(wanted) and not existing - wanted:
            break
        time.sleep(LABEL_DELAY_SECONDS)
    return len(wanted)


def effective_security(client: GitHubClient, owner: str, name: str) -> dict[str, bool]:
    """Odczytuje faktyczny stan funkcji bezpieczeństwa z GitHub; samo przyjęcie żądania nie oznacza włączenia."""
    base = repository_path(owner, name)
    section = client.required("GET", base).get("security_and_analysis") or {}

    def on(field: str) -> bool:
        return (section.get(field) or {}).get("status") == "enabled"

    fixes = client.api("GET", f"{base}/automated-security-fixes")
    return {
        "dependabot-alerts": client.api("GET", f"{base}/vulnerability-alerts").status == 204,
        "dependabot-security-updates": bool(fixes.ok and isinstance(fixes.data, dict) and fixes.data.get("enabled")),
        "secret-scanning": on("secret_scanning"),
        "secret-scanning-push-protection": on("secret_scanning_push_protection"),
        "code-security": on("code_security"),
    }


def disable_paid_security(client: GitHubClient, owner: str, name: str, public: bool) -> dict[str, str]:
    """Wyłącza Dependabota (alerty i aktualizacje bezpieczeństwa) oraz płatne funkcje (secret scanning, push protection, code security).

    W repozytorium publicznym secret scanning i push protection są bezpłatne, więc zostają bez zmian; Dependabot jest wyłączany zawsze.
    Wynik opisuje stan faktyczny po zmianie: `disabled` albo `enabled` (funkcja wymuszona polityką właściciela albo bezpłatna w repozytorium publicznym).
    """
    base = repository_path(owner, name)
    client.api("DELETE", f"{base}/automated-security-fixes")
    client.api("DELETE", f"{base}/vulnerability-alerts")
    if not public:
        for field in ("secret_scanning_push_protection", "secret_scanning", "code_security"):
            client.api("PATCH", base, {"security_and_analysis": {field: {"status": "disabled"}}})
    return {feature: "enabled" if state else "disabled" for feature, state in effective_security(client, owner, name).items()}


def disable_actions(client: GitHubClient, owner: str, name: str) -> str:
    """Wyłącza GitHub Actions w repozytorium i zwraca stan faktyczny `disabled`; Actions włączone po zmianie dają błąd.

    Po stronie GitHub nie wykonuje się żaden test ani analiza, także workflow uruchamiane przez GitHub bez pliku w repozytorium.
    """
    client.required("PUT", f"{repository_path(owner, name)}/actions/permissions", {"enabled": False})
    if actions_enabled(client, owner, name):
        raise GitHubError(0, f"GitHub Actions w {owner}/{name} pozostaje włączone po wyłączeniu (polityka organizacji)")
    return "disabled"


def actions_enabled(client: GitHubClient, owner: str, name: str) -> bool:
    """Odczytuje z GitHub, czy GitHub Actions jest włączone w repozytorium."""
    data = client.required("GET", f"{repository_path(owner, name)}/actions/permissions")
    return not isinstance(data, dict) or bool(data.get("enabled", True))


def ruleset_name(kind: str) -> str:
    """Zwraca nazwę zestawu reguł gałęzi domyślnej: „Kolejka scalania” w organizacji, „Ochrona gałęzi domyślnej” na koncie osobistym."""
    return RULESET_NAME if kind == "Organization" else USER_RULESET_NAME


def ruleset_body(kind: str) -> dict:
    """Buduje zestaw reguł gałęzi domyślnej bez wymaganych statusów commitów: kolejka scalania (organizacja), zakaz usunięcia i force-push.

    Testy i kontrole działają wyłącznie lokalnie (`tools/verify/verify.py --level full` przed dodaniem pull requestu do kolejki), więc zestaw
    nie wymaga statusów, a kolejka scala pull request bez oczekiwania na kontrole GitHub. Kolejka scalania istnieje tylko w repozytoriach
    organizacji: repozytorium konta osobistego dostaje zakaz usunięcia i force-push, bez obejścia dla administratorów organizacji.
    """
    rules: list[dict] = [{"type": "deletion"}, {"type": "non_fast_forward"}]
    body: dict = {"name": ruleset_name(kind), "target": "branch", "enforcement": "active",
                  "conditions": {"ref_name": {"include": ["~DEFAULT_BRANCH"], "exclude": []}}, "rules": rules}
    if kind == "Organization":
        rules.insert(0, {"type": "merge_queue", "parameters": dict(MERGE_QUEUE_PARAMETERS)})
        body["bypass_actors"] = [{"actor_id": 1, "actor_type": "OrganizationAdmin", "bypass_mode": "pull_request"}]
    return body


def create_ruleset(client: GitHubClient, owner: str, name: str, kind: str) -> None:
    client.required("POST", f"{repository_path(owner, name)}/rulesets", ruleset_body(kind))


def verify_repository(client: GitHubClient, owner: str, name: str, kind: str, expected: dict[str, object]) -> list[str]:
    """Porównuje ustawienia zapisane na GitHub z oczekiwanymi i zwraca listę rozbieżności (pusta, gdy zgodne).

    Sprawdza pola repozytorium, rodzaje reguł zestawu reguł repozytorium (w tym brak reguły wymaganych statusów) i wyłączenie GitHub Actions.
    """
    base = repository_path(owner, name)
    data = client.required("GET", base)
    problems = [f"{key}: jest {data.get(key)!r}, oczekiwano {value!r}" for key, value in expected.items() if data.get(key) != value]
    wanted = ruleset_body(kind)
    rulesets = client.required("GET", f"{base}/rulesets") or []
    found = next((item for item in rulesets if item.get("name") == wanted["name"] and item.get("source_type", "Repository") == "Repository"), None)
    if found is None:
        problems.append(f"brak zestawu reguł {wanted['name']}")
    else:
        rules = client.required("GET", f"{base}/rulesets/{found['id']}").get("rules") or []
        types, expected_types = sorted(str(rule.get("type")) for rule in rules), sorted(rule["type"] for rule in wanted["rules"])
        if types != expected_types:
            problems.append(f"zestaw reguł {wanted['name']}: reguły {', '.join(types)}, oczekiwano {', '.join(expected_types)}")
    if actions_enabled(client, owner, name):
        problems.append("GitHub Actions: włączone, oczekiwano wyłączonych")
    return problems

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
