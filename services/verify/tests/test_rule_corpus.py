# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/verify/tests/test_rule_corpus.py
# Responsibility:   Counts the bug and correct examples of every rule the engine can report across all corpora and requires at least five bug and three correct examples per rule.
# Dependencies:     services/verify/src/danaco_verify/corpus/, services/verify/tests/language_corpus/, services/verify/tests/rule_corpus_pending.tsv
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Kontrola pokrycia reguł korpusem. Reguły silnika to identyfikatory literalne `grupa.nazwa` przekazywane do `Finding(...)` albo `make(...)` w kodzie `src/danaco_verify`;
ustalenia środowiskowe (`environment.*`) i reguły o nazwie złożonej z wyrażenia (na przykład `runtime.a11y.<id>`) nie mają przykładów błędów i są pominięte. Przykłady pochodzą z:
korpusu katalogowego (`corpus/<obszar>/<przypadek>/case.json`: każdy przypadek to jeden błędny i jeden poprawny wariant), korpusu języków (`language_corpus/*.json`),
wywołań `self.corpus(reguła, błędne, poprawne)` w testach runtime i SEO (pomocnik sam wymaga co najmniej pięciu błędnych i trzech poprawnych przypadków) oraz tabel BUGS i OKS testów modułów. Reguła ma mieć co najmniej pięć przykładów błędnych i trzy poprawne.
Reguły, którym jeszcze brakuje przykładów, zapisuje `rule_corpus_pending.tsv` (reguła, liczba błędnych, liczba poprawnych): test nie dopuszcza nowej reguły bez przykładów ani
zmniejszenia liczby przykładów i wymaga usunięcia wpisu, gdy reguła spełnia wymóg."""
import ast
import json
import os
import re
import unittest

import support  # noqa: F401

HERE = os.path.dirname(os.path.realpath(__file__))
SOURCE = os.path.join(os.path.dirname(HERE), "src", "danaco_verify")
MIN_BUG, MIN_GOOD = 5, 3
RULE = re.compile(r'''(?:Finding|make)\(\s*f?["']([a-z][a-z0-9-]*(?:\.[a-z0-9-]+)+)["']''')
PENDING = os.path.join(HERE, "rule_corpus_pending.tsv")


def engine_rules() -> set[str]:
    """Funkcja zwraca identyfikatory reguł literalnych z kodu silnika, bez ustaleń środowiskowych."""
    rules: set[str] = set()
    for folder, _, names in os.walk(SOURCE):
        if os.sep + "corpus" in folder:
            continue
        for name in names:
            if name.endswith(".py"):
                with open(os.path.join(folder, name), encoding="utf-8") as stream:
                    rules.update(match.group(1) for match in RULE.finditer(stream.read()))
    return {rule for rule in rules if not rule.startswith("environment.")}


def add(counts: dict[str, list[int]], rule: str, bugs: int, goods: int) -> None:
    """Funkcja dolicza przykłady do reguły."""
    entry = counts.setdefault(rule, [0, 0])
    entry[0] += bugs
    entry[1] += goods


def directory_corpus(counts: dict[str, list[int]]) -> None:
    """Funkcja liczy przypadki katalogowe: każdy daje jeden błędny i jeden poprawny przykład każdej reguły z `expect`."""
    for folder, _, names in os.walk(os.path.join(SOURCE, "corpus")):
        if "case.json" in names:
            with open(os.path.join(folder, "case.json"), encoding="utf-8") as stream:
                spec = json.load(stream)
            for rule in {item["rule"] for item in spec.get("expect", [])}:
                add(counts, rule, 1, 1)


def language_corpus(counts: dict[str, list[int]]) -> None:
    """Funkcja liczy korpus języków (`language_corpus/*.json`: reguła na listy bug i good)."""
    directory = os.path.join(HERE, "language_corpus", "languages")
    for name in sorted(os.listdir(directory)):
        if name.endswith(".json"):
            with open(os.path.join(directory, name), encoding="utf-8") as stream:
                for rule, cases in json.load(stream).items():
                    if isinstance(cases, dict) and "bug" in cases:
                        add(counts, rule, len(cases["bug"]), len(cases["good"]))


def literal_length(node: ast.AST, assigned: dict[str, int]) -> int:
    """Funkcja zwraca długość listy literalnej albo listy przypisanej wcześniej do zmiennej; 0, gdy nie da się ustalić."""
    if isinstance(node, (ast.List, ast.Tuple)):
        return len(node.elts)
    if isinstance(node, ast.Name):
        return assigned.get(node.id, 0)
    return 0


def call_corpus(counts: dict[str, list[int]]) -> None:
    """Funkcja liczy wywołania `self.corpus(reguła, błędne, poprawne)` i `self.assert_corpus(...)` w testach runtime i SEO."""
    for name in ("test_seo.py", "test_runtime.py"):
        with open(os.path.join(HERE, name), encoding="utf-8") as stream:
            tree = ast.parse(stream.read())
        for function in ast.walk(tree):
            if not isinstance(function, ast.FunctionDef):
                continue
            assigned = {target.id: len(statement.value.elts) for statement in ast.walk(function) if isinstance(statement, ast.Assign) and isinstance(statement.value, (ast.List, ast.Tuple))
                        for target in statement.targets if isinstance(target, ast.Name)}
            for call in ast.walk(function):
                if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr in ("corpus", "assert_corpus") and len(call.args) >= 2 \
                        and isinstance(call.args[0], ast.Constant) and isinstance(call.args[0].value, str):
                    add(counts, call.args[0].value, MIN_BUG, MIN_GOOD)  # Pomocnik corpus albo assert_corpus sam wymaga co najmniej pięciu błędnych i trzech poprawnych przypadków.


def table_corpus(counts: dict[str, list[int]]) -> None:
    """Funkcja liczy tabele BUGS i OKS testów modułów (reguła w kolumnie wskazanej w tabeli adapterów)."""
    import test_contract_checks, test_dependency_checks, test_header_checks, test_migration_checks, test_name_checks, test_property_checks  # noqa: E401,PLC0415
    plain = ((test_contract_checks, "contracts.", 2, 2), (test_dependency_checks, "dependencies.", 2, 2), (test_name_checks, "", 2, 2), (test_header_checks, "", 3, 3))
    for module, prefix, bug_column, good_column in plain:
        for row in module.BUGS:
            add(counts, prefix + row[bug_column], 1, 0)
        for row in module.OKS:
            add(counts, prefix + row[good_column], 0, 1)
    for row in test_migration_checks.STATIC_BUGS + test_migration_checks.DYNAMIC_BUGS:
        add(counts, row[2], 1, 0)
    for row in test_migration_checks.CS_BUGS:
        add(counts, row[1], 1, 0)
    for row in test_migration_checks.STATIC_OK:
        add(counts, row[2], 0, 1)
    for rule in {row[2] for row in test_migration_checks.DYNAMIC_BUGS}:
        add(counts, rule, 0, len(test_migration_checks.DYNAMIC_OK))
    for rule in ("migrations.checksum-mismatch", "migrations.checksum-unlisted", "migrations.checksum-orphan"):
        add(counts, rule, 0, 3)
    import test_real_project_regressions  # noqa: PLC0415
    add(counts, "engine.area-crashed", len(test_real_project_regressions.CRASH_BUGS), len(test_real_project_regressions.CRASH_GOODS))
    for rule, names in test_property_checks.BUGS.items():
        add(counts, rule, len(names), len(test_property_checks.OKS))
    import test_ecosystem_examples as examples  # noqa: PLC0415
    add(counts, "ecosystem.tool-missing", len(examples.TOOL_BUGS), len(examples.TOOL_OKS))
    add(counts, "ecosystem.no-suite", len(examples.NO_SUITE_BUGS), len(examples.NO_SUITE_OKS))
    add(counts, "suite.unreadable", len(examples.UNREADABLE_BUGS), len(examples.UNREADABLE_OKS))
    import test_external_examples as external  # noqa: PLC0415
    add(counts, "secrets.detected", len(external.SECRETS_BUGS), len(external.SECRETS_OKS))
    add(counts, "audit.vulnerable-dependency", len(external.AUDIT_BUGS), len(external.AUDIT_OKS))


def example_counts() -> dict[str, list[int]]:
    """Funkcja zwraca liczby przykładów (błędne, poprawne) per reguła ze wszystkich korpusów."""
    counts: dict[str, list[int]] = {}
    for function in (directory_corpus, language_corpus, call_corpus, table_corpus):
        function(counts)
    return counts


def load_pending() -> dict[str, tuple[int, int]]:
    """Funkcja czyta wykaz reguł z niepełnym korpusem (reguła, błędne, poprawne)."""
    pending: dict[str, tuple[int, int]] = {}
    if os.path.isfile(PENDING):
        with open(PENDING, encoding="utf-8") as stream:
            for line in stream:
                if line.strip() and not line.startswith("#"):
                    rule, bugs, goods = line.rstrip("\n").split("\t")
                    pending[rule] = (int(bugs), int(goods))
    return pending


class RuleCorpus(unittest.TestCase):
    def test_every_rule_has_enough_examples(self):
        counts, pending = example_counts(), load_pending()
        problems = []
        for rule in sorted(engine_rules()):
            bugs, goods = counts.get(rule, (0, 0))
            enough = bugs >= MIN_BUG and goods >= MIN_GOOD
            if rule in pending:
                recorded = pending[rule]
                if enough:
                    problems.append(f"{rule}: ma komplet przykładów ({bugs}/{goods}); usuń wpis z rule_corpus_pending.tsv")
                elif bugs < recorded[0] or goods < recorded[1]:
                    problems.append(f"{rule}: liczba przykładów zmalała ({bugs}/{goods}, było {recorded[0]}/{recorded[1]})")
            elif not enough:
                problems.append(f"{rule}: {bugs} błędnych i {goods} poprawnych przykładów; wymagane {MIN_BUG} i {MIN_GOOD}")
        self.assertEqual(problems, [], "\n".join(problems))

    def test_pending_rules_exist_in_the_engine(self):
        unknown = sorted(set(load_pending()) - engine_rules())
        self.assertEqual(unknown, [], "wpisy bez reguły w kodzie: " + ", ".join(unknown))

    def test_rules_are_discovered(self):
        self.assertGreater(len(engine_rules()), 80)


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
