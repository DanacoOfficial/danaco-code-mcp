# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/tests/test_runtime_host.py
# Responsibility:   Tests of the runtime-host area: skipping outside a systemd host, symbolic links of releases, secrets that are never read, optional paths.
# Dependencies:     danaco_git_test/areas/runtime_host.py, danaco_git_test/techniques/host_units.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy obszaru `runtime-host` na drzewach tymczasowych, które udają system plików hosta; testy nie czytają `/etc` prawdziwego hosta."""
import json
import os
import subprocess
import tempfile
import unittest

import support  # noqa: F401
from danaco_git_test import engine
from danaco_git_test.finding import OK, SKIPPED
from danaco_git_test.settings import Settings
from danaco_git_test.techniques.host_units import Host

SERVICE = "[Unit]\nDescription=Test\n\n[Service]\n{}\n"


class HostTree(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory(prefix="runtime-host-")
        self.addCleanup(self.scratch.cleanup)
        self.root = os.path.join(self.scratch.name, "repository")
        self.host = os.path.join(self.root, "host")
        os.makedirs(os.path.join(self.host, "etc", "systemd", "system"))
        subprocess.run(["git", "-C", self.root, "init", "-q"], check=True, capture_output=True)

    def write(self, relative, text="", mode=0o644):
        path = os.path.join(self.host, relative)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as stream:
            stream.write(text)
        os.chmod(path, mode)
        return path

    def unit(self, name, *lines):
        return self.write(f"etc/systemd/system/{name}", SERVICE.format("\n".join(lines)))

    def run_area(self, **options):
        options = {"host_root": "host", "require_systemd": False, **options}
        os.makedirs(os.path.join(self.root, ".github"), exist_ok=True)
        with open(os.path.join(self.root, ".github", "git-test.json"), "w", encoding="utf-8") as stream:
            json.dump({"areas": {"runtime-host": options}}, stream)
        report = engine.run(self.root, scope="full", areas=["runtime-host"], settings=Settings(workdir=self.scratch.name), files=[])
        return report.results[0]

    def rules(self, result):
        return sorted(item.rule for item in result.findings)


class SymbolicLinks(HostTree):
    def test_current_link_to_release_resolves_inside_host_root(self):
        self.write("srv/platform/releases/one/deploy/run.sh", "#!/bin/sh\n", 0o755)
        os.symlink("/srv/platform/releases/one", os.path.join(self.host, "srv", "platform", "current"))
        self.unit("a.service", "ExecStart=/srv/platform/current/deploy/run.sh")
        self.assertEqual(self.rules(self.run_area()), [])

    def test_current_link_to_release_without_script_is_reported(self):
        self.write("srv/platform/releases/two/deploy/other.sh", "x\n", 0o755)
        os.symlink("releases/two", os.path.join(self.host, "srv", "platform", "current"))
        self.unit("a.service", "ExecStart=/srv/platform/current/deploy/run.sh")
        self.assertEqual(self.rules(self.run_area()), ["runtime-host.unit-exec-missing"])

    def test_link_loop_is_not_followed_forever(self):
        os.makedirs(os.path.join(self.host, "srv"))
        os.symlink("/srv/b", os.path.join(self.host, "srv", "a"))
        os.symlink("/srv/a", os.path.join(self.host, "srv", "b"))
        self.assertIsNone(Host(self.host).resolve("/srv/a/file"))

    def test_parent_references_stay_inside_host_root(self):
        self.write("etc/hostname", "x\n")
        self.assertIsNotNone(Host(self.host).resolve("/../../../etc/hostname"))


class SystemdDetection(HostTree):
    def test_step_is_skipped_outside_systemd_host(self):
        self.unit("a.service", "ExecStart=/missing/program")
        result = self.run_area(require_systemd=True)
        self.assertEqual(result.status, SKIPPED)
        self.assertEqual(result.findings, [])

    def test_area_runs_when_systemd_directory_exists(self):
        self.write("run/systemd/system/.keep")
        self.unit("a.service", "ExecStart=/missing/program")
        result = self.run_area(require_systemd=True)
        self.assertEqual(self.rules(result), ["runtime-host.unit-exec-missing"])

    def test_clean_host_gives_ok_step(self):
        self.write("opt/run.sh", "#!/bin/sh\n", 0o755)
        self.unit("a.service", "ExecStart=/opt/run.sh")
        self.assertEqual(self.run_area().status, OK)

    def test_missing_unit_directories_give_no_findings(self):
        self.assertEqual(self.rules(self.run_area(unit_dirs=["/nonexistent"])), [])


class Secrets(HostTree):
    def test_values_of_secret_keys_are_not_read_or_reported(self):
        self.write("srv/app/readme.txt", "x\n")
        self.write("etc/app.env", "API_TOKEN=/srv/hidden/token-value\nDB_PASSWORD=/srv/hidden/password-value\nDATA_DIR=/srv/app/missing\n")
        self.unit("a.service", "EnvironmentFile=/etc/app.env", "ExecStart=/opt/none")
        result = self.run_area()
        text = " ".join(item.render() for item in result.findings)
        self.assertNotIn("hidden", text)
        self.assertIn("/srv/app/missing", text)

    def test_environment_reader_keeps_only_path_values(self):
        path = self.write("etc/app.env", "NAME=value\nPORT=8080\nDATA_DIR=/srv/data\nAPI_TOKEN=/srv/x\nTOKEN_FILE=/srv/token\n# NOTE_DIR=/srv/comment\n")
        kept = {(entry.key, entry.value) for entry in Host(self.host).environment(path)}
        self.assertEqual(kept, {("DATA_DIR", "/srv/data"), ("TOKEN_FILE", "/srv/token")})

    def test_secret_looking_lines_of_configuration_are_skipped(self):
        self.write("srv/app/readme.txt", "x\n")
        self.write("etc/app.conf", "password /srv/never/read\nroot /srv/app/gone\n")
        self.unit("a.service", "ExecStart=/opt/none /etc/app.conf")
        text = " ".join(item.message for item in self.run_area().findings)
        self.assertNotIn("never", text)
        self.assertIn("/srv/app/gone", text)


class Permissions(HostTree):
    @unittest.skipIf(os.geteuid() == 0, "administrator ignores directory permissions")
    def test_unreadable_directory_gives_unverified_step_not_missing_file(self):
        self.write("srv/closed/deploy/run.sh", "#!/bin/sh\n", 0o755)
        self.unit("a.service", "ExecStart=/srv/closed/deploy/run.sh")
        closed = os.path.join(self.host, "srv", "closed")
        os.chmod(closed, 0)
        self.addCleanup(os.chmod, closed, 0o755)
        result = self.run_area()
        self.assertEqual(self.rules(result), ["environment.host-unreadable"])
        self.assertEqual(result.status, "missing")

    def test_executable_bit_is_read_from_mode_not_from_current_user(self):
        self.write("opt/run.sh", "#!/bin/sh\n", 0o700)
        self.unit("a.service", "ExecStart=/opt/run.sh")
        self.assertEqual(self.rules(self.run_area()), [])


class Optional(HostTree):
    def test_optional_prefixes_and_negated_conditions_are_not_reported(self):
        self.write("srv/app/readme.txt", "x\n")
        self.unit("a.service", "ExecStart=-/srv/app/optional", "EnvironmentFile=-/etc/optional.env", "ReadWritePaths=-/srv/app/gone", "WorkingDirectory=-/srv/app/nowhere")
        self.assertEqual(self.rules(self.run_area()), [])

    def test_specifiers_and_unknown_variables_are_not_resolved_or_reported(self):
        self.unit("a.service", "ExecStart=/srv/%i/run", "WorkingDirectory=%S/app", "ExecReload=$UNKNOWN/bin/reload")
        self.assertEqual(self.rules(self.run_area(unit_dirs=["/etc/systemd/system"])), [])

    def test_unit_patterns_limit_checked_units(self):
        self.unit("a.service", "ExecStart=/opt/a")
        self.unit("b.service", "ExecStart=/opt/b")
        result = self.run_area(units=["b.*"])
        self.assertEqual([item.path for item in result.findings], ["host/etc/systemd/system/b.service"])

    def test_etc_unit_shadows_run_unit_of_same_name(self):
        self.write("opt/run.sh", "#!/bin/sh\n", 0o755)
        self.unit("a.service", "ExecStart=/opt/run.sh")
        self.write("run/systemd/system/a.service", SERVICE.format("ExecStart=/opt/gone"))
        self.assertEqual(self.rules(self.run_area()), [])


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
