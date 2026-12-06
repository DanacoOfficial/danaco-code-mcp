# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/remote/src/danaco_remote/transfers.py
# Responsibility:   Przekazywanie plików użytkownika między klientem a maszyną wirtualną przez katalog pośredni usługi.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Przekazywanie plików użytkownika między klientem a maszyną wirtualną przez katalog pośredni usługi.

Pliki wejściowe lądują w katalogu transferu tylko na czas przesłania ich do maszyny wirtualnej poleceniem `danaco-vm`, a wyniki
pobrane z maszyny czekają w katalogu wyników na odbiór przez klienta. Katalog jest tworzony na transfer, a nie na użytkownika,
identyfikator transferu jest losowy, a użytkownik, który go otworzył, jest zapisany w pamięci usługi, więc cudzy identyfikator
daje odpowiedź „brak transferu”. Zamknięcie transferu usuwa jego katalog natychmiast. Usługa nie wykonuje sprzątania po czasie:
po restarcie procesu poprzednie identyfikatory są nieważne, więc katalogi z poprzedniego procesu są usuwane przy starcie.
"""
from __future__ import annotations

import errno
import os
import re
import secrets
import stat
import threading
from dataclasses import dataclass, field
from typing import Protocol

from danaco_remote import safefs
from danaco_remote.config import Settings

ID_PATTERN = re.compile(r"^tr_[A-Za-z0-9_-]{22,48}$")
VIRTUAL_PATH = re.compile(r"^/transfers/(tr_[A-Za-z0-9_-]{22,48})/(input|results)(?:/(.+))?$")
CHUNK = 64 * 1024
MAX_LISTED_RESULTS = 100_000


class TransferError(Exception):
    """Klasa opisuje błąd operacji na transferze: kod odpowiedzi HTTP i komunikat bez ścieżek serwera."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


class BodyReader(Protocol):
    """Protokół opisuje źródło treści żądania czytane we fragmentach."""

    def read(self, size: int) -> bytes:
        """Zwraca najwyżej `size` bajtów treści, a pusty wynik oznacza koniec treści."""


@dataclass
class Transfer:
    """Klasa przechowuje stan jednego transferu: katalog, użytkownika oraz liczniki limitów rozmiaru i liczby pozycji."""

    transfer_id: str
    owner: str
    path: str
    lock: threading.Lock = field(default_factory=threading.Lock)
    sizes: dict[str, int] = field(default_factory=dict)
    directories: set[str] = field(default_factory=set)
    total_bytes: int = 0
    pending_bytes: int = 0
    pending_entries: int = 0
    closing: bool = False

    @property
    def stage_path(self) -> str:
        """Zwraca katalog wysyłany do maszyny, który zawiera podkatalog `in` z plikami wejściowymi."""
        return os.path.join(self.path, "stage")

    @property
    def input_path(self) -> str:
        """Zwraca katalog plików wejściowych przesłanych przez klienta."""
        return os.path.join(self.stage_path, "in")

    @property
    def results_path(self) -> str:
        """Zwraca katalog wyników przeznaczonych do odbioru przez klienta."""
        return os.path.join(self.path, "results")

    @property
    def fetch_path(self) -> str:
        """Zwraca katalog tymczasowy, do którego trafiają wyniki pobrane z maszyny przed przeniesieniem do katalogu wyników."""
        return os.path.join(self.path, "fetch")

    @property
    def virtual_input(self) -> str:
        """Zwraca ścieżkę katalogu wejściowego widzianą przez narzędzie ProgramsRun."""
        return f"/transfers/{self.transfer_id}/input"

    @property
    def virtual_results(self) -> str:
        """Zwraca ścieżkę katalogu wyników widzianą przez narzędzie ProgramsRun."""
        return f"/transfers/{self.transfer_id}/results"

    def entry_count(self) -> int:
        """Zwraca liczbę zapisanych pozycji (pliki i katalogi) razem z zarezerwowanymi."""
        return len(self.sizes) + len(self.directories) + self.pending_entries


