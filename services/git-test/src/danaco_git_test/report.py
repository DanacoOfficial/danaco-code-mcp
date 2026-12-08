# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/report.py
# Responsibility:   Report of a run: summary counts, text and JSON rendering, exit decision.
# Dependencies:     danaco_git_test/finding.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Raport przebiegu: podsumowanie (liczby według statusów, reguł i poprawek), postać tekstowa i JSON oraz decyzja o powodzeniu."""
from __future__ import annotations

import json
from dataclasses import dataclass

from danaco_git_test import VERSION
from danaco_git_test.finding import FAIL, MISSING, OK, AreaResult


@dataclass
class Report:
    """Klasa Report zbiera wyniki obszarów jednego przebiegu."""

    root: str
    scope: str
    mode: str
    results: list[AreaResult]
    seconds: float

    @property
    def passed(self) -> bool:
        """Zwraca prawdę, gdy żaden krok nie jest niepowodzeniem (ustalenia niepoprawione albo brak programu)."""
        return not any(result.failed() for result in self.results)

    def succeeded(self, strict_missing: bool) -> bool:
        """Zwraca prawdę, gdy żaden krok nie ma statusu fail, a przy `strict_missing` także żaden nie ma statusu missing (brak programu liczy się jako błąd tylko w trybie ścisłym)."""
        return not any(result.status == FAIL or (result.status == MISSING and strict_missing) for result in self.results)

    def counts(self) -> tuple[int, int, dict[str, int]]:
        """Zwraca liczbę ustaleń do poprawy ręcznej, liczbę poprawionych automatycznie i liczby ustaleń do poprawy ręcznej według reguł."""
        manual: dict[str, int] = {}
        fixed = 0
        for result in self.results:
            for item in result.findings:
                if item.environment:
                    continue
                if item.fix_applied:
                    fixed += 1
                else:
                    manual[item.rule] = manual.get(item.rule, 0) + 1
        return sum(manual.values()), fixed, dict(sorted(manual.items(), key=lambda pair: (-pair[1], pair[0])))

    def summary(self) -> str:
        """Zwraca jednowierszowe podsumowanie: statusy, ustalenia według reguł, poprawki automatyczne i ręczne, czas."""
        status = {name: sum(1 for result in self.results if result.status == name) for name in ("ok", "fail", "missing", "unsupported", "skipped")}
        manual, fixed, by_rule = self.counts()
        text = f"weryfikacja {VERSION}: zakres {self.scope}, tryb {self.mode}, {status['ok']} zaliczonych, {status['fail']} niezaliczonych, {status['missing']} z błędem braku programu"
        if manual or fixed:
            text += f", ustaleń {manual} ({', '.join(f'{rule}={number}' for rule, number in list(by_rule.items())[:8])}), poprawionych automatycznie {fixed}, do poprawy ręcznej {manual}"
        return text + f", czas {self.seconds:.1f} s"

    def render_text(self, limit: int = 25) -> str:
        """Zwraca raport tekstowy: wiersz na krok i do limit ustaleń na krok, na końcu podsumowanie."""
        lines = []
        for result in self.results:
            lines.append(f"{result.status:8} {result.area}: {result.name} ({result.seconds:.1f} s)")
            lines.extend("         " + line for line in result.detail[:limit])
            if len(result.detail) > limit:
                lines.append(f"         … oraz {len(result.detail) - limit} kolejnych")
        lines.append(self.summary())
        return "\n".join(lines)

    def to_dict(self) -> dict:
        """Zwraca raport jako słownik: wersja, zakres, tryb, wynik, liczby, kroki z ustaleniami (pola rule, path, line, column, message, expected, fix_applied)."""
        manual, fixed, by_rule = self.counts()
        return {"version": VERSION, "root": self.root, "scope": self.scope, "mode": self.mode, "seconds": round(self.seconds, 2), "passed": self.passed,
                "findings_total": manual, "fixed_total": fixed, "by_rule": by_rule, "results": [result.to_dict() for result in self.results]}

    def render_json(self) -> str:
        """Zwraca raport jako tekst JSON."""
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=2)

    def render(self, fmt: str) -> str:
        """Zwraca raport w formacie text albo json."""
        return self.render_json() if fmt == "json" else self.render_text()


__all__ = ["MISSING", "OK", "Report"]

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
