# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           packages/core/src/danaco_core/mcp_arguments.py
# Responsibility:   Schemat wejścia narzędzia i walidacja argumentów wywołania.
# Dependencies:     packages/core/src/danaco_core/mcp_settings.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Schemat wejścia narzędzia i walidacja argumentów wywołania.

Każda funkcja `*_argument` zwraca wartość pola albo wartość domyślną; złe pole daje `ArgumentError` z opisem dopuszczalnych wartości.
"""
from __future__ import annotations


from collections.abc import Collection
from typing import Any, Literal, overload

from danaco_core.mcp_settings import ArgumentError


def schema(properties: dict[str, Any], required: list[str] | None = None, *, always_required: bool = False,
           required_first: bool = True) -> dict[str, Any]:
    """Buduje schemat wejścia narzędzia: jeden obiekt bez pól spoza `properties`.

    Domyślnie `required` występuje tylko, gdy niepuste, przed `additionalProperties`. Serwery istniejące zachowują swój układ
    kluczy (bajt w bajt): agents — `always_required=True`; programs — `required_first=False` (required po additionalProperties)."""
    result: dict[str, Any] = {"type": "object", "properties": properties}
    if required_first and (required or always_required):
        result["required"] = required or []
    result["additionalProperties"] = False
    if not required_first and required:
        result["required"] = required
    return result


def text_argument(arg: dict[str, Any], name: str, required: bool = False, low: int = 1, high: int = 100000) -> str:
    """Funkcja zwraca pole tekstowe bez białych znaków na brzegach albo pusty napis.

    Brak wymaganego pola, inny typ i długość spoza zakresu `low`–`high` dają ArgumentError.
    """
    value = arg.get(name)
    if value is None or (isinstance(value, str) and not value.strip() and not required):
        if required:
            raise ArgumentError(f"Pole {name} jest wymagane.")
        return ""
    if not isinstance(value, str):
        raise ArgumentError(f"Pole {name} musi być napisem.")
    if not low <= len(value.strip()) <= high:
        raise ArgumentError(f"Pole {name} musi mieć od {low} do {high} znaków; podano {len(value.strip())}.")
    return value.strip()


def number_argument(arg: dict[str, Any], name: str, default: float | None, low: float, high: float, integer: bool = True) -> Any:
    """Liczba (napis z liczbą akceptowany); `integer=False` dopuszcza ułamki; domyślne None czyni pole wymaganym."""
    value = arg.get(name, default)
    if isinstance(value, str):
        try:
            value = int(value.strip()) if integer else float(value.strip())
        except ValueError:
            raise ArgumentError(f"Pole {name} musi być liczbą od {low} do {high}.") from None
    if isinstance(value, bool) or not isinstance(value, int if integer else (int, float)):
        raise ArgumentError(f"Pole {name} musi być liczbą{' całkowitą' if integer else ''} od {low} do {high}.")
    if not low <= value <= high:
        raise ArgumentError(f"Pole {name} musi mieścić się w zakresie od {low} do {high}; podano {value}.")
    return value


def integer_argument(arg: dict[str, Any], name: str, default: int, low: int, high: int) -> int:
    """Zwraca liczbę całkowitą; napis jest akceptowany tylko w postaci cyfr (z minusem)."""
    value = arg.get(name, default)
    if isinstance(value, str) and value.strip().lstrip("-").isdigit():
        value = int(value.strip())
    if isinstance(value, bool) or not isinstance(value, int):
        raise ArgumentError(f"Pole {name} musi być liczbą całkowitą od {low} do {high}.")
    if not low <= value <= high:
        raise ArgumentError(f"Pole {name} musi mieścić się w zakresie od {low} do {high}; podano {value}.")
    return value


@overload
def boolean_argument(arg: dict[str, Any], name: str, default: bool | None, allow_none: Literal[True]) -> bool | None: ...


@overload
def boolean_argument(arg: dict[str, Any], name: str, default: bool, allow_none: Literal[False] = False) -> bool: ...


def boolean_argument(arg: dict[str, Any], name: str, default: bool | None, allow_none: bool = False) -> bool | None:
    """Wartość logiczna z pola (także napisy true i false); `allow_none` dopuszcza brak wartości."""
    value = arg.get(name, default)
    if isinstance(value, str) and value.strip().lower() in ("true", "false"):
        return value.strip().lower() == "true"
    if value is None and allow_none:
        return None
    if not isinstance(value, bool):
        raise ArgumentError(f"Pole {name} musi mieć wartość true albo false.")
    return value


def choice_argument(arg: dict[str, Any], name: str, allowed: Collection[Any], default: str = "", blank_default: bool = True) -> str:
    """Wartość z listy; `blank_default` traktuje brak i pusty napis jako wartość domyślną."""
    value = arg.get(name, default)
    if blank_default and value in (None, ""):
        return default
    if value not in allowed:
        raise ArgumentError(f"Pole {name} przyjmuje wyłącznie wartości: {', '.join(allowed)}; podano {value!r}.")
    return str(value)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
