async def load(name: str) -> str:
    """Funkcja wczytuje plik."""
    value = name.strip()
    return value.lower()
