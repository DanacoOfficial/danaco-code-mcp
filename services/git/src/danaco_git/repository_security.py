# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git/src/danaco_git/repository_security.py
# Responsibility:   Ustawienie i odczyt funkcji bezpieczeństwa repozytorium GitHub według standardu organizacji.
# Dependencies:     danaco_git.repository_remote
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Bezpieczeństwo repozytorium GitHub: konfiguracja bezpieczeństwa organizacji, funkcje przez API repozytorium i stan faktyczny."""
from __future__ import annotations

import time

from danaco_git.repository_remote import GitHubClient, repository_path

#: Słownik przypisuje widoczności repozytorium wymagany stan funkcji bezpieczeństwa GitHub. Wartości odpowiadają wymuszonym konfiguracjom
#: bezpieczeństwa organizacji DanacoOfficial „Danaco — repozytoria publiczne” i „Danaco — repozytoria prywatne”; CodeQL (code security) jest
#: wyłączony, bo testy i kontrole działają wyłącznie lokalnie.
SECURITY_POLICY: dict[str, dict[str, bool]] = {
    "public": {"dependabot-alerts": True, "dependabot-security-updates": True, "secret-scanning": True,
               "secret-scanning-push-protection": True, "private-vulnerability-reporting": True, "code-security": False},
    "private": {"dependabot-alerts": True, "dependabot-security-updates": True, "secret-scanning": False,
                "secret-scanning-push-protection": False, "private-vulnerability-reporting": False, "code-security": False},
}
#: Słownik przypisuje widoczności repozytorium wartości `default_for_new_repos` konfiguracji bezpieczeństwa domyślnej w organizacji.
DEFAULT_CONFIGURATION_SCOPES = {"public": ("public", "all"), "private": ("private_and_internal", "all")}
SECURITY_ATTEMPTS = 5
SECURITY_DELAY_SECONDS = 3


def effective_security(client: GitHubClient, owner: str, name: str) -> dict[str, bool]:
    """Odczytuje faktyczny stan funkcji bezpieczeństwa z GitHub; samo przyjęcie żądania nie oznacza włączenia."""
    base = repository_path(owner, name)
    section = client.required("GET", base).get("security_and_analysis") or {}

    def on(field: str) -> bool:
        return (section.get(field) or {}).get("status") == "enabled"

    fixes = client.api("GET", f"{base}/automated-security-fixes")
    reporting = client.api("GET", f"{base}/private-vulnerability-reporting")
    return {
        "dependabot-alerts": client.api("GET", f"{base}/vulnerability-alerts").status == 204,
        "dependabot-security-updates": bool(fixes.ok and isinstance(fixes.data, dict) and fixes.data.get("enabled")),
        "secret-scanning": on("secret_scanning"),
        "secret-scanning-push-protection": on("secret_scanning_push_protection"),
        "private-vulnerability-reporting": bool(reporting.ok and isinstance(reporting.data, dict) and reporting.data.get("enabled")),
        "code-security": on("code_security"),
    }


def default_configuration(client: GitHubClient, owner: str, visibility: str) -> dict | None:
    """Zwraca konfigurację bezpieczeństwa organizacji domyślną dla nowych repozytoriów o tej widoczności albo None, gdy jej nie ma."""
    result = client.api("GET", f"orgs/{owner}/code-security/configurations/defaults")
    if not result.ok or not isinstance(result.data, list):
        return None
    scopes = DEFAULT_CONFIGURATION_SCOPES[visibility]
    for item in result.data:
        if isinstance(item, dict) and item.get("default_for_new_repos") in scopes and isinstance(item.get("configuration"), dict):
            return item["configuration"]
    return None


def attach_configuration(client: GitHubClient, owner: str, name: str, configuration: dict) -> None:
    """Dołącza konfigurację bezpieczeństwa organizacji do repozytorium, gdy repozytorium ma inną konfigurację albo żadnej."""
    base = repository_path(owner, name)
    current = client.api("GET", f"{base}/code-security-configuration")
    attached = current.data.get("configuration") if current.ok and isinstance(current.data, dict) else None
    if isinstance(attached, dict) and attached.get("id") == configuration.get("id"):
        return
    repository_id = client.required("GET", base).get("id")
    client.required("POST", f"orgs/{owner}/code-security/configurations/{configuration['id']}/attach",
                    {"scope": "selected", "selected_repository_ids": [repository_id]})


def enable_security(client: GitHubClient, owner: str, name: str, visibility: str) -> None:
    """Włącza funkcje bezpieczeństwa z SECURITY_POLICY przez API repozytorium (konto osobiste albo organizacja bez konfiguracji domyślnej)."""
    base = repository_path(owner, name)
    client.api("PUT", f"{base}/vulnerability-alerts")
    client.api("PUT", f"{base}/automated-security-fixes")
    if SECURITY_POLICY[visibility]["secret-scanning"]:
        for field in ("secret_scanning", "secret_scanning_push_protection"):
            client.api("PATCH", base, {"security_and_analysis": {field: {"status": "enabled"}}})
    if SECURITY_POLICY[visibility]["private-vulnerability-reporting"]:
        client.api("PUT", f"{base}/private-vulnerability-reporting")


def security_differences(states: dict[str, str], visibility: str) -> list[str]:
    """Zwraca opisy funkcji, których stan faktyczny różni się od SECURITY_POLICY dla widoczności repozytorium (pusta lista oznacza zgodność)."""
    differences = []
    for feature, wanted in SECURITY_POLICY[visibility].items():
        expected = "enabled" if wanted else "disabled"
        if states.get(feature) != expected:
            differences.append(f"{feature}: jest {states.get(feature, 'brak')}, oczekiwano {expected}")
    return differences


def apply_security(client: GitHubClient, owner: str, name: str, kind: str, visibility: str) -> tuple[dict[str, str], str]:
    """Ustawia bezpieczeństwo repozytorium i zwraca parę: stan faktyczny funkcji (`enabled` albo `disabled`) i nazwę konfiguracji organizacji.

    W organizacji repozytorium dostaje konfigurację bezpieczeństwa domyślną dla nowych repozytoriów o tej widoczności. Konto osobiste i organizacja
    bez takiej konfiguracji dostają funkcje z SECURITY_POLICY przez API repozytorium (nazwa konfiguracji jest wtedy pusta). Dołączenie konfiguracji
    działa asynchronicznie, więc stan jest odczytywany najwyżej SECURITY_ATTEMPTS razy, do zgodności z SECURITY_POLICY.
    """
    configuration = default_configuration(client, owner, visibility) if kind == "Organization" else None
    if configuration:
        attach_configuration(client, owner, name, configuration)
    else:
        enable_security(client, owner, name, visibility)
    states: dict[str, str] = {}
    for attempt in range(SECURITY_ATTEMPTS):
        states = {feature: "enabled" if on else "disabled" for feature, on in effective_security(client, owner, name).items()}
        if not security_differences(states, visibility) or attempt == SECURITY_ATTEMPTS - 1:
            break
        time.sleep(SECURITY_DELAY_SECONDS)
    return states, str(configuration.get("name", "")) if configuration else ""

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
