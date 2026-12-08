from pager import last_index


def test_last_index() -> None:
    assert last_index([1, 2, 3]) == 2  # BUG
