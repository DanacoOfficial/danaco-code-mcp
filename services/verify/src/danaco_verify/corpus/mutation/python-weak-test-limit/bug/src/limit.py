def reduced(value: int) -> int:
    if value >= 100:  # BUG
        return value - 1
    return value
