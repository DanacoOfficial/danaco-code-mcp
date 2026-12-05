# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/remote/src/danaco_remote/tool_types.py
# Responsibility:   Wspólne typy narzędzi usługi zdalnej.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Wspólne typy narzędzi usługi zdalnej: tożsamość użytkownika, wynik narzędzia i definicja narzędzia."""
from __future__ import annotations

import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, NamedTuple


@dataclass(frozen=True)
class Identity:
    """Klasa opisuje użytkownika żądania: identyfikator z nagłówka bramy i jego skrót używany w nazwach zadań maszyn."""

    user: str
    key: str

    @staticmethod
    def of(user: str) -> Identity:
        """Tworzy tożsamość z identyfikatora użytkownika; skrót ma 12 znaków szesnastkowych."""
        return Identity(user=user, key=hashlib.sha256(user.encode("utf-8")).hexdigest()[:12])


class Outcome(NamedTuple):
    """Klasa przechowuje wynik narzędzia: tekst dla modelu, znacznik błędu i opcjonalne dane strukturalne."""

    text: str
    error: bool = False
    data: dict[str, Any] | None = None


Handler = Callable[[Identity, dict[str, Any]], Outcome]


def text_handler(function: Callable[[dict[str, Any]], str]) -> Handler:
    """Opakowuje funkcję narzędzia zwracającą tekst w obsługę przyjmującą tożsamość i zwracającą wynik narzędzia."""
    def handle(identity: Identity, arguments: dict[str, Any]) -> Outcome:
        return Outcome(function(arguments))
    return handle


@dataclass(frozen=True)
class Definition:
    """Klasa opisuje narzędzie MCP wystawiane użytkownikom zdalnym: nazwę, schematy, adnotacje i obsługę."""

    name: str
    title: str
    description: str
    input_schema: dict[str, Any]
    annotations: dict[str, Any]
    output_schema: dict[str, Any] | None
    handler: Handler

    def listing(self) -> dict[str, Any]:
        """Zwraca opis narzędzia w postaci wpisu odpowiedzi `tools/list`."""
        tool: dict[str, Any] = {"name": self.name, "title": self.title, "description": self.description,
                                "inputSchema": self.input_schema, "annotations": {"title": self.title, **self.annotations}}
        if self.output_schema:
            tool["outputSchema"] = self.output_schema
        return tool

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
