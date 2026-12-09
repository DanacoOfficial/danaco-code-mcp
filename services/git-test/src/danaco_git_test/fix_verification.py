# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/fix_verification.py
# Responsibility:   Verify every change of the fix mode at once: announce it with the diff and reason, check syntax and the area again, run the tests and revert a change that makes anything worse.
# Dependencies:     danaco_git_test/fix_changes.py, danaco_git_test/finding.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Weryfikacja poprawek trybu fix.

Każdy plik zmieniony przez obszar trafia do podglądu i dziennika w chwili wykrycia (zdarzenie `fix-applied`: plik, rodzaj zmiany, reguły i komunikaty
ustaleń z poprawką, różnica). Weryfikacja obszaru: składnia plików Python, JSON i TOML po zmianie nie może być gorsza niż przed nią, a ponowna kontrola
obszaru w trybie check nie może zgłosić w zmienionych plikach więcej ustaleń danej reguły niż przed poprawką (bez ustaleń poprawionych). Plik, który
nie przejdzie weryfikacji, wraca do treści sprzed poprawki (zdarzenie `fix-reverted`, ustalenie `fix.reverted` z powodem i cofniętą różnicą). Po wszystkich
obszarach z zachowanymi poprawkami program uruchamia testy; nowy niezaliczony test (zaliczony na treści sprzed poprawek) cofa wszystkie poprawki przebiegu.

