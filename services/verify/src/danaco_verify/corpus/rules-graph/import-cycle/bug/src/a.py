from b import beta  # BUG


def alpha() -> int:
    return beta()
