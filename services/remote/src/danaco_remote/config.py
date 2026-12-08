# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/remote/src/danaco_remote/config.py
# Responsibility:   Konfiguracja usługi zdalnej.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Konfiguracja usługi zdalnej: plik TOML, nadpisania zmiennymi środowiska i kontrola poprawności.

Plik konfiguracji wskazuje opcja wiersza poleceń `--config` albo zmienna `DANACO_CODE_MCP_REMOTE_CONFIG`. Każde pole pliku można nadpisać
zmienną `DANACO_CODE_MCP_REMOTE_<NAZWA_POLA>` zapisaną wielkimi literami. Położenie katalogu programów, katalogu przekazywania plików,
katalogu stanu i adres bramy pochodzą wyłącznie z tej konfiguracji, a usługa nie zawiera ścieżki ani adresu przypisanego do
konkretnego serwera.
"""
from __future__ import annotations

import dataclasses
import os
import pathlib
import tomllib
from collections.abc import Mapping
from typing import Any
from danaco_core import config

ENV_PREFIX = "DANACO_CODE_MCP_REMOTE_"
MIN_KEY_LENGTH = 24
KNOWN_POOLS = ("linux", "windows", "windows-arm", "android", "design-studio")


class ConfigError(ValueError):
    """Błąd konfiguracji usługi; komunikat wymienia wszystkie wykryte problemy."""


@dataclasses.dataclass(frozen=True)
class Settings:
    """Klasa przechowuje wartości konfiguracji usługi zdalnej razem z wartościami domyślnymi."""

    listen_host: str = "127.0.0.1"
    listen_port: int = 8787
    service_key: str = ""
    service_key_file: str = ""
    key_header: str = "X-Danaco-Service-Key"
    user_header: str = "X-Danaco-User"
    gateway_url: str = ""
    introspect: bool = False
    introspect_timeout_s: float = 5.0
    introspect_cache_s: int = 60

    programs_dir: str = ""
    catalog_dir: str = ""
    assignment_file: str = ""
    transfers_dir: str = "/var/lib/danaco-code-mcp/transfers"
    state_dir: str = "/var/lib/danaco-code-mcp/state"
    vm_client_dir: str = ""
    vm_pools: tuple[str, ...] = KNOWN_POOLS
    vm_job_prefix: str = "zdalne"
    vm_wait_s: int = 600

    max_request_bytes: int = 4 * 1024 * 1024
    socket_timeout_s: int = 120
    max_workers: int = 32
    result_limit_chars: int = 100_000
    max_file_bytes: int = 512 * 1024 * 1024
    max_transfer_bytes: int = 2 * 1024 * 1024 * 1024
    max_transfer_entries: int = 10_000
    max_results_bytes: int = 2 * 1024 * 1024 * 1024
    max_open_transfers_per_user: int = 8

    max_concurrent_runs_per_user: int = 2
    daily_run_seconds_per_user: int = 14_400
    run_timeout_default_s: int = 3600
    run_timeout_max_s: int = 7200

    @property
    def catalog_path(self) -> pathlib.Path:
        """Zwraca katalog z rejestrem programów: wartość pola `catalog_dir` albo podkatalog `catalog` katalogu programów."""
        return pathlib.Path(self.catalog_dir) if self.catalog_dir else pathlib.Path(self.programs_dir) / "catalog"


def _coerce(name: str, raw: Any, default: Any) -> Any:
    """Zamienia wartość z pliku albo ze środowiska na typ pola wynikający z wartości domyślnej."""
    try:
        if isinstance(default, bool):
            if isinstance(raw, str):
                return raw.strip().lower() in ("1", "true", "yes", "tak", "on")
            return bool(raw)
        if isinstance(default, int):
            return int(raw)
        if isinstance(default, float):
            return float(raw)
        if isinstance(default, tuple):
            if isinstance(raw, str):
                return tuple(part.strip() for part in raw.split(",") if part.strip())
            return tuple(str(part) for part in raw)
        return str(raw)
    except (TypeError, ValueError) as error:
        raise ConfigError(f"Pole {name} ma niepoprawną wartość: {raw!r}.") from error


def _read_key_file(path: str) -> str:
    try:
        return pathlib.Path(path).read_text(encoding="utf-8").strip()
    except OSError as error:
        raise ConfigError(f"Nie można odczytać pliku klucza usługi: {error.strerror or error.__class__.__name__}.") from error


def load_settings(config_path: str | None = None, environ: Mapping[str, str] | None = None) -> Settings:
    """Wczytuje konfigurację: wartości domyślne, plik TOML i nadpisania zmiennymi `DANACO_CODE_MCP_REMOTE_*`; klucz usługi z pliku klucza."""
    environ = config.environment() if environ is None else environ
    path = config_path or environ.get(ENV_PREFIX + "CONFIG", "")
    data: dict[str, Any] = {}
    if path:
        try:
            with open(path, "rb") as stream:
                data = tomllib.load(stream)
        except OSError as error:
            raise ConfigError(f"Nie można odczytać pliku konfiguracji: {error.strerror or error.__class__.__name__}.") from error
        except tomllib.TOMLDecodeError as error:
            raise ConfigError(f"Plik konfiguracji nie jest poprawnym plikiem TOML: {error}.") from error
    defaults = Settings()
    unknown = sorted(set(data) - {field.name for field in dataclasses.fields(Settings)})
    if unknown:
        raise ConfigError("Nieznane pola konfiguracji: " + ", ".join(unknown) + ".")
    values: dict[str, Any] = {}
    for field in dataclasses.fields(Settings):
        default = getattr(defaults, field.name)
        if field.name in data:
            values[field.name] = _coerce(field.name, data[field.name], default)
        override = environ.get(ENV_PREFIX + field.name.upper())
        if override is not None:
            values[field.name] = _coerce(field.name, override, default)
    settings = Settings(**values)
    if not settings.service_key and settings.service_key_file:
        settings = dataclasses.replace(settings, service_key=_read_key_file(settings.service_key_file))
    return settings


def _inside(child: pathlib.Path, parent: pathlib.Path) -> bool:
    return child == parent or parent in child.parents


def problems(settings: Settings) -> list[str]:
    """Zwraca listę problemów konfiguracji; pusta lista oznacza konfigurację poprawną."""
    found: list[str] = []
    if len(settings.service_key) < MIN_KEY_LENGTH:
        found.append(f"Klucz usługi (service_key albo service_key_file) musi mieć co najmniej {MIN_KEY_LENGTH} znaków.")
    if not 0 <= settings.listen_port <= 65535:
        found.append("Pole listen_port musi leżeć w zakresie od 0 do 65535.")
    if settings.introspect and not settings.gateway_url:
        found.append("Potwierdzanie tożsamości (introspect) wymaga pola gateway_url.")
    if settings.gateway_url and not settings.gateway_url.startswith(("http://", "https://")):
        found.append("Pole gateway_url musi być adresem http albo https.")
    for name in ("key_header", "user_header"):
        if not getattr(settings, name).strip() or " " in getattr(settings, name):
            found.append(f"Pole {name} musi być nazwą nagłówka bez odstępów.")
    positive = ("max_request_bytes", "result_limit_chars", "max_file_bytes", "max_transfer_bytes", "max_transfer_entries",
                "max_results_bytes", "max_open_transfers_per_user", "max_concurrent_runs_per_user", "daily_run_seconds_per_user",
                "run_timeout_default_s", "run_timeout_max_s", "introspect_cache_s", "vm_wait_s", "socket_timeout_s", "max_workers")
    found += [f"Pole {name} musi być liczbą dodatnią." for name in positive if getattr(settings, name) <= 0]
    if settings.run_timeout_default_s > settings.run_timeout_max_s:
        found.append("Pole run_timeout_default_s nie może przekraczać pola run_timeout_max_s.")
    unknown_pools = sorted(set(settings.vm_pools) - set(KNOWN_POOLS))
    if unknown_pools or not settings.vm_pools:
        found.append("Pole vm_pools musi wymieniać co najmniej jedną z pul: " + ", ".join(KNOWN_POOLS) + ".")
    if not settings.vm_job_prefix.replace("-", "").isalnum():
        found.append("Pole vm_job_prefix może zawierać wyłącznie litery, cyfry i myślniki.")
    if not settings.programs_dir or not os.path.isabs(settings.programs_dir):
        found.append("Pole programs_dir (katalog programów) jest wymagane i musi być ścieżką bezwzględną.")
    elif not os.path.isdir(settings.catalog_path):
        found.append("Katalog z rejestrem programów (catalog_dir albo podkatalog catalog katalogu programów) nie istnieje.")
    for name in ("transfers_dir", "state_dir"):
        if not os.path.isabs(getattr(settings, name)):
            found.append(f"Pole {name} musi być ścieżką bezwzględną.")
    if not found:
        transfers = pathlib.Path(os.path.realpath(settings.transfers_dir))
        state = pathlib.Path(os.path.realpath(settings.state_dir))
        if _inside(transfers, state) or _inside(state, transfers):
            found.append("Pola transfers_dir i state_dir nie mogą się zawierać nawzajem.")
        readable = [pathlib.Path(os.path.realpath(settings.programs_dir)), pathlib.Path(os.path.realpath(settings.catalog_path))]
        for name, directory in (("transfers_dir", transfers), ("state_dir", state)):
            if any(_inside(directory, root) or _inside(root, directory) for root in readable):
                found.append(f"Pole {name} nie może leżeć w katalogu programów ani go zawierać: usługa tylko odczytuje katalog programów.")
    return found


def validate(settings: Settings) -> Settings:
    """Zgłasza `ConfigError` ze wszystkimi problemami konfiguracji albo zwraca ją bez zmian."""
    found = problems(settings)
    if found:
        raise ConfigError(" ".join(found))
    return settings

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
