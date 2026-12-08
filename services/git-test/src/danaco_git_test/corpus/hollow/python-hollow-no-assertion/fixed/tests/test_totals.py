from totals import total


def test_total_runs() -> None:
    assert total([1, 2, 3]) == 6
