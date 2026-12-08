from limit import reduced


def test_values() -> None:
    assert reduced(0) == 0
    assert reduced(5) == 5
    assert reduced(99) == 99
    assert reduced(100) == 99
    assert reduced(101) == 100
    assert reduced(500) == 499
