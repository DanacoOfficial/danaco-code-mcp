from price import price


def test_prices() -> None:
    assert price(0) == 0
    assert price(1) == 10
    assert price(2) == 20
    assert price(10) == 100
    assert price(11) == 99
    assert price(20) == 180
