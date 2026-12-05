# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git/src/danaco_git/repo.py
# Responsibility:   Wywołania `git` przez subprocess bez powłoki, rozpoznanie repozytorium oraz kontrola ścieżek i rewizji.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Wywołania `git` przez subprocess bez powłoki, rozpoznanie repozytorium oraz kontrola ścieżek i rewizji."""
from __future__ import annotations

import os
import re
import shutil
import signal
import subprocess

from danaco_core import mcp_environment, mcp_guard

TIMEOUT_VARIABLE = "DANACO_CODE_MCP_GIT_TIMEOUT_S"
DEFAULT_TIMEOUT_S = 30
_REVISION = re.compile(r"^[A-Za-z0-9_./~^@{}+,-]+$")


class GitError(Exception):
    """Błąd operacji git; `code` należy do zamkniętej listy kodów rdzenia."""

    def __init__(self, code: str, message: str, hint: str = "") -> None:
        super().__init__(message)
        self.code, self.message, self.hint = code, message, hint


def executable() -> str:
    return shutil.which("git") or "/usr/bin/git"


def timeout_seconds() -> int:
    return max(1, mcp_environment.env_int(TIMEOUT_VARIABLE, DEFAULT_TIMEOUT_S))


def environment(readonly: bool = True) -> dict[str, str]:
    extra = {"LC_ALL": "C.UTF-8", "GIT_TERMINAL_PROMPT": "0", "GIT_EDITOR": "true", "GIT_PAGER": "cat"}
    if readonly:
        extra.update(GIT_OPTIONAL_LOCKS="0", GIT_CONFIG_NOSYSTEM="1", GIT_ATTR_NOSYSTEM="1")
    return mcp_environment.command_environment(**extra)


def command(args: list[str], readonly: bool = True, overrides: tuple[str, ...] = ()) -> list[str]:
    """Zwraca pełne polecenie git. Odczyt wyłącza wykonywanie kodu z konfiguracji repozytorium (fsmonitor, haki, filtry z `overrides`)."""
    settings = ["core.quotepath=off", "color.ui=never", "core.fsmonitor=false"]
    if readonly:
        settings += ["core.hooksPath=/dev/null", "core.untrackedCache=false", *overrides]
    return [executable(), *(part for item in settings for part in ("-c", item)), *args]


def _kill_group(process: subprocess.Popen[str]) -> None:
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        process.kill()


def _execute(root: str, full: list[str], stdin: str | None, readonly: bool) -> subprocess.CompletedProcess[str]:
    """Uruchamia polecenie we własnej grupie procesów; po przekroczeniu limitu zabija całą grupę (także haki i filtry potomne)."""
    limit = timeout_seconds()
    try:
        process = subprocess.Popen(full, cwd=root, stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", env=environment(readonly),
                                   start_new_session=True)
    except OSError as error:
        raise GitError("not_found", f"Nie można uruchomić git: {error.strerror or error}.") from None
    try:
        out, err = process.communicate(stdin, timeout=limit)
    except subprocess.TimeoutExpired:
        _kill_group(process)
        try:
            process.communicate(timeout=2)
        except subprocess.TimeoutExpired:
            pass
        raise GitError("timeout", f"Polecenie git przekroczyło limit {limit} s.") from None
    return subprocess.CompletedProcess(full, process.returncode, out, err)


def filter_overrides(root: str) -> tuple[str, ...]:
    """Ustawienia `-c` zerujące polecenia filtrów `filter.<nazwa>.{clean,smudge,process}` z konfiguracji, aby odczyt ich nie uruchamiał."""
    done = _execute(root, command(["config", "--name-only", "--get-regexp", r"^filter\."], readonly=False), None, False)
    names: list[str] = []
    for line in done.stdout.splitlines():
        driver, _, variable = line[len("filter."):].rpartition(".")
        if driver and variable in ("clean", "smudge", "process", "required"):
            names.append(f"filter.{driver}.{variable}={'false' if variable == 'required' else ''}")
    return tuple(dict.fromkeys(names))


def run(root: str, args: list[str], *, stdin: str | None = None, readonly: bool = True, allow_failure: bool = False) -> str:
    """Wykonuje `git <args>` w `root` i zwraca standardowe wyjście; błąd polecenia to GitError (chyba że `allow_failure`)."""
    done = _execute(root, command(args, readonly, filter_overrides(root) if readonly else ()), stdin, readonly)
    if done.returncode != 0 and not allow_failure:
        message = mcp_guard.mask((done.stderr or done.stdout).strip()) or f"git zakończył się kodem {done.returncode}"
        raise GitError("invalid_argument", message[:600])
    return done.stdout


