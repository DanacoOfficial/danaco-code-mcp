# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/tests/test_header_checks.py
# Responsibility:   Corpus of the header rules: generic Responsibility, version with a hand-written date and English formal comments, with the date fix.
# Dependencies:     services/git-test/src/danaco_git_test/techniques/headers/checks.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Korpus reguł nagłówków: `headers.responsibility-generic`, `headers.version-date`, `headers.comment-language` (język zgodności `pl` albo `en`, przypadki `en-*`) i `headers.config-invalid`; przypadek `bug` podaje plik i wiersz ustalenia, przypadek `ok`
nie może dać ustalenia tej reguły. Test trybu `fix` sprawdza usunięcie daty z pola Version i brak ustaleń w kolejnym przebiegu."""
import os
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.realpath(__file__))
sys.dont_write_bytecode = True
import support  # noqa: F401
from danaco_git_test.techniques.headers import checks, settings  # noqa: E402

CONCRETE = "Parses the migration files of the repository into up and down statements with their line offsets."


def header(responsibility, version="1.0.0", lead="# ", tail=""):
    """Funkcja zwraca dziewięciowierszowy nagłówek pliku z podanym polem Responsibility (wiersz 6) i Version (wiersz 9)."""
    rows = ["Copyright (c) 2026 Danaco Official", "Use is subject to license terms", "https://github.com/DanacoOfficial", "", "Module:           src/a.py",
            f"Responsibility:   {responsibility}", "Dependencies:     none", "Author:           Danaco Official", f"Version:          {version}"]
    return "".join(f"{lead}{row}{tail}\n" if row else f"{lead.rstrip()}\n" for row in rows)


def found(name, path, text, rule):
    """Funkcja zwraca wiersze ustaleń reguły dla pliku (nagłówek i komentarze); przypadek z przedrostkiem `en-` sprawdza język zgodności angielski,
    a reguła `headers.config-invalid` traktuje treść jako wartość pola `comment_language` konfiguracji."""
    if rule == "headers.config-invalid":
        with mock.patch.dict(os.environ, {}, clear=False), tempfile.TemporaryDirectory() as root:
            os.environ.pop(settings.PREFIX + "COMMENT_LANGUAGE", None)
            return [item.line for item in checks.analyze(root, [], {"comment_language": text}, root) if item.rule == rule]
    language = "en" if name.startswith("en-") else "pl"
    items, _ = checks.header_findings(path, text, False, False)
    return [item.line for item in items + checks.comment_findings(path, text, language) if item.rule == rule]


# Tabela ma kolumny: nazwa, ścieżka, treść, reguła i wiersz.
BUGS = [
    ("responsibility-implements-x", "src/a.py", header("Implements x."), "headers.responsibility-generic", 6),
    ("responsibility-handles-things", "src/a.ts", header("Handles things.", lead="// "), "headers.responsibility-generic", 6),
    ("responsibility-placeholder-html", "docs/a.md", header("TBD", lead="<!-- ", tail=" -->"), "headers.responsibility-generic", 6),
    ("responsibility-single-word", "src/a.go", header("Utilities.", lead="// "), "headers.responsibility-generic", 6),
    ("responsibility-file-name", "src/parser.py", header("Parser code for the parser."), "headers.responsibility-generic", 6),
    ("responsibility-empty", "src/a.rs", header("", lead="// "), "headers.responsibility-generic", 6),
    ("version-date-comma", "src/a.py", header(CONCRETE, "1.0.0, 2026-12-05"), "headers.version-date", 9),
    ("version-date-ts", "src/a.ts", header(CONCRETE, "2.3.1, 2026-01-02", lead="// "), "headers.version-date", 9),
    ("version-date-html", "docs/a.md", header(CONCRETE, "1.0.0, 2026-12-05", lead="<!-- ", tail=" -->"), "headers.version-date", 9),
    ("version-date-go", "src/a.go", header(CONCRETE, "0.4.0, 2025-11-30", lead="// "), "headers.version-date", 9),
    ("version-date-only", "src/a.rs", header(CONCRETE, "2026-12-05", lead="// "), "headers.version-date", 9),
    ("comment-python-function", "src/a.py", 'def f():\n    """Returns the sum of the values and the count."""\n    return 1\n', "headers.comment-language", 2),
    ("comment-python-class", "src/a.py", 'import os\n\nclass A:\n    """This class is used for the storage of the data."""\n', "headers.comment-language", 4),
    ("comment-ts-function", "src/a.ts", "const x = 1;\n// Returns the value of the thing and the name.\nexport function f() {}\n", "headers.comment-language", 2),
    ("comment-go-function", "src/a.go", "package a\n\n// Reads the file from the disk and returns the content.\nfunc Read() {}\n", "headers.comment-language", 3),
    ("comment-rust-function", "src/a.rs", "/// Creates the buffer with the given size for the reader.\nfn make() {}\n", "headers.comment-language", 1),
    ("en-comment-python-function", "src/a.py", 'def f():\n    """Funkcja zwraca sumę wartości i liczbę elementów."""\n    return 1\n', "headers.comment-language", 2),
    ("en-comment-python-class", "src/a.py", 'import os\n\nclass A:\n    """Klasa przechowuje dane konfiguracji połączenia."""\n', "headers.comment-language", 4),
    ("en-comment-ts-function", "src/a.ts", "const x = 1;\n// Zwraca wartość elementu i jego nazwę.\nexport function f() {}\n", "headers.comment-language", 2),
    ("en-comment-go-function", "src/a.go", "package a\n\n// Read czyta plik z dysku i zwraca zawartość.\nfunc Read() {}\n", "headers.comment-language", 3),
    ("en-comment-rust-function", "src/a.rs", "/// Tworzy bufor o podanym rozmiarze dla czytnika.\nfn make() {}\n", "headers.comment-language", 1),
    ("config-language-german", ".github/git-test.json", "de", "headers.config-invalid", 1),
    ("config-language-polish-word", ".github/git-test.json", "polski", "headers.config-invalid", 1),
    ("config-language-english-word", ".github/git-test.json", "english", "headers.config-invalid", 1),
    ("config-language-locale", ".github/git-test.json", "pl-PL", "headers.config-invalid", 1),
    ("config-language-both", ".github/git-test.json", "pl,en", "headers.config-invalid", 1),
]
OKS = [
    ("responsibility-concrete", "src/a.py", header(CONCRETE), "headers.responsibility-generic"),
    ("responsibility-polish", "src/a.py", header("Parsuje pliki migracji repozytorium na instrukcje up i down z przesunięciami wierszy."), "headers.responsibility-generic"),
    ("responsibility-verb-with-detail", "src/a.ts", header("Implements the retry policy of the gateway client with exponential backoff.", lead="// "), "headers.responsibility-generic"),
    ("version-plain", "src/a.py", header(CONCRETE, "1.0.0"), "headers.version-date"),
    ("version-prerelease", "src/a.ts", header(CONCRETE, "1.0.0-rc.1", lead="// "), "headers.version-date"),
    ("version-placeholder", "src/a.py", header(CONCRETE, "1.0.0"), "headers.version-date"),
    ("comment-polish-function", "src/a.py", 'def f():\n    """Funkcja zwraca sumę wartości i liczbę elementów."""\n    return 1\n', "headers.comment-language"),
    ("comment-polish-with-identifiers", "src/a.go", "package a\n\n// Read czyta plik z dysku i zwraca zawartość.\nfunc Read() {}\n", "headers.comment-language"),
    ("comment-diacritics-only", "src/a.ts", "// Zwraca wartość.\nexport function f() {}\n", "headers.comment-language"),
    ("comment-dunder-skipped", "src/a.py", 'class A:\n    def __init__(self):\n        """Returns the value of the thing and the name."""\n', "headers.comment-language"),
    ("en-comment-english-function", "src/a.py", 'def f():\n    """Returns the sum of the values and the count."""\n    return 1\n', "headers.comment-language"),
    ("en-comment-english-go", "src/a.go", "package a\n\n// Reads the file from the disk and returns the content.\nfunc Read() {}\n", "headers.comment-language"),
    ("en-comment-english-rust", "src/a.rs", "/// Creates the buffer with the given size for the reader.\nfn make() {}\n", "headers.comment-language"),
    ("config-language-polish", ".github/git-test.json", "pl", "headers.config-invalid"),
    ("config-language-english-upper", ".github/git-test.json", "EN", "headers.config-invalid"),
    ("config-language-default", ".github/git-test.json", "", "headers.config-invalid"),
]


class Corpus(unittest.TestCase):
    def test_every_rule_has_five_bugs_and_three_correct_cases(self):
        for rule in {item[3] for item in BUGS}:
            self.assertGreaterEqual(sum(1 for item in BUGS if item[3] == rule), 5, rule)
            self.assertGreaterEqual(sum(1 for item in OKS if item[3] == rule), 3, rule)

    def test_allow_date_setting_disables_the_rule(self):
        items, _ = checks.header_findings("src/a.py", header(CONCRETE, "1.0.0, 2026-12-05"), True, False)
        self.assertEqual([item for item in items if item.rule == "headers.version-date"], [])

    def test_fix_removes_the_date_and_second_run_is_clean(self):
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "src"))
            path = os.path.join(root, "src", "a.py")
            with open(path, "w", encoding="utf-8") as stream:
                stream.write(header(CONCRETE, "1.2.3, 2026-12-05") + "x = 1\n")
            first = checks.analyze(root, ["src/a.py"], {"fix": True, "allow_date": False}, root)
            self.assertTrue(any(item.rule == "headers.version-date" and item.fix_applied for item in first))
            self.assertIn("Version:          1.2.3\n", open(path, encoding="utf-8").read())
            self.assertEqual([item for item in checks.analyze(root, ["src/a.py"], {"fix": True, "allow_date": False}, root) if item.rule == "headers.version-date"], [])

    def test_check_mode_changes_nothing(self):
        with tempfile.TemporaryDirectory() as root:
            text = header(CONCRETE, "1.2.3, 2026-12-05")
            with open(os.path.join(root, "a.py"), "w", encoding="utf-8") as stream:
                stream.write(text)
            checks.analyze(root, ["a.py"], {"allow_date": False}, root)
            self.assertEqual(open(os.path.join(root, "a.py"), encoding="utf-8").read(), text)


for _name, _path, _text, _rule, _line in BUGS:
    setattr(Corpus, f"test_bug_{_name.replace('-', '_')}", (lambda name, path, text, rule, line: lambda self: self.assertIn(line, found(name, path, text, rule), f"brak {rule} w {path}:{line}"))(_name, _path, _text, _rule, _line))
for _name, _path, _text, _rule in OKS:
    setattr(Corpus, f"test_ok_{_name.replace('-', '_')}", (lambda name, path, text, rule: lambda self: self.assertEqual(found(name, path, text, rule), []))(_name, _path, _text, _rule))


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
