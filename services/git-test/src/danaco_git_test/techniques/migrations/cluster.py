# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/migrations/cluster.py
# Responsibility:   Starts a temporary PostgreSQL cluster on localhost and a free port, runs SQL files and schema dumps in it, and removes it completely.
# Dependencies:     initdb, pg_ctl, psql, pg_dump (programs of the catalog), services/git-test/src/danaco_git_test/techniques/findings.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Tymczasowy klaster PostgreSQL do kontroli migracji: katalog danych w katalogu tymczasowym, nasłuch wyłącznie na 127.0.0.1 na wolnym porcie, uwierzytelnianie
scram-sha-256 z hasłem losowym na czas przebiegu, bez gniazda uniksowego. Po przebiegu serwer jest zatrzymywany, a katalog usuwany także po błędzie."""
from __future__ import annotations

import os
import re
import secrets
import shutil
import socket
import tempfile

from danaco_git_test.techniques.compat import ToolFailure

from .programs import option, run_program

DEFAULT_TIMEOUT = 180
START_ATTEMPTS = 5
HOST = "127.0.0.1"
CONTEXT_LINE = re.compile(r"^LINE \d+: (?:\.\.\.)?(.+?)(?:\.\.\.)?$", re.MULTILINE)


def statement_line(path: str, error: str, reported: int) -> int:
    """Funkcja zwraca wiersz pliku, w którym zaczyna się błędna instrukcja: psql podaje wiersz końca instrukcji (przy niezamkniętym nawiasie koniec pliku), a fragment z komunikatu `LINE n:` wskazuje właściwy wiersz."""
    match = CONTEXT_LINE.search(error)
    snippet = match.group(1).strip() if match else ""
    if not snippet:
        return reported
    with open(path, encoding="utf-8") as stream:
        lines = stream.read().splitlines()
    hits = [number for number, text in enumerate(lines[:reported], 1) if snippet in text]
    return hits[-1] if hits else reported


ERROR_LINE = re.compile(r"psql:(?P<file>.+?):(?P<line>\d+): (?:ERROR|FATAL): (?P<text>.*)")
SERVER_SETTINGS = "-c fsync=off -c synchronous_commit=off -c full_page_writes=off -c max_connections=20 -c shared_buffers=16MB"


def free_port() -> int:
    """Funkcja zwraca wolny port TCP na 127.0.0.1 wskazany przez system."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind((HOST, 0))
        return int(probe.getsockname()[1])


