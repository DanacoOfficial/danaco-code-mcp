# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/cron/tests/test_schedule.py
# Responsibility:   Testy harmonogramu.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy harmonogramu: interwały, wyrażenia cron, kolejny termin, wygaśnięcie."""
from __future__ import annotations

import datetime
import unittest

import cron_helpers  # noqa: F401
from danaco_cron import schedule

NOW = datetime.datetime(2026, 11, 8, 20, 31, 45)


class ParseTests(unittest.TestCase):
    def test_intervals(self) -> None:
        self.assertEqual(schedule.parse("every 10m").interval_s, 600)
        self.assertEqual(schedule.parse("90s").interval_s, 90)
        self.assertEqual(schedule.parse("co 2h").interval_s, 7200)
        self.assertEqual(schedule.parse("1d").interval_s, 86400)

    def test_interval_bounds(self) -> None:
        for text in ("every 5s", "every 400d"):
            with self.assertRaises(schedule.ScheduleError):
                schedule.parse(text)

    def test_cron_fields(self) -> None:
        parsed = schedule.parse("*/15 8-10 1,15 jan-mar mon-fri")
        self.assertEqual(parsed.minutes, frozenset({0, 15, 30, 45}))
        self.assertEqual(parsed.hours, frozenset({8, 9, 10}))
        self.assertEqual(parsed.days, frozenset({1, 15}))
        self.assertEqual(parsed.months, frozenset({1, 2, 3}))
        self.assertEqual(parsed.weekdays, frozenset({1, 2, 3, 4, 5}))

    def test_sunday_seven_and_step_from_value(self) -> None:
        self.assertEqual(schedule.parse("5/20 * * * 7").minutes, frozenset({5, 25, 45}))
        self.assertEqual(schedule.parse("0 0 * * 7").weekdays, frozenset({0}))

    def test_invalid(self) -> None:
        for text in ("", "   ", "* * * *", "61 * * * *", "a * * * *", "*/0 * * * *", "5-1 * * * *", "*/x * * * *", "1,,2 * * * *", None):
            with self.subTest(text=text), self.assertRaises(schedule.ScheduleError):
                schedule.parse(text)  # type: ignore[arg-type]


class NextTests(unittest.TestCase):
    def test_interval(self) -> None:
        self.assertEqual(schedule.parse("every 10m").next_after(NOW), NOW + datetime.timedelta(minutes=10))

    def test_every_minute(self) -> None:
        self.assertEqual(schedule.parse("* * * * *").next_after(NOW), datetime.datetime(2026, 11, 8, 20, 32))

    def test_next_hour_and_day(self) -> None:
        self.assertEqual(schedule.parse("0 22 * * *").next_after(NOW), datetime.datetime(2026, 11, 8, 22, 0))
        self.assertEqual(schedule.parse("0 8 * * *").next_after(NOW), datetime.datetime(2026, 11, 9, 8, 0))

    def test_strictly_after(self) -> None:
        exact = datetime.datetime(2026, 11, 8, 22, 0)
        self.assertEqual(schedule.parse("0 22 * * *").next_after(exact), datetime.datetime(2026, 11, 9, 22, 0))

    def test_weekday(self) -> None:
        self.assertEqual(schedule.parse("30 9 * * mon").next_after(NOW), datetime.datetime(2026, 11, 9, 9, 30))

    def test_day_or_weekday_when_both_restricted(self) -> None:
        parsed = schedule.parse("0 12 10 * mon")
        self.assertEqual(parsed.next_after(NOW), datetime.datetime(2026, 11, 9, 12, 0))

    def test_month_rollover(self) -> None:
        self.assertEqual(schedule.parse("0 0 1 jan *").next_after(NOW), datetime.datetime(2027, 1, 1, 0, 0))

    def test_no_date(self) -> None:
        with self.assertRaises(schedule.ScheduleError):
            schedule.parse("0 0 31 feb *").next_after(NOW)


class ExpiryTests(unittest.TestCase):
    def test_relative(self) -> None:
        self.assertEqual(schedule.parse_expiry("+2h", NOW), NOW + datetime.timedelta(hours=2))
        self.assertEqual(schedule.parse_expiry("30m", NOW), NOW + datetime.timedelta(minutes=30))

    def test_iso(self) -> None:
        self.assertEqual(schedule.parse_expiry("2026-12-01T10:00:00", NOW), datetime.datetime(2026, 12, 1, 10, 0))
        zoned = schedule.parse_expiry("2099-01-01T00:00:00+00:00", NOW)
        self.assertIsNone(zoned.tzinfo)

    def test_invalid_and_past(self) -> None:
        for text in ("jutro", "2020-01-01T00:00:00"):
            with self.subTest(text=text), self.assertRaises(schedule.ScheduleError):
                schedule.parse_expiry(text, NOW)


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