Zmiana pliku bez ustalenia z poprawką (na przykład edycja użytkownika w trakcie przebiegu) daje ustalenie `fix.unexplained-change` i nie jest cofana;
cofnięcie, które zastałoby w pliku inną treść niż po poprawce, nie zapisuje niczego i daje ustalenie `fix.revert-conflict`."""
from __future__ import annotations

import dataclasses
from collections import Counter
from collections.abc import Callable

from danaco_git_test.finding import FAIL, OK, AreaResult, Finding
from danaco_git_test.fix_changes import Change, Snapshot, reapply, restore, syntax_error

Notify = Callable[[str, str, dict], None]
VERIFIED = "składnia i ponowna kontrola obszaru bez nowych ustaleń"
SUMMARY_NAME = "poprawki i ich weryfikacja"
DETAIL_DIFF_LINES = 40


def notifier(recorder) -> Notify:  # noqa: ANN001
    """Funkcja zwraca powiadamianie o zmianach: zdarzenie dziennika przebiegu `recorder` i wiersze podglądu postępu (tekst i początek różnicy); bez zapisu nic."""

    def emit(kind: str, text: str, data: dict) -> None:
        """Zapisuje zdarzenie rodzaju `kind` z danymi i pokazuje je w podglądzie w chwili wystąpienia."""
        if recorder is None:
            return
        recorder.log.event(kind, message=text, **data)
        if recorder.progress is not None:
            recorder.progress(text)
            for line in str(data.get("diff", "")).splitlines()[:DETAIL_DIFF_LINES]:
                recorder.progress("    " + line)
    return emit


def fixed_reasons(findings: list[Finding]) -> dict[str, list[str]]:
    """Funkcja zwraca powody poprawek według plików: reguła i komunikat każdego ustalenia z poprawką."""
    reasons: dict[str, list[str]] = {}
    for item in findings:
        if item.fix_applied:
            reasons.setdefault(item.path, []).append(f"[{item.rule}] {item.message}")
    return reasons


def explained(changes: list[Change], reasons: dict[str, list[str]]) -> tuple[list[Change], list[Change]]:
    """Funkcja dzieli zmiany na objaśnione ustaleniem z poprawką i pozostałe.

    Przy zmianie nazwy pliku (usunięty plik z ustaleniem z poprawką) wszystkie zmiany obszaru są objaśnione, bo obejmują też odwołania do nowej nazwy."""
    renamed = any(change.kind == "deleted" and change.path in reasons for change in changes)
    if renamed:
        return list(changes), []
    return [change for change in changes if change.path in reasons], [change for change in changes if change.path not in reasons]


def syntax_regressions(changes: list[Change]) -> dict[str, str]:
    """Funkcja zwraca pliki, których składnia po zmianie jest błędna, a przed zmianą była poprawna, z opisem błędu."""
    found = {}
    for change in changes:
        after = syntax_error(change.path, change.after)
        if after and not syntax_error(change.path, change.before):
            found[change.path] = f"po poprawce plik ma błąd składni ({after})"
    return found


def rule_counts(findings: list[Finding], paths: set[str], merged: bool, unfixed: bool) -> Counter:
    """Funkcja liczy ustalenia zmienionych plików według pary plik i reguła albo, przy `merged`, według samej reguły; pomija ustalenia środowiskowe, a przy `unfixed` także poprawione."""
    chosen = [item for item in findings if item.path in paths and not item.environment and not (unfixed and item.fix_applied)]
    return Counter(item.rule if merged else (item.path, item.rule) for item in chosen)


def count_regressions(changes: list[Change], before: list[Finding], after: list[Finding]) -> dict[str, str]:
    """Funkcja zwraca pliki, w których ponowna kontrola zgłasza więcej ustaleń reguły niż przed poprawką (bez ustaleń poprawionych), z opisem.

    Przy zmianie nazwy pliku liczby są sumowane po wszystkich zmienionych plikach, bo ustalenie przechodzi wtedy na nową ścieżkę."""
    paths = {change.path for change in changes}
    merged = any(change.kind != "modified" for change in changes)
    old, new = rule_counts(before, paths, merged, True), rule_counts(after, paths, merged, False)
    found: dict[str, str] = {}
    for name, count in new.items():
        if count > old.get(name, 0):
            rule = name if merged else name[1]
            text = f"po poprawce kontrola zgłasza regułę {rule} {count} razy, a przed poprawką {old.get(name, 0)} razy (bez ustaleń poprawionych)"
            found.update({path: text for path in (paths if merged else {name[0]})})
    return found


def failing_tests(findings: list[Finding]) -> set[str]:
    """Funkcja zwraca klucze niezaliczonych testów: plik i początek komunikatu z nazwą testu."""
    return {f"{item.path}: {item.message.split(':', 1)[0]}" for item in findings if item.rule.startswith("test.")}


def reverted_lines(detail: list[str], paths: set[str], reason: str) -> tuple[list[str], bool]:
    """Funkcja zamienia w opisie kroku poprawek werdykt `zachowana` plików `paths` na `cofnięta` z powodem; zwraca opis i informację, czy coś zamieniła."""
    kept, lines, changed = f"zachowana: {VERIFIED}", [], False
    for line in detail:
        if line.endswith(kept) and line.split(" (", 1)[0] in paths:
            line, changed = line[: -len(kept)] + f"cofnięta: {reason}", True
        lines.append(line)
    return lines, changed


def unfix(result: AreaResult, paths: set[str], reason: str = "") -> AreaResult:
    """Funkcja zwraca wynik obszaru, w którym ustalenia plików `paths` nie są już poprawione; krok z takim ustaleniem ma status fail.

    Opis kroku jest aktualizowany: wiersze ustaleń tracą dopisek o poprawce, a w kroku poprawek werdykt zachowania pliku zmienia się na cofnięcie z powodem `reason`."""
    findings = [dataclasses.replace(item, fix_applied=False) if item.fix_applied and item.path in paths else item for item in result.findings]
    renders = {old.render(): new.render() for old, new in zip(result.findings, findings) if old is not new}
    detail = [renders.get(line, line) for line in result.detail]
    status = FAIL if findings != result.findings and any(not item.environment and not item.fix_applied for item in findings) else result.status
    if reason and result.name == SUMMARY_NAME:
        detail, changed = reverted_lines(detail, paths, reason)
        status = FAIL if changed else status
    return AreaResult(result.area, result.name, status, result.seconds, detail, findings)


class FixVerifier:
    """Klasa FixVerifier weryfikuje poprawki obszarów trybu fix, ogłasza każdą zmianę w chwili wykrycia i cofa zmiany, które cokolwiek pogarszają."""

    def __init__(self, root: str, notify: Notify, config: dict) -> None:
        """Tworzy weryfikator repozytorium `root`; `notify(rodzaj, tekst, dane)` zapisuje zdarzenie w dzienniku i podglądzie przebiegu."""
        self.root, self.notify = root, notify
        self.kept: list[tuple[str, Change]] = []
        self.records: list[dict] = []
        self.verify_tests = bool((config.get("fix") or {}).get("verify_tests", True))

    def guard(self, area_id: str, run: Callable[[], list[AreaResult]], recheck: Callable[[], list[Finding]]) -> list[AreaResult]:
        """Wykonuje obszar w trybie fix, ogłasza i weryfikuje jego zmiany, cofa niezweryfikowane i dopisuje krok poprawek z opisem każdej zmiany."""
        snapshot = Snapshot.take(self.root)
        results = run()
        changes = snapshot.changes()
        if not changes:
            return results
        findings = [item for result in results for item in result.findings]
        reasons = fixed_reasons(findings)
        fixes, others = explained(changes, reasons)
        for change in fixes:
            self._announce(area_id, change, reasons.get(change.path, ["zmiana powiązana ze zmianą nazwy pliku"]))
        extra = [self._unexplained(area_id, change) for change in others]
        reverted, revert_findings = self._verify(area_id, fixes, findings, recheck)
        results = [unfix(result, set(reverted)) for result in results]
        return results + [self._summary(area_id, fixes, reverted, revert_findings + extra)]

    def _announce(self, area_id: str, change: Change, reasons: list[str]) -> None:
        """Ogłasza zmianę pliku: zdarzenie `fix-applied` z różnicą i powodem oraz zapis do wykazu poprawek przebiegu."""
        reason = "; ".join(reasons)[:600]
        record = {"area": area_id, "path": change.path, "change": change.kind, "stat": change.stat(), "reason": reason, "status": "applied", "diff": change.diff()}
        self.records.append(record)
        self.notify("fix-applied", f"poprawka obszaru {area_id}: {change.path} ({change.kind}, {record['stat']}); powód: {reason}", dict(record))

    def _unexplained(self, area_id: str, change: Change) -> Finding:
        """Zwraca ustalenie zmiany bez ustalenia z poprawką i ogłasza ją; zmiana nie jest cofana."""
        record = {"area": area_id, "path": change.path, "change": change.kind, "stat": change.stat(), "reason": "", "status": "unexplained", "diff": change.diff()}
        self.records.append(record)
        text = (f"plik {change.path} zmienił się w trakcie obszaru {area_id} ({change.kind}, {record['stat']}) bez ustalenia z poprawką; program nie cofa tej "
                "zmiany, bo może to być zmiana użytkownika albo innego programu")
        self.notify("fix-unexplained", text, dict(record))
        return Finding("fix.unexplained-change", change.path, 1, 1, text, f"Sprawdź różnicę pliku; zmianę, która nie jest Twoja, cofnij poleceniem git checkout -- {change.path}.", area_id)

    def _verify(self, area_id: str, changes: list[Change], findings: list[Finding], recheck: Callable[[], list[Finding]]) -> tuple[dict[str, str], list[Finding]]:
        """Weryfikuje zmiany obszaru (składnia, ponowna kontrola) i cofa pliki, które nie przeszły; zwraca powody cofnięć i ustalenia cofnięć.

        Po cofnięciu części plików kontrola jest powtarzana na pozostałych; gdy nadal zgłasza nowe ustalenia, cofane są wszystkie zmiany obszaru."""
        failed = syntax_regressions(changes)
        if any(change.path not in failed for change in changes):
            failed.update({path: text for path, text in count_regressions(changes, findings, recheck()).items() if path not in failed})
        reverted = [self._revert(area_id, change, failed[change.path]) for change in changes if change.path in failed]
        kept = [change for change in changes if change.path not in failed]
        if reverted and kept:
            again = count_regressions(kept, findings, recheck())
            if again:
                reason = "po cofnięciu części poprawek ponowna kontrola nadal zgłasza nowe ustalenia: " + next(iter(again.values()))
                failed.update({change.path: reason for change in kept})
                reverted += [self._revert(area_id, change, reason) for change in kept]
                kept = []
        for change in kept:
            self.kept.append((area_id, change))
            self._mark(area_id, change.path, "verified", VERIFIED)
            self.notify("fix-verified", f"poprawka obszaru {area_id} w pliku {change.path} zweryfikowana: {VERIFIED}", {"area": area_id, "path": change.path})
        return failed, reverted

    def _mark(self, area_id: str, path: str, status: str, reason: str) -> None:
        """Ustawia status i wynik weryfikacji zmiany w wykazie poprawek przebiegu."""
        for record in self.records:
            if record["area"] == area_id and record["path"] == path and record["status"] in ("applied", "verified"):
                record.update(status=status, verification=reason)

    def _revert(self, area_id: str, change: Change, reason: str) -> Finding:
        """Cofa zmianę pliku z powodem; gdy plik zmienił się po poprawce, niczego nie zapisuje i zwraca ustalenie konfliktu."""
        if not restore(self.root, change):
            self._mark(area_id, change.path, "conflict", reason)
            text = f"poprawka obszaru {area_id} w pliku {change.path} nie przeszła weryfikacji ({reason}), ale plik zmienił się po poprawce, więc program go nie cofnął"
            self.notify("fix-revert-conflict", text, {"area": area_id, "path": change.path, "reason": reason})
            return Finding("fix.revert-conflict", change.path, 1, 1, text, "Sprawdź plik ręcznie i usuń błędną część poprawki.", area_id)
        self._mark(area_id, change.path, "reverted", reason)
        text = f"poprawka automatyczna obszaru {area_id} w pliku {change.path} została cofnięta: {reason}. Cofnięta zmiana ({change.stat()}):\n{change.diff()}"
        self.notify("fix-reverted", f"poprawka obszaru {area_id} w pliku {change.path} cofnięta: {reason}", {"area": area_id, "path": change.path, "reason": reason})
        return Finding("fix.reverted", change.path, 1, 1, text, "Popraw plik ręcznie według pozostałych ustaleń; poprawka automatyczna nie przeszła weryfikacji.", area_id)

    def _summary(self, area_id: str, changes: list[Change], reverted: dict[str, str], findings: list[Finding]) -> AreaResult:
        """Zwraca krok poprawek obszaru: wiersz na zmieniony plik (rodzaj, skrót, wynik weryfikacji) z początkiem różnicy oraz ustalenia cofnięć."""
        detail = []
        for change in changes:
            verdict = f"cofnięta: {reverted[change.path]}" if change.path in reverted else f"zachowana: {VERIFIED}"
            detail.append(f"{change.path} ({change.kind}, {change.stat()}) {verdict}")
            detail.extend("    " + line for line in change.diff().splitlines()[:DETAIL_DIFF_LINES])
        detail.extend(item.render() for item in findings if item.rule == "fix.unexplained-change")
        return AreaResult(area_id, SUMMARY_NAME, FAIL if findings else OK, 0.0, detail, findings)

    def check_tests(self, run_tests: Callable[[], list[Finding]] | None, results: list[AreaResult]) -> AreaResult | None:
        """Uruchamia testy po poprawkach; nowy niezaliczony test (zaliczony na treści sprzed poprawek) cofa wszystkie zachowane poprawki przebiegu.

        Funkcja zmienia `results` w miejscu (ustalenia cofniętych plików nie są poprawione) i zwraca krok testów po poprawkach albo None bez poprawek."""
        if not self.kept or not self.verify_tests or run_tests is None:
            return None
        self.notify("fix-tests", f"testy po poprawkach: {len(self.kept)} zmienionych plików", {"paths": [change.path for _area, change in self.kept]})
        new = failing_tests(run_tests())
        if new:
            new -= self._baseline(run_tests)
        if not new:
            text = "testy po poprawkach nie mają nowych niezaliczonych testów"
            self.notify("fix-tests-passed", text, {})
            return AreaResult("fix", "testy po poprawkach", OK, 0.0, [text], [])
        reason = "po poprawkach nie przechodzą testy, które przechodziły przed nimi: " + ", ".join(sorted(new)[:10])
        reverted = [self._revert(area_id, change, reason) for area_id, change in reversed(self.kept)]
        paths = {change.path for _area, change in self.kept}
        results[:] = [unfix(result, paths, reason) for result in results]
        self.kept = []
        return AreaResult("fix", "testy po poprawkach", FAIL, 0.0, [reason], reverted)

    def _baseline(self, run_tests: Callable[[], list[Finding]]) -> set[str]:
        """Zwraca niezaliczone testy na treści sprzed poprawek: przywraca ją na czas testów i potem ponownie stosuje poprawki."""
        self.notify("fix-tests-baseline", "testy na treści sprzed poprawek (porównanie z wynikiem po poprawkach)", {})
        for _area, change in reversed(self.kept):
            restore(self.root, change)
        try:
            return failing_tests(run_tests())
        finally:
            for _area, change in self.kept:
                reapply(self.root, change)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
