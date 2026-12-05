# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/files/tests/test_files_minor_findings.py
# Responsibility:   Testy drobnych ustaleń przeglądu kodu.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy drobnych ustaleń przeglądu kodu: typy pól wyszukiwania, limit rozwinięć klamer, `stat` dowiązań, wynik wsadu bez sukcesu,
kontrola pliku po otwarciu, lista zapasowa bez `secrets_guard`, numery przypisów i wybór bloków w renderze strony."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest import mock


from danaco_files import ops
from danaco_files import search
from danaco_core import mcp_guard
import test_files_mcp as base


class FieldTypeTests(base.FilesCase):
    def test_non_string_values_are_argument_errors_not_internal_errors(self):
        self.put("a.txt", "needle\n")
        cases = [("SearchFile", {"pattern": "*", "path": 5}), ("SearchFile", {"pattern": "*", "path": str(self.work), "name_regex": 7}),
                 ("SearchFile", {"pattern": "*", "path": str(self.work), "min_size": 5}), ("SearchContent", {"pattern": "x", "path": 5}),
                 ("SearchContent", {"pattern": "x", "path": str(self.work), "glob": 3}), ("SearchContent", {"pattern": "x", "path": str(self.work), "type": 3}),
                 ("SearchContent", {"pattern": 5, "path": str(self.work)})]
        for name, arguments in cases:
            with self.subTest(tool=name, arguments=arguments):
                result = self.result(name, arguments)
                self.assertEqual(result["structuredContent"]["error"]["code"], "invalid_argument")


class BraceLimitTests(base.FilesCase):
    def test_expansion_is_limited_before_it_grows_exponentially(self):
        self.assertEqual(search.expand_braces("a.{py,js}"), ["a.py", "a.js"])
        self.assertEqual(len(search.expand_braces("{a,b}" * 9)), 512)
        with self.assertRaises(ValueError):
            search.expand_braces("{a,b}" * 16)

    def test_glob_reports_the_limit_as_an_argument_error(self):
        result = self.result("SearchFile", {"pattern": "{a,b}" * 16, "path": str(self.work)})
        self.assertEqual(result["structuredContent"]["error"]["code"], "invalid_argument")
        self.assertIn("1000 alternatyw", result["content"][0]["text"])


class StatSymlinkTests(base.FilesCase):
    def test_symlink_is_reported_as_a_link_with_its_target(self):
        target = self.put("target.txt", "x\n")
        link = self.work / "link.txt"
        link.symlink_to(target)
        row = self.body("Stat", {"paths": [str(link)], "columns": ["type", "symlink"]}).split("\t")
        self.assertEqual(row[1:], ["l", target])
        plain = self.body("Stat", {"paths": [target], "columns": ["type", "symlink"]}).split("\t")
        self.assertEqual(plain[1], "f")

    def test_link_to_a_protected_target_is_still_refused(self):
        secret = self.put(".sekrety/key.txt", base.SECRET)
        link = self.work / "innocent.txt"
        link.symlink_to(secret)
        result = self.result("Stat", {"paths": [str(link)]})
        self.assertEqual(result["structuredContent"]["error"]["code"], "protected_path")


class BatchResultTests(base.FilesCase):
    def test_batch_without_any_readable_file_is_an_error_result(self):
        result = self.result("Read", {"paths": [str(self.work / "missing-one.txt"), str(self.work / "missing-two.txt")]})
        self.assertTrue(result["isError"])
        self.assertFalse(result["structuredContent"]["ok"])
        mixed = self.result("Read", {"paths": [self.put("a.txt", "x\n"), str(self.work / "missing-one.txt")]})
        self.assertFalse(mixed["isError"])


class OpenedFileVerificationTests(base.FilesCase):
    def test_file_swapped_for_a_protected_target_after_the_check_is_refused(self):
        secret = self.put(".sekrety/key.txt", base.SECRET)
        public = self.put("public.txt", "jawny\n")
        real_open = os.open

        def swap(path, flags, *args, **kwargs):
            return real_open(secret if path == public else path, flags, *args, **kwargs)

        with mock.patch.object(ops.os, "open", swap):
            result = self.result("Read", {"file_path": public})
        self.assertEqual(result["structuredContent"]["error"]["code"], "protected_path")
        self.assertNotIn(base.SECRET, str(result))

    def test_descriptor_is_closed_when_verification_refuses(self):
        path = self.put("a.txt", "x\n")
        before = len(os.listdir("/proc/self/fd"))

        def refuse(_actual: str) -> None:
            raise mcp_guard.PolicyDenied()

        with self.assertRaises(mcp_guard.PolicyDenied):
            ops.open_regular(path, refuse)
        self.assertEqual(len(os.listdir("/proc/self/fd")), before)

    def test_verification_receives_the_real_path_of_the_opened_file(self):
        path = self.put("a.txt", "x\n")
        seen: list[str] = []
        with ops.open_regular(path, seen.append):
            pass
        self.assertEqual(seen, [os.path.realpath(path)])

    def test_final_symlink_component_is_not_followed(self):
        target = self.put("a.txt", "x\n")
        link = self.work / "l"
        link.symlink_to(target)
        with self.assertRaises(OSError):
            ops.open_regular(str(link))


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
