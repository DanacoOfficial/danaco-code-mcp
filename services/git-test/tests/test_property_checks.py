# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/tests/test_property_checks.py
# Responsibility:   Corpus of the property rules: five functions with an injected exception, hang or wrong return type per rule and correct functions that must not be reported.
# Dependencies:     services/git-test/src/danaco_git_test/techniques/properties/checks.py, pytest and hypothesis from the program provider
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Korpus reguł testów właściwości: jeden plik źródłowy z funkcjami błędnymi (po pięć na regułę `properties.unexpected-exception`, `properties.hang`, `properties.return-type`)
i poprawnymi (nie mogą dać ustalenia), uruchamiany jednym przebiegiem pytest z Hypothesis; wiersz ustalenia to wiersz definicji funkcji. Brak programu pytest daje pominięcie
„niesprawdzone”. Osobne testy dotyczą wyboru kandydatów (czystość, adnotacje, moduły z kodem przy imporcie), bez uruchamiania Hypothesis."""
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.realpath(__file__))
sys.dont_write_bytecode = True
import support  # noqa: F401
from danaco_git_test.techniques.compat import ToolMissing  # noqa: E402
from danaco_git_test.techniques.properties import checks  # noqa: E402

SOURCE = '''"""Moduł próbny."""


def first_char(text: str) -> str:
    return text[0]


def ratio(a: int, b: int) -> float:
    return a / b


def get_key(text: str) -> str:
    return {"a": "b"}[text]


def head_upper(text: str) -> str:
    return text.split(",")[1].upper()


def parse_port(text: str) -> int:
    return int(text.split(":")[1])


def wait_zero(n: int) -> int:
    while n < 1000000000000:
        n = n // 2
    return n


def loop_empty(text: str) -> str:
    while text == "":
        pass
    return text


def drain(items: list[int]) -> int:
    while len(items) == 0:
        pass
    return len(items)


def countdown(n: int) -> int:
    while n <= 0:
        n = n
    return n


def seek(text: str) -> int:
    i = 0
    while text[i:] == text:
        pass
    return i


def length(text: str) -> int:
    return str(len(text))


def flag(n: int) -> bool:
    return n


def name_of(n: int) -> str:
    return n


def items_of(text: str) -> list:
    return tuple(text)


def maybe(n: int) -> int:
    return None


def safe_first(text: str) -> str:
    return text[:1]


def add(a: int, b: int) -> int:
    return a + b


def parse_int(text: str) -> int:
    return int(text)


def halve(n: int) -> int:
    return n // 2


def raises_declared(text: str) -> str:
    """Zwraca tekst; zgłasza KeyError dla pustego."""
    if not text:
        raise KeyError(text)
    return text


def documented_only(text: str) -> str:
    """Zwraca pierwszy znak; dla pustego tekstu zgłasza IndexError."""
    return text[0]


def bounded(n: int) -> int:
    total = 0
    for i in range(min(abs(n), 100)):
        total += i
    return total


def prints(text: str) -> str:
    print(text)
    return text[0]


def unannotated(x):
    return x[0]


def optional_result(n: int) -> int | None:
    return None if n else n
'''
BUGS = {"properties.unexpected-exception": ["first_char", "ratio", "get_key", "head_upper", "parse_port"],
        "properties.hang": ["wait_zero", "loop_empty", "drain", "countdown", "seek"],
        "properties.return-type": ["length", "flag", "name_of", "items_of", "maybe"]}
OKS = ["safe_first", "add", "parse_int", "halve", "raises_declared", "documented_only", "bounded", "prints", "unannotated", "optional_result"]


def line_of(name):
    """Funkcja zwraca numer wiersza definicji funkcji w źródle próbnym."""
    return next(number for number, content in enumerate(SOURCE.splitlines(), 1) if content.startswith(f"def {name}("))


class Candidates(unittest.TestCase):
    def test_pure_typed_functions_are_candidates(self):
        names = [item.name for item in checks.candidates(SOURCE)]
        for name in ("first_char", "ratio", "safe_first", "parse_int", "optional_result"):
            self.assertIn(name, names)

    def test_impure_unannotated_and_methods_are_not_candidates(self):
        names = [item.name for item in checks.candidates(SOURCE)]
        self.assertNotIn("prints", names)
        self.assertNotIn("unannotated", names)
        self.assertEqual(checks.candidates("class A:\n    def f(self, x: int) -> int:\n        return x\n"), [])

    def test_module_with_code_at_import_has_no_candidates(self):
        self.assertEqual(checks.candidates("import os\nos.system('x')\n\ndef f(x: int) -> int:\n    return x\n"), [])

    def test_parser_allows_value_error_and_declared_exceptions_are_allowed(self):
        by_name = {item.name: item for item in checks.candidates(SOURCE)}
        self.assertIn("ValueError", by_name["parse_int"].allowed)
        self.assertIn("KeyError", by_name["raises_declared"].allowed)
        self.assertIn("IndexError", by_name["documented_only"].allowed)
        self.assertNotIn("ValueError", by_name["add"].allowed)

    def test_harness_has_one_test_per_candidate_with_time_limit(self):
        items = checks.candidates(SOURCE)
        text = checks.harness("m.py", "/r", items, 20, 1)
        self.assertEqual(text.count("\n@given("), len(items))
        self.assertIn("signal.alarm(1)", text)
        compile(text, "harness", "exec")

    def test_every_rule_has_five_bugs_and_three_correct_cases(self):
        for rule, names in BUGS.items():
            self.assertGreaterEqual(len(names), 5, rule)
        self.assertGreaterEqual(len(OKS), 3)

    def test_dictionary_output_parser_maps_exception_hang_and_type(self):
        items = checks.candidates(SOURCE)
        index = {item.name: number for number, item in enumerate(items)}
        output = "\n".join([f"FAILED t.py::test_{index['first_char']}_first_char - IndexError: string index out of range", f"FAILED t.py::test_{index['wait_zero']}_wait_zero - Hang: wywołanie trwa dłużej niż 1 s",
                            f"FAILED t.py::test_{index['length']}_length - AssertionError: wynik typu str zamiast int"])
        rules = {item.rule for item in checks.parse_output(output, items, "m.py")}
        self.assertEqual(rules, set(BUGS))


class Fuzz(unittest.TestCase):
    """Jeden przebieg Hypothesis na pliku próbnym; testy poszczególnych funkcji sprawdzają ustalenia z tego przebiegu."""

    result = None

    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory(prefix="property-corpus-") as scratch:
            root = os.path.join(scratch, "repository")
            os.makedirs(root)
            with open(os.path.join(root, "sample.py"), "w", encoding="utf-8") as stream:
                stream.write(SOURCE)
            work = os.path.join(scratch, "work")
            os.makedirs(work)
            try:
                cls.result = checks.analyze_file(root, "sample.py", SOURCE, {"max_examples": 30, "call_seconds": 1, "file_timeout": 300}, work)
            except ToolMissing as error:
                cls.skip = f"niesprawdzone: brak programu {error.name}"
            else:
                cls.skip = ""

    def setUp(self):
        if self.skip:
            self.skipTest(self.skip)
        environment = [item for item in self.result if item.rule.startswith("environment.")]
        if environment:
            self.skipTest("niesprawdzone: " + environment[0].message)


for _rule, _names in BUGS.items():
    for _name in _names:
        setattr(Fuzz, f"test_bug_{_name}", (lambda rule, name: lambda self: self.assertIn((rule, line_of(name)), [(item.rule, item.line) for item in self.result], f"brak {rule} dla {name}: {[item.render() for item in self.result]}"))(_rule, _name))
for _name in OKS:
    setattr(Fuzz, f"test_ok_{_name}", (lambda name: lambda self: self.assertEqual([item.render() for item in self.result if item.line == line_of(name)], []))(_name))


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
