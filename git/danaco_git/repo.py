# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Wywołania `git` przez subprocess bez powłoki, rozpoznanie repozytorium oraz kontrola ścieżek i rewizji."""
from __future__ import annotations

import os
import re
import shutil
import subprocess

from danaco_core import mcp_environment, mcp_guard

TIMEOUT_VARIABLE = "DANACO_CODE_CLI_TOOLS_GIT_TIMEOUT_S"
DEFAULT_TIMEOUT_S = 30
_REVISION = re.compile(r"^[A-Za-z0-9_./~^@{}:+,-]+$")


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
        extra["GIT_OPTIONAL_LOCKS"] = "0"
    return mcp_environment.command_environment(**extra)


def run(root: str, args: list[str], *, stdin: str | None = None, readonly: bool = True, allow_failure: bool = False) -> str:
    """Wykonuje `git <args>` w `root` i zwraca standardowe wyjście; błąd polecenia to GitError (chyba że `allow_failure`)."""
    command = [executable(), "-c", "core.quotepath=off", "-c", "color.ui=never", *args]
    try:
        done = subprocess.run(command, cwd=root, input=stdin, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=timeout_seconds(), env=environment(readonly), check=False)
    except subprocess.TimeoutExpired:
        raise GitError("timeout", f"Polecenie git przekroczyło limit {timeout_seconds()} s.") from None
    except OSError as error:
        raise GitError("not_found", f"Nie można uruchomić git: {error.strerror or error}.") from None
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
    """Poprawna nazwa rewizji (bez opcji i białych znaków)."""
    text = (value or "").strip()
    if not text or text.startswith("-") or not _REVISION.match(text):
        raise GitError("invalid_argument", f"Pole {name} zawiera niedozwoloną rewizję: {value!r}.")
    return text


def branch_name(root: str, value: str) -> str:
    """Nazwa gałęzi zgodna z `git check-ref-format --branch`."""
    text = (value or "").strip()
    if not text or text.startswith("-"):
        raise GitError("invalid_argument", f"Niedozwolona nazwa gałęzi: {value!r}.")
    run(root, ["check-ref-format", "--branch", text])
    return text


def current_branch(root: str) -> str:
    return run(root, ["rev-parse", "--abbrev-ref", "HEAD"], allow_failure=True).strip() or "HEAD"
