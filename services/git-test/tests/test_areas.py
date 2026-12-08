# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/tests/test_areas.py
# Responsibility:   Tests of the built-in areas: technique areas, rule groups, project areas and the adapter of detection modules to the providers.
# Dependencies:     danaco_git_test/areas, danaco_git_test/techniques/compat.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy obszarów wbudowanych: obszary technik (statusy kroków, ekosystemy), grupy reguł (limity z konfiguracji, poprawki idempotentne), obszary projektu (konfigurowalność, standard,
sekrety, audyt z programami próbnymi w katalogu ze zmiennej) oraz adapter modułów wykrywania do dostawców programów (lokalny, zdalny z wysłaniem plików)."""
import json
import os
import stat
import subprocess
import sys
import unittest
from unittest import mock

import support
from danaco_git_test import engine, registry
from danaco_git_test.finding import Finding
from danaco_git_test.providers import LocalProvider, ProgramMissing, ProviderChain, ProviderError, RemoteProvider
from danaco_git_test.settings import Settings
from danaco_git_test.techniques import compat, detect

registry.discover()


class Base(support.Repository):
    def run_engine(self, areas, scope="full", mode="check", directories=(), remote=None):
        chain = ProviderChain(LocalProvider(directories), remote)
        return engine.run(self.root, areas=areas, scope=scope, mode=mode, settings=self.settings, providers=chain)

    def program(self, name, body):
        """Zapisuje program próbny w katalogu ze zmiennej programów i zwraca ten katalog."""
        directory = os.path.join(self.directory.name, "programs")
        os.makedirs(directory, exist_ok=True)
        path = os.path.join(directory, name)
        with open(path, "w", encoding="utf-8") as stream:
            stream.write("#!/bin/sh\n" + body + "\n")
        os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)
        return directory


class TechniqueAreaTests(Base):
    def test_a_step_per_ecosystem_with_the_status_from_the_findings(self):
        self.write("a.py", "x = 1\n")
        self.write("b.go", "package b\n")
        finding = Finding("mypy:union-attr", "a.py", 3, 5, "brak None", "sprawdź None")

        def analyze(technique, ecosystem, root, files, config, workdir):
            if ecosystem == "go":
                raise detect.NotSupported("brak")
            return [finding]

        with mock.patch.object(detect, "analyze", analyze):
            report = self.run_engine(["static-deep"])
        self.assertEqual([(result.name, result.status) for result in report.results], [("analiza głęboka python", "fail")])
        self.assertEqual(report.results[0].findings[0].area, "static-deep")

    def test_environment_findings_missing_program_and_failures_map_to_statuses(self):
        self.write("a.py", "x = 1\n")
        cases = ((Finding("environment.missing-dependency", "a.py", 1, 1, "brak zależności"), "missing"), (ProgramMissing("ruff", ["PATH"]), "missing"), (ProviderError("czas"), "fail"))
        for outcome, status in cases:
            def analyze(*arguments, outcome=outcome):
                if isinstance(outcome, Exception):
                    raise outcome
                return [outcome]
            with mock.patch.object(detect, "analyze", analyze):
                report = self.run_engine(["tests"])
            self.assertEqual((report.results[0].status, report.passed), (status, False), outcome)

    def test_fixed_findings_make_the_step_pass(self):
        self.write("a.py", "x = 1\n")
        fixed = Finding("ruff:F401", "a.py", 1, 1, "nieużywany import", fix_applied=True)
        with mock.patch.object(detect, "analyze", lambda *arguments: [fixed]):
            report = self.run_engine(["static-deep"], mode="fix")
        self.assertEqual((report.results[0].status, report.passed), ("ok", True))

    def test_staged_scope_passes_only_index_files_and_empty_index_gives_no_steps(self):
        self.write("a.py", "x = 1\n")
        subprocess.run(["git", "-C", self.root, "-c", "user.email=a@b.c", "-c", "user.name=T", "-c", "commit.gpgsign=false", "commit", "-q", "-m", "x"], check=True)
        self.assertEqual(self.run_engine(["hollow"], scope="staged").results, [])
        seen = []
        self.write("b.py", "y = 1\n")
        with mock.patch.object(detect, "analyze", lambda technique, ecosystem, root, files, *rest: seen.append(files) or []):
            self.run_engine(["hollow"], scope="staged")
        self.assertEqual(seen, [["b.py"]])

    def test_mutation_scope_all_in_the_area_configuration_runs_the_whole_repository(self):
        self.write("a.py", "x = 1\n")
        self.write(".github/git-test.json", json.dumps({"areas": {"mutation": {"mutation_scope": "all"}}}))
        seen = []
        with mock.patch.object(detect, "analyze", lambda technique, ecosystem, root, files, *rest: seen.append(files) or []):
            self.run_engine(["mutation"])
        self.assertEqual(seen, [None])


class RuleGroupTests(Base):
    def test_every_group_except_conflicts_is_an_area_and_fast_groups_work_on_staged(self):
        areas = registry.areas()
        for key in ("length", "versions", "comments", "duplicates", "directories", "graph", "documentation"):
            self.assertIn(f"rules-{key}", areas)
        self.assertNotIn("rules-conflicts", areas)
        self.assertIn("staged", areas["rules-length"].scopes)
        self.assertNotIn("staged", areas["rules-graph"].scopes)

    def test_limit_from_the_area_configuration_gives_the_exact_place(self):
        self.write("src/a.py", "\n".join(["# komentarz"] * 7) + "\n")
        self.write(".github/git-test.json", json.dumps({"areas": {"rules-length": {"rules": {"max_file_lines": 5}}}}))
        report = self.run_engine(["rules-length"])
        item = report.results[0].findings[0]
        self.assertEqual((item.rule, item.path, item.line, item.column, item.area), ("structure.file-length", "src/a.py", 6, 1, "rules-length"))

    def test_header_version_fix_is_applied_once_and_check_mode_changes_nothing(self):
        self.write("VERSION", "2.0.0\n")
        path = self.write("src/a.py", "# Version:          1.0.0\nX = 1\n")
        before = self.read("src/a.py")
        self.assertFalse(self.run_engine(["rules-versions"]).passed)
        self.assertEqual(self.read("src/a.py"), before)
        fixed = self.run_engine(["rules-versions"], mode="fix")
        self.assertEqual((fixed.passed, fixed.results[0].findings[0].fix_applied), (True, True))
        self.assertIn("2.0.0", open(path, encoding="utf-8").read())
        again = self.run_engine(["rules-versions"], mode="fix")
        self.assertEqual((again.passed, again.results[0].findings), (True, []))

    def test_import_cycle_is_reported_in_the_first_file_of_the_cycle(self):
        self.write("src/a.py", "from b import beta\n")
        self.write("src/b.py", "from a import alpha\n")
        item = self.run_engine(["rules-graph"]).results[0].findings[0]
        self.assertEqual((item.rule, item.path, item.line), ("structure.import-cycle", "src/a.py", 1))


class ProjectAreaTests(Base):
    def test_environment_prefix_comes_from_the_remote_name_the_directory_or_the_configuration(self):
        from danaco_git_test.areas import project
        self.assertEqual(project.environment_prefix("/x/r", {}, "git@host:Org/danaco-pulse-app.git\n"), "DANACO_PULSE_APP_")
        self.assertEqual(project.environment_prefix("/x/danaco-too/repository", {}, ""), "DANACO_TOO_")
        self.assertEqual(project.environment_prefix("/x/r", {"env_prefix": "ZZ_"}, ""), "ZZ_")

    def test_config_area_reports_variable_rules_with_the_config_prefix(self):
        self.write("src/app.py", 'import os\nA = os.environ["OTHER_A"]\n')
        self.write(".env.example", "# opis\nOTHER_A=\n")
        self.write(".github/git-test.json", json.dumps({"areas": {"config": {"env_prefix": "DANACO_X_"}}}))
        rules = sorted(item.rule for item in self.run_engine(["config"]).results[0].findings)
        self.assertEqual(rules, ["config.variable-name", "config.variable-read-outside-config"])

    def test_standard_area_parses_the_tsv_of_the_repository_script(self):
        self.write("tools/standard/check-project-standard.py", 'print("naming.case\\tAbC.md\\t1\\tnazwa z wielkiej litery\\tzmień nazwę")\nraise SystemExit(1)\n')
        item = self.run_engine(["standard"]).results[0].findings[0]
        self.assertEqual((item.rule, item.path, item.line, item.message, item.expected), ("naming.case", "AbC.md", 1, "nazwa z wielkiej litery", "zmień nazwę"))

    def test_standard_area_without_the_script_is_a_finding(self):
        self.write("a.txt", "x\n")
        self.assertEqual(self.run_engine(["standard"]).results[0].findings[0].rule, "standard.script-missing")

    def test_secrets_area_reports_file_and_line_without_the_value(self):
        report = '[{"RuleID": "aws-key", "File": "cfg/a.env", "StartLine": 4, "StartColumn": 9, "Secret": "WARTOSC-TAJNA"}]'
        body = 'while [ $# -gt 0 ]; do [ "$1" = "--report-path" ] && shift && printf \'%s\' \'' + report + '\' > "$1"; shift; done; exit 1'
        directory = self.program("gitleaks", body)
        self.write("a.txt", "x\n")
        result = self.run_engine(["secrets"], directories=[directory]).results[0]
        item = result.findings[0]
        self.assertEqual((item.rule, item.path, item.line, item.column), ("secrets.aws-key", "cfg/a.env", 4, 9))
        self.assertNotIn("WARTOSC-TAJNA", json.dumps([result.detail, item.to_dict()]))

    def test_secrets_area_without_the_program_is_the_missing_program_error(self):
        self.write("a.txt", "x\n")
        with mock.patch.dict(os.environ, {"PATH": "/usr/bin:/bin"}):
            result = self.run_engine(["secrets"]).results[0]
        self.assertEqual(result.status, "missing")
        self.assertIn("gitleaks", result.detail[0])

    def test_audit_area_runs_only_in_release_and_a_nonzero_code_is_a_finding(self):
        self.write("a.txt", "x\n")
        self.assertNotIn("audit", [area.id for area in registry.select(None, "full")])
        directory = self.program("osv-scanner", "echo 'Total 3 packages affected by 5 vulnerabilities'; exit 1")
        item = self.run_engine(["audit"], scope="release", directories=[directory]).results[0].findings[0]
        self.assertEqual(item.rule, "audit.vulnerable-dependency")
        self.assertIn("vulnerabilities", item.message)


class CompatTests(Base):
    def test_need_prefers_the_local_program_then_the_remote_marker_then_the_instruction(self):
        local = ProviderChain(LocalProvider([]), None)
        with compat.use_chain(local):
            self.assertTrue(compat.need("echo").endswith("echo"))
            with self.assertRaises(ProgramMissing) as raised:
                compat.need("no-such-program-zz")
        self.assertIn("DANACO_CODE_MCP_GIT_TEST_PROGRAMS_DIR", str(raised.exception))
        remote = ProviderChain(LocalProvider([]), RemoteProvider("https://h/mcp", "/nonexistent"))
        with compat.use_chain(remote):
            self.assertEqual(compat.need("no-such-program-zz"), "remote:no-such-program-zz")

    def test_remote_run_uploads_the_tracked_files_and_returns_the_output(self):
        self.write("src/a.py", "x = 1\n")
        sent = {}

        class Provider(RemoteProvider):
            def run(self, program, arguments, cwd, *, files=None, timeout=None, **_):
                sent.update({"program": program, "arguments": list(arguments), "files": dict(files or {})})
                from danaco_git_test.providers import RunResult
                return RunResult(1, "out", "err", {}, "remote")

        with compat.use_chain(ProviderChain(LocalProvider([]), Provider("https://h/mcp", "/t"))):
            result = compat.run_tool(["remote:ruff", "check", "."], self.root, 30)
        self.assertEqual((result, sent["program"], sent["arguments"], sorted(sent["files"])), ((1, "out", "err"), "ruff", ["check", "."], ["src/a.py"]))

    def test_upload_over_the_limit_is_a_provider_error(self):
        self.write("src/a.py", "x = 1\n")
        with mock.patch.object(compat, "UPLOAD_LIMIT", 2), self.assertRaises(ProviderError):
            compat._upload(self.root)

    def test_local_run_strips_git_variables_and_a_timeout_is_a_provider_error(self):
        with mock.patch.dict(os.environ, {"GIT_DIR": "/nonexistent"}), compat.use_chain(ProviderChain(LocalProvider([]), None)):
            code, out, _ = compat.run_tool([sys.executable, "-c", "import os;print(os.environ.get('GIT_DIR','brak'))"], self.root, 30)
            self.assertEqual((code, out.strip()), (0, "brak"))
            with self.assertRaises(ProviderError):
                compat.run_tool([sys.executable, "-c", "import time;time.sleep(5)"], self.root, 1)

    def test_local_program_finds_the_project_binary_nearest_to_the_directory(self):
        binary = os.path.join(self.root, "apps", "web", "node_modules", ".bin")
        os.makedirs(binary)
        path = os.path.join(binary, "vitest")
        open(path, "w", encoding="utf-8").close()
        self.assertEqual(compat.local_program("vitest", os.path.join(self.root, "apps", "web", "src"), self.root), path)

    def test_relative_keeps_outside_paths_and_strips_the_root(self):
        self.assertEqual(compat.relative(self.root, os.path.join(self.root, "a", "b.py")), os.path.join("a", "b.py"))
        self.assertEqual(compat.relative(self.root, "/usr/lib/x.py"), "/usr/lib/x.py")


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
