from delta import negated


def test_negated() -> None:
    assert negated(4) == -4  # BUG
