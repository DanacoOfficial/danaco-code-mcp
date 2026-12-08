import os
import tempfile


def test_first_run_only() -> None:  # BUG
    marker = os.path.join(tempfile.gettempdir(), "flaky-corpus-marker")
    first = not os.path.exists(marker)
    with open(marker, "a", encoding="utf-8") as stream:
        stream.write("x")
    assert first
