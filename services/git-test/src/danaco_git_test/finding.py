# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/finding.py
# Responsibility:   Result model: a finding with the exact place and an area result with the status.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Model wyniku: ustalenie z dokładnym miejscem (plik, wiersz, kolumna), wyjaśnieniem, oczekiwaną wartością i statusem poprawki oraz wynik obszaru ze statusem."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

OK, FAIL, MISSING, UNSUPPORTED, SKIPPED = "ok", "fail", "missing", "unsupported", "skipped"
STATUSES = (OK, FAIL, MISSING, UNSUPPORTED, SKIPPED)
ENVIRONMENT_PREFIX = "environment."


@dataclass(frozen=True)
class Finding:
    """Klasa Finding opisuje jedno ustalenie: regułę, plik względem korzenia repozytorium, wiersz i kolumnę (od 1), wyjaśnienie i oczekiwaną wartość."""

    rule: str
    path: str
    line: int
    column: int
    message: str
    expected: str = ""
    area: str = ""
    ecosystem: str = ""
    fix_applied: bool = False
    reproduction: str = ""
    stack: tuple[str, ...] = field(default_factory=tuple)
    end_line: int = 0  # Ostatni wiersz funkcji albo klasy, której dotyczy ustalenie; 0 oznacza ustalenie jednego wiersza.
    machine: str = ""  # Wariant vm podaje maszynę (linux, windows-x64, windows-arm64, android); pusty napis oznacza ten serwer.

    def place(self) -> str:
        """Zwraca miejsce ustalenia: ścieżka:wiersz:kolumna."""
        if not self.line:
            return self.path
        return f"{self.path}:{self.line}:{self.column}" if self.column else f"{self.path}:{self.line}"

    def render(self) -> str:
        """Zwraca ustalenie w jednym wierszu: reguła, miejsce, wyjaśnienie, oczekiwana wartość i status poprawki."""
        text = f"[{self.rule}] {self.place()}" + (f" (maszyna {self.machine})" if self.machine else "") + f": {self.message}"
        text += f" Oczekiwane: {self.expected}" if self.expected else ""
        text += f" Odtworzenie: {self.reproduction}" if self.reproduction else ""
        return text + (" Poprawiono automatycznie." if self.fix_applied else "")

    def to_dict(self) -> dict:
        """Zwraca ustalenie jako słownik z polami rule, path, line, column, message, expected, fix_applied i polami dodatkowymi (end_line i machine tylko, gdy są ustawione)."""
        data = asdict(self)
        data["stack"] = list(self.stack)
        for name in ("end_line", "machine"):
            if not data[name]:
                del data[name]
        return data

    @property
    def environment(self) -> bool:
        """Zwraca prawdę dla ustalenia środowiskowego (brak zależności projektu): obszar jest wtedy niesprawdzony, a nie błędny."""
        return self.rule.startswith(ENVIRONMENT_PREFIX)


@dataclass
class AreaResult:
    """Klasa AreaResult opisuje wynik jednego kroku obszaru: status, czas, wiersze opisu i ustalenia."""

    area: str
    name: str
    status: str
    seconds: float = 0.0
    detail: list[str] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)

    def failed(self) -> bool:
        """Zwraca prawdę, gdy krok jest niepowodzeniem: ustalenia niepoprawione albo brak programu (jawny błąd z instrukcją)."""
        return self.status in (FAIL, MISSING)

    def to_dict(self) -> dict:
        """Zwraca wynik kroku jako słownik z ustaleniami."""
        return {"area": self.area, "name": self.name, "status": self.status, "seconds": round(self.seconds, 2), "detail": self.detail, "findings": [item.to_dict() for item in self.findings]}

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
