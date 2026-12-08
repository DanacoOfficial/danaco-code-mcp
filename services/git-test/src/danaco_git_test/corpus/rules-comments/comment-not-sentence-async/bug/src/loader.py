async def load(name: str) -> str:  # BUG
    """Funkcja wczytuje plik"""
    value = name.strip()
    return value.lower()
