# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           packages/core/tests/test_cache.py
# Responsibility:   Testy cache.py.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy cache.py: etag, odpowiedź „bez zmian” (unchanged_since), LRU pamięci i dysku, migawki kursora."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from danaco_core import cache


class EtagTests(unittest.TestCase):
    def test_etag_is_sha256_prefix_of_configured_length(self):
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_ETAG_LEN": "12"}):
            value = cache.etag("treść")
        self.assertEqual(len(value), 12)
        self.assertEqual(value, cache.etag(b"tre\xc5\x9b\xc4\x87"))
        self.assertEqual(cache.etag("a", 6), cache.etag("a")[:6])
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_ETAG_LEN": "20"}):
            self.assertEqual(len(cache.etag("a")), 20)

    def test_etag_of_structure_is_deterministic(self):
        self.assertEqual(cache.etag({"b": 1, "a": [1, 2]}), cache.etag({"a": [1, 2], "b": 1}))
        self.assertNotEqual(cache.etag({"a": 1}), cache.etag({"a": 2}))

    def test_unchanged_since_matching_etag_means_no_content(self):
        current = cache.etag("zawartość")
        self.assertTrue(cache.is_unchanged(current, current))
        self.assertTrue(cache.is_unchanged(f" {current} ", current))
        self.assertFalse(cache.is_unchanged(cache.etag("inna"), current))
        for empty in (None, "", "  ", 5):
            self.assertFalse(cache.is_unchanged(empty, current))

    def test_invalid_etag_length_variable_falls_back(self):
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_ETAG_LEN": "abc"}):
            self.assertEqual(len(cache.etag("x")), 12)


class ContentCacheTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_memory_lru_evicts_oldest(self):
        store = cache.ContentCache(memory_bytes=10, directory="")
        store.put("a", "12345")
        store.put("b", "12345")
        store.get("a")
        store.put("c", "12345")
        self.assertEqual((store.get("a"), store.get("b"), store.get("c")), ("12345", None, "12345"))

    def test_validator_mismatch_invalidates_entry(self):
        store = cache.ContentCache(directory=self.dir)
        store.put("k", "wartość", ("path", 1, 100, 7))
        self.assertEqual(store.get("k", ("path", 1, 100, 7)), "wartość")
        self.assertIsNone(store.get("k", ("path", 1, 101, 7)))

    def test_disk_level_survives_new_instance_and_is_private(self):
        first = cache.ContentCache(directory=self.dir)
        first.put("k", "z dysku", ("v",))
        second = cache.ContentCache(directory=self.dir)
        self.assertEqual(second.get("k", ("v",)), "z dysku")
        self.assertIsNone(second.get("k", ("inny",)))
        files = list(Path(self.dir).glob("*.json"))
        self.assertEqual(len(files), 1)
        self.assertEqual(files[0].stat().st_mode & 0o777, 0o600)

    def test_disk_limit_removes_oldest(self):
        store = cache.ContentCache(directory=self.dir, disk_bytes=600)
        for index in range(6):
            store.put(f"k{index}", "x" * 150)
            os.utime(next(iter(sorted(Path(self.dir).glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True))), (index, index))
        total = sum(p.stat().st_size for p in Path(self.dir).glob("*.json"))
        self.assertLessEqual(total, 600)

    def test_file_validator(self):
        path = Path(self.dir) / "f.txt"
        self.assertEqual(cache.file_validator(str(path)), ())
        path.write_text("a", encoding="utf-8")
        first = cache.file_validator(str(path))
        path.write_text("ab", encoding="utf-8")
        self.assertNotEqual(first, cache.file_validator(str(path)))


class SnapshotTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.store = cache.SnapshotStore(ttl_s=300, max_snapshots=2, directory=self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_paging_through_snapshot_without_drift(self):
        items = list(range(7))
        cursor = self.store.put(items, session="s1")
        page, nxt, total = self.store.page(cursor, 3, "s1")
        self.assertEqual((page, total), ([0, 1, 2], 7))
        items.append(99)  # Zmiana źródła nie wpływa na migawkę.
        page, nxt, _ = self.store.page(nxt, 3, "s1")
        self.assertEqual(page, [3, 4, 5])
        page, nxt, _ = self.store.page(nxt, 3, "s1")
        self.assertEqual((page, nxt), ([6], None))

    def test_same_cursor_is_repeatable(self):
        cursor = self.store.put(list("abcdef"))
        self.assertEqual(self.store.page(cursor, 2)[0], self.store.page(cursor, 2)[0])

    def test_expired_cursor_raises_cursor_expired(self):
        cursor = self.store.put([1, 2, 3])
        with mock.patch.object(cache.time, "time", return_value=10**10), self.assertRaises(cache.CursorExpired) as caught:
            self.store.page(cursor, 1)
        self.assertEqual(caught.exception.code, "cursor_expired")

    def test_unknown_and_malformed_cursors_and_other_session(self):
        for bad in ("brak.0", "../../etc/passwd", "", None):
            with self.subTest(cursor=bad), self.assertRaises(cache.CursorExpired):
                self.store.page(bad, 1)  # type: ignore[arg-type]
        cursor = self.store.put([1], session="s1")
        with self.assertRaises(cache.CursorExpired):
            self.store.page(cursor, 1, "s2")

    def test_snapshot_limit_evicts_oldest_from_memory_and_disk(self):
        first = self.store.put([1])
        self.store.put([2])
        self.store.put([3])
        self.assertEqual(len(self.store._items), 2)
        self.assertEqual(len(list(Path(self.tmp.name).glob("*.json"))), 2)
        with self.assertRaises(cache.CursorExpired):
            self.store.page(first, 1)

    def test_expired_snapshot_files_are_removed_from_disk(self):
        old = self.store.put([1])
        path = Path(self.tmp.name) / f"{old.split('.')[0]}.json"
        os.utime(path, (1, 1))
        self.store.put([2])
        self.assertFalse(path.exists())

if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
