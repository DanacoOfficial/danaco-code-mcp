# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/tests/test_corpus.py
# Responsibility:   Corpus test: every case of every area must be found at the marked place and the fixed variant must be clean.
# Dependencies:     danaco_git_test/corpus.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Test korpusu wszystkich obszarów: przypadek to katalog corpus/<obszar>/<przypadek>; brak programu daje pominięcie z napisem „niesprawdzone”."""
import os
import unittest

import support  # noqa: F401
from danaco_git_test import corpus


class CorpusCase(unittest.TestCase):
    case = ""

    def run_case(self):
        try:
            corpus.check_case(self.case)
        except corpus.CaseSkipped as skipped:
            self.skipTest(str(skipped))


def make(directory):
    name = os.path.relpath(directory, corpus.CORPUS_ROOT).replace(os.sep, "_").replace("-", "_")
    return type(f"Corpus_{name}", (CorpusCase,), {"case": directory, f"test_{name}": lambda self: self.run_case()})


for _directory in corpus.case_directories():
    _case = make(_directory)
    globals()[_case.__name__] = _case
del CorpusCase

if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
