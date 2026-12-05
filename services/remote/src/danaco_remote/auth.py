# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/remote/src/danaco_remote/auth.py
# Responsibility:   Uwierzytelnianie żądań usługi zdalnej.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Uwierzytelnianie żądań usługi zdalnej: klucz usługi bramy, tożsamość użytkownika i opcjonalne potwierdzenie przez bramę.

Ruch od użytkowników dociera wyłącznie przez bramę, która sprawdza token użytkownika i przekazuje żądanie z nagłówkiem tożsamości
oraz kluczem usługi. Usługa przyjmuje tylko żądania z poprawnym kluczem. Gdy włączono potwierdzanie tożsamości, usługa dodatkowo
pyta bramę metodą POST pod adresem `/v1/auth/introspect` i zapamiętuje pozytywną odpowiedź na czas z konfiguracji.
"""
from __future__ import annotations

import hmac
import json
import re
import threading
import time
import urllib.error
import urllib.request
from typing import Any

from danaco_remote.config import Settings
from danaco_remote.tool_types import Identity

USER_PATTERN = re.compile(r"^[A-Za-z0-9._@:+-]{1,128}$")
INTROSPECT_PATH = "/v1/auth/introspect"


class AuthFailure(Exception):
    """Klasa opisuje odrzucenie żądania: kod odpowiedzi HTTP i komunikat bez szczegółów klucza."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


class Authenticator:
    """Klasa sprawdza klucz usługi i tożsamość użytkownika w nagłówkach żądania."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._key = settings.service_key.encode("utf-8")
        self._confirmed: dict[str, float] = {}
        self._lock = threading.Lock()

    def authenticate(self, headers: Any) -> Identity:
        """Zwraca tożsamość użytkownika albo zgłasza `AuthFailure` przy braku klucza, złym kluczu lub braku tożsamości."""
        provided = (headers.get(self.settings.key_header) or "").encode("utf-8")
        if not provided or not hmac.compare_digest(provided, self._key):
            raise AuthFailure(401, "Brak poprawnego klucza usługi.")
        user = (headers.get(self.settings.user_header) or "").strip()
        if not USER_PATTERN.match(user):
            raise AuthFailure(400, "Brak poprawnej tożsamości użytkownika w nagłówku żądania.")
        if self.settings.introspect:
            self._confirm(user)
        return Identity.of(user)

    def _confirm(self, user: str) -> None:
        """Potwierdza tożsamość użytkownika w bramie, korzystając z pamięci podręcznej pozytywnych odpowiedzi."""
        now = time.monotonic()
        with self._lock:
            if self._confirmed.get(user, 0.0) > now:
                return
        body = json.dumps({"user": user}).encode("utf-8")
        request = urllib.request.Request(self.settings.gateway_url.rstrip("/") + INTROSPECT_PATH, data=body, method="POST",
                                         headers={"Content-Type": "application/json", self.settings.key_header: self.settings.service_key})
        try:
            with urllib.request.urlopen(request, timeout=self.settings.introspect_timeout_s) as response:  # noqa: S310 — adres z konfiguracji
                answer = json.loads(response.read(65536).decode("utf-8"))
        except urllib.error.HTTPError as error:
            raise AuthFailure(401 if error.code in (401, 403) else 503, "Brama odrzuciła tożsamość użytkownika.") from error
        except (urllib.error.URLError, OSError, ValueError, TimeoutError) as error:
            raise AuthFailure(503, "Nie można potwierdzić tożsamości użytkownika w bramie.") from error
        if not isinstance(answer, dict) or answer.get("active") is not True or answer.get("user", user) != user:
            raise AuthFailure(401, "Brama nie potwierdziła tożsamości użytkownika.")
        with self._lock:
            self._confirmed[user] = now + self.settings.introspect_cache_s

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
