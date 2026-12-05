# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/verify/tests/test_cli.py
# Responsibility:   Tests of the danaco-project-verify command.
# Dependencies:     danaco_verify/cli.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy polecenia danaco-project-verify: kody wyjścia, wykaz obszarów i zmiennych, format JSON, błędy konfiguracji."""
import contextlib
import io
import json
import os
import unittest
from unittest import mock

import support
from danaco_verify import cli


class CliTests(support.Repository):
    def call(self, *arguments, env=None):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), mock.patch.dict(os.environ, env or {}):
            code = cli.main(list(arguments))
        return code, out.getvalue(), err.getvalue()

    def test_clean_repository_passes_with_json_and_a_conflict_fails_with_the_place(self):
        self.write("a.py", "x = 1\n")
        code, out, _ = self.call("--path", self.root, "--areas", "conflicts", "--format", "json")
        self.assertEqual((code, json.loads(out)["passed"]), (0, True))
        self.write("b.py", "<<<<<<< HEAD\nx\n=======\ny\n>>>>>>> t\n")
        code, out, _ = self.call("--path", self.root, "--areas", "conflicts")
        self.assertEqual(code, 1)
        self.assertIn("[conflict.marker] b.py:1:1", out)

    def test_list_areas_prints_areas_and_variables_without_running(self):
        code, out, _ = self.call("--list-areas")
        self.assertEqual(code, 0)
        self.assertIn("conflicts\t", out)
        self.assertIn("DANACO_CODE_MCP_VERIFY_REMOTE_URL", out)

    def test_invalid_settings_and_unknown_area_give_exit_code_2(self):
        self.assertEqual(self.call("--path", self.root, env={"DANACO_CODE_MCP_VERIFY_STEP_TIMEOUT": "x"})[0], 2)
        self.assertEqual(self.call("--path", self.root, "--areas", "no-such-area")[0], 2)


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