def resolve(path: str | None, op: str = "read", tool: str = "") -> str:
    """Katalog główny repozytorium zawierającego `path` (domyślnie katalog serwera); ścieżki chronione są odrzucane."""
    try:
        real = mcp_guard.check_path(op, path or os.getcwd(), tool=tool)
    except mcp_guard.PolicyDenied as error:
        raise GitError("protected_path", str(error)) from None
    directory = real if os.path.isdir(real) else os.path.dirname(real)
    if not os.path.isdir(directory):
        raise GitError("not_found", f"Katalog nie istnieje: {directory}.")
    top = run(directory, ["rev-parse", "--show-toplevel"], allow_failure=True).strip()
    if not top:
        raise GitError("not_found", f"To nie jest repozytorium git: {directory}.", "Wskaż katalog repozytorium w polu repo.")
    try:
        return mcp_guard.check_path(op, top, tool=tool)
    except mcp_guard.PolicyDenied as error:
        raise GitError("protected_path", str(error)) from None


def relative_paths(root: str, paths: list[str] | None, op: str = "read", tool: str = "") -> list[str]:
    """Ścieżki względem `root` po kontroli polityki; ścieżka poza repozytorium jest odrzucana."""
    result: list[str] = []
    for item in paths or []:
        try:
            real = mcp_guard.check_path(op, item, cwd=root, tool=tool)
        except mcp_guard.PolicyDenied as error:
            raise GitError("protected_path", str(error)) from None
        if os.path.commonpath([root, real]) != root:
            raise GitError("invalid_argument", f"Ścieżka leży poza repozytorium: {item}.")
        result.append(os.path.relpath(real, root))
    return result


def revision(value: str, name: str = "rev") -> str:
    """Poprawna nazwa rewizji (bez opcji, białych znaków i dwukropka, który wskazywałby zawartość pliku `rewizja:ścieżka`)."""
    text = (value or "").strip()
    if not text or text.startswith("-") or not _REVISION.match(text):
        raise GitError("invalid_argument", f"Pole {name} zawiera niedozwoloną rewizję: {value!r}.")
    return text


def commit_of(root: str, value: str, name: str = "rev") -> str:
    """Pełny skrót rewizji (commit) wskazanej nazwy; obiekty inne niż rewizja (blob, drzewo) są odrzucane."""
    text = revision(value, name)
    resolved = run(root, ["rev-parse", "--verify", "--quiet", "--end-of-options", text + "^{commit}"], allow_failure=True).strip()
    if not resolved:
        raise GitError("invalid_argument", f"Pole {name} nie wskazuje rewizji: {value!r}.")
    return resolved


def protected_pathspecs(root: str, listing: list[str], paths: list[str] | None = None) -> tuple[list[str], int]:
    """Wykluczenia pathspec dla plików chronionych (`mcp_guard.is_protected`) spośród tych, które wypisuje `listing` (polecenie z `--name-only`).

    Zwraca (wzorce `:(exclude,literal)…`, liczba ukrytych plików). Rozpoznawanie rename jest wyłączone, więc każda ścieżka jest oceniana osobno."""
    names = [item for item in run(root, [*listing, "--name-only", "-z", "--no-renames", "--", *(paths or [])]).split("\0") if item]
    hidden = [item for item in names if mcp_guard.is_protected(item, root)]
    return [f":(exclude,literal){item}" for item in hidden], len(hidden)


def branch_name(root: str, value: str) -> str:
    """Zwraca nazwę gałęzi zgodną z `git check-ref-format --branch`."""
    text = (value or "").strip()
    if not text or text.startswith("-"):
        raise GitError("invalid_argument", f"Niedozwolona nazwa gałęzi: {value!r}.")
    run(root, ["check-ref-format", "--branch", text])
    return text


def current_branch(root: str) -> str:
    return run(root, ["rev-parse", "--abbrev-ref", "HEAD"], allow_failure=True).strip() or "HEAD"


def head_branch(root: str) -> str:
    """Zwraca gałąź wskazywaną przez HEAD (także nieutworzoną); pusty napis przy odłączonym HEAD."""
    return run(root, ["symbolic-ref", "--quiet", "--short", "HEAD"], allow_failure=True).strip()


def git_directory(root: str) -> str:
    return run(root, ["rev-parse", "--absolute-git-dir"]).strip()


def operation_in_progress(root: str) -> str:
    """Zwraca nazwę trwającej operacji wieloetapowej (rebase, cherry-pick, revert) albo pusty napis."""
    directory = git_directory(root)
    for name, label in (("rebase-merge", "rebase"), ("rebase-apply", "rebase"), ("CHERRY_PICK_HEAD", "cherry-pick"), ("REVERT_HEAD", "revert")):
        if os.path.exists(os.path.join(directory, name)):
            return label
    return ""

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