class Cluster:
    """Klasa Cluster zakłada, uruchamia i usuwa tymczasowy klaster PostgreSQL oraz wykonuje w nim pliki SQL i zrzuty schematu."""

    def __init__(self, config: dict) -> None:
        self.user = str(option(config, "user", "verify"))
        self.timeout = int(option(config, "timeout", DEFAULT_TIMEOUT))
        self.base = ""
        self.port = 0
        self.password = ""

    def __enter__(self) -> "Cluster":
        self.start()
        return self

    def __exit__(self, *_: object) -> None:
        self.stop()

    def _environment(self) -> dict[str, str]:
        return {"PGPASSWORD": self.password, "PGCONNECT_TIMEOUT": "10"}

    def start(self) -> None:
        """Funkcja zakłada klaster (initdb) i uruchamia go (pg_ctl) na wolnym porcie; po nieudanym starcie ponawia z innym portem."""
        self.base = tempfile.mkdtemp(prefix="verify-pg-")
        self.password = secrets.token_urlsafe(18)
        pwfile = os.path.join(self.base, "password")
        with open(pwfile, "w", encoding="utf-8") as stream:
            stream.write(self.password + "\n")
        os.chmod(pwfile, 0o600)
        data = os.path.join(self.base, "data")
        code, out, err = run_program("initdb", ["-D", data, "-U", self.user, "-E", "UTF8", "-N", "--locale-provider=icu", "--icu-locale=pl-PL",
                                   "--auth-local=scram-sha-256", "--auth-host=scram-sha-256", f"--pwfile={pwfile}", "--no-instructions"], self.base, self.timeout)
        if code:
            raise ToolFailure("initdb nie założył klastra: " + (err.strip().splitlines() or out.strip().splitlines() or ["brak komunikatu"])[-1])
        last = ""
        for _ in range(START_ATTEMPTS):
            self.port = free_port()
            options = f"-p {self.port} -c listen_addresses={HOST} -c unix_socket_directories='' {SERVER_SETTINGS}"
            code, out, err = run_program("pg_ctl", ["-D", data, "-l", os.path.join(self.base, "server.log"), "-w", "-t", "60", "-o", options, "start"], self.base, self.timeout)
            if code == 0:
                return
            last = (err.strip().splitlines() or out.strip().splitlines() or ["brak komunikatu"])[-1]
        raise ToolFailure("pg_ctl nie uruchomił klastra: " + last)

    def stop(self) -> None:
        """Funkcja zatrzymuje serwer (tryb immediate) i usuwa cały katalog klastra."""
        if self.base:
            data = os.path.join(self.base, "data")
            if os.path.isdir(data):
                try:
                    run_program("pg_ctl", ["-D", data, "-m", "immediate", "-w", "-t", "30", "stop"], self.base, self.timeout)
                except ToolFailure:
                    pass
            shutil.rmtree(self.base, ignore_errors=True)
            self.base = ""

    def _psql(self, arguments: list[str], cwd: str) -> tuple[int, str, str]:
        argv = ["-X", "-q", "-v", "ON_ERROR_STOP=1", "-h", HOST, "-p", str(self.port), "-U", self.user, "-d", "postgres", *arguments]
        return run_program("psql", argv, cwd, self.timeout, self._environment())

    def reset(self, cwd: str) -> None:
        """Funkcja przywraca pustą bazę: usuwa i zakłada od nowa schemat public."""
        code, _, err = self._psql(["-c", "DROP SCHEMA IF EXISTS public CASCADE; CREATE SCHEMA public; COMMENT ON DATABASE postgres IS NULL; ALTER DATABASE postgres RESET ALL;"], cwd)
        if code:
            raise ToolFailure("nie przywrócono pustej bazy: " + err.strip())

    def run_file(self, path: str, cwd: str) -> tuple[bool, int, str]:
        """Funkcja wykonuje plik SQL w jednej transakcji; zwraca powodzenie, wiersz błędu (0 bez błędu) i komunikat."""
        code, _, err = self._psql(["-1", "-f", path], cwd)
        if code == 0:
            return True, 0, ""
        for line in err.splitlines():
            match = ERROR_LINE.search(line)
            if match:
                return False, statement_line(path, err, int(match.group("line"))), match.group("text").strip()
        return False, 1, (err.strip().splitlines() or ["błąd bez komunikatu"])[-1]

    def dump(self, cwd: str) -> str:
        """Funkcja zwraca zrzut samego schematu bazy (pg_dump -s) bez właścicieli, uprawnień i komentarzy."""
        argv = ["-s", "--no-owner", "--no-privileges", "--no-comments", "-h", HOST, "-p", str(self.port), "-U", self.user, "-d", "postgres"]
        code, out, err = run_program("pg_dump", argv, cwd, self.timeout, self._environment())
        if code:
            raise ToolFailure("pg_dump nie wykonał zrzutu: " + err.strip())
        return out

    def query(self, sql: str, cwd: str) -> list[list[str]]:
        """Funkcja wykonuje zapytanie i zwraca wiersze jako listy tekstów (psql -At, separator tabulatora)."""
        code, out, err = self._psql(["-At", "-F", "\t", "-c", sql], cwd)
        if code:
            raise ToolFailure("zapytanie nie powiodło się: " + err.strip())
        return [line.split("\t") for line in out.splitlines() if line]

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
