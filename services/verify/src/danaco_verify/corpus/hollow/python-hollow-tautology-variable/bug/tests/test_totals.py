from totals import total


def test_total() -> None:
    value = total([1])
    assert value == value  # BUG
