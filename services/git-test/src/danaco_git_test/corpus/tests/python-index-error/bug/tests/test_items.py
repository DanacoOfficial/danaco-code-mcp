from items import last_item


def test_last_item() -> None:
    assert last_item([1, 2, 3]) == 3
