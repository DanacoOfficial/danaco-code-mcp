# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/tests/test_name_checks.py
# Responsibility:   Corpus of the name rules: at least five injected Polish members found at the exact place, three correct names, and the rename with references.
# Dependencies:     services/git-test/src/danaco_git_test/techniques/names/checks.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Korpus reguł nazw: `names.polish-member` (plik i katalog) i `names.polish-identifier` (identyfikator) na słowniku próbnym oraz test trybu `fix`: zmiana nazwy pliku z odwołaniami
i brak ustaleń w kolejnym przebiegu."""
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.realpath(__file__))
sys.dont_write_bytecode = True
import support  # noqa: F401
from danaco_git_test.techniques.names import checks  # noqa: E402

MEMBERS = "# człon\tpodpowiedź\nplik\tfile\npliki\tfiles\nkatalog\tdirectory\nadres\taddress\nczas\ttime\nwynik\tresult\nkonto\t\nparagraf\tparagraph\nwyślij\tsend\n"
TRANSLATIONS = "# człon\todpowiedniki\nkonto\taccount,profile\n"
EXCEPTIONS = "# wzorzec\tpowód\nparagraf\tnazwa własna produktu\nvendor/*\twzorzec ścieżki\nre:legacy_plik\twyjątek\nident:zachowajPlik\tnazwa narzucona\n"
DICTIONARY = checks.Dictionary(MEMBERS, TRANSLATIONS, EXCEPTIONS)

# Tabela ma kolumny: nazwa, pliki, reguła, ścieżka i wiersz.
BUGS = [
    ("file-python", {"src/plik_pomocniczy.py": "x = 1\n"}, "names.polish-member", "src/plik_pomocniczy.py", 1),
    ("directory", {"src/katalog/a.py": "x = 1\n"}, "names.polish-member", "src/katalog", 1),
    ("file-kebab-ts", {"src/czas-trwania.ts": "export const a = 1;\n"}, "names.polish-member", "src/czas-trwania.ts", 1),
    ("file-camel-go", {"AdresKlienta.go": "package a\n"}, "names.polish-member", "AdresKlienta.go", 1),
    ("file-diacritic-rust", {"src/wyślij.rs": "fn a() {}\n"}, "names.polish-member", "src/wyślij.rs", 1),
    ("file-without-hint", {"src/konto.py": "x = 1\n"}, "names.polish-member", "src/konto.py", 1),
    ("identifier-python-def", {"a.py": "import os\n\ndef wyslij_plik():\n    pass\n"}, "names.polish-identifier", "a.py", 3),
    ("identifier-python-class", {"a.py": "class AdresKlienta:\n    pass\n"}, "names.polish-identifier", "a.py", 1),
    ("identifier-ts-const", {"a.ts": "const a = 1;\nexport const czasStartu = 2;\n"}, "names.polish-identifier", "a.ts", 2),
    ("identifier-go-func", {"a.go": "package a\n\nfunc PobierzWynik() {}\n"}, "names.polish-identifier", "a.go", 3),
    ("identifier-rust-fn", {"a.rs": "fn main() {}\nfn zapisz_plik() {}\n"}, "names.polish-identifier", "a.rs", 2),
]
OKS = [
    ("english-file", {"src/file_helper.py": "def send_file():\n    pass\n"}, "names.polish-member"),
    ("product-name-exception", {"src/paragraf.py": "x = 1\n"}, "names.polish-member"),
    ("path-pattern-exception", {"vendor/plik.py": "x = 1\n"}, "names.polish-member"),
    ("regex-exception", {"src/legacy_plik.py": "x = 1\n"}, "names.polish-member"),
    ("identifier-english", {"a.py": "def send_file():\n    pass\n\nclass AddressBook:\n    pass\n"}, "names.polish-identifier"),
    ("identifier-exception", {"a.ts": "export const zachowajPlik = 1;\n"}, "names.polish-identifier"),
    ("identifier-dunder", {"a.py": "def __plik__():\n    pass\n"}, "names.polish-identifier"),
    ("identifier-product-name", {"a.py": "class ParagrafBook:\n    pass\n"}, "names.polish-identifier"),
]


class Corpus(unittest.TestCase):
    def test_every_rule_has_five_bugs_and_three_correct_cases(self):
        for rule in {item[2] for item in BUGS}:
            self.assertGreaterEqual(sum(1 for item in BUGS if item[2] == rule), 5 if rule == "names.polish-member" else 5, rule)
            self.assertGreaterEqual(sum(1 for item in OKS if item[2] == rule), 3, rule)

    def test_proposal_replaces_members_and_keeps_case(self):
        self.assertEqual(checks.propose(DICTIONARY, "plik_pomocniczy"), "file_pomocniczy")
        self.assertEqual(checks.propose(DICTIONARY, "AdresKlienta"), "AddressKlienta")
        self.assertEqual(checks.propose(DICTIONARY, "konto"), "account")
        self.assertEqual(checks.propose(DICTIONARY, "file"), "")

    def test_missing_dictionary_is_an_environment_finding(self):
        with tempfile.TemporaryDirectory() as root:
            os.environ.pop("DANACO_CODE_MCP_GIT_TEST_NAMES_MEMBERS", None)
            found = checks.analyze(root, [], {}, root)
        self.assertEqual([item.rule for item in found], ["environment.names-dictionary"])

    def test_fix_renames_file_with_references_and_second_run_is_clean(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = os.path.join(scratch, "repository")
            os.makedirs(os.path.join(root, "src"))
            paths = []
            for name, text in {"members.tsv": MEMBERS, "translations.tsv": TRANSLATIONS, "exceptions.tsv": EXCEPTIONS}.items():
                with open(os.path.join(scratch, name), "w", encoding="utf-8") as stream:
                    stream.write(text)
                paths.append(os.path.join(scratch, name))
            sources = {"src/plik_a.py": "x = 1\n", "src/main.py": "from src import plik_a\n", "README.md": "Zobacz src/plik_a.py\n"}
            for name, text in sources.items():
                with open(os.path.join(root, name), "w", encoding="utf-8") as stream:
                    stream.write(text)
            config = {"members": paths[0], "translations": paths[1], "exceptions": paths[2]}
            names = sorted(sources)
            check = checks.analyze(root, names, config, scratch)
            self.assertEqual([item.path for item in check if item.rule == "names.polish-member"], ["src/plik_a.py"])
            self.assertTrue(os.path.exists(os.path.join(root, "src/plik_a.py")))
            fixed = checks.analyze(root, names, {**config, "fix": True}, scratch)
            self.assertTrue(all(item.fix_applied for item in fixed if item.rule == "names.polish-member"))
            self.assertTrue(os.path.exists(os.path.join(root, "src/file_a.py")))
            self.assertIn("file_a", open(os.path.join(root, "src/main.py"), encoding="utf-8").read())
            self.assertIn("src/file_a.py", open(os.path.join(root, "README.md"), encoding="utf-8").read())
            again = checks.analyze(root, ["src/file_a.py", "src/main.py", "README.md"], {**config, "fix": True}, scratch)
            self.assertEqual([item for item in again if item.rule.startswith("names.")], [])


for _name, _files, _rule, _path, _line in BUGS:
    setattr(Corpus, f"test_bug_{_name.replace('-', '_')}", (lambda files, rule, path, line: lambda self: self.assertIn((path, line), [(item.path, item.line) for item in checks.analyze_names(DICTIONARY, files) if item.rule == rule],
                                                                                                                  f"brak {rule} w {path}:{line}"))(_files, _rule, _path, _line))
for _name, _files, _rule in OKS:
    setattr(Corpus, f"test_ok_{_name.replace('-', '_')}", (lambda files, rule: lambda self: self.assertEqual([item.render() for item in checks.analyze_names(DICTIONARY, files) if item.rule == rule], []))(_files, _rule))


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
