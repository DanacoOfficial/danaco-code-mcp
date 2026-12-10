#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/compat.py
# Responsibility:   Adapter of the detection modules to the engine: findings, program lookup and execution through the program providers (local and remote).
# Dependencies:     danaco_git_test/finding.py, danaco_git_test/providers.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Adapter modułów wykrywania do biblioteki: ustalenie to `danaco_git_test.finding.Finding`, brak programu to ProgramMissing, a uruchomienia idą przez dostawcę programów bieżącego
przebiegu (lokalnie, a gdy programu lokalnie nie ma i skonfigurowano serwer zdalny, zdalnie z plikami śledzonymi repozytorium)."""
from __future__ import annotations

import contextlib
import contextvars
import os
import subprocess
import threading
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field

from danaco_git_test import host_guard
from danaco_git_test.finding import Finding
from danaco_git_test.providers import (
    LocalProvider,
    ProgramMissing,
    ProviderChain,
    ProviderError,
)
from danaco_git_test.settings import PREFIX, child_environment

ToolMissing = ProgramMissing
ToolFailure = ProviderError
TOOLING_PREFIXES = ("tools/standard/", "tools/git-test/")
REMOTE_MARK = "remote:"
UPLOAD_LIMIT = 64 * 1024 * 1024

_CHAIN: contextvars.ContextVar[ProviderChain] = contextvars.ContextVar("danaco_git_test_chain", default=ProviderChain(LocalProvider()))


def current_chain() -> ProviderChain:
    """Zwraca łańcuch dostawców programów bieżącego obszaru."""
    return _CHAIN.get()


@contextlib.contextmanager
def use_chain(chain: ProviderChain) -> Iterator[None]:
    """Ustawia dostawcę programów dla modułów wykrywania na czas jednego obszaru."""
    token = _CHAIN.set(chain)
    try:
        yield
    finally:
        _CHAIN.reset(token)


@dataclass
class Step:
    """Klasa Step opisuje krok grupy reguł: etap, nazwę, status, czas, wiersze opisu i ustalenia."""

    stage: str
    name: str
    status: str
    seconds: float = 0.0
    detail: list[str] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)


def need(name: str, extra: tuple[str, ...] = ()) -> str:
    """Zwraca ścieżkę programu lokalnego; gdy go nie ma, a skonfigurowano serwer zdalny, znacznik programu zdalnego; bez żadnego źródła ProgramMissing z instrukcją."""
    chain = _CHAIN.get()
    found = chain.locate(name, extra)
    if found:
        return found
    if chain.remote is not None:
        return REMOTE_MARK + name
    raise ProgramMissing(name, [f"PATH i katalogi lokalne ({', '.join(chain.local.directories) or 'brak katalogów w ' + PREFIX + 'PROGRAMS_DIR'})", f"dostawca zdalny nieskonfigurowany ({PREFIX}REMOTE_URL)"])


def read_text(path: str) -> str:
    """Czyta plik tekstowy w UTF-8 (znaki niepoprawne zastępowane) i zamyka go."""
    with open(path, encoding="utf-8", errors="replace") as stream:
        return stream.read()


def local_program(name: str, directory: str, root: str) -> str:
    """Zwraca program z `node_modules/.bin` projektu (najbliższy katalogowi, w górę do korzenia), a gdy go nie ma, program dostawcy."""
    current, stop = os.path.realpath(directory), os.path.realpath(root)
    while True:
        candidate = os.path.join(current, "node_modules", ".bin", name)
        if os.path.exists(candidate):
            return candidate
        if current == stop or os.path.dirname(current) == current:
            break
        current = os.path.dirname(current)
    return need(name)


def relative(root: str, path: str) -> str:
    """Zwraca ścieżkę względem korzenia repozytorium (ścieżki spoza korzenia zostają bez zmian)."""
    if not os.path.isabs(path):
        return os.path.normpath(path)
    real_root, real_path = os.path.realpath(root), os.path.realpath(path)
    if real_path == real_root or real_path.startswith(real_root + os.sep):
        return os.path.relpath(real_path, real_root)
    return path


def _upload(cwd: str) -> dict[str, bytes]:
    """Zbiera pliki śledzone repozytorium (względem cwd) do wysłania na serwer zdalny; przekroczenie limitu rozmiaru to ProviderError."""
    names = subprocess.run(["git", "-C", cwd, "ls-files", "-z", "--cached", "--others", "--exclude-standard"], capture_output=True, text=True, check=False).stdout.split("\0")
    files: dict[str, bytes] = {}
    total = 0
    for name in names:
        path = os.path.join(cwd, name)
        if name and os.path.isfile(path):
            with open(path, "rb") as stream:
                content = stream.read()
            total += len(content)
            if total > UPLOAD_LIMIT:
                raise ProviderError(f"pliki projektu do wysłania na serwer zdalny przekraczają {UPLOAD_LIMIT // (1024 * 1024)} MiB")
            files[name] = content
    return files


def _stream(argv: list[str], cwd: str, timeout: int, environment: dict[str, str], on_line: Callable[[str], None]) -> tuple[int, str, str]:
    """Uruchamia program lokalnie i przekazuje każdy wiersz standardowego wyjścia do `on_line` w chwili jego wypisania; zwraca kod i oba wyjścia."""
    expired: list[bool] = []
    with subprocess.Popen(argv, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=environment, errors="replace") as process:
        output, error_stream = process.stdout, process.stderr
        if output is None or error_stream is None:
            raise ProviderError(f"nie otwarto wyjścia programu {argv[0]}")
        errors: list[str] = []
        reader = threading.Thread(target=lambda: errors.append(error_stream.read()), daemon=True)
        reader.start()
        timer = threading.Timer(timeout, lambda: (expired.append(True), process.kill()))
        timer.start()
        lines = []
        try:
            for line in output:
                lines.append(line)
                on_line(line)
            code = process.wait()
        finally:
            timer.cancel()
            reader.join(timeout=5)
    if expired:
        raise ProviderError(f"przekroczono limit czasu {timeout} s: {' '.join(argv[:3])}")
    return code, "".join(lines), "".join(errors)


def run_tool(argv: list[str], cwd: str, timeout: int, environment: dict[str, str] | None = None, on_line: Callable[[str], None] | None = None) -> tuple[int, str, str]:
    """Uruchamia program (lokalnie albo zdalnie) i zwraca kod, standardowe wyjście i wyjście błędów; przekroczenie czasu to ProviderError.

    Czytnik `on_line` dostaje wiersze standardowego wyjścia programu lokalnego na bieżąco (wynik każdego testu); program zdalny zwraca wyjście dopiero po zakończeniu."""
    chain = _CHAIN.get()
    program, arguments = argv[0], argv[1:]
    if program.startswith(REMOTE_MARK):
        if chain.remote is None:
            raise ProgramMissing(program[len(REMOTE_MARK):], ["dostawca zdalny nieskonfigurowany"])
        done = chain.remote.run(program[len(REMOTE_MARK):], arguments, cwd, files=_upload(cwd), timeout=timeout)
        return done.code, done.stdout, done.stderr
    host_guard.check(program)
    environment_final = child_environment()
    environment_final.setdefault("NODE_DISABLE_COMPILE_CACHE", "1")  # Node nie zostawia katalogu node-compile-cache w TMPDIR przebiegu.
    environment_final.update(environment or {})
    try:
        if on_line is not None:
            return _stream(argv, cwd, timeout, environment_final, on_line)
        done = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, timeout=timeout, env=environment_final, check=False, errors="replace")
    except subprocess.TimeoutExpired as error:
        raise ProviderError(f"przekroczono limit czasu {timeout} s: {' '.join(argv[:3])}") from error
    except OSError as error:
        raise ProviderError(f"nie uruchomiono {argv[0]}: {error}") from error
    return done.returncode, done.stdout, done.stderr

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
