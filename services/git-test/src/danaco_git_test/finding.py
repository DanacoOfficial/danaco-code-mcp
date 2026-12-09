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

#: Poziomy ważności od najwyższego: blocker blokuje wydanie (niezaliczony test, awaria, podatność, konflikt), error to błąd kodu albo kontraktu,
#: warning to ryzyko do oceny, style to uwaga stylu i dokumentacji, environment to kontrola niewykonana z powodu środowiska.
BLOCKER, ERROR, WARNING, STYLE, ENVIRONMENT = "blocker", "error", "warning", "style", "environment"
SEVERITIES = (BLOCKER, ERROR, WARNING, STYLE, ENVIRONMENT)
MESSAGE_LIMIT = 2000

#: Przedrostki reguł według ważności; pierwszy pasujący przedrostek (sprawdzany od najdłuższego) wyznacza poziom, a reguła bez dopasowania ma poziom warning.
SEVERITY_PREFIXES: dict[str, str] = {
    ENVIRONMENT_PREFIX: ENVIRONMENT,
    "test.": BLOCKER, "properties.fuzz-crash": BLOCKER, "race.": BLOCKER, "secrets.": BLOCKER, "conflict.": BLOCKER,
    "audit.vulnerable-dependency": BLOCKER, "engine.area-crashed": BLOCKER, "engine.tool-failed": BLOCKER, "runtime.build-failed": BLOCKER,
    "python.syntax-error": BLOCKER, "migrations.up-failed": BLOCKER, "migrations.down-failed": BLOCKER, "migrations.checksum-mismatch": BLOCKER,
    "quality.failed": BLOCKER,
    "properties.": ERROR, "flaky.": ERROR, "migrations.": ERROR, "contracts.": ERROR, "python.": ERROR, "go.": ERROR, "rust.": ERROR, "rs.": ERROR,
    "cs.": ERROR, "kt.": ERROR, "sh.": ERROR, "sql.": ERROR, "ts.": ERROR, "runtime.": ERROR, "runtime-host.": ERROR, "dependencies.undeclared": ERROR,
    "dependencies.lockfile-mismatch": ERROR, "engine.": ERROR, "config.": ERROR, "staging.": ERROR, "design.tokens-invalid": ERROR,
    "headers.": STYLE, "comments.": STYLE, "names.": STYLE, "docs.": STYLE, "seo.": STYLE, "commits.": STYLE, "design.literal-color": STYLE,
    "design.token-unused": STYLE, "dead-code.": STYLE, "worktree.": WARNING,
    "fix.revert-conflict": ERROR, "fix.unexplained-change": ERROR, "fix.reverted": WARNING,
}
#: Ustalenia programów zewnętrznych mają regułę `program:poziom` albo `program:kod`; poziom programu wyznacza ważność.
TOOL_LEVELS = {"error": ERROR, "fatal": BLOCKER, "warning": WARNING, "note": STYLE, "info": STYLE, "style": STYLE, "convention": STYLE, "refactor": STYLE}


def severity_of(rule: str) -> str:
    """Funkcja zwraca poziom ważności reguły: według przedrostka z SEVERITY_PREFIXES (najdłuższy pasujący), dla reguł programów `program:poziom` według poziomu programu, a w pozostałych przypadkach warning."""
    for prefix in sorted(SEVERITY_PREFIXES, key=len, reverse=True):
        if rule.startswith(prefix):
            return SEVERITY_PREFIXES[prefix]
    if ":" in rule:
        level = rule.rsplit(":", 1)[1].strip().lower()
        if level in TOOL_LEVELS:
            return TOOL_LEVELS[level]
        return ERROR if level[:1] in ("e", "f") and level[1:].isdigit() else STYLE
    return WARNING


def shorten(text: str, limit: int = MESSAGE_LIMIT) -> str:
    """Funkcja skraca tekst dłuższy niż `limit` znaków: zostawia początek i koniec oraz podaje liczbę pominiętych znaków."""
    if len(text) <= limit:
        return text
    head, tail = text[:limit * 3 // 4], text[-(limit // 4 - 60):]
    return f"{head.rstrip()} … [pominięto {len(text) - len(head) - len(tail)} znaków] … {tail.lstrip()}"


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
    severity: str = ""  # Poziom ważności z SEVERITIES; pusty napis oznacza poziom wyznaczony z reguły (severity_of).

    def __post_init__(self) -> None:
        """Uzupełnia poziom ważności z reguły i skraca komunikat oraz oczekiwaną wartość do MESSAGE_LIMIT znaków."""
        if self.severity not in SEVERITIES:
            object.__setattr__(self, "severity", severity_of(self.rule))
        object.__setattr__(self, "message", shorten(str(self.message)))
        object.__setattr__(self, "expected", shorten(str(self.expected)))
        object.__setattr__(self, "reproduction", shorten(str(self.reproduction)))

    @property
    def blocking(self) -> bool:
        """Zwraca prawdę dla ustalenia blokującego wydanie (poziom blocker), którego nie poprawiono automatycznie."""
        return self.severity == BLOCKER and not self.fix_applied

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
