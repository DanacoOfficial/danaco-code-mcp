from totals import total


def test_other_runs() -> None:  # BUG
    value = total([4, 5])
    print(value)
