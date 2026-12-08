#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/tests/test_mutation_rules.py
# Responsibility:   Corpus of the mutation.no-tests rule: sources with and without tests related to them.
# Dependencies:     services/git-test/src/danaco_git_test/techniques/jsmutate.py, services/git-test/tests/support.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Korpus reguły `mutation.no-tests`: pięć źródeł, dla których `vitest related` nie znajduje żadnego testu (z przejściem testów i bez), oraz trzy źródła z testami powiązanymi.
Program vitest jest zastąpiony wynikiem tabeli (zaliczone, liczba testów), więc test nie wymaga vitest ani Node."""
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.dont_write_bytecode = True
import support  # noqa: F401
from danaco_git_test.techniques import jsmutate  # noqa: E402

SOURCE = "export const total = 1 + 2;\n"
NO_TESTS_BUGS = (("src/a.ts", (True, 0)), ("src/lib/b.ts", (False, 0)), ("packages/x/src/c.ts", (True, 0)), ("src/d.tsx", (True, 0)), ("index.js", (False, 0)))
NO_TESTS_OKS = (("src/a.ts", (True, 1)), ("src/lib/b.ts", (True, 7)), ("src/c.ts", (True, 12)))


class NoTestsRule(unittest.TestCase):
    """Klasa NoTestsRule sprawdza, że plik bez testów powiązanych daje ustalenie `mutation.no-tests`, a plik z testami nie daje."""

    def findings(self, source: str, outcome: tuple[bool, int]) -> list:
        """Metoda uruchamia mutacje jednego pliku z podmienionym wynikiem `vitest related` i zwraca ustalenia."""
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root, work = os.path.join(directory.name, "repository"), os.path.join(directory.name, "work")
        os.makedirs(os.path.join(root, os.path.dirname(source)))
        os.makedirs(work)
        with open(os.path.join(root, source), "w", encoding="utf-8") as stream:
            stream.write(SOURCE)
        with mock.patch.object(jsmutate, "need"), mock.patch.object(jsmutate, "local_program", return_value="vitest"), \
                mock.patch.object(jsmutate, "_project_directory", side_effect=lambda copy, path: copy), mock.patch.object(jsmutate, "_run_related", return_value=outcome), \
                mock.patch.object(jsmutate, "_copy", side_effect=lambda origin, target: shutil.copytree(origin, target)):
            return jsmutate.run(root, [source], {"mutation_max": 0}, work)

    def test_source_without_related_tests_is_reported(self) -> None:
        for source, outcome in NO_TESTS_BUGS:
            found = self.findings(source, outcome)
            self.assertEqual(["mutation.no-tests"], [item.rule for item in found], (source, outcome))
            self.assertTrue(found[0].path == source and found[0].line == 1 and found[0].expected, (source, outcome))

    def test_source_with_related_tests_is_not_reported(self) -> None:
        for source, outcome in NO_TESTS_OKS:
            self.assertEqual([], self.findings(source, outcome), (source, outcome))


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
