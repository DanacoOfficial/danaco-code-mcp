# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/tests/test_external_examples.py
# Responsibility:   Examples of the rules secrets.detected and audit.vulnerable-dependency with substitute programs that stand in for gitleaks and osv-scanner.
# Dependencies:     danaco_git_test/areas/project.py, danaco_git_test/engine.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Przykłady reguł obszarów, które uruchamiają programy zewnętrzne: programy zastępcze (skrypty powłoki w katalogu tymczasowym) udają gitleaks i osv-scanner z wybranym kodem wyjścia, więc testy
nie wymagają zainstalowanych narzędzi ani sieci."""
import os
import stat
import subprocess
import tempfile
import unittest

import support  # noqa: F401
from danaco_git_test import engine
from danaco_git_test.settings import Settings

SECRETS_BUGS = (1, 2, 3, 4, 5)
SECRETS_OKS = ("", "no leaks found", "scanned 3 commits")
AUDIT_BUGS = ("Package a 1.0 has CVE-1", "Package b 2.0 has CVE-2", "Package c 3.0 has CVE-3", "Package d 4.0 has CVE-4", "Package e 5.0 has CVE-5")
AUDIT_OKS = ("", "No issues found", "Scanned 4 packages")


class ExternalExamples(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory(prefix="external-examples-")
        self.addCleanup(self.scratch.cleanup)
        self.root = os.path.join(self.scratch.name, "repository")
        os.makedirs(self.root)
        with open(os.path.join(self.root, "app.py"), "w", encoding="utf-8") as stream:
            stream.write("value = 1\n")
        subprocess.run(["git", "-C", self.root, "init", "-q"], check=True, capture_output=True)
        subprocess.run(["git", "-C", self.root, "add", "-A"], check=True, capture_output=True)

    def substitute(self, program, code, output):
        programs = os.path.join(self.scratch.name, "programs")
        os.makedirs(programs, exist_ok=True)
        path = os.path.join(programs, program)
        with open(path, "w", encoding="utf-8") as stream:
            stream.write(f"#!/bin/sh\nprintf '%s\\n' '{output}'\nexit {code}\n")
        os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)
        return Settings(programs_dir=(programs,), workdir=os.path.join(self.scratch.name, "work"))

    def rules(self, area, scope, settings):
        os.makedirs(settings.workdir, exist_ok=True)
        report = engine.run(self.root, scope=scope, areas=[area], settings=settings, files=["app.py"])
        return [item.rule for result in report.results for item in result.findings]

    def test_nonzero_exit_without_report_is_reported_as_secret(self):
        for code in SECRETS_BUGS:
            with self.subTest(code=code):
                self.assertEqual(self.rules("secrets", "full", self.substitute("gitleaks", code, "leaks")), ["secrets.detected"])

    def test_clean_scan_gives_no_secret_finding(self):
        for output in SECRETS_OKS:
            with self.subTest(output=output):
                self.assertEqual(self.rules("secrets", "full", self.substitute("gitleaks", 0, output)), [])

    def test_vulnerable_dependency_is_reported_with_last_output_line(self):
        for output in AUDIT_BUGS:
            with self.subTest(output=output):
                self.assertEqual(self.rules("audit", "release", self.substitute("osv-scanner", 1, output)), ["audit.vulnerable-dependency"])

    def test_clean_audit_gives_no_finding(self):
        for output in AUDIT_OKS:
            with self.subTest(output=output):
                self.assertEqual(self.rules("audit", "release", self.substitute("osv-scanner", 0, output)), [])


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
