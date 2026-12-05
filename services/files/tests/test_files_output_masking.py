# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/files/tests/test_files_output_masking.py
# Responsibility:   Wspólny filtr rdzenia maskujący poświadczenia w wynikach `Read`, `SearchContent`, `Bash`, `Jobs` i `danaco_web_fetch` (zapis `[ZAMASKOWANO.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Wspólny filtr rdzenia maskujący poświadczenia w wynikach `Read`, `SearchContent`, `Bash`, `Jobs`
i `danaco_web_fetch` (zapis `[ZAMASKOWANO: <rodzaj>]`, wpis w dzienniku bezpieczeństwa i w szczegółach zdarzenia)."""
from __future__ import annotations

import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock


from danaco_files import read_tools as files
from danaco_core import mcp_core as core
from danaco_core import mcp_guard
import test_files_mcp as files_base

PEM = "-----BEGIN OPENSSH PRIVATE KEY-----\nb3BlbnNzaC1rZXktdjEAAAAABG5vbmU\nQyNTUxOQAAACD\n-----END OPENSSH PRIVATE KEY-----"
GITHUB = "ghp_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3"
LONG_VALUE = "wartosc-poufna-1234567890"
SAMPLE = "\n".join([
    "przed", PEM, f"token: {GITHUB}", f"API_SECRET={LONG_VALUE}", f'DB_PASSWORD="{LONG_VALUE}"', "Authorization: Bearer abc.def.ghi1234567890",
    f"url=https://admin:{LONG_VALUE}@host.example/path", "mysql -uroot -pTajneHaslo123 baza", "curl --password hunter2hunter2 x",
    "curl -H 'X-Api-Key: abcdef1234567890' https://x", "po"])
NOT_SECRETS = ("DANACO_TOOLS_CORE_BUDGET_TOKENS=0", "MAX_TOKENS=4000", "SECRET_FILE=/etc/danaco/secret-file-with-long-path", "API_KEY=1234",
               "password = get_password_hash(user.password_value)", "api_key = settings.SERVICE_API_KEY_VALUE_HERE", "token = os.environ.get('NAME')",
               "Zwykły tekst o tokenach i hasłach, dostatecznie długi dla progu.", "SECRET_KEY_BASE: ${SECRET_KEY_BASE_FROM_VAULT}")


class MaskResultTests(unittest.TestCase):
    def test_every_kind_is_replaced_with_a_labelled_marker_and_reported(self):
        masked, kinds = mcp_guard.mask_result(SAMPLE)
        for secret in (PEM.split("\n")[1], GITHUB, LONG_VALUE, "abc.def.ghi1234567890", "TajneHaslo123", "hunter2hunter2", "abcdef1234567890"):
            self.assertNotIn(secret, masked)
        self.assertEqual(masked.split("\n")[0], "przed")
        self.assertEqual(masked.split("\n")[-1], "po")
        for kind in ("klucz prywatny", "token dostawcy", "wartość poświadczenia", "nagłówek autoryzacji", "dane w adresie URL",
                     "hasło w poleceniu", "nagłówek z kluczem"):
            self.assertIn(f"[ZAMASKOWANO: {kind}]", masked)
            self.assertIn(kind, kinds)

    def test_text_that_is_not_a_secret_stays_unchanged(self):
        for text in NOT_SECRETS:
            with self.subTest(text=text):
                self.assertEqual(mcp_guard.mask_result(text), (text, []))

    def test_empty_text(self):
        self.assertEqual(mcp_guard.mask_result(""), ("", []))

    def test_values_up_to_sixteen_characters_stay_in_results_but_are_masked_in_logs(self):
        text = "API_TOKEN=abcdefgh12345678"
        self.assertEqual(len(text.split("=")[1]), 16)
        self.assertEqual(mcp_guard.mask_result(text)[0], text)
        self.assertEqual(mcp_guard.mask_result("API_TOKEN=abcdefgh123456789")[1], ["wartość poświadczenia"])
        self.assertEqual(mcp_guard.mask(text), f"API_TOKEN={mcp_guard.MASK}")

    def test_polish_credential_names_are_recognised(self):
        masked, kinds = mcp_guard.mask_result(f"DB_HASLO={LONG_VALUE}\nKLUCZ_API=\"{LONG_VALUE}\"")
        self.assertNotIn(LONG_VALUE, masked)
        self.assertEqual(kinds, ["wartość poświadczenia"] * 2)

    def test_log_mask_keeps_the_previous_marker_and_covers_new_forms(self):
        self.assertEqual(mcp_guard.mask("mysql -uroot -pTajneHaslo123 baza"), f"mysql -uroot -p{mcp_guard.MASK} baza")
        self.assertEqual(mcp_guard.mask("https://u:TajneHaslo123@host/"), f"https://u:{mcp_guard.MASK}@host/")
        self.assertEqual(mcp_guard.mask("curl -H 'X-Api-Key: abcdef1234567890' x"), f"curl -H 'X-Api-Key: {mcp_guard.MASK}' x")
        self.assertEqual(mcp_guard.mask("mysql -p -uroot"), "mysql -p -uroot")


class ReadAndGrepMaskingTests(files_base.FilesCase):
    def setUp(self) -> None:
        super().setUp()
        self.path = self.put("settings.cfg", SAMPLE + "\n")
        self.audit = self.root / "audit.jsonl"

    def assert_masked(self, text: str) -> None:
        for secret in (GITHUB, LONG_VALUE, "TajneHaslo123", PEM.split("\n")[1]):
            self.assertNotIn(secret, text)
        self.assertIn("[ZAMASKOWANO: ", text)

    def test_read_masks_and_logs_kinds_without_values(self):
        result = self.ok("Read", {"file_path": self.path})
        self.assert_masked(core.strip_mark(result["content"][0]["text"]))
        self.assertNotIn(LONG_VALUE, json.dumps(result))
        events = [json.loads(line) for line in self.audit.read_text(encoding="utf-8").splitlines()]
        masked = [event for event in events if event.get("event") == "masked"]
        self.assertEqual(masked[-1]["tool"], "Read")
        self.assertIn("klucz prywatny", masked[-1]["kinds"])
        self.assertNotIn(LONG_VALUE, self.audit.read_text(encoding="utf-8"))

    def test_read_keeps_the_etag_of_the_real_content(self):
        first = self.ok("Read", {"file_path": self.path})
        again = self.ok("Read", {"file_path": self.path, "unchanged_since": first["structuredContent"]["etag"]})
        self.assertTrue(core.strip_mark(again["content"][0]["text"]).startswith("= "))

    def test_ordinary_file_is_not_changed_by_the_filter(self):
        path = self.put("code.py", "password = get_password_hash(user)\nAPI_KEY = os.environ['NAME']\n")
        self.assertEqual(self.body("Read", {"file_path": path}), "1\tpassword = get_password_hash(user)\n2\tAPI_KEY = os.environ['NAME']")

    @unittest.skipUnless(files_base.HAVE_RG, "rg niedostępny")
    def test_grep_content_masks_matching_lines(self):
        result = self.ok("SearchContent", {"pattern": "SECRET|PASSWORD|ghp_", "path": str(self.work), "output_mode": "content"})
        self.assertNotIn(LONG_VALUE, core.strip_mark(result["content"][0]["text"]))
        self.assertNotIn(GITHUB, core.strip_mark(result["content"][0]["text"]))
        self.assertIn("[ZAMASKOWANO: ", core.strip_mark(result["content"][0]["text"]))

    def test_glob_and_stat_are_not_filtered(self):
        self.assertIn("settings.cfg", self.body("SearchFile", {"pattern": "*.cfg", "path": str(self.work)}))


class CoreSwitchTests(files_base.FilesCase):
    def test_only_mask_results_set_to_zero_turns_the_filter_off(self):
        path = self.put("settings.cfg", f"API_SECRET={LONG_VALUE}\n")
        self.assertIn("[ZAMASKOWANO: ", self.body("Read", {"file_path": path}))
        with mock.patch.dict(os.environ, {"DANACO_CODE_CLI_TOOLS_CORE_ENABLED": "0"}):
            self.assertIn("[ZAMASKOWANO: ", self.body("Read", {"file_path": path}))
        with mock.patch.dict(os.environ, {"DANACO_TOOLS_CORE_MASK_RESULTS": "0"}):
            self.assertIn(LONG_VALUE, self.body("Read", {"file_path": path}))


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
