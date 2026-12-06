# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git/tests/test_repository_create.py
# Responsibility:   Testy narzędzia GitRepositoryCreate.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy narzędzia GitRepositoryCreate: szablon, wpis w katalogu, zestaw reguł, kody błędów, cofanie i brak ścieżek serwera."""
from __future__ import annotations

import json
import os
import shutil
import sys
import re
import subprocess
import tempfile
from pathlib import Path
from unittest import mock

import git_helpers as helpers
from danaco_core import mcp_core as core
from danaco_git import repository_catalog, repository_create, repository_remote, repository_scaffold, repository_security, repository_tool
from danaco_git.repo import GitError

PROGRAM_DIRECTORY = Path(__file__).resolve().parents[1] / "danaco_git"
VERIFY_COMMAND = str(Path(__file__).resolve().parents[2] / "verify" / "bin" / "danaco-project-verify")
DESCRIPTION = "Projekt próbny do sprawdzenia narzędzia zakładania projektów."
CATALOG = """## 3. Role

tekst

## 4. Struktura zawartości

- `README.md` — ten opis
- `alfa/` — pierwszy projekt
- `gamma/` — trzeci projekt,
  opis w dwóch wierszach

---

## 5. Przepływy
"""


def scaffold_values(profile: str) -> repository_scaffold.Values:
    return repository_scaffold.build_values("acme-sample", profile, DESCRIPTION, "", "", "AcmeOrg", ("@acme-owner",), "/projects/acme-sample")


