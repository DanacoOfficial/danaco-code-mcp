from limit import reduced


def test_small() -> None:
    assert reduced(5) == 5
