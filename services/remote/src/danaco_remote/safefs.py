# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/remote/src/danaco_remote/safefs.py
# Responsibility:   Operacje na plikach transferu odporne na ścieżki wychodzące i dowiązania symboliczne.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Operacje na plikach transferu odporne na ścieżki wychodzące i dowiązania symboliczne.

Każda operacja przechodzi po katalogach składnik po składniku na deskryptorach katalogów z flagą `O_NOFOLLOW`, więc dowiązanie
symboliczne w dowolnym miejscu ścieżki kończy się odrzuceniem, a nie podążeniem za nim. Ścieżki względne są walidowane przed
użyciem: pusty składnik, kropka, podwójna kropka, znak zerowy, znak sterujący i ukośnik wsteczny są niedozwolone.
"""
from __future__ import annotations

import os
import stat
import urllib.parse
from collections.abc import Iterator

MAX_SEGMENT_BYTES = 255
MAX_PATH_BYTES = 1024
MAX_DEPTH = 32
PART_PREFIX = ".danaco-part-"
DIRECTORY_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC


class PathRejected(ValueError):
    """Ścieżka naruszyła zasady bezpieczeństwa albo koliduje z istniejącą pozycją."""


def parse_url_path(raw: str, allow_trailing_slash: bool = False) -> tuple[list[str], bool]:
    """Dzieli zakodowaną ścieżkę adresu na składniki i zwraca je razem z informacją o końcowym ukośniku.

    Dekodowanie procentowe następuje po podziale, więc zakodowany ukośnik nie tworzy nowego składnika, tylko jest odrzucany."""
    trailing = raw.endswith("/")
    if trailing and not allow_trailing_slash:
        raise PathRejected("Ścieżka nie może kończyć się ukośnikiem.")
    try:
        parts = [urllib.parse.unquote(piece, errors="strict") for piece in (raw[:-1] if trailing else raw).split("/")]
    except UnicodeDecodeError as error:
        raise PathRejected("Ścieżka zawiera niepoprawne kodowanie znaków.") from error
    return validate_parts(parts), trailing


def validate_parts(parts: list[str]) -> list[str]:
    """Sprawdza składniki ścieżki względnej i zwraca je bez zmian albo zgłasza `PathRejected`."""
    if not parts or len(parts) > MAX_DEPTH:
        raise PathRejected("Ścieżka jest pusta albo zbyt głęboka.")
    total = 0
    for part in parts:
        try:
            encoded = part.encode("utf-8")
        except UnicodeEncodeError as error:
            raise PathRejected("Składnik ścieżki zawiera niepoprawne znaki.") from error
        total += len(encoded) + 1
        if part in ("", ".", "..") or len(encoded) > MAX_SEGMENT_BYTES or part.startswith(PART_PREFIX):
            raise PathRejected("Składnik ścieżki jest niedozwolony.")
        if any(ord(char) < 32 or ord(char) == 127 or char in "/\\" for char in part):
            raise PathRejected("Składnik ścieżki zawiera niedozwolony znak.")
    if total > MAX_PATH_BYTES:
        raise PathRejected("Ścieżka jest zbyt długa.")
    return parts


def open_directory(parent_fd: int, name: str) -> int:
    """Otwiera podkatalog bez podążania za dowiązaniem; brak katalogu zgłasza `FileNotFoundError`, a pozostałe błędy `PathRejected`."""
    try:
        return os.open(name, DIRECTORY_FLAGS, dir_fd=parent_fd)
    except FileNotFoundError:
        raise
    except OSError as error:
        raise PathRejected("Składnik ścieżki nie jest katalogiem albo jest dowiązaniem.") from error


def open_directory_chain(root_fd: int, parts: list[str], create: bool = False) -> int:
    """Otwiera katalog wskazany składnikami względem `root_fd`; przy `create` brakujące katalogi są zakładane (tryb 0700).

    Wynikowy deskryptor należy do wołającego. Przy błędzie wszystkie pośrednie deskryptory są zamykane."""
    current = os.dup(root_fd)
    try:
        for part in parts:
            try:
                following = open_directory(current, part)
            except FileNotFoundError:
                if not create:
                    raise
                try:
                    os.mkdir(part, 0o700, dir_fd=current)
                except FileExistsError:
                    pass
                following = open_directory(current, part)
            os.close(current)
            current = following
        return current
    except BaseException:
        os.close(current)
        raise


def open_regular_file(root_fd: int, parts: list[str]) -> tuple[int, int]:
    """Otwiera zwykły plik do odczytu i zwraca deskryptor oraz rozmiar; dowiązanie albo plik specjalny kończy się `PathRejected`."""
    parent = open_directory_chain(root_fd, parts[:-1])
    try:
        try:
            descriptor = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=parent)
        except FileNotFoundError:
            raise
        except OSError as error:
            raise PathRejected("Pozycja jest dowiązaniem albo plikiem niedostępnym.") from error
    finally:
        os.close(parent)
    info = os.fstat(descriptor)
    if not stat.S_ISREG(info.st_mode):
        os.close(descriptor)
        raise PathRejected("Pozycja nie jest zwykłym plikiem.")
    return descriptor, info.st_size


def entry_exists(root_fd: int, parts: list[str]) -> bool:
    """Sprawdza bez podążania za dowiązaniami, czy wskazana pozycja (plik albo katalog) istnieje."""
    try:
        parent = open_directory_chain(root_fd, parts[:-1])
    except (FileNotFoundError, PathRejected):
        return False
    try:
        info = os.lstat(parts[-1], dir_fd=parent)
    except OSError:
        return False
    finally:
        os.close(parent)
    return stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)


def walk_entries(directory_fd: int, prefix: tuple[str, ...] = (), depth: int = 0) -> Iterator[tuple[tuple[str, ...], bool, int]]:
    """Wylicza katalogi i zwykłe pliki drzewa jako trójki (składniki ścieżki, czy katalog, rozmiar); pozostałe pozycje są pomijane."""
    if depth > MAX_DEPTH:
        return
    with os.scandir(directory_fd) as entries:
        listing = sorted(entries, key=lambda entry: entry.name)
    for entry in listing:
        try:
            if entry.is_symlink():
                continue
            if entry.is_dir(follow_symlinks=False):
                try:
                    child = open_directory(directory_fd, entry.name)
                except (FileNotFoundError, PathRejected):
                    continue
                try:
                    yield (*prefix, entry.name), True, 0
                    yield from walk_entries(child, (*prefix, entry.name), depth + 1)
                finally:
                    os.close(child)
            elif entry.is_file(follow_symlinks=False):
                yield (*prefix, entry.name), False, entry.stat(follow_symlinks=False).st_size
        except OSError:
            continue


def walk_files(directory_fd: int) -> Iterator[tuple[tuple[str, ...], int]]:
    """Wylicza zwykłe pliki drzewa jako pary (składniki ścieżki, rozmiar); dowiązania i pliki specjalne są pomijane."""
    for parts, is_directory, size in walk_entries(directory_fd):
        if not is_directory:
            yield parts, size


def purge_unsafe(directory_fd: int, depth: int = 0) -> int:
    """Usuwa z drzewa dowiązania i pliki specjalne; zwraca liczbę usuniętych pozycji."""
    removed = 0
    with os.scandir(directory_fd) as entries:
        listing = list(entries)
    for entry in listing:
        try:
            info = os.lstat(entry.name, dir_fd=directory_fd)
            if stat.S_ISDIR(info.st_mode):
                if depth >= MAX_DEPTH:
                    remove_tree(directory_fd, entry.name)
                    removed += 1
                    continue
                child = open_directory(directory_fd, entry.name)
                try:
                    removed += purge_unsafe(child, depth + 1)
                finally:
                    os.close(child)
            elif not stat.S_ISREG(info.st_mode):
                os.unlink(entry.name, dir_fd=directory_fd)
                removed += 1
        except (OSError, PathRejected):
            continue
    return removed


def remove_tree(parent_fd: int, name: str) -> None:
    """Usuwa pozycję rekurencyjnie bez podążania za dowiązaniami; katalogi bez uprawnień są najpierw odblokowywane."""
    try:
        info = os.lstat(name, dir_fd=parent_fd)
    except FileNotFoundError:
        return
    if not stat.S_ISDIR(info.st_mode):
        os.unlink(name, dir_fd=parent_fd)
        return
    try:
        descriptor = os.open(name, DIRECTORY_FLAGS, dir_fd=parent_fd)
    except PermissionError:
        locator = os.open(name, os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=parent_fd)
        try:
            os.chmod(f"/proc/self/fd/{locator}", 0o700)
        finally:
            os.close(locator)
        descriptor = os.open(name, DIRECTORY_FLAGS, dir_fd=parent_fd)
    try:
        os.fchmod(descriptor, 0o700)
        with os.scandir(descriptor) as entries:
            children = [entry.name for entry in entries]
        for child in children:
            remove_tree(descriptor, child)
    finally:
        os.close(descriptor)
    os.rmdir(name, dir_fd=parent_fd)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
