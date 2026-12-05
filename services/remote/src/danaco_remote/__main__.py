# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/remote/src/danaco_remote/__main__.py
# Responsibility:   Punkt wejścia usługi zdalnej.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Punkt wejścia usługi zdalnej: `python3 -m danaco_remote --config <plik.toml>`.

Opcja `--check` sprawdza konfigurację i kończy działanie, a bez niej usługa nasłuchuje na adresie z konfiguracji do sygnału
SIGTERM albo SIGINT. Przy starcie usługa usuwa katalogi transferów pozostałe po poprzednim procesie, a przy zatrzymaniu zapisuje
podsumowanie zużycia.
"""
from __future__ import annotations

import argparse
import logging
import shutil
import signal
import sys
import threading

from danaco_remote import VERSION
from danaco_remote.config import ConfigError, load_settings, problems
from danaco_remote.http_app import make_server
from danaco_remote.service import create_service

LOGGER = logging.getLogger("danaco_remote")


def main(argv: list[str] | None = None) -> int:
    """Uruchamia usługę albo, z opcją `--check`, sprawdza konfigurację; zwraca kod wyjścia procesu."""
    parser = argparse.ArgumentParser(prog="danaco_remote", description="Usługa zdalna programów Danaco (MCP Streamable HTTP).")
    parser.add_argument("--config", help="plik konfiguracji TOML (domyślnie zmienna DANACO_CODE_MCP_REMOTE_CONFIG)")
    parser.add_argument("--check", action="store_true", help="sprawdza konfigurację i kończy działanie")
    arguments = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, stream=sys.stderr, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    try:
        settings = load_settings(arguments.config)
    except ConfigError as error:
        LOGGER.error("konfiguracja: %s", error)
        return 2
    found = problems(settings)
    if found:
        for problem in found:
            LOGGER.error("konfiguracja: %s", problem)
        return 2
    if arguments.check:
        LOGGER.info("konfiguracja poprawna (wersja %s)", VERSION)
        return 0
    service = create_service(settings)
    removed = service.store.purge_orphans()
    if removed:
        LOGGER.info("usunięto %d katalogów transferów z poprzedniego procesu", removed)
    if shutil.which("danaco-vm") is None:
        LOGGER.warning("polecenie danaco-vm nie jest dostępne w PATH; narzędzia maszyn zwrócą błąd")
    server = make_server(service)
    stopping = threading.Event()

    def stop(signal_number: int, _frame: object) -> None:
        if not stopping.is_set():
            stopping.set()
            LOGGER.info("zatrzymanie po sygnale %d", signal_number)
            threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    LOGGER.info("usługa %s nasłuchuje na %s:%d", VERSION, *server.server_address[:2])
    try:
        server.serve_forever()
    finally:
        server.server_close()
        service.ledger.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
