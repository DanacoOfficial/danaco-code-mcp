#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/tests/test_design_area.py
# Responsibility:   Corpus of the design area: tokens, contrast, components, brand book and the interface standard.
# Dependencies:     services/git-test/src/danaco_git_test/areas/design.py, services/git-test/src/danaco_git_test/design_tokens.py, services/git-test/tests/support.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Korpus obszaru `design`: repozytorium z plikami stylów, tokenów, komponentów i księgi znaku; program `danaco-interface-guard` zastępuje skrypt, który kończy się kodem 1 dla pliku
z napisem `BAD`. Każda tabela zawiera przypadki błędne i poprawne jednej reguły (przypadek to słownik: ścieżka na treść pliku)."""
import os
import subprocess
import unittest

import support
from danaco_git_test import design_tokens
from danaco_git_test.area import AreaContext
from danaco_git_test.areas.design import Design
from danaco_git_test.providers import LocalProvider, ProviderChain

TOKENS = '{\n  "color": {\n    "text": {"value": "#111111"},\n    "background": {"value": "#ffffff"}\n  }\n}\n'
USES_TOKENS = "p { color: var(--color-text); background: var(--color-background); }\n"
THEMED = ".card-a { color: var(--c); }\n"
GUARD_SCRIPT = "import sys\ntext = open(sys.argv[1]).read()\nif 'BAD' in text:\n    print('naruszenie')\n    sys.exit(1)\n"


def pairs(foreground: str, background: str, pair: str = '["color.text", "color.background"]') -> dict:
    """Funkcja zwraca plik tokenów z dwoma kolorami i jedną parą kontrastu."""
    return {"design/tokens/c.json": f'{{"color": {{"text": {{"value": "{foreground}"}}, "background": {{"value": "{background}"}}}}, "pairs": [{pair}]}}'}


LITERAL_BUGS = ({"a.css": "p { color: #fff; }\n"}, {"a.css": "p { background: rgb(1, 2, 3); }\n"}, {"a.scss": "p { border: 1px solid #12345678; }\n"},
                {"a.html": '<p style="color: #ff0000">x</p>\n'}, {"a.js": "el.style.background = hsl(10, 20%, 30%);\n"})
LITERAL_OKS = ({"a.css": ":root { --brand: #ff0000; }\np { color: var(--brand); }\n"}, {"a.html": '<a href="#add">x</a>\n'}, {"design/tokens/c.json": TOKENS})
UNDEFINED_BUGS = ({"a.css": "p { color: var(--missing); }\n"}, {"a.css": ".a { margin: var(--space-4); }\n"}, {"a.html": '<div style="color: var(--nope)">x</div>\n'},
                  {"design/tokens/c.json": TOKENS, "a.css": "p { color: var(--color-texts); }\n"}, {"a.js": "x.style.color = 'var(--ghost)';\n"})
UNDEFINED_OKS = ({"a.css": ":root { --a: 1px; }\np { margin: var(--a); }\n"}, {"design/tokens/c.json": TOKENS, "a.css": USES_TOKENS}, {"a.css": "p { color: var(--x, red); }\n"})
UNUSED_BUGS = ({"design/tokens/c.json": TOKENS}, {"design/tokens/c.json": TOKENS, "a.css": "p { color: var(--color-text); }\n"}, {"design/tokens/c.json": TOKENS, "a.css": "p { margin: 0; }\n"},
               {"design/tokens/a.json": TOKENS, "design/tokens/b.json": '{"space": {"s": {"value": "4px"}}}', "a.css": USES_TOKENS}, {"design/tokens/c.json": TOKENS, "a.css": "/* nic */\n"})
UNUSED_OKS = ({"design/tokens/c.json": TOKENS, "a.css": USES_TOKENS}, {"a.css": "p { margin: 0; }\n"}, {"design/tokens/c.json": TOKENS, "a.css": "p { color: var(--color-text, red); background: var(--color-background, white); }\n"})
CONTRAST_BUGS = (pairs("#777777", "#888888"), pairs("#ffffff", "#ffffff"), pairs("#aaaaaa", "#ffffff"), pairs("#111111", "#ffffff", '["color.text", "color.nope"]'),
                 pairs("#111111", "#ffffff", '["color.text"]'))
CONTRAST_OKS = (pairs("#000000", "#ffffff"), pairs("#111", "#fff"), pairs("rgb(0,0,0)", "#ffffff"))
INVALID_BUGS = ({"design/tokens/c.json": "{ not json"}, {"design/tokens/c.json": "[1, 2]"}, {"design/tokens/c.json": '{"a": {"value": ""}}'}, {"design/tokens/c.json": '{"a": {"value": ["x"]}}'},
                {"design/tokens/c.json": '{"a": {"b-c": {"value": "1"}}, "a-b": {"c": {"value": "2"}}}'})
INVALID_OKS = ({"design/tokens/c.json": TOKENS}, {"design/tokens/c.json": '{"pairs": []}'}, {"design/tokens/c.json": '{"space": {"s": {"value": "4px"}}}'})
NO_TOKENS_BUGS = ({"components/card/card.css": ".card-a { color: red; }\n"}, {"komponenty/panel/panel.css": ".panel-a { margin: 0; }\n"}, {"src/components/nav/nav.css": ".nav-a { padding: 1px; }\n"},
                  {"components/card/card.css": ""}, {"components/tab/tab.css": ".tab-a { margin: 1px; }\n", "components/tab/tab.js": "x"})
NO_TOKENS_OKS = ({"components/card/card.css": THEMED}, {"a.css": "p { margin: 0; }\n"}, {"komponenty/panel/panel.css": ".panel-a { margin: var(--s); }\n"})
NO_TEST_BUGS = ({"components/card/card.css": THEMED}, {"komponenty/panel/panel.css": ".panel-a { margin: var(--s); }\n", "komponenty/panel/panel.js": "x"}, {"src/components/nav/nav.css": ".nav-a { margin: var(--s); }\n"},
                {"components/card/card.css": THEMED, "tests/other.test.js": "x"}, {"components/card/card.css": THEMED, "components/card/README.md": "x"})
NO_TEST_OKS = ({"components/card/card.css": THEMED, "components/card/card.test.js": "x"}, {"components/card/card.css": THEMED, "tests/test_card.py": "x"}, {"a.css": "p { margin: 0; }\n"})
BRAND_BUGS = ({"design/brand/notes.txt": "x"}, {"design/brand/README.md": "x"}, {"design/brand/logo.svg": "<svg/>"}, {"design/brand/palette.json": "{}"}, {"design/brand/logo.png": "x"})
BRAND_OKS = ({"design/brand/README.md": "x", "design/brand/logo.svg": "<svg/>"}, {"design/brand/README.md": "x", "design/brand/logo-mono.svg": "<svg/>"}, {"a.css": "p { margin: 0; }\n"})
GUARD_BUGS = ({"components/card/card.css": "BAD"}, {"components/card/card.js": "BAD"}, {"komponenty/panel/panel.css": "BAD"}, {"components/a/a.css": "ok", "components/b/b.css": "BAD"},
              {"src/components/nav/nav.js": "BAD x"})
GUARD_OKS = ({"components/card/card.css": "fine"}, {"components/card/card.js": "fine"}, {"a.css": "BAD"})


class DesignCorpus(support.Repository):
    """Klasa DesignCorpus uruchamia obszar design na repozytorium z plikami tabeli przypadków."""

    def analyze(self, files: dict, script: str = GUARD_SCRIPT) -> list:
        """Metoda zapisuje pliki, buduje kontekst z zastępnikiem programu kontroli interfejsu i zwraca ustalenia obszaru."""
        for name, text in files.items():
            self.write(name, text)
        self.write("first.txt", "1\n")
        guard = os.path.join(self.directory.name, "guard.py")
        with open(guard, "w", encoding="utf-8") as stream:
            stream.write(script)
        names = subprocess.run(["git", "-C", self.root, "ls-files"], capture_output=True, text=True, check=True).stdout.split()
        configuration = {"areas": {"design": {"interface_guard_command": ["python3", guard]}}}
        context = AreaContext(self.root, "full", "check", names, configuration, self.settings, ProviderChain(LocalProvider()), self.directory.name, all_files=names)
        return Design().analyze(context)

    def check_bugs(self, rule: str, bugs: tuple) -> None:
        """Metoda sprawdza, że każdy przypadek błędny daje ustalenie reguły z miejscem i zaleceniem."""
        for files in bugs:
            found = [item for item in self.analyze(files) if item.rule == rule]
            self.assertTrue(found and all(item.path and item.line >= 1 and item.expected for item in found), (rule, files))
            self.setUp()

    def check_oks(self, rule: str, oks: tuple) -> None:
        """Metoda sprawdza, że żaden przypadek poprawny nie daje ustalenia reguły."""
        for files in oks:
            self.assertEqual([], [item for item in self.analyze(files) if item.rule == rule], (rule, files))
            self.setUp()

    def test_literal_colors_are_reported(self) -> None:
        self.check_bugs("design.literal-color", LITERAL_BUGS)

    def test_tokens_and_definitions_are_not_literal_colors(self) -> None:
        self.check_oks("design.literal-color", LITERAL_OKS)

    def test_undefined_variables_are_reported(self) -> None:
        self.check_bugs("design.token-undefined", UNDEFINED_BUGS)

    def test_defined_or_guarded_variables_are_not_reported(self) -> None:
        self.check_oks("design.token-undefined", UNDEFINED_OKS)

    def test_unused_tokens_are_reported(self) -> None:
        self.check_bugs("design.token-unused", UNUSED_BUGS)

    def test_used_tokens_are_not_reported(self) -> None:
        self.check_oks("design.token-unused", UNUSED_OKS)

    def test_low_contrast_and_broken_pairs_are_reported(self) -> None:
        self.check_bugs("design.contrast", CONTRAST_BUGS)

    def test_sufficient_contrast_is_not_reported(self) -> None:
        self.check_oks("design.contrast", CONTRAST_OKS)

    def test_broken_token_files_are_reported(self) -> None:
        self.check_bugs("design.tokens-invalid", INVALID_BUGS)

    def test_valid_token_files_are_not_reported(self) -> None:
        self.check_oks("design.tokens-invalid", INVALID_OKS)

    def test_components_without_tokens_are_reported(self) -> None:
        self.check_bugs("design.component-without-tokens", NO_TOKENS_BUGS)

    def test_components_with_tokens_are_not_reported(self) -> None:
        self.check_oks("design.component-without-tokens", NO_TOKENS_OKS)

    def test_components_without_tests_are_reported(self) -> None:
        self.check_bugs("design.component-without-test", NO_TEST_BUGS)

    def test_components_with_tests_are_not_reported(self) -> None:
        self.check_oks("design.component-without-test", NO_TEST_OKS)

    def test_incomplete_brand_book_is_reported(self) -> None:
        self.check_bugs("design.brand-incomplete", BRAND_BUGS)

    def test_complete_or_absent_brand_book_is_not_reported(self) -> None:
        self.check_oks("design.brand-incomplete", BRAND_OKS)

    def test_interface_guard_violations_are_reported(self) -> None:
        self.check_bugs("design.interface-standard", GUARD_BUGS)

    def test_clean_components_pass_the_interface_guard(self) -> None:
        self.check_oks("design.interface-standard", GUARD_OKS)

    def test_guard_failure_is_environmental_not_a_pass(self) -> None:
        found = self.analyze({"components/card/card.css": "x"}, script="import sys\nsys.exit(2)\n")
        self.assertEqual(["environment.interface-guard-failed"], [item.rule for item in found if item.rule.startswith("environment.")])

    def test_repository_without_design_files_has_nothing_to_check(self) -> None:
        self.assertEqual([], self.analyze({}))


class TokenHelpers(unittest.TestCase):
    """Klasa TokenHelpers sprawdza spłaszczanie tokenów, odwołania i kontrast WCAG."""

    def test_flatten_builds_dotted_names_and_variables(self) -> None:
        flat = design_tokens.flatten({"color": {"text": {"value": "#111"}}, "space": {"s": {"value": "4px"}}})
        self.assertEqual({"color.text": "#111", "space.s": "4px"}, flat)
        self.assertEqual("--color-text", design_tokens.variable("color.text"))

    def test_references_distinguish_guarded_uses(self) -> None:
        text = "a { color: var(--a); margin: var(--b, 1px); }"
        self.assertEqual({"--a", "--b"}, design_tokens.references(text))
        self.assertEqual({"--a"}, design_tokens.references(text, unguarded=True))

    def test_contrast_of_black_on_white_is_the_maximum(self) -> None:
        self.assertAlmostEqual(21.0, design_tokens.contrast((0, 0, 0), (255, 255, 255)), places=2)
        self.assertEqual((17, 17, 17), design_tokens.rgb("#111"))
        self.assertIsNone(design_tokens.rgb("rgb(0,0,0)"))


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
