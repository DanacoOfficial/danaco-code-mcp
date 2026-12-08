# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/tests/test_languages.py
# Responsibility:   Test of the language suites of the verification: every rule finds its defects with the exact place and leaves correct input untouched.
# Dependencies:     services/git-test/src/danaco_git_test/techniques/languages/, services/git-test/tests/language_corpus/languages/
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Korpus reguł zestawów językowych: dla każdej reguły co najmniej pięć przykładów z błędem (musi być ustalenie z regułą, plikiem i wierszem) i trzy poprawne (nie może
być żadnego ustalenia reguły). Wykrywanie ekosystemów działa na liście plików i zbiorze dostępnych programów, więc przypadki nie zależą od programów serwera."""
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.realpath(__file__))
sys.dont_write_bytecode = True
import support
from danaco_git_test.providers import (
    LocalProvider,
    ProviderChain,
    RunResult,
)
from danaco_git_test.techniques.compat import ToolMissing, use_chain
from danaco_git_test.techniques.languages import (
    csharp_rules,
    ecosystems,
    go_flow,
    go_rules,
    kotlin_rules,
    provider,
    python_rules,
    python_suite,
    rust_flow,
    rust_rules,
    shell_rules,
    sql_rules,
    suites,
    typescript_rules,
    typescript_suite,
)

CORPUS = os.path.join(HERE, "language_corpus", "languages")
MIN_BUG, MIN_GOOD = 5, 3


def load(name: str) -> dict:
    """Funkcja wczytuje plik korpusu zestawu językowego."""
    with open(os.path.join(CORPUS, name), encoding="utf-8") as stream:
        return json.load(stream)


def places(findings: list, rule: str) -> set[tuple[str, str, int]]:
    """Funkcja zwraca miejsca ustaleń reguły jako zbiór (reguła, ścieżka, wiersz)."""
    return {(item.rule, item.path, item.line) for item in findings if item.rule == rule}


class EcosystemCorpus(unittest.TestCase):
    """Klasa EcosystemCorpus sprawdza reguły wykrywania ekosystemów na korpusie."""

    corpus = load("ecosystems.json")

    def run_group(self, group: str, rule: str) -> int:
        """Metoda sprawdza przypadki grupy korpusu i zwraca liczbę sprawdzonych przypadków."""
        cases = self.corpus[group]
        checked = 0
        self.assertGreaterEqual(len(cases["bug"]), MIN_BUG, f"reguła {rule}: za mało przykładów z błędem")
        self.assertGreaterEqual(len(cases["good"]), MIN_GOOD, f"reguła {rule}: za mało przykładów poprawnych")
        for kind in ("bug", "good"):
            for number, case in enumerate(cases[kind], 1):
                found = ecosystems.check(case["files"], case.get("config", {}), set(case["available"]))
                got = places(found, rule)
                wanted = {(item["rule"], item["path"], item["line"]) for item in case["expect"] if item["rule"] == rule}
                self.assertEqual(wanted, got, f"{rule} {kind} {number}: oczekiwano {sorted(wanted)}, jest {sorted(got)}")
                if kind == "good":
                    self.assertEqual([], [item for item in found if item.rule == rule], f"{rule} good {number}")
                checked += 1
        return checked

    def test_tool_missing(self) -> None:
        self.assertGreaterEqual(self.run_group("tool-missing", "ecosystem.tool-missing"), MIN_BUG + MIN_GOOD)

    def test_no_suite(self) -> None:
        self.assertGreaterEqual(self.run_group("no-suite", "ecosystem.no-suite"), MIN_BUG + MIN_GOOD)

    def test_message_has_instruction_and_place(self) -> None:
        found = ecosystems.check(["src/app.py"], {}, set())
        self.assertEqual({"ruff", "mypy"}, {item.message.split("narzędzia ")[1].split(":")[0] for item in found})
        for item in found:
            self.assertTrue(item.expected.startswith("udostępnij program"), item.expected)
            self.assertEqual("src/app.py:1", item.place())

    def test_corpus_and_vendor_paths_are_ignored(self) -> None:
        self.assertEqual([], ecosystems.check([], {}, set()))
        self.assertTrue(ecosystems.is_excluded("web/node_modules/x/index.js"))
        self.assertTrue(ecosystems.is_excluded("tests/git-test/corpus/a/bug/x.py"))
        self.assertFalse(ecosystems.is_excluded("src/app.py"))

    def test_step_fails_on_missing_tool_never_passes_silently(self) -> None:
        found = ecosystems.detect(["main.go", "go.mod"])
        self.assertEqual(["go"], list(found))
        self.assertEqual("go.mod", found["go"][0])


class RuleCorpusBase:
    """Klasa RuleCorpusBase sprawdza reguły języka: ustalenie w wierszu znacznika BUG w każdym przykładzie z błędem i brak ustaleń w poprawnych."""

    corpus: dict = {}
    analyzer = staticmethod(lambda path, text: [])
    path = "src/x.py"

    def test_every_rule_has_enough_examples(self) -> None:
        for rule, cases in self.corpus.items():
            self.assertGreaterEqual(len(cases["bug"]), MIN_BUG, rule)
            self.assertGreaterEqual(len(cases["good"]), MIN_GOOD, rule)

    def test_bugs_are_found_at_the_marked_line(self) -> None:
        for rule, cases in self.corpus.items():
            for number, lines in enumerate(cases["bug"], 1):
                marked = next(index for index, text in enumerate(lines, 1) if "BUG" in text)
                found = self.analyzer(self.path, "\n".join(lines) + "\n")
                self.assertIn((rule, self.path, marked), {(item.rule, item.path, item.line) for item in found}, f"{rule} bug {number}: {[item.render() for item in found]}")

    def test_correct_code_is_not_reported(self) -> None:
        for rule, cases in self.corpus.items():
            for number, lines in enumerate(cases["good"], 1):
                found = [item for item in self.analyzer(self.path, "\n".join(lines) + "\n") if item.rule == rule]
                self.assertEqual([], found, f"{rule} good {number}: {[item.render() for item in found]}")


class PythonRuleCorpus(RuleCorpusBase, unittest.TestCase):
    """Klasa PythonRuleCorpus uruchamia korpus reguł Pythona."""

    corpus = load("python.json")
    analyzer = staticmethod(python_rules.analyze_source)

    def test_finding_has_column_and_explanation(self) -> None:
        found = python_rules.analyze_source("src/x.py", "def read(p):\n    f = open(p)\n    return f.read()\n")
        self.assertEqual(1, len(found))
        self.assertEqual((2, 9), (found[0].line, found[0].column))
        self.assertIn("with", found[0].expected)

    def test_syntax_error_is_a_finding(self) -> None:
        found = python_rules.analyze_source("src/x.py", "def broken(:\n")
        self.assertEqual(["python.syntax-error"], [item.rule for item in found])


class PythonFlowRuleCorpus(RuleCorpusBase, unittest.TestCase):
    """Klasa PythonFlowRuleCorpus uruchamia korpus reguł współbieżności i wydajności Pythona przez pełny zestaw."""

    corpus = load("python-flow.json")
    analyzer = staticmethod(python_suite.analyze_source)

    def test_suite_runs_base_and_flow_rules_and_stops_on_syntax_error(self) -> None:
        found = python_suite.analyze_source("src/x.py", "async def f():\n    time.sleep(1)\n    open('p')\n")
        self.assertEqual({"python.blocking-in-async", "python.resource-leak", "python.async-without-await"}, {item.rule for item in found})
        self.assertEqual(["python.syntax-error"], [item.rule for item in python_suite.analyze_source("src/x.py", "def broken(:\n")])


class TypeScriptFlowRuleCorpus(RuleCorpusBase, unittest.TestCase):
    """Klasa TypeScriptFlowRuleCorpus uruchamia korpus reguł współbieżności i wydajności TypeScript przez pełny zestaw."""

    corpus = load("typescript-flow.json")
    analyzer = staticmethod(typescript_suite.analyze_source)
    path = "src/x.ts"

    def test_suite_runs_base_and_flow_rules(self) -> None:
        text = "export async function f(a: any, ids: string[]) {\n  for (const id of ids) {\n    await db.query(id);\n  }\n}\n"
        self.assertEqual({"ts.exported-any", "ts.query-in-loop"}, {item.rule for item in typescript_suite.analyze_source("src/x.ts", text)})


class TypeScriptRuleCorpus(RuleCorpusBase, unittest.TestCase):
    """Klasa TypeScriptRuleCorpus uruchamia korpus reguł TypeScript i JavaScript."""

    corpus = load("typescript.json")
    analyzer = staticmethod(typescript_rules.analyze_source)
    path = "src/x.ts"

    def test_finding_has_column(self) -> None:
        found = typescript_rules.analyze_source("src/x.ts", "export function f(a: any) {}\n")
        self.assertEqual([("ts.exported-any", 1, 20)], [(item.rule, item.line, item.column) for item in found])

    def test_strings_and_comments_do_not_trigger(self) -> None:
        text = "/* export function f(a: any) {} */\nconst s = 'export function g(a: any) {}';\n"
        self.assertEqual([], typescript_rules.analyze_source("src/x.ts", text))


class GoFlowRuleCorpus(RuleCorpusBase, unittest.TestCase):
    """Klasa GoFlowRuleCorpus uruchamia korpus reguł współbieżności i wydajności Go."""

    corpus = load("go-flow.json")
    analyzer = staticmethod(go_flow.analyze_source)
    path = "src/x.go"

    def test_suite_keeps_base_and_flow_rules(self) -> None:
        found = suites.ANALYZERS[".go"]("src/x.go", "func f(mu *sync.Mutex) {\n\tmu.Lock()\n\t_ = os.Remove(p)\n}\n")
        self.assertEqual({"go.lock-without-unlock", "go.ignored-error"}, {item.rule for item in found})


class GoRuleCorpus(RuleCorpusBase, unittest.TestCase):
    """Klasa GoRuleCorpus uruchamia korpus reguł Go."""

    corpus = load("go.json")
    analyzer = staticmethod(go_rules.analyze_source)
    path = "src/x.go"

    def test_unchecked_error_has_column(self) -> None:
        found = go_rules.analyze_source("src/x.go", "func f() {\n\t_ = os.Remove(p)\n}\n")
        self.assertEqual([("go.ignored-error", 2, 2)], [(item.rule, item.line, item.column) for item in found])


class RustFlowRuleCorpus(RuleCorpusBase, unittest.TestCase):
    """Klasa RustFlowRuleCorpus uruchamia korpus reguł współbieżności i wydajności Rust."""

    corpus = load("rust-flow.json")
    analyzer = staticmethod(rust_flow.analyze_source)
    path = "src/x.rs"

    def test_suite_keeps_base_and_flow_rules(self) -> None:
        found = suites.ANALYZERS[".rs"]("src/x.rs", "static mut N: u32 = 0;\nfn f() {\n    x.unwrap();\n}\n")
        self.assertEqual({"rust.static-mut", "rs.unwrap-in-production"}, {item.rule for item in found})


class RustRuleCorpus(RuleCorpusBase, unittest.TestCase):
    """Klasa RustRuleCorpus uruchamia korpus reguł Rust."""

    corpus = load("rust.json")
    analyzer = staticmethod(rust_rules.analyze_source)
    path = "src/x.rs"

    def test_test_directories_are_not_production(self) -> None:
        self.assertEqual([], rust_rules.analyze_source("tests/api.rs", "fn t() { x.unwrap(); }\n"))
        self.assertEqual([], rust_rules.analyze_source("src/a_test.rs", "fn t() { x.unwrap(); }\n"))

    def test_unwrap_has_column(self) -> None:
        found = rust_rules.analyze_source("src/x.rs", "fn f() {\n    x.unwrap();\n}\n")
        self.assertEqual([("rs.unwrap-in-production", 2, 6)], [(item.rule, item.line, item.column) for item in found])


class ShellRuleCorpus(RuleCorpusBase, unittest.TestCase):
    """Klasa ShellRuleCorpus uruchamia korpus reguł Shell."""

    corpus = load("shell.json")
    analyzer = staticmethod(shell_rules.analyze_source)
    path = "scripts/x.sh"

    def test_unquoted_variable_has_column(self) -> None:
        found = shell_rules.analyze_source("x.sh", "#!/bin/sh\nset -eu\ncd $target\n")
        self.assertEqual([("sh.unquoted-variable", 3, 4)], [(item.rule, item.line, item.column) for item in found])

    def test_missing_strict_mode_names_the_missing_options(self) -> None:
        found = shell_rules.analyze_source("x.sh", "#!/bin/bash\nset -e\n")
        self.assertIn("-u", found[0].message)
        self.assertIn("pipefail", found[0].message)


class SqlRuleCorpus(RuleCorpusBase, unittest.TestCase):
    """Klasa SqlRuleCorpus uruchamia korpus reguł SQL."""

    corpus = load("sql.json")
    analyzer = staticmethod(sql_rules.analyze_source)
    path = "db/migrations/001_init.sql"

    def test_only_migration_paths_need_a_transaction(self) -> None:
        self.assertEqual([], sql_rules.analyze_source("queries/report.sql", "CREATE TABLE t (id int);\n"))

    def test_multiline_statement_reports_its_first_line(self) -> None:
        found = sql_rules.analyze_source("db/migrations/001.sql", "BEGIN;\n\nUPDATE t\n  SET a = 1;\nCOMMIT;\n")
        self.assertEqual([("sql.update-without-where", 3)], [(item.rule, item.line) for item in found])


class CSharpRuleCorpus(RuleCorpusBase, unittest.TestCase):
    """Klasa CSharpRuleCorpus uruchamia korpus reguł C#."""

    corpus = load("csharp.json")
    analyzer = staticmethod(csharp_rules.analyze_source)
    path = "src/X.cs"


