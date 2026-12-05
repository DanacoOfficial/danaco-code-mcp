# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git/tests/test_no_host_paths.py
# Responsibility:   Checks that the code of the git service and of the repository template contains no fixed paths of the Danaco server, so that the service runs on another host.
# Dependencies:     services/git/src/danaco_git/
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Kontrola przenośności: w kodzie `services/git/src` nie ma stałych ścieżek serwera (korzeń instalacji serwera i katalog konfiguracji serwera). Wyjątki to wzorce wykrywające takie ścieżki w kontroli standardu
szablonu (`tools/standard/check-project-standard.py`) i dane wejściowe testów szablonu (`test-suite/`): nazwy ścieżek są tam przedmiotem kontroli, a nie lokalizacją, z której program korzysta."""
import os
import re
import unittest

HERE = os.path.dirname(os.path.realpath(__file__))
SOURCE = os.path.join(os.path.dirname(HERE), "src", "danaco_git")
HOST = re.compile(r"/danaco-nexus|/etc/danaco")
DETECTORS = ("templates/repository/tools/standard/check-project-standard.py",)


class HostPaths(unittest.TestCase):
    def test_service_code_has_no_server_paths(self):
        found = []
        for folder, _, names in os.walk(SOURCE):
            for name in names:
                path = os.path.join(folder, name)
                relative = os.path.relpath(path, SOURCE).replace(os.sep, "/")
                if relative in DETECTORS or "/test-suite/" in relative or name.endswith((".pyc", ".png", ".svg", ".webp")):
                    continue
                with open(path, encoding="utf-8", errors="replace") as stream:
                    for number, line in enumerate(stream, 1):
                        if HOST.search(line):
                            found.append(f"{relative}:{number}")
        self.assertEqual(found, [], "stałe ścieżki serwera: " + ", ".join(found))


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
