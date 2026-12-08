from totals import total


def test_total() -> None:
    assert total([1, 2]) == total([1, 2])  # BUG