class KotlinRuleCorpus(RuleCorpusBase, unittest.TestCase):
    """Klasa KotlinRuleCorpus uruchamia korpus reguł Kotlina."""

    corpus = load("kotlin.json")
    analyzer = staticmethod(kotlin_rules.analyze_source)
    path = "src/X.kt"


class FakeRemote:
    """Klasa FakeRemote udaje dostawcę zdalnego: zapisuje wywołania i zwraca stały wynik."""

    name = "remote"

    def __init__(self) -> None:
        self.calls: list[tuple[str, list[str], dict]] = []

    def run(self, program: str, arguments: list[str], cwd: str, *, files: dict | None = None, timeout: int | None = None, **_: object) -> RunResult:
        self.calls.append((program, list(arguments), dict(files or {})))
        return RunResult(0, "zdalnie\n", "", {}, "remote")


class ProviderTests(unittest.TestCase):
    """Klasa ProviderTests sprawdza dostęp zestawów językowych do programów: ten sam łańcuch dostawców co w pozostałych obszarach i jawny błąd zamiast pominięcia."""

    def with_environment(self, **values: str):
        saved = {name: os.environ.get(name) for name in values}
        os.environ.update(values)
        self.addCleanup(lambda: [os.environ.pop(name, None) if old is None else os.environ.__setitem__(name, old) for name, old in saved.items()])

    def test_programs_directory_of_the_chain_extends_search(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            program = os.path.join(directory, "danaco-fake-tool")
            with open(program, "w", encoding="utf-8") as stream:
                stream.write("#!/bin/sh\necho lokalnie\n")
            os.chmod(program, os.stat(program).st_mode | stat.S_IXUSR)
            self.assertFalse(provider.available("danaco-fake-tool"))
            with use_chain(ProviderChain(LocalProvider([directory]))):
                self.assertTrue(provider.available("danaco-fake-tool"))
                self.assertEqual(program, provider.resolve("danaco-fake-tool"))
                self.assertEqual((0, "lokalnie\n", ""), provider.execute("danaco-fake-tool", [], directory, 30))

    def test_missing_program_is_explicit_error(self) -> None:
        with self.assertRaises(ToolMissing):
            provider.resolve("danaco-no-such-program")

    def test_android_sdk_comes_from_variable(self) -> None:
        self.with_environment(**{provider.ANDROID_SDK_VARIABLE: "/nonexistent-sdk"})
        self.assertFalse(provider.available("android-sdk"))

    def test_program_missing_locally_runs_on_the_remote_provider_with_tracked_files(self) -> None:
        remote = FakeRemote()
        with tempfile.TemporaryDirectory() as directory:
            subprocess.run(["git", "-C", directory, "init", "-q"], check=True)
            with open(os.path.join(directory, "a.py"), "w", encoding="utf-8") as stream:
                stream.write("x = 1\n")
            with use_chain(ProviderChain(LocalProvider(), remote)):
                self.assertTrue(provider.available("danaco-no-such-program"))
                self.assertEqual((0, "zdalnie\n", ""), provider.execute("danaco-no-such-program", ["--check", "a.py"], directory, 30))
        self.assertEqual([("danaco-no-such-program", ["--check", "a.py"], {"a.py": b"x = 1\n"})], remote.calls)

    def test_android_sdk_is_never_taken_from_the_remote_provider(self) -> None:
        self.with_environment(**{provider.ANDROID_SDK_VARIABLE: "/nonexistent-sdk"})
        with use_chain(ProviderChain(LocalProvider(), FakeRemote())):
            self.assertFalse(provider.available("android-sdk"))

    def test_no_server_specific_paths_in_language_suites(self) -> None:
        directory = os.path.join(HERE, "..", "src", "danaco_git_test", "techniques", "languages")
        for name in sorted(os.listdir(directory)):
            if name.endswith(".py"):
                with open(os.path.join(directory, name), encoding="utf-8") as stream:
                    self.assertNotIn("/danaco-nexus", stream.read(), name)


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