class ScaffoldTests(helpers.unittest.TestCase):
    def render(self, profile: str) -> tuple[str, list[str]]:
        directory = tempfile.mkdtemp(prefix="git-repository-test-")
        self.addCleanup(shutil.rmtree, directory, True)
        return directory, repository_scaffold.render_repository(directory, scaffold_values(profile))

    def test_names(self) -> None:
        for name in ("acme", "acme-portal", "a1-b2"):
            self.assertTrue(repository_scaffold.NAME_PATTERN.match(name), name)
        for name in ("", "Acme", "acme_portal", "-acme", "acme-", "acme--portal"):
            self.assertFalse(repository_scaffold.NAME_PATTERN.match(name), name)

    def test_every_manifest_row_has_a_template_and_every_template_a_row(self) -> None:
        manifest = repository_scaffold.load_manifest()
        for entry in manifest:
            self.assertTrue(os.path.isfile(os.path.join(repository_scaffold.TEMPLATES_DIRECTORY, "repository", entry.template)), entry.template)
        found = set()
        base = os.path.join(repository_scaffold.TEMPLATES_DIRECTORY, "repository")
        for directory, _, files in os.walk(base):
            found.update(os.path.relpath(os.path.join(directory, name), base) for name in files)
        self.assertEqual(found, {entry.template for entry in manifest})

    def test_template_has_no_directory_named_tests(self) -> None:
        """Wydanie serwera pomija katalogi o nazwie tests, więc szablon przechowuje testy w katalogu test-suite."""
        for directory, names, _ in os.walk(repository_scaffold.TEMPLATES_DIRECTORY):
            self.assertNotIn("tests", names, directory)

    def test_no_placeholder_remains_in_any_profile(self) -> None:
        for profile in repository_scaffold.PROFILES:
            directory, written = self.render(profile)
            for relative in written:
                self.assertNotIn("@@", Path(directory, relative).read_text(encoding="utf-8"), f"{profile}: {relative}")

    def test_code_owners_are_substituted(self) -> None:
        directory, _ = self.render("aplikacja")
        self.assertIn("* @acme-owner", Path(directory, ".github", "CODEOWNERS").read_text(encoding="utf-8"))

    def test_unknown_placeholder_is_rejected(self) -> None:
        with self.assertRaises(repository_scaffold.ScaffoldError):
            repository_scaffold.substitute("@@UNKNOWN@@", {}, "x")

    def test_profile_directories(self) -> None:
        for profile, required in repository_scaffold.PROFILES.items():
            directory, _ = self.render(profile)
            for name in required:
                self.assertTrue(os.path.isfile(os.path.join(directory, name, "README.md")), f"{profile}: {name}")
            self.assertEqual(os.path.exists(os.path.join(directory, "apps")), "apps" in required)

    def test_template_has_no_actions_workflows_and_no_dependabot(self) -> None:
        for profile in repository_scaffold.PROFILES:
            directory, written = self.render(profile)
            self.assertFalse(os.path.exists(os.path.join(directory, ".github", "workflows")), profile)
            self.assertNotIn(".github/dependabot.yml", written)

    def test_full_profiles_carry_the_local_verification(self) -> None:
        for profile in ("aplikacja", "wieloskladnikowy"):
            _, written = self.render(profile)
            for relative in ("tools/verify/verify.py", "tools/verify/README.md", ".github/verify.json", ".github/verify-exceptions.tsv", "tools/standard/add-headers.py"):
                self.assertIn(relative, written, f"{profile}: {relative}")

    def test_rendered_repository_passes_its_own_standard_and_verification_tests(self) -> None:
        directory, _ = self.render("wieloskladnikowy")
        subprocess.run(["git", "init", "-q"], cwd=directory, check=True)
        subprocess.run(["git", "add", "-A"], cwd=directory, check=True)
        standard = subprocess.run([sys.executable, "-I", "tools/standard/check-project-standard.py", "--full", "--mode", "block"], cwd=directory, capture_output=True, text=True)
        self.assertEqual(standard.returncode, 0, standard.stdout + standard.stderr)
        command_directory = tempfile.mkdtemp(prefix="verify-command-")
        self.addCleanup(shutil.rmtree, command_directory, True)
        os.symlink(VERIFY_COMMAND, os.path.join(command_directory, "danaco-project-verify"))
        with_command = {**os.environ, "PATH": command_directory + os.pathsep + os.environ.get("PATH", "")}
        configurability = subprocess.run([sys.executable, "-I", "tools/verify/verify.py", "--level", "full", "--only", "config", "--json"], cwd=directory,
                                         capture_output=True, text=True, env=with_command)
        results = json.loads(configurability.stdout)["results"]
        self.assertEqual([(result["area"], result["status"], result["detail"]) for result in results], [("config", "ok", [])])
        for script in ("tests/standard/test-standard.sh", "tests/verify/test-verify.sh"):
            done = subprocess.run(["bash", script], cwd=directory, capture_output=True, text=True, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
            self.assertEqual(done.returncode, 0, script + done.stdout + done.stderr)

    def test_archive_profile_is_minimal(self) -> None:
        directory, written = self.render("archiwum")
        self.assertIn("README.md", written)
        self.assertNotIn("CONTRIBUTING.md", written)
        self.assertFalse(os.path.exists(os.path.join(directory, "tests")))

    def test_layout_test_passes_in_a_git_repository(self) -> None:
        for profile in ("aplikacja", "wieloskladnikowy", "konfiguracja"):
            directory, _ = self.render(profile)
            subprocess.run(["git", "init", "-q"], cwd=directory, check=True)
            subprocess.run(["git", "add", "-A"], cwd=directory, check=True)
            done = subprocess.run(["bash", "tests/repository/test-layout.sh"], cwd=directory, capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_executable_modes(self) -> None:
        directory, _ = self.render("aplikacja")
        for relative in (".githooks/pre-commit", ".githooks/pre-push", "tests/run-all.sh"):
            self.assertTrue(os.access(os.path.join(directory, relative), os.X_OK), relative)

    def test_project_readme_lists_account_directories(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            target = os.path.join(directory, "README.md")
            repository_scaffold.render_project_readme(target, scaffold_values("aplikacja"), ("workspace",))
            text = Path(target).read_text(encoding="utf-8")
        self.assertIn("├── workspace/", text)
        self.assertIn("└── .deployments.lock", text)
        self.assertIn("| `workspace/` |", text)
        self.assertNotIn("@@", text)

    def test_project_readme_shows_the_full_layout_of_the_standard(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            target = os.path.join(directory, "README.md")
            repository_scaffold.render_project_readme(target, scaffold_values("aplikacja"), ())
            text = Path(target).read_text(encoding="utf-8")
        for name in ("releases/", "environments/", "previews/", "staging/", "production/", "build/", "data/", "logs/", "deployments.tsv", "requests/", "inbox/", "outbox/", "state/",
                     "danaco-official/", "worktrees/", "repository/", ".deployments.lock"):
            self.assertIn(name, text)
        self.assertNotIn("pustych katalogów się nie zakłada", text)
        self.assertNotIn("powstają, gdy projekt dostaje wydania", text)
        self.assertNotIn("@@", text)

    def test_labels_are_unique_and_complete(self) -> None:
        labels = repository_remote.load_labels()
        names = [label.name for label in labels]
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual(len(names), 12)
        for label in labels:
            self.assertRegex(label.color, r"^[0-9A-F]{6}$")


class NoHostPathTests(helpers.unittest.TestCase):
    """Narzędzie jest globalne: kod i szablon nie zawierają ścieżek serwera ani wartości domyślnych na nie wskazujących."""

    FORBIDDEN = re.compile(r"/danaco-nexus|/etc/danaco|danaco-programs|danaco-projects|danaco-release|danaco-project-provision")

    def test_code_and_templates_have_no_server_paths(self) -> None:
        for path in sorted(PROGRAM_DIRECTORY.rglob("*")):
            relative = path.relative_to(PROGRAM_DIRECTORY)
            if not path.is_file() or path.suffix in (".png", ".ttf", ".pyc") or "__pycache__" in path.parts:
                continue
            if not (relative.parts[0] == "templates" or relative.name.startswith("repository_")):
                continue
            if len(relative.parts) > 1 and relative.parts[-2] == "standard":
                continue  # Kontrola standardu i jej testy zawierają wzorce ścieżek hosta jako dane zakazu.
            self.assertIsNone(self.FORBIDDEN.search(path.read_text(encoding="utf-8")), str(path.relative_to(PROGRAM_DIRECTORY)))


class CatalogTests(helpers.unittest.TestCase):
    TARGET = repository_catalog.CatalogTarget("AcmeOrg/catalog", "README.md", r"^## 4\. ", "- `{name}/` — {description}; repozytorium `{repository}`")

    def test_entry_line(self) -> None:
        line = repository_catalog.entry_line(self.TARGET, "beta", "Opis.", "AcmeOrg/beta")
        self.assertEqual(line, "- `beta/` — Opis; repozytorium `AcmeOrg/beta`")

    def test_entry_is_inserted_alphabetically(self) -> None:
        result = repository_catalog.insert_entry(CATALOG, self.TARGET.section_pattern, "beta", "- `beta/` — drugi").split("\n")
        self.assertEqual(result.index("- `beta/` — drugi"), result.index("- `alfa/` — pierwszy projekt") + 1)

    def test_entry_goes_after_a_wrapped_last_bullet(self) -> None:
        result = repository_catalog.insert_entry(CATALOG, self.TARGET.section_pattern, "zeta", "- `zeta/` — ostatni").split("\n")
        self.assertEqual(result[result.index("- `zeta/` — ostatni") - 1], "  opis w dwóch wierszach")

    def test_duplicate_and_missing_section_are_rejected(self) -> None:
        with self.assertRaises(repository_catalog.CatalogError):
            repository_catalog.insert_entry(CATALOG, self.TARGET.section_pattern, "alfa", "x")
        with self.assertRaises(repository_catalog.CatalogError):
            repository_catalog.insert_entry(CATALOG, r"^## 9\. ", "beta", "x")

    def test_invalid_template_is_rejected(self) -> None:
        target = repository_catalog.CatalogTarget("AcmeOrg/catalog", "README.md", r"^## 4\. ", "- `{unknown}/`")
        with self.assertRaises(repository_catalog.CatalogError):
            repository_catalog.entry_line(target, "beta", "Opis.", "AcmeOrg/beta")


class FakeGitHub(repository_remote.GitHubClient):
    """Klient GitHub bez sieci: odpowiedzi wywołań `required` pochodzą ze słownika ścieżek, a wywołania trafiają do listy `calls`."""

    def __init__(self, responses: dict[str, object]) -> None:
        super().__init__("")
        self.responses, self.calls = responses, []

    def required(self, method: str, path: str, body: object = None) -> object:
        self.calls.append((method, path, body))
        return None if method in ("PUT", "POST") else self.responses[path]

    def api(self, method: str, path: str, body: object = None) -> repository_remote.ApiResult:
        self.calls.append((method, path, body))
        if path in self.responses:
            return repository_remote.ApiResult(200, self.responses[path])
        return repository_remote.ApiResult(404, {"message": "Not Found"})


class SecurityGitHub(repository_remote.GitHubClient):
    """Klient GitHub bez sieci dla funkcji bezpieczeństwa: stan funkcji podaje słownik `enabled`, a wywołania trafiają do listy `calls`."""

    BASE = "repos/AcmeOrg/acme"
    FIELDS = (("secret-scanning", "secret_scanning"), ("secret-scanning-push-protection", "secret_scanning_push_protection"),
              ("code-security", "code_security"))

    def __init__(self, enabled: dict[str, bool], defaults: list | None = None, attached: int | None = None) -> None:
        super().__init__("")
        self.enabled, self.defaults, self.attached = enabled, defaults, attached
        self.calls: list[tuple[str, str, object]] = []

    def required(self, method: str, path: str, body: object = None) -> object:
        self.calls.append((method, path, body))
        if method == "GET" and path == self.BASE:
            section = {field: {"status": "enabled" if self.enabled.get(feature) else "disabled"} for feature, field in self.FIELDS}
            return {"id": 42, "security_and_analysis": section}
        return {}

    def api(self, method: str, path: str, body: object = None) -> repository_remote.ApiResult:
        self.calls.append((method, path, body))
        result = repository_remote.ApiResult
        if method != "GET":
            return result(204, None)
        if path.endswith("/code-security/configurations/defaults"):
            return result(200, self.defaults) if self.defaults is not None else result(404, None)
        if path == f"{self.BASE}/code-security-configuration":
            return result(200, {"configuration": {"id": self.attached}}) if self.attached else result(404, None)
        if path == f"{self.BASE}/vulnerability-alerts":
            return result(204 if self.enabled.get("dependabot-alerts") else 404, None)
        features = {f"{self.BASE}/automated-security-fixes": "dependabot-security-updates",
                    f"{self.BASE}/private-vulnerability-reporting": "private-vulnerability-reporting"}
        if path in features:
            return result(200, {"enabled": bool(self.enabled.get(features[path]))})
        return result(404, None)


class RemoteTests(helpers.unittest.TestCase):
    BASE = "repos/AcmeOrg/acme"

    def test_organization_ruleset_uses_the_merge_queue_without_required_statuses(self) -> None:
        body = repository_remote.ruleset_body("Organization")
        self.assertEqual(body["name"], repository_remote.RULESET_NAME)
        self.assertEqual([rule["type"] for rule in body["rules"]], ["merge_queue", "deletion", "non_fast_forward"])
        parameters = body["rules"][0]["parameters"]
        self.assertEqual((parameters["merge_method"], parameters["grouping_strategy"]), ("MERGE", "ALLGREEN"))
        self.assertEqual((parameters["min_entries_to_merge"], parameters["min_entries_to_merge_wait_minutes"]), (1, 0))
        self.assertNotIn("required_status_checks", json.dumps(body))
        self.assertIn("bypass_actors", body)

    def test_organization_ruleset_leaves_inherited_protections_to_the_parent_rulesets(self) -> None:
        body = repository_remote.ruleset_body("Organization", frozenset({"deletion", "non_fast_forward", "pull_request"}))
        self.assertEqual([rule["type"] for rule in body["rules"]], ["merge_queue"])
        body = repository_remote.ruleset_body("Organization", frozenset({"deletion"}))
        self.assertEqual([rule["type"] for rule in body["rules"]], ["merge_queue", "non_fast_forward"])

    def test_ruleset_is_created_with_the_rules_inherited_from_the_enterprise(self) -> None:
        inherited = [{"type": "deletion", "ruleset_source_type": "Enterprise"}, {"type": "non_fast_forward", "ruleset_source_type": "Enterprise"},
                     {"type": "required_signatures", "ruleset_source_type": "Organization"}, {"type": "merge_queue", "ruleset_source_type": "Repository"}]
        client = FakeGitHub({f"{self.BASE}/rules/branches/main": inherited})
        self.assertEqual(repository_remote.create_ruleset(client, "AcmeOrg", "acme", "Organization", "main"), ["merge_queue"])
        posted = [call for call in client.calls if call[0] == "POST"]
        self.assertEqual(posted[0][1], f"{self.BASE}/rulesets")
        self.assertEqual([rule["type"] for rule in posted[0][2]["rules"]], ["merge_queue"])

    def test_user_ruleset_has_no_merge_queue_no_required_statuses_and_no_bypass(self) -> None:
        body = repository_remote.ruleset_body("User")
        self.assertEqual(body["name"], repository_remote.USER_RULESET_NAME)
        self.assertEqual([rule["type"] for rule in body["rules"]], ["deletion", "non_fast_forward"])
        self.assertNotIn("bypass_actors", body)

    def test_actions_are_disabled_and_the_state_is_read_back(self) -> None:
        client = FakeGitHub({f"{self.BASE}/actions/permissions": {"enabled": False, "allowed_actions": "all"}})
        self.assertEqual(repository_remote.disable_actions(client, "AcmeOrg", "acme"), "disabled")
        self.assertEqual(client.calls[0], ("PUT", f"{self.BASE}/actions/permissions", {"enabled": False}))
        self.assertEqual(client.calls[1][:2], ("GET", f"{self.BASE}/actions/permissions"))

    def test_actions_left_enabled_by_the_organization_policy_are_an_error(self) -> None:
        client = FakeGitHub({f"{self.BASE}/actions/permissions": {"enabled": True}})
        with self.assertRaises(repository_remote.GitHubError):
            repository_remote.disable_actions(client, "AcmeOrg", "acme")

    def remote_state(self, kind: str, rules: list[dict], actions: bool, source: str = "Repository") -> FakeGitHub:
        name = repository_remote.ruleset_name(kind)
        return FakeGitHub({
            self.BASE: {"private": True},
            f"{self.BASE}/rulesets": [{"id": 7, "name": name, "source_type": source}],
            f"{self.BASE}/rulesets/7": {"rules": rules},
            f"{self.BASE}/actions/permissions": {"enabled": actions},
        })

    def test_verification_accepts_the_standard_settings(self) -> None:
        for kind in ("Organization", "User"):
            client = self.remote_state(kind, repository_remote.ruleset_body(kind)["rules"], actions=False)
            self.assertEqual(repository_remote.verify_repository(client, "AcmeOrg", "acme", kind, {"private": True}), [], kind)

    def test_verification_reports_required_statuses_and_enabled_actions(self) -> None:
        rules = [{"type": "required_status_checks"}, {"type": "deletion"}, {"type": "non_fast_forward"}]
        problems = repository_remote.verify_repository(self.remote_state("Organization", rules, actions=True), "AcmeOrg", "acme", "Organization", {})
        self.assertEqual(len(problems), 2, problems)
        self.assertIn("required_status_checks", problems[0])
        self.assertIn("GitHub Actions", problems[1])

    def test_verification_accepts_the_merge_queue_alone_under_enterprise_protections(self) -> None:
        client = self.remote_state("Organization", [{"type": "merge_queue"}], actions=False)
        self.assertNotEqual(repository_remote.verify_repository(client, "AcmeOrg", "acme", "Organization", {}), [])
        client.responses[f"{self.BASE}/rules/branches/main"] = [{"type": "deletion", "ruleset_source_type": "Enterprise"},
                                                               {"type": "non_fast_forward", "ruleset_source_type": "Enterprise"}]
        self.assertEqual(repository_remote.verify_repository(client, "AcmeOrg", "acme", "Organization", {}), [])

    def test_verification_ignores_a_ruleset_of_the_same_name_set_by_the_organization(self) -> None:
        client = self.remote_state("Organization", repository_remote.ruleset_body("Organization")["rules"], actions=False, source="Organization")
        self.assertEqual(repository_remote.verify_repository(client, "AcmeOrg", "acme", "Organization", {}),
                         [f"brak zestawu reguł {repository_remote.RULESET_NAME}"])

    def test_repository_settings_use_merge_commits(self) -> None:
        body = repository_remote.creation_body("acme", "opis", "", "private")
        self.assertTrue(body["allow_merge_commit"] and body["delete_branch_on_merge"] and body["private"])
        self.assertFalse(body["allow_squash_merge"] or body["allow_rebase_merge"])

    def test_token_file_is_parsed(self) -> None:
        with tempfile.NamedTemporaryFile("w", suffix=".env", delete=False) as stream:
            stream.write("# komentarz\nOTHER=1\nexport GH_TOKEN='wartosc-probna'\n")
        try:
            self.assertEqual(repository_remote.read_token_file(stream.name), "wartosc-probna")
        finally:
            os.remove(stream.name)
        self.assertIsNone(repository_remote.read_token_file("/nonexistent/github.env"))

    DEFAULTS = [{"default_for_new_repos": "public", "configuration": {"id": 9, "name": "Publiczne"}},
                {"default_for_new_repos": "private_and_internal", "configuration": {"id": 10, "name": "Prywatne"}}]

    def test_organization_repository_gets_the_default_configuration_of_its_visibility(self) -> None:
        client = SecurityGitHub(dict(repository_security.SECURITY_POLICY["private"]), self.DEFAULTS)
        states, name = repository_security.apply_security(client, "AcmeOrg", "acme", "Organization", "private")
        self.assertEqual(name, "Prywatne")
        self.assertIn(("POST", "orgs/AcmeOrg/code-security/configurations/10/attach", {"scope": "selected", "selected_repository_ids": [42]}),
                      client.calls)
        self.assertEqual(repository_security.security_differences(states, "private"), [])
        self.assertEqual((states["dependabot-alerts"], states["dependabot-security-updates"], states["code-security"]), ("enabled", "enabled", "disabled"))

    def test_attached_configuration_is_not_attached_again(self) -> None:
        client = SecurityGitHub(dict(repository_security.SECURITY_POLICY["public"]), self.DEFAULTS, attached=9)
        states, name = repository_security.apply_security(client, "AcmeOrg", "acme", "Organization", "public")
        self.assertEqual(name, "Publiczne")
        self.assertFalse([call for call in client.calls if call[0] == "POST"])
        self.assertEqual(repository_security.security_differences(states, "public"), [])

    def test_personal_repository_gets_the_features_through_the_repository_api(self) -> None:
        client = SecurityGitHub(dict(repository_security.SECURITY_POLICY["public"]))
        states, name = repository_security.apply_security(client, "someone", "acme", "User", "public")
        self.assertEqual(name, "")
        self.assertFalse([call for call in client.calls if call[1].endswith("/configurations/defaults")])
        puts = sorted(call[1].rsplit("/", 1)[-1] for call in client.calls if call[0] == "PUT")
        self.assertEqual(puts, ["automated-security-fixes", "private-vulnerability-reporting", "vulnerability-alerts"])
        self.assertEqual(len([call for call in client.calls if call[0] == "PATCH"]), 2)

    def test_private_repository_without_configuration_gets_no_paid_features(self) -> None:
        client = SecurityGitHub(dict(repository_security.SECURITY_POLICY["private"]), defaults=[])
        states, name = repository_security.apply_security(client, "AcmeOrg", "acme", "Organization", "private")
        self.assertEqual(name, "")
        self.assertFalse([call for call in client.calls if call[0] == "PATCH"])
        self.assertEqual(repository_security.security_differences(states, "private"), [])

    def test_differences_from_the_standard_are_reported_after_the_attempts(self) -> None:
        client = SecurityGitHub({"code-security": True}, self.DEFAULTS)
        with mock.patch.object(repository_security.time, "sleep") as sleep:
            states, _name = repository_security.apply_security(client, "AcmeOrg", "acme", "Organization", "private")
        self.assertEqual(sleep.call_count, repository_security.SECURITY_ATTEMPTS - 1)
        differences = repository_security.security_differences(states, "private")
        self.assertEqual(sorted(item.split(":")[0] for item in differences), ["code-security", "dependabot-alerts", "dependabot-security-updates"])

    def test_missing_token_without_file_is_reported(self) -> None:
        client = repository_remote.GitHubClient("")
        with mock.patch.object(repository_remote.GitHubClient, "scopes", return_value=None):
            with self.assertRaises(repository_remote.GitHubError):
                client.prepare(("repo",))


class ToolTests(helpers.RepoCase):
    """Testy wywołują narzędzie przez serwer programu w katalogu tymczasowym, bez GitHub (dry_run i local_only)."""

    def setUp(self) -> None:
        super().setUp()
        base = os.path.dirname(self.root)
        self.home = os.path.join(base, "home")
        os.makedirs(self.home)
        Path(self.home, ".gitconfig").write_text("[user]\n\tname = Test User\n\temail = test@example.org\n[commit]\n\tgpgsign = false\n", encoding="utf-8")
        patcher = mock.patch.dict(os.environ, {"HOME": self.home})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.parent = os.path.join(base, "projects")
        os.makedirs(self.parent)

    def create(self, **extra: object) -> dict:
        arguments = {"name": "acme-sample", "parent_directory": self.parent, "owner": "AcmeOrg", "description": DESCRIPTION,
                     "profile": "usluga", "local_only": True, "format": "json", **extra}
        return self.raw("GitRepositoryCreate", arguments)

    def raw(self, name: str, arguments: dict) -> dict:
        self._id += 1
        self.server.handle({"jsonrpc": "2.0", "id": self._id, "method": "tools/call", "params": {"name": name, "arguments": arguments}}, sync=True)
        return [m for m in self.messages if m.get("id") == self._id][0]["result"]

    def test_spec_follows_the_description_contract(self) -> None:
        self.assertEqual(core.description_problems(repository_tool.DESCRIPTION), [])
        self.assertEqual(set(repository_tool.spec().required), {"name", "parent_directory", "owner", "description", "profile"})

    def test_dry_run_changes_nothing_and_returns_a_plan(self) -> None:
        result = self.create(dry_run=True)
        self.assertFalse(result.get("isError"))
        data = self.data(result)
        self.assertTrue(data["dry_run"])
        self.assertEqual([item["step"] for item in data["plan"]][0], "directories")
        self.assertIn("README.md", data["planned_files"])
        self.assertEqual(os.listdir(self.parent), [])

    def test_local_creation_builds_tree_repository_and_commit(self) -> None:
        result = self.create(account_directories=["workspace"], directory_mode="2775")
        self.assertFalse(result.get("isError"), self.text(result))
        data = self.data(result)
        project = os.path.join(self.parent, "acme-sample")
        self.assertEqual(sorted(os.listdir(project)), sorted([".deployments.lock", "README.md", "build", "danaco-official", "data", "environments", "logs", "releases", "repository", "requests",
                                                              "workspace", "worktrees"]))
        for relative in repository_scaffold.PROJECT_DIRECTORIES:
            self.assertTrue(os.path.isdir(os.path.join(project, relative)), relative)
        for relative in ("environments/previews", "environments/staging", "environments/production", "data/staging", "data/production", "data/previews", "logs/staging", "logs/production",
                         "requests/inbox", "requests/outbox", "requests/state"):
            self.assertTrue(os.path.isdir(os.path.join(project, relative)), relative)
        with open(os.path.join(project, "logs", "deployments.tsv"), encoding="utf-8") as stream:
            self.assertEqual(stream.read(), repository_scaffold.DEPLOYMENTS_HEADER)
        self.assertEqual(os.path.getsize(os.path.join(project, ".deployments.lock")), 0)
        with open(os.path.join(project, "README.md"), encoding="utf-8") as stream:
            readme = stream.read()
        self.assertIn("environments/", readme)
        self.assertNotIn("pustych katalogów się nie zakłada", readme)
        self.assertEqual(oct(os.stat(project).st_mode & 0o7777), "0o2775")
        subject = helpers.git(os.path.join(project, "repository"), "log", "--format=%s")
        self.assertEqual(subject.strip(), repository_create.COMMIT_SUBJECT)
        message = helpers.git(os.path.join(project, "repository"), "log", "-1", "--format=%B")
        self.assertIn("Signed-off-by:", message)
        self.assertIn("Co-Authored-By: Danaco Agent", message)
        self.assertEqual(helpers.git(os.path.join(project, "repository"), "config", "core.hooksPath").strip(), ".githooks")
        self.assertIn("zgodny z profilem usluga", data["verification"]["layout_test"])
        reasons = {item["step"] for item in data["skipped"]}
        self.assertTrue({"github", "catalog_entry"} <= reasons)
        self.assertEqual(data["repository"]["commit"], helpers.git(os.path.join(project, "repository"), "rev-parse", "--short", "HEAD").strip())

    def test_invalid_arguments_are_rejected(self) -> None:
        for extra in ({"name": "Zle Nazwa"}, {"profile": "inny"}, {"description": "krótki"}, {"parent_directory": "wzgledna"},
                      {"directory_mode": "9"}, {"topics": ["Zły Temat"]}, {"code_owners": ["bez-malpy"]}):
            result = self.create(**extra)
            self.assertTrue(result["isError"], extra)
            self.assertIn("invalid_argument", self.text(result), extra)

    def test_missing_required_argument_is_rejected(self) -> None:
        self.assertTrue(self.raw("GitRepositoryCreate", {"name": "acme"})["isError"])

    def test_existing_directory_and_missing_parent(self) -> None:
        os.makedirs(os.path.join(self.parent, "acme-sample"))
        self.assertIn("exists", self.text(self.create()))
        self.assertIn("not_found", self.text(self.create(name="acme-other", parent_directory=os.path.join(self.parent, "missing"))))

    def test_failure_rolls_back_and_keep_on_failure_keeps(self) -> None:
        with mock.patch.object(repository_create, "build_repository", side_effect=GitError("internal", "błąd próbny")):
            result = self.create()
            self.assertIn("internal", self.text(result))
            self.assertEqual(os.listdir(self.parent), [])
            result = self.create(keep_on_failure=True)
            self.assertTrue(result["isError"])
            self.assertEqual(os.listdir(self.parent), ["acme-sample"])

    def test_journal_undoes_in_reverse_order(self) -> None:
        order: list[int] = []
        journal = repository_create.Journal()
        journal.add("pierwszy", lambda: order.append(1))
        journal.add("drugi", lambda: order.append(2))
        self.assertEqual(journal.rollback(), (["drugi", "pierwszy"], []))
        self.assertEqual(order, [2, 1])

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
