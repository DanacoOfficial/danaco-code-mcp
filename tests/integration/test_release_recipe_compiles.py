# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           tests/integration/test_release_recipe_compiles.py
# Responsibility:   Checks that every Python file the release recipe of this repository puts into a release compiles.
# Dependencies:     deploy/release.conf, deploy/releases.py, git
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Test przepisu wydania: każdy plik Pythona, który `deploy/release.conf` umieszcza w wydaniu, kompiluje się.

Budowa wydania (`deploy/releases.py build`) kończy się błędem `compileall`, gdy w ścieżkach `parts` po odjęciu katalogów `exclude` zostaje plik
z błędem składni, na przykład przypadek korpusu weryfikacji z celowo wstrzykniętym błędem. Test wykrywa to przy bramce, przed budową wydania.
"""
from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "deploy"))

import releases  # noqa: E402


def release_python_files() -> list[str]:
    """Zwraca śledzone pliki `.py` ze ścieżek `parts` przepisu, bez plików w katalogach o nazwach z `exclude`."""
    recipe = releases.read_recipe((ROOT / "deploy" / "release.conf").read_text(encoding="utf-8"))
    parts = sorted({part for element in recipe.elements for part in element.parts})
    excluded = {name for element in recipe.elements for name in element.exclude}
    listed = subprocess.run(["git", "ls-files", "-z", "--", *parts], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    names = [name for name in listed.split("\0") if name.endswith(".py")]
    return [name for name in names if not excluded & set(Path(name).parts[:-1])]


class ReleaseRecipeTests(unittest.TestCase):
    def test_every_python_file_of_the_release_compiles(self) -> None:
        names = release_python_files()
        self.assertTrue(names, "przepis wydania nie obejmuje żadnego pliku Pythona")
        broken = []
        for name in names:
            try:
                compile((ROOT / name).read_bytes(), name, "exec")
            except SyntaxError as error:
                broken.append(f"{name}:{error.lineno}: {error.msg}")
        self.assertEqual(broken, [], "pliki wydania z błędem składni (dopisz katalog do exclude albo popraw plik)")

    def test_the_verification_corpus_is_excluded_from_the_release(self) -> None:
        self.assertFalse([name for name in release_python_files() if "/corpus/" in f"/{name}"])


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
