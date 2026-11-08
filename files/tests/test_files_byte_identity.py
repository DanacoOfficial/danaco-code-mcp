# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Tożsamość bajtowa wyników narzędzi programu Files (PW-01): pierwszy blok `text`, `isError` i typy bloków `content` każdego
przypadku muszą być identyczne ze zrzutami źródłowego serwera plików (katalog snapshots/results, nazwy narzędzi po zbudowaniu)."""
from __future__ import annotations

import pytest

import byte_snapshot as snapshot

CASE_IDS = [snapshot.case_id(index) for index in range(len(snapshot.CASES))]


@pytest.fixture(scope="module")
def current() -> dict[str, bytes]:
    if not snapshot.RESULTS.is_dir():
        pytest.skip("Brak katalogu zrzutów snapshots/results.")
    return snapshot.run_cases()


@pytest.mark.parametrize("ident", CASE_IDS)
def test_result_is_byte_identical(current: dict[str, bytes], ident: str) -> None:
    problems = snapshot.compare(current, names={f"{ident}.txt", f"{ident}.json"})
    assert not problems, "\n".join(problems)
