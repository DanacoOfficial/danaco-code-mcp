def price(quantity: int) -> int:
    if quantity > 10:  # BUG
        return quantity * 9
    return quantity * 10