class TransferStore:
    """Klasa przechowuje rejestr transferów otwartych w procesie i wykonuje operacje na ich plikach."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._lock = threading.Lock()
        self._transfers: dict[str, Transfer] = {}
        os.makedirs(settings.transfers_dir, mode=0o700, exist_ok=True)

    def purge_orphans(self) -> int:
        """Usuwa katalogi transferów pozostałe po poprzednim procesie i zwraca ich liczbę."""
        removed = 0
        root_fd = os.open(self.settings.transfers_dir, safefs.DIRECTORY_FLAGS)
        try:
            with os.scandir(root_fd) as entries:
                names = [entry.name for entry in entries if ID_PATTERN.match(entry.name)]
            for name in names:
                safefs.remove_tree(root_fd, name)
                removed += 1
        finally:
            os.close(root_fd)
        return removed

    def open_count(self, owner: str) -> int:
        """Zwraca liczbę otwartych transferów użytkownika."""
        with self._lock:
            return sum(1 for item in self._transfers.values() if item.owner == owner and not item.closing)

    def create(self, owner: str) -> Transfer:
        """Otwiera transfer: zakłada katalogi `stage/in` i `results` oraz zapisuje użytkownika w rejestrze."""
        with self._lock:
            opened = sum(1 for item in self._transfers.values() if item.owner == owner and not item.closing)
            if opened >= self.settings.max_open_transfers_per_user:
                raise TransferError(429, "Przekroczono liczbę jednocześnie otwartych transferów użytkownika.")
            transfer_id = "tr_" + secrets.token_urlsafe(18)
            path = os.path.join(self.settings.transfers_dir, transfer_id)
            try:
                os.mkdir(path, 0o700)
                os.makedirs(os.path.join(path, "stage", "in"), mode=0o700)
                os.mkdir(os.path.join(path, "results"), 0o700)
            except OSError as error:
                raise TransferError(507, "Nie można założyć katalogu transferu.") from error
            transfer = Transfer(transfer_id, owner, path)
            self._transfers[transfer_id] = transfer
            return transfer

    def get(self, owner: str, transfer_id: str) -> Transfer:
        """Zwraca transfer użytkownika, a brak transferu i cudzy transfer dają ten sam błąd 404."""
        with self._lock:
            transfer = self._transfers.get(transfer_id) if ID_PATTERN.match(transfer_id) else None
        if transfer is None or transfer.owner != owner or transfer.closing:
            raise TransferError(404, "Nie ma takiego transferu.")
        return transfer

    def delete(self, owner: str, transfer_id: str) -> None:
        """Zamyka transfer użytkownika i natychmiast usuwa jego katalog razem z zawartością."""
        self.discard(self.get(owner, transfer_id))

    def discard(self, transfer: Transfer) -> None:
        """Usuwa katalog transferu i wpis w rejestrze bez sprawdzania użytkownika."""
        with transfer.lock:
            transfer.closing = True
        with self._lock:
            self._transfers.pop(transfer.transfer_id, None)
        root_fd = os.open(self.settings.transfers_dir, safefs.DIRECTORY_FLAGS)
        try:
            safefs.remove_tree(root_fd, transfer.transfer_id)
        finally:
            os.close(root_fd)

    def resolve_virtual(self, owner: str, value: str, kind: str) -> tuple[Transfer, list[str]]:
        """Rozkłada ścieżkę `/transfers/<id>/<rodzaj>[/<ścieżka>]` na transfer użytkownika i składniki ścieżki względnej.

        Ścieżka musi wskazywać transfer użytkownika oraz żądany rodzaj (`input` albo `results`), a każda inna ścieżka kończy się
        błędem, więc narzędzia nie przyjmują ścieżek dysku serwera."""
        match = VIRTUAL_PATH.match(value.rstrip("/"))
        if match is None or match.group(2) != kind:
            raise TransferError(400, f"Ścieżka musi wskazywać katalog transferu plików ({kind}).")
        transfer = self.get(owner, match.group(1))
        try:
            parts = safefs.validate_parts(match.group(3).split("/")) if match.group(3) else []
        except safefs.PathRejected as error:
            raise TransferError(400, str(error)) from error
        return transfer, parts

    def host_directory(self, transfer: Transfer, kind: str, parts: list[str], create: bool = False) -> str:
        """Zwraca ścieżkę katalogu transferu na dysku po sprawdzeniu, że żaden składnik nie jest dowiązaniem."""
        base = transfer.input_path if kind == "input" else transfer.results_path
        if not parts:
            return base
        root_fd = os.open(base, safefs.DIRECTORY_FLAGS)
        try:
            descriptor = safefs.open_directory_chain(root_fd, parts, create=create)
            os.close(descriptor)
        except FileNotFoundError as error:
            raise TransferError(404, "Nie ma takiego katalogu w transferze.") from error
        except safefs.PathRejected as error:
            raise TransferError(409, str(error)) from error
        finally:
            os.close(root_fd)
        return os.path.join(base, *parts)

    def put_directory(self, transfer: Transfer, parts: list[str]) -> None:
        """Zakłada katalog (także pusty) w katalogu wejściowym transferu."""
        missing = [key for key in _prefixes(parts) if key not in transfer.directories]
        with transfer.lock:
            self._ensure_open(transfer)
            if transfer.entry_count() + len(missing) > self.settings.max_transfer_entries:
                raise TransferError(413, "Przekroczono liczbę pozycji transferu.")
        root_fd = os.open(transfer.input_path, safefs.DIRECTORY_FLAGS)
        try:
            descriptor = safefs.open_directory_chain(root_fd, parts, create=True)
            os.close(descriptor)
        except safefs.PathRejected as error:
            raise TransferError(409, str(error)) from error
        finally:
            os.close(root_fd)
        with transfer.lock:
            transfer.directories.update(_prefixes(parts))

    def put_file(self, transfer: Transfer, parts: list[str], body: BodyReader, declared: int | None) -> int:
        """Zapisuje plik wejściowy z treści żądania z kontrolą limitów i zwraca liczbę zapisanych bajtów.

        Zapis idzie do pliku tymczasowego w tym samym katalogu i kończy się atomową zamianą nazwy, więc przerwane wysyłanie nie
        zostawia częściowego pliku pod docelową nazwą."""
        key = "/".join(parts)
        parents = [item for item in _prefixes(parts[:-1]) if item not in transfer.directories]
        settings = self.settings
        with transfer.lock:
            self._ensure_open(transfer)
            previous = transfer.sizes.get(key)
            new_entries = (1 if previous is None else 0) + len(parents)
            if transfer.entry_count() + new_entries > settings.max_transfer_entries:
                raise TransferError(413, "Przekroczono liczbę pozycji transferu.")
            available = settings.max_transfer_bytes - (transfer.total_bytes - (previous or 0)) - transfer.pending_bytes
            budget = min(settings.max_file_bytes, available)
            if budget < 0 or (declared is not None and declared > budget):
                raise TransferError(413, "Plik przekracza limit rozmiaru pliku albo transferu.")
            reserved = declared if declared is not None else budget
            transfer.pending_bytes += reserved
            transfer.pending_entries += new_entries
        try:
            written = self._write(transfer, parts, body, declared, budget)
        finally:
            with transfer.lock:
                transfer.pending_bytes -= reserved
                transfer.pending_entries -= new_entries
        with transfer.lock:
            transfer.total_bytes += written - (transfer.sizes.get(key) or 0)
            transfer.sizes[key] = written
            transfer.directories.update(_prefixes(parts[:-1]))
        return written

    def _write(self, transfer: Transfer, parts: list[str], body: BodyReader, declared: int | None, budget: int) -> int:
        root_fd = os.open(transfer.input_path, safefs.DIRECTORY_FLAGS)
        try:
            try:
                parent = safefs.open_directory_chain(root_fd, parts[:-1], create=True)
            except safefs.PathRejected as error:
                raise TransferError(409, str(error)) from error
            try:
                return self._write_file(parent, parts[-1], body, declared, budget)
            finally:
                os.close(parent)
        except OSError as error:
            if error.errno in (errno.ENOSPC, errno.EDQUOT):
                raise TransferError(507, "Brak miejsca na zapis pliku.") from error
            raise TransferError(500, "Nie można zapisać pliku.") from error
        finally:
            os.close(root_fd)

    @staticmethod
    def _write_file(parent: int, name: str, body: BodyReader, declared: int | None, budget: int) -> int:
        try:
            if stat.S_ISDIR(os.lstat(name, dir_fd=parent).st_mode):
                raise TransferError(409, "W tym miejscu istnieje katalog o tej nazwie.")
        except FileNotFoundError:
            pass
        temporary = safefs.PART_PREFIX + secrets.token_hex(8)
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600, dir_fd=parent)
        written = 0
        try:
            while True:
                chunk = body.read(min(CHUNK, budget - written + 1))
                if not chunk:
                    break
                written += len(chunk)
                if written > budget:
                    raise TransferError(413, "Plik przekracza limit rozmiaru pliku albo transferu.")
                view = memoryview(chunk)
                while view:
                    view = view[os.write(descriptor, view):]
            if declared is not None and written != declared:
                raise TransferError(400, "Treść żądania jest krótsza od deklarowanej.")
            os.close(descriptor)
            descriptor = -1
            os.rename(temporary, name, src_dir_fd=parent, dst_dir_fd=parent)
            return written
        except BaseException:
            if descriptor >= 0:
                os.close(descriptor)
            try:
                os.unlink(temporary, dir_fd=parent)
            except OSError:
                pass
            raise

    @staticmethod
    def _ensure_open(transfer: Transfer) -> None:
        if transfer.closing:
            raise TransferError(404, "Nie ma takiego transferu.")

    def list_results(self, transfer: Transfer) -> list[tuple[str, int]]:
        """Zwraca wykaz zwykłych plików wyników (ścieżka względna, rozmiar), pomijając dowiązania i pliki specjalne."""
        root_fd = os.open(transfer.results_path, safefs.DIRECTORY_FLAGS)
        try:
            listing = []
            for parts, size in safefs.walk_files(root_fd):
                listing.append(("/".join(parts), size))
                if len(listing) >= MAX_LISTED_RESULTS:
                    break
            return listing
        finally:
            os.close(root_fd)

    def open_result(self, transfer: Transfer, parts: list[str]) -> tuple[int, int]:
        """Otwiera plik wyniku do odczytu i zwraca deskryptor oraz rozmiar, a dowiązania i pliki specjalne odrzuca."""
        root_fd = os.open(transfer.results_path, safefs.DIRECTORY_FLAGS)
        try:
            return safefs.open_regular_file(root_fd, parts)
        except (FileNotFoundError, safefs.PathRejected) as error:
            raise TransferError(404, "Nie ma takiego pliku wyniku.") from error
        finally:
            os.close(root_fd)

    def input_exists(self, transfer: Transfer, parts: list[str]) -> bool:
        """Sprawdza, czy wskazana pozycja istnieje w katalogu wejściowym transferu."""
        root_fd = os.open(transfer.input_path, safefs.DIRECTORY_FLAGS)
        try:
            return safefs.entry_exists(root_fd, parts)
        finally:
            os.close(root_fd)

    def input_summary(self, transfer: Transfer) -> tuple[int, int]:
        """Zwraca liczbę plików i łączny rozmiar katalogu wejściowego."""
        return self._summary(transfer.input_path)

    def results_summary(self, transfer: Transfer) -> tuple[int, int]:
        """Usuwa z wyników dowiązania i pliki specjalne, po czym zwraca liczbę plików i łączny rozmiar wyników."""
        root_fd = os.open(transfer.results_path, safefs.DIRECTORY_FLAGS)
        try:
            safefs.purge_unsafe(root_fd)
        finally:
            os.close(root_fd)
        return self._summary(transfer.results_path)

    def adopt_fetched(self, transfer: Transfer) -> None:
        """Przenosi zawartość katalogu `fetch/out` do katalogu wyników po usunięciu dowiązań i plików specjalnych."""
        try:
            fetch_fd = os.open(transfer.fetch_path, safefs.DIRECTORY_FLAGS)
        except FileNotFoundError:
            return
        try:
            safefs.purge_unsafe(fetch_fd)
            try:
                out_fd = safefs.open_directory(fetch_fd, "out")
            except FileNotFoundError:
                return
            try:
                results_fd = os.open(transfer.results_path, safefs.DIRECTORY_FLAGS)
                try:
                    with os.scandir(out_fd) as entries:
                        names = [entry.name for entry in entries]
                    for name in names:
                        safefs.remove_tree(results_fd, name)
                        os.rename(name, name, src_dir_fd=out_fd, dst_dir_fd=results_fd)
                finally:
                    os.close(results_fd)
            finally:
                os.close(out_fd)
        finally:
            os.close(fetch_fd)
            root_fd = os.open(transfer.path, safefs.DIRECTORY_FLAGS)
            try:
                safefs.remove_tree(root_fd, "fetch")
            finally:
                os.close(root_fd)

    def clear_results(self, transfer: Transfer) -> None:
        """Usuwa całą zawartość katalogu wyników transferu."""
        root_fd = os.open(transfer.results_path, safefs.DIRECTORY_FLAGS)
        try:
            with os.scandir(root_fd) as entries:
                names = [entry.name for entry in entries]
            for name in names:
                safefs.remove_tree(root_fd, name)
        finally:
            os.close(root_fd)

    def discard_fetched(self, transfer: Transfer) -> None:
        """Usuwa katalog tymczasowy pobierania `fetch` (na przykład po przerwanym pobraniu), jeśli istnieje."""
        root_fd = os.open(transfer.path, safefs.DIRECTORY_FLAGS)
        try:
            safefs.remove_tree(root_fd, "fetch")
        finally:
            os.close(root_fd)

    def directory_bytes(self, path: str) -> int:
        """Zwraca łączny rozmiar plików katalogu; katalog nieistniejący albo zmieniany w trakcie odczytu daje 0 (pomiar w trakcie pobierania)."""
        try:
            return self._summary(path)[1]
        except OSError:
            return 0

    @staticmethod
    def _summary(path: str) -> tuple[int, int]:
        root_fd = os.open(path, safefs.DIRECTORY_FLAGS)
        try:
            sizes = [size for _, size in safefs.walk_files(root_fd)]
        finally:
            os.close(root_fd)
        return len(sizes), sum(sizes)


def _prefixes(parts: list[str]) -> list[str]:
    return ["/".join(parts[: index + 1]) for index in range(len(parts))]

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
