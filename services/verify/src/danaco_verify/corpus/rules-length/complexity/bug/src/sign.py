def sign(value: int) -> str:  # BUG
    if value > 0:
        return "plus"
    if value < 0:
        return "minus"
    return "zero"
