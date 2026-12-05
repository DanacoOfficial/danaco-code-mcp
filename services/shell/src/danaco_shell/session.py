# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/shell/src/danaco_shell/session.py
# Responsibility:   Trwała sesja bash narzędzia Bash.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Trwała sesja bash narzędzia Bash: jeden długotrwały proces `bash` na sesję i nazwę powłoki.

Polecenie trafia do pliku `user.sh` w katalogu zadania (`job-N`) i jest wykonywane przez `source` w procesie sesji, więc katalog roboczy,
zmienne (także nieeksportowane), funkcje, aliasy, `set -o`/`shopt` i aktywacje środowisk przechodzą do kolejnych poleceń. Po każdym
poleceniu powłoka zapisuje migawkę stanu (`state.sh`, `cwd`), `result.json` w formacie runnera zadań i sygnał końca na deskryptorze 3.
Polecenie dłuższe niż czas pierwszego planu zostaje w tle jako zadanie `Jobs`; następne wywołanie dostaje nową powłokę odtworzoną z migawki.
"""
from __future__ import annotations

import contextlib
import os
import re
import shlex
import signal
import subprocess
import threading
import time
from collections.abc import Callable
from typing import Any

from danaco_shell import jobs

NAME_RE = re.compile(r"[A-Za-z0-9_-]{1,32}")
DEFAULT_NAME = "main"
READY_TIMEOUT_S = 15.0
SKIPPED_VARIABLES = ("BASH*", "EUID", "PPID", "UID", "SHELLOPTS", "BASHOPTS", "FUNCNAME", "GROUPS", "HISTCMD", "LINENO", "RANDOM",
                     "SRANDOM", "SECONDS", "EPOCHREALTIME", "EPOCHSECONDS", "PIPESTATUS", "DIRSTACK", "COMP_*", "_", "__danaco*", "PWD",
                     "SHLVL", "OPTIND", "OPTERR", "HOSTNAME", "HOSTTYPE", "MACHTYPE", "OSTYPE", "IFS", "PS1", "PS2", "PS4", "MAILCHECK",
                     "HISTFILE", "HISTFILESIZE", "HISTSIZE", "COLUMNS", "LINES")

#: Mikrosekundy od epoki jako liczba całkowita; separator dziesiętny zależy od ustawień regionalnych (`.` albo `,`), więc usuwane są oba.
EPOCH_MICROSECONDS = "${EPOCHREALTIME/[.,]/}"

#: Definicje pomocnicze sesji; `__danaco_done` zapisuje migawkę stanu i wynik polecenia, potem sygnał końca na fd 3.
BOOTSTRAP = r"""
exec 3>&"$__DANACO_SIGNAL_FD"; exec {__DANACO_SIGNAL_FD}>&-; builtin unset __DANACO_SIGNAL_FD
builtin set +o history 2>/dev/null; builtin unset PROMPT_COMMAND
__danaco_state() {
  local IFS=$' \t\n' __danaco_f="$1" __danaco_v __danaco_e="" __danaco_m
  builtin set +f
  [ ! -f "$__DANACO_STATE_DIR/shell.pid" ] || [ "$(<"$__DANACO_STATE_DIR/shell.pid")" = "$$" ] || return 0
  __danaco_m=$(builtin umask); builtin umask 077
  {
    builtin alias -p
    while IFS= read -r __danaco_v; do
      case "$__danaco_v" in __danaco*) continue ;; esac
      builtin declare -f -- "$__danaco_v" 2>/dev/null
    done < <(builtin compgen -A function)
    while IFS= read -r __danaco_v; do
      case "$__danaco_v" in %SKIP%) continue ;; esac
      builtin declare -p -- "$__danaco_v" 2>/dev/null
    done < <(builtin compgen -v)
    while IFS= read -r __danaco_v; do __danaco_e+=" $__danaco_v"; done < <(builtin compgen -e)
    builtin printf '__danaco_exported=%q\n' "$__danaco_e "
    builtin shopt -p
    while IFS= read -r __danaco_v; do
      case "$__danaco_v" in *' history'|*' errexit') continue ;; esac
      builtin printf '%s\n' "$__danaco_v"
    done < <(builtin set +o)
  } >| "$__danaco_f.tmp" 2>/dev/null && command mv -f -- "$__danaco_f.tmp" "$__danaco_f"
  builtin printf '%s' "$PWD" >| "$__DANACO_STATE_DIR/cwd.tmp" && command mv -f -- "$__DANACO_STATE_DIR/cwd.tmp" "$__DANACO_STATE_DIR/cwd"
  builtin umask "$__danaco_m"
}
# Migawkę wczytuje wiersz najwyższego poziomu (declare w funkcji tworzy zmienne lokalne); funkcja usuwa zmienne spoza migawki.
__danaco_restore() {
  local IFS=$' \t\n' __danaco_v
  builtin set +f
  if [ -n "${__danaco_exported:-}" ]; then
    for __danaco_v in $(builtin compgen -e); do
      case "$__danaco_exported" in *" $__danaco_v "*) ;; *) case "$__danaco_v" in DANACO_*|TMPDIR|PATH|HOME) ;; *) builtin unset -- "$__danaco_v" ;; esac ;; esac
    done
  fi
  [ -f "$__DANACO_STATE_DIR/cwd" ] && builtin cd -- "$(<"$__DANACO_STATE_DIR/cwd")" 2>/dev/null
  return 0
}
__danaco_done() {
  local __danaco_d="$1" __danaco_rc="$2" __danaco_t1=%EPOCH%
  __danaco_state "$__DANACO_STATE_DIR/state.sh"
  builtin printf '%s' "$PWD" >| "$__danaco_d/cwd"
  builtin printf '{"exitCode": %d, "signal": "", "timedOut": false, "stopped": false, "usage": {}, "ended": %d.%06d, "durationMs": %d}\n' \
    "$__danaco_rc" "$((__danaco_t1 / 1000000))" "$((__danaco_t1 % 1000000))" "$(((__danaco_t1 - __danaco_t0) / 1000))" \
    >| "$__danaco_d/result.json.tmp" && command mv -f -- "$__danaco_d/result.json.tmp" "$__danaco_d/result.json"
  builtin printf 'done %s %s\n' "$__danaco_rc" "$__danaco_d" >&3
}
""".replace("%SKIP%", "|".join(SKIPPED_VARIABLES)).replace("%EPOCH%", EPOCH_MICROSECONDS)


def limit_prefix(limits: dict[str, int]) -> str:
    """Nakłada ograniczenia polecenia pierwszego planu w podpowłoce: pamięć wirtualna (MB), czas CPU (s), obniżenie priorytetu (nice).
    Podpowłoka chroni proces sesji przed limitem, a stan sesji po takim poleceniu się nie zmienia."""
    parts = []
    if int(limits.get("max_mem_mb") or 0) > 0:
        parts.append(f"ulimit -S -v {int(limits['max_mem_mb']) * 1024} || exit 125; ")
    if int(limits.get("max_cpu_s") or 0) > 0:
        parts.append(f"ulimit -S -t {int(limits['max_cpu_s'])} || exit 125; ")
    if int(limits.get("nice") or 0) > 0:
        parts.append(f"renice -n {int(limits['nice'])} -p $BASHPID >/dev/null 2>&1; ")
    return "".join(parts)


class SessionBusy(RuntimeError):
    """Powłoka wykonuje inne polecenie (wywołania tej samej powłoki są szeregowane)."""


class ShellSession:
    """Klasa prowadzi proces `bash` sesji z kanałem sygnałów końca (fd 3) i wykonuje jedno polecenie naraz."""

    def __init__(self, name: str, state_dir: str, env: dict[str, str], cwd: str) -> None:
        self.name, self.state_dir = name, state_dir
        os.makedirs(state_dir, mode=0o700, exist_ok=True)
        read_fd, write_fd = os.pipe()
        env = dict(env, __DANACO_STATE_DIR=state_dir, __DANACO_SIGNAL_FD=str(write_fd))
        log = os.open(os.path.join(state_dir, "shell.log"), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        try:
            self.proc = subprocess.Popen(["bash", "--noprofile", "--norc"], stdin=subprocess.PIPE, stdout=log, stderr=log, cwd=cwd,
                                         env=env, start_new_session=True, pass_fds=(write_fd,), close_fds=True)
        except BaseException:
            os.close(read_fd)
            raise
        finally:
            os.close(log)
            os.close(write_fd)
        # Tylko powłoka o tym PID zapisuje migawkę; odłączona poprzednia powłoka po zakończeniu polecenia jej nie nadpisuje.
        jobs.atomic_write(os.path.join(state_dir, "shell.pid"), str(self.proc.pid))
        self._signals = os.fdopen(read_fd, "r", encoding="utf-8", errors="replace")
        self._lock = threading.Lock()
        self._waiters: dict[str, Callable[[int], None]] = {}
        self._ready = threading.Event()
        self.restored = False
        self.current: jobs.Job | None = None
        self.detached = False
        threading.Thread(target=self._read_signals, daemon=True).start()
        self._send(BOOTSTRAP)
        self._send('[ -f "$__DANACO_STATE_DIR/state.sh" ] && builtin source -- "$__DANACO_STATE_DIR/state.sh" 2>/dev/null; '
                   "__danaco_restore; builtin printf 'ready\\n' >&3")
        self.restored = os.path.isfile(os.path.join(state_dir, "state.sh"))
        if not self._ready.wait(READY_TIMEOUT_S):
            self.close()
            raise RuntimeError("Powłoka sesji nie zgłosiła gotowości.")

    @property
    def pid(self) -> int:
        return self.proc.pid

    def alive(self) -> bool:
        return self.proc.poll() is None

    def busy(self) -> bool:
        return self._lock.locked()

    def _send(self, text: str) -> None:
        if self.proc.stdin is None:
            raise BrokenPipeError("stdin powłoki zamknięte")
        self.proc.stdin.write((text.rstrip("\n") + "\n").encode("utf-8"))
        self.proc.stdin.flush()

    def _read_signals(self) -> None:
        for line in self._signals:
            parts = line.rstrip("\n").split(" ", 2)
            if parts[0] == "ready":
                self._ready.set()
            elif parts[0] == "done" and len(parts) == 3:
                callback = self._waiters.pop(parts[2], None)
                if callback is not None:
                    with contextlib.suppress(Exception):
                        callback(int(parts[1]) if parts[1].lstrip("-").isdigit() else 1)
        code = self.proc.wait()
        self._signals.close()
        for directory, callback in list(self._waiters.items()):
            self._waiters.pop(directory, None)
            with contextlib.suppress(Exception):
                callback(code if code < 0 else code + 1000)

    def acquire(self, timeout: float) -> None:
        if not self._lock.acquire(timeout=max(0.0, timeout)):
            raise SessionBusy(self.current.job_id if self.current else "")

    def release(self) -> None:
        with contextlib.suppress(RuntimeError):
            self._lock.release()

    def run(self, job: jobs.Job, *, one_off_cwd: str = "", one_off_env: dict[str, str] | None = None, merge_stderr: bool = False,
            on_done: Callable[[int], None], start_cwd: str = "", limits: dict[str, int] | None = None) -> None:
        """Wysyła polecenie zadania do powłoki; `on_done(kod)` woła wątek sygnałów (kod ≥ 1000 albo < 0 = koniec procesu powłoki).
        `start_cwd` przenosi powłokę do podanego katalogu przed poleceniem (na przykład po wyjściu z katalogu chronionego)."""
        directory = job.directory
        user = os.path.join(directory, "user.sh")
        jobs.atomic_write(user, job.command + "\n")
        quoted = shlex.quote(directory)
        stdin = shlex.quote(job.stdin_path) if job.stdin_path else "/dev/null"
        body = f"builtin source -- {shlex.quote(user)}"
        restrictions = limit_prefix(limits or {})
        if one_off_cwd or one_off_env or restrictions:
            exports = "".join(f"builtin export {name}={shlex.quote(value)}; " for name, value in (one_off_env or {}).items())
            cd = f"builtin cd -- {shlex.quote(one_off_cwd)} || builtin exit 1; " if one_off_cwd else ""
            body = f"( {restrictions}{cd}{exports}{body} )"
        if start_cwd:
            body = f"builtin cd -- {shlex.quote(start_cwd)} 2>/dev/null; {body}"
        errors = "2>&1" if merge_stderr else f"2>|{shlex.quote(job.stderr_path)}"
        self.current = job
        self._waiters[directory] = on_done
        line = (f"__danaco_t0={EPOCH_MICROSECONDS}; {{ {body}; }} <{stdin} >|{shlex.quote(job.stdout_path)} {errors} 3>&-; "
                f"__danaco_done {quoted} \"$?\"")
        self._send(line)

    def detach(self) -> None:
        """Polecenie zostaje w tle: powłoka nie przyjmuje kolejnych poleceń i kończy się po bieżącym (EOF na stdin)."""
        self.detached = True
        with contextlib.suppress(OSError, ValueError):
            if self.proc.stdin is not None:
                self.proc.stdin.close()

    def close(self, kill: bool = True) -> None:
        self.detach()
        if kill and self.alive():
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.killpg(self.proc.pid, signal.SIGTERM)
            try:
                self.proc.wait(3)
            except subprocess.TimeoutExpired:
                with contextlib.suppress(ProcessLookupError, PermissionError):
                    os.killpg(self.proc.pid, signal.SIGKILL)

    def cwd(self) -> str:
        try:
            with open(os.path.join(self.state_dir, "cwd"), encoding="utf-8") as handle:
                return handle.read()
        except OSError:
            return ""


class SessionPool:
    """Powłoki jednej sesji Code CLI: nazwa na `ShellSession`; powłoka odłączona albo martwa jest zastępowana nową z migawki."""

    def __init__(self, root: str) -> None:
        self.root = root
        self._sessions: dict[str, ShellSession] = {}
        self._lock = threading.Lock()

    def state_dir(self, name: str) -> str:
        return os.path.join(self.root, "shells", name)

    def get(self, name: str, env_fn: Callable[[], dict[str, str]], cwd: str) -> tuple[ShellSession, str]:
        """Powłoka o nazwie `name` i powód jej utworzenia: `""` (istniejąca), `new`, `restored` (po odłączeniu, `exit` albo awarii)."""
        with self._lock:
            session = self._sessions.get(name)
            if session is not None and session.alive() and not session.detached:
                return session, ""
            session = ShellSession(name, self.state_dir(name), env_fn(), cwd)
            self._sessions[name] = session
            return session, "restored" if session.restored else "new"

    def reset(self, name: str) -> None:
        with self._lock:
            session = self._sessions.pop(name, None)
        if session is not None:
            session.close()
        for file_name in ("state.sh", "cwd"):
            with contextlib.suppress(OSError):
                os.unlink(os.path.join(self.state_dir(name), file_name))

    def discard(self, name: str, session: ShellSession) -> None:
        """Usuwa z puli powłokę `session` (tylko ten obiekt) i kończy jej proces; pliki migawki zostają."""
        with self._lock:
            if self._sessions.get(name) is session:
                del self._sessions[name]
        session.close()

    def names(self) -> list[str]:
        with self._lock:
            return sorted(name for name, item in self._sessions.items() if item.alive() and not item.detached)

    def describe(self) -> list[dict[str, Any]]:
        with self._lock:
            items = list(self._sessions.items())
        return [{"shell": name, "pid": item.pid, "alive": item.alive(), "busy": item.busy(), "cwd": item.cwd(),
                 "job": item.current.job_id if item.current and item.busy() else ""} for name, item in sorted(items)]

    def prelude(self, name: str) -> str:
        """Zwraca skrypt odtwarzający stan powłoki `name` w osobnym procesie (zadanie w tle); migawka nie zawiera katalogu roboczego."""
        state = os.path.join(self.state_dir(name), "state.sh")
        return f"[ -f {shlex.quote(state)} ] && source -- {shlex.quote(state)} 2>/dev/null; true" if os.path.isfile(state) else ""

    def close_all(self) -> None:
        with self._lock:
            sessions = list(self._sessions.values())
            self._sessions.clear()
        for session in sessions:
            session.close()


def wait_for(event: threading.Event, timeout: float, tick: Callable[[], None] | None = None, step: float = 1.0) -> bool:
    end = time.monotonic() + max(0.0, timeout)
    while True:
        remaining = end - time.monotonic()
        if event.wait(min(step, max(0.0, remaining))):
            return True
        if remaining <= 0:
            return False
        if tick is not None:
            tick()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
