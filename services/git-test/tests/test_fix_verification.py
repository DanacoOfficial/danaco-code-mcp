# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/tests/test_fix_verification.py
# Responsibility:   Tests of the verified fix mode: every change announced with its diff and reason, a fix kept only without regression, otherwise reverted with the reason.
# Dependencies:     danaco_git_test
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy weryfikacji poprawek trybu fix: ogłoszenie zmiany w chwili wykrycia, zachowanie poprawki zweryfikowanej i cofnięcie poprawki, która cokolwiek pogarsza."""
from __future__ import annotations

import os
import unittest
from unittest import mock

import support
from danaco_git_test import engine, registry
from danaco_git_test.finding import ERROR, FAIL, OK, WARNING, AreaResult, Finding, severity_of
from danaco_git_test.fix_changes import Change, Snapshot, restore
from danaco_git_test.fix_verification import FixVerifier, count_regressions, explained, syntax_regressions

GOOD = "def value():\n    return 1\n"
BROKEN = "def value(:\n    return 1\n"
LEFT = [Finding("fake.rule", "a.py", 1, 1, "nadal")]
#: Tabela podaje poprawki, które weryfikator cofa (błąd składni po zmianie albo więcej ustaleń niż przed nią): plik, treść przed, treść po i ustalenia kontroli.
REVERT_BUGS = (("a.py", "x = 1\n", "x = (1\n", []), ("a.json", "{}\n", "{,}\n", []), ("a.toml", "a = 1\n", "a = \n", []),
               ("a.py", "x = 1\n", "x = 2\n", LEFT), ("a.py", "x = 1\n", "x = 2\n", [Finding("other.rule", "a.py", 1, 1, "nowe")]))
#: Tabela podaje poprawki, które weryfikator zachowuje: poprawna składnia, plik błędny już przed zmianą i ustalenia innego pliku.
REVERT_GOODS = (("a.py", "x = 1\n", "x = 2\n", []), ("a.json", "{}\n", "{\"a\": 1}\n", []), ("a.py", "x = (\n", "x = (\n#\n", []),
                ("a.py", "x = 1\n", "x = 2\n", [Finding("fake.rule", "b.py", 1, 1, "inny plik")]))
#: Tabela podaje zmiany bez ustalenia z poprawką: plik i treść po zmianie, a None oznacza usunięcie pliku.
UNEXPLAINED_BUGS = (("b.py", "x = 2\n"), ("new.py", "y = 1\n"), ("b.py", None), ("dir/c.txt", "tekst\n"), ("bin.dat", "\u0000\u0001"))
#: Tabela podaje ścieżki z ustaleniem z poprawką, a pusta lista oznacza brak zmian.
UNEXPLAINED_GOODS = ([], ["b.py"], ["b.py", "new.py"])
#: Tabela podaje cofnięcia z konfliktem: treść przed, treść po poprawce i treść zastaną na dysku, a None oznacza brak pliku.
CONFLICT_BUGS = ((b"1", b"2", b"3"), (b"1", b"2", None), (b"1", None, b"4"), (None, b"2", b"5"), (None, b"2", None))
#: Tabela podaje cofnięcia bez konfliktu, bo na dysku jest treść po poprawce.
CONFLICT_GOODS = ((b"1", b"2", b"2"), (None, b"2", b"2"), (b"1", None, None))


class FakeArea:
    """Klasa FakeArea udaje obszar, który w trybie fix zapisuje podaną treść pliku i zgłasza ustalenie z poprawką."""

    title = "obszar testowy"

    def __init__(self, path: str, fixed: str, check: list[Finding] | None = None) -> None:
        """Tworzy obszar zapisujący `fixed` do `path`; `check` to ustalenia zgłaszane w trybie check."""
        self.id, self.path, self.fixed, self.check = "fake", path, fixed, check or []

    def runs_in(self, scope: str) -> bool:
        """Zwraca prawdę dla każdego zakresu."""
        return True

    def run(self, context) -> list[AreaResult]:  # noqa: ANN001
        """Zapisuje poprawkę w trybie fix albo zwraca ustalenia trybu check."""
        if context.mode == "check":
            return [AreaResult(self.id, "kontrola", FAIL if self.check else OK, 0.0, [], list(self.check))]
        with open(os.path.join(context.root, self.path), "w", encoding="utf-8") as stream:
            stream.write(self.fixed)
        found = Finding("fake.rule", self.path, 1, 1, "wartość do poprawy", "wartość poprawna", self.id, fix_applied=True)
        return [AreaResult(self.id, "poprawka", OK, 0.0, [found.render()], [found])]


class Events:
    """Klasa Events zbiera powiadomienia weryfikatora w kolejności wystąpienia."""

    def __init__(self) -> None:
        """Tworzy pustą listę zdarzeń."""
        self.items: list[tuple[str, str, dict]] = []

    def __call__(self, kind: str, text: str, data: dict) -> None:
        """Zapisuje zdarzenie."""
        self.items.append((kind, text, data))

    def kinds(self) -> list[str]:
        """Zwraca rodzaje zdarzeń."""
        return [kind for kind, _text, _data in self.items]


class FixVerifierTests(support.Repository):
    """Weryfikator zachowuje poprawki bez regresji i cofa pozostałe z powodem; każda zmiana jest ogłaszana z różnicą."""

    def setUp(self) -> None:
        super().setUp()
        self.write("a.py", "def value():\n  return 1\n")
        self.events = Events()
        self.verifier = FixVerifier(self.root, self.events, {})

    def guard(self, fixed: str, check: list[Finding] | None = None) -> list[AreaResult]:
        """Uruchamia obszar zastępczy pod nadzorem weryfikatora."""
        area = FakeArea("a.py", fixed, check)
        context = mock.Mock(root=self.root, mode="fix")
        return self.verifier.guard("fake", lambda: area.run(context), lambda: area.run(mock.Mock(root=self.root, mode="check"))[0].findings)

    def test_verified_fix_is_kept_and_announced_with_diff_and_reason(self):
        results = self.guard(GOOD)
        self.assertEqual(self.read("a.py"), GOOD)
        self.assertEqual(self.events.kinds(), ["fix-applied", "fix-verified"])
        applied = self.events.items[0][2]
        self.assertIn("+    return 1", applied["diff"])
        self.assertIn("[fake.rule] wartość do poprawy", applied["reason"])
        self.assertEqual(results[-1].name, "poprawki i ich weryfikacja")
        self.assertEqual(results[-1].status, OK)
        self.assertTrue(results[0].findings[0].fix_applied)
        self.assertEqual(self.verifier.records[0]["status"], "verified")

    def test_fix_with_syntax_error_is_reverted(self):
        results = self.guard(BROKEN)
        self.assertEqual(self.read("a.py"), "def value():\n  return 1\n")
        self.assertIn("fix-reverted", self.events.kinds())
        reverted = [item for item in results[-1].findings if item.rule == "fix.reverted"]
        self.assertEqual(len(reverted), 1)
        self.assertIn("błąd składni", reverted[0].message)
        self.assertFalse(results[0].findings[0].fix_applied)
        self.assertEqual(results[0].status, FAIL)
        self.assertEqual(self.verifier.records[0]["status"], "reverted")

    def test_fix_that_leaves_more_findings_is_reverted(self):
        worse = [Finding("fake.rule", "a.py", 1, 1, "nadal"), Finding("fake.rule", "a.py", 2, 1, "nowe")]
        results = self.guard(GOOD, worse)
        self.assertEqual(self.read("a.py"), "def value():\n  return 1\n")
        self.assertIn("kontrola zgłasza regułę fake.rule 2 razy", results[-1].findings[0].message)

    def test_change_without_fix_finding_is_reported_and_not_reverted(self):
        self.write("b.py", "x = 1\n")

        def run():
            with open(os.path.join(self.root, "b.py"), "w", encoding="utf-8") as stream:
                stream.write("x = 2\n")
            return [AreaResult("fake", "kontrola", OK, 0.0, [], [])]

        results = self.verifier.guard("fake", run, lambda: [])
        self.assertEqual(self.read("b.py"), "x = 2\n")
        self.assertEqual([item.rule for item in results[-1].findings], ["fix.unexplained-change"])
        self.assertEqual(self.events.kinds(), ["fix-unexplained"])

    def test_revert_conflict_writes_nothing(self):
        change = Change("a.py", b"old\n", b"fixed\n")
        self.assertFalse(restore(self.root, change))
        found = self.verifier._revert("fake", change, "powód")
        self.assertEqual(found.rule, "fix.revert-conflict")
        self.assertEqual(self.read("a.py"), "def value():\n  return 1\n")

    def test_new_failing_test_reverts_all_kept_fixes(self):
        results = self.guard(GOOD)
        failing = [Finding("test.failed", "tests/test_a.py", 3, 1, "test_value: AssertionError")]
        runs = iter([failing, []])
        step = self.verifier.check_tests(lambda: next(runs), results)
        self.assertEqual(step.status, FAIL)
        self.assertEqual(self.read("a.py"), "def value():\n  return 1\n")
        self.assertFalse(results[0].findings[0].fix_applied)
        self.assertIn("tests/test_a.py: test_value", step.findings[0].message)
        summary = results[-1]
        self.assertEqual(summary.status, FAIL)
        self.assertTrue(summary.detail[0].startswith("a.py (modified, "))
        self.assertIn("cofnięta: po poprawkach nie przechodzą testy", summary.detail[0])
        self.assertNotIn("Poprawiono automatycznie.", results[0].detail[0])
        self.assertEqual(results[0].detail[0], results[0].findings[0].render())

    def test_failing_test_present_before_fix_keeps_fix(self):
        results = self.guard(GOOD)
        failing = [Finding("test.failed", "tests/test_a.py", 3, 1, "test_value: AssertionError")]
        step = self.verifier.check_tests(lambda: list(failing), results)
        self.assertEqual(step.status, OK)
        self.assertEqual(self.read("a.py"), GOOD)
        self.assertIn("fix-tests-baseline", self.events.kinds())


class FixRuleTables(support.Repository):
    """Klasa sprawdza tabele przypadków reguł fix.reverted, fix.unexplained-change i fix.revert-conflict z korpusu reguł."""

    def verify(self, path: str, before: str, after: str, check: list[Finding]) -> list[str]:
        """Zapisuje plik, stosuje poprawkę obszaru zastępczego i zwraca reguły kroku poprawek."""
        self.write(path, before)
        area = FakeArea(path, after, check)
        verifier = FixVerifier(self.root, Events(), {})
        results = verifier.guard("fake", lambda: area.run(mock.Mock(root=self.root, mode="fix")), lambda: list(check))
        return [item.rule for item in results[-1].findings]

    def test_reverted_table(self):
        for case in REVERT_BUGS:
            with self.subTest(case=case[:3]):
                self.assertEqual(self.verify(*case), ["fix.reverted"])
                self.assertEqual(self.read(case[0]), case[1])
        for case in REVERT_GOODS:
            with self.subTest(case=case[:3]):
                self.assertEqual(self.verify(*case), [])
                self.assertEqual(self.read(case[0]), case[2])

    def changed(self, path: str, after: str | None, explained_paths: list[str]) -> list[str]:
        """Zmienia plik w trakcie obszaru zastępczego i zwraca reguły kroku poprawek."""
        self.write("b.py", "x = 1\n")

        def run() -> list[AreaResult]:
            full = os.path.join(self.root, path)
            if after is None:
                os.remove(full)
            else:
                os.makedirs(os.path.dirname(full), exist_ok=True)
                with open(full, "w", encoding="utf-8") as stream:
                    stream.write(after)
            found = [Finding("fake.rule", name, 1, 1, "powod", area="fake", fix_applied=True) for name in explained_paths]
            return [AreaResult("fake", "poprawka", OK, 0.0, [], found)]

        results = FixVerifier(self.root, Events(), {}).guard("fake", run, lambda: [])
        return [item.rule for item in results[-1].findings] if len(results) > 1 else []

    def test_unexplained_table(self):
        for path, after in UNEXPLAINED_BUGS:
            with self.subTest(path=path):
                self.assertEqual(self.changed(path, after, []), ["fix.unexplained-change"])
        for case in UNEXPLAINED_GOODS:
            with self.subTest(case=case):
                path, after = ("b.py", "x = 1\n") if not case else ("b.py", "x = 3\n")
                if "new.py" in case:
                    self.write("new.py", "y = 0\n")
                self.assertEqual(self.changed(path, after, case), [])

    def put(self, data: bytes | None) -> None:
        """Ustawia treść pliku c.dat na dysku (None usuwa plik)."""
        full = os.path.join(self.root, "c.dat")
        if data is None:
            if os.path.exists(full):
                os.remove(full)
            return
        with open(full, "wb") as stream:
            stream.write(data)

    def test_conflict_table(self):
        verifier = FixVerifier(self.root, Events(), {})
        for before, after, current in CONFLICT_BUGS:
            with self.subTest(case=(before, after, current)):
                self.put(current)
                self.assertEqual(verifier._revert("fake", Change("c.dat", before, after), "powód").rule, "fix.revert-conflict")
                self.assertEqual(os.path.exists(os.path.join(self.root, "c.dat")), current is not None)
        for before, after, current in CONFLICT_GOODS:
            with self.subTest(case=(before, after, current)):
                self.put(current)
                self.assertEqual(verifier._revert("fake", Change("c.dat", before, after), "powód").rule, "fix.reverted")
                self.assertEqual(os.path.exists(os.path.join(self.root, "c.dat")), before is not None)


class FixRulesTests(unittest.TestCase):
    """Reguły fix mają poziomy ważności, a funkcje pomocnicze wykrywają regresje i objaśniają zmiany."""

    def test_severities(self):
        self.assertEqual(severity_of("fix.reverted"), WARNING)
        self.assertEqual(severity_of("fix.revert-conflict"), ERROR)
        self.assertEqual(severity_of("fix.unexplained-change"), ERROR)

    def test_syntax_regression_only_when_file_was_valid(self):
        self.assertIn("a.py", syntax_regressions([Change("a.py", GOOD.encode(), BROKEN.encode())]))
        self.assertEqual(syntax_regressions([Change("a.py", BROKEN.encode(), BROKEN.encode() + b"#\n")]), {})

    def test_count_regressions_ignore_fixed_findings(self):
        before = [Finding("r", "a.py", 1, 1, "x", fix_applied=True), Finding("r", "a.py", 2, 1, "y")]
        change = [Change("a.py", b"1", b"2")]
        self.assertEqual(count_regressions(change, before, [Finding("r", "a.py", 2, 1, "y")]), {})
        self.assertIn("a.py", count_regressions(change, before, [Finding("r", "a.py", 1, 1, "x"), Finding("r", "a.py", 2, 1, "y")]))

    def test_rename_explains_every_change_of_area(self):
        changes = [Change("old.py", b"1", None), Change("new.py", None, b"1"), Change("user.py", b"1", b"2")]
        self.assertEqual(len(explained(changes, {"old.py": ["[names.file] nazwa"]})[0]), 3)
        self.assertEqual([change.path for change in explained(changes, {"user.py": ["r"]})[1]], ["old.py", "new.py"])


class EngineFixModeTests(support.Repository):
    """Tryb fix funkcji engine.run ogłasza i weryfikuje poprawki obszarów, a raport zawiera wykaz zmian."""

    def run_fix(self, area: FakeArea) -> engine.Report:
        """Uruchamia tryb fix z jednym obszarem zastępczym i bez obszaru testów."""
        with mock.patch.object(registry, "select", lambda names, scope: [area]), mock.patch.object(registry, "areas", lambda: {}):
            return engine.run(self.root, mode="fix", settings=self.settings)

    def test_report_lists_kept_fix(self):
        self.write("a.py", "def value():\n  return 1\n")
        report = self.run_fix(FakeArea("a.py", GOOD))
        self.assertEqual([(item["path"], item["status"]) for item in report.fixes], [("a.py", "verified")])
        self.assertIn("zachowanych po weryfikacji 1", report.summary())
        self.assertEqual(report.to_dict()["fixes"][0]["change"], "modified")

    def test_report_lists_reverted_fix(self):
        self.write("a.py", "def value():\n  return 1\n")
        report = self.run_fix(FakeArea("a.py", BROKEN))
        self.assertEqual([(item["path"], item["status"]) for item in report.fixes], [("a.py", "reverted")])
        self.assertEqual(self.read("a.py"), "def value():\n  return 1\n")
        self.assertFalse(report.passed)


class SnapshotTests(support.Repository):
    """Zapis stanu wyznacza treść sprzed obszaru także dla plików zmienionych i nieśledzonych."""

    def test_dirty_and_untracked_files(self):
        self.write("a.py", "1\n")
        self.write("a.py", "2\n", add=False)
        self.write("n.py", "3\n", add=False)
        snapshot = Snapshot.take(self.root)
        self.assertEqual(snapshot.before("a.py"), b"2\n")
        self.assertEqual(snapshot.before("n.py"), b"3\n")
        self.assertIsNone(snapshot.before("missing.py"))


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
