# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/cron/src/danaco_cron/schedule.py
# Responsibility:   Harmonogram.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Harmonogram: wyrażenie cron 5-polowe albo interwał (`every 10m`) oraz obliczanie kolejnego terminu uruchomienia."""
from __future__ import annotations

import datetime
import re
from dataclasses import dataclass

MIN_INTERVAL_S = 30
MAX_INTERVAL_S = 366 * 86400
_UNITS = {"s": 1, "m": 60, "h": 3600, "d": 86400}
_INTERVAL = re.compile(r"^(?:every\s+|co\s+)?(\d+)\s*([smhd])$", re.IGNORECASE)
_DURATION = re.compile(r"^\+?(\d+)\s*([smhd])$", re.IGNORECASE)
_MONTHS = {name: index for index, name in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1)}
_WEEKDAYS = {name: index for index, name in enumerate(("sun", "mon", "tue", "wed", "thu", "fri", "sat"))}
_RANGES = ((0, 59), (0, 23), (1, 31), (1, 12), (0, 7))
_SEARCH_DAYS = 366 * 5


class ScheduleError(ValueError):
    """Wyjątek oznacza nieprawidłowy harmonogram."""


@dataclass(frozen=True)
class Schedule:
    """Klasa opisuje harmonogram: `interval_s` większe od 0 oznacza interwał, w przeciwnym razie pięć zbiorów pól cron."""

    text: str
    interval_s: int = 0
    minutes: frozenset[int] = frozenset()
    hours: frozenset[int] = frozenset()
    days: frozenset[int] = frozenset()
    months: frozenset[int] = frozenset()
    weekdays: frozenset[int] = frozenset()
    days_any: bool = True
    weekdays_any: bool = True

    def next_after(self, moment: datetime.datetime) -> datetime.datetime:
        """Zwraca pierwszy termin ściśle po `moment` (czas lokalny bez strefy)."""
        if self.interval_s:
            return moment + datetime.timedelta(seconds=self.interval_s)
        start = moment.replace(second=0, microsecond=0) + datetime.timedelta(minutes=1)
        for offset in range(_SEARCH_DAYS):
            day = (start + datetime.timedelta(days=offset)).date()
            if not self._day_matches(day):
                continue
            for hour in sorted(self.hours):
                for minute in sorted(self.minutes):
                    candidate = datetime.datetime.combine(day, datetime.time(hour, minute))
                    if candidate >= start:
                        return candidate
        raise ScheduleError("Harmonogram nie ma terminu w ciągu pięciu lat.")

    def _day_matches(self, day: datetime.date) -> bool:
        if day.month not in self.months:
            return False
        by_day = day.day in self.days
        by_weekday = (day.isoweekday() % 7) in self.weekdays
        if self.days_any or self.weekdays_any:
            return by_day and by_weekday
        return by_day or by_weekday


def _number(token: str, names: dict[str, int], low: int, high: int) -> int:
    if token.lower() in names:
        value = names[token.lower()]
    elif token.isascii() and token.isdigit():
        value = int(token)
    else:
        raise ScheduleError(f"Nieprawidłowa wartość pola cron: {token!r}.")
    if not low <= value <= high:
        raise ScheduleError(f"Wartość {value} poza zakresem {low}–{high}.")
    return value


def _field(text: str, low: int, high: int, names: dict[str, int]) -> frozenset[int]:
    values: set[int] = set()
    for part in text.split(","):
        base, slash, step_text = part.partition("/")
        if slash and not (step_text.isascii() and step_text.isdigit()):
            raise ScheduleError(f"Nieprawidłowy krok: {part!r}.")
        step = int(step_text) if slash else 1
        if step < 1:
            raise ScheduleError("Krok musi być dodatni.")
        if base == "*":
            first, last = low, high
        elif "-" in base:
            left, right = base.split("-", 1)
            first, last = _number(left, names, low, high), _number(right, names, low, high)
            if first > last:
                raise ScheduleError(f"Zakres odwrócony: {base!r}.")
        else:
            first = _number(base, names, low, high)
            last = high if slash else first
        values.update(range(first, last + 1, step))
    return frozenset(values)


def parse(text: str) -> Schedule:
    """Parsuje interwał (`every 10m`, `30s`, `2h`, `1d`) albo wyrażenie cron `m h dom mon dow`."""
    if not isinstance(text, str) or not text.strip():
        raise ScheduleError("Harmonogram jest wymagany.")
    value = " ".join(text.split())
    match = _INTERVAL.match(value)
    if match:
        seconds = int(match.group(1)) * _UNITS[match.group(2).lower()]
        if not MIN_INTERVAL_S <= seconds <= MAX_INTERVAL_S:
            raise ScheduleError(f"Interwał musi mieścić się w zakresie {MIN_INTERVAL_S} s – {MAX_INTERVAL_S // 86400} dni.")
        return Schedule(value, interval_s=seconds)
    fields = value.split(" ")
    if len(fields) != 5:
        raise ScheduleError("Wyrażenie cron musi mieć pięć pól (minuta godzina dzień miesiąc dzień_tygodnia) albo być interwałem, np. every 10m.")
    minutes = _field(fields[0], *_RANGES[0], {})
    hours = _field(fields[1], *_RANGES[1], {})
    days = _field(fields[2], *_RANGES[2], {})
    months = _field(fields[3], *_RANGES[3], _MONTHS)
    weekdays = frozenset(day % 7 for day in _field(fields[4], *_RANGES[4], _WEEKDAYS))
    return Schedule(value, 0, minutes, hours, days, months, weekdays,
                    days_any=fields[2].startswith("*"), weekdays_any=fields[4].startswith("*"))


def parse_expiry(text: str, now: datetime.datetime) -> datetime.datetime:
    """Zwraca wygaśnięcie: czas względny (`+2h`, `30m`, `1d`) albo datę ISO 8601 (czas lokalny, gdy bez strefy)."""
    value = str(text).strip()
    match = _DURATION.match(value)
    if match:
        return now + datetime.timedelta(seconds=int(match.group(1)) * _UNITS[match.group(2).lower()])
    try:
        moment = datetime.datetime.fromisoformat(value)
    except ValueError:
        raise ScheduleError("Pole expires musi być czasem względnym (np. 2h) albo datą ISO 8601.") from None
    if moment.tzinfo is not None:
        moment = moment.astimezone().replace(tzinfo=None)
    if moment <= now:
        raise ScheduleError("Termin wygaśnięcia jest w przeszłości.")
    return moment

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
