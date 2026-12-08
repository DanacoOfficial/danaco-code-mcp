def total(values: list[int]) -> int:  # BUG
    """Suma wartości listy"""
    result = 0
    for value in values:
        result += value
    return result
