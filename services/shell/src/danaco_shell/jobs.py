# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/shell/src/danaco_shell/jobs.py
# Responsibility:   Zadania powłoki serwera danaco-shell-mcp.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Zadania powłoki serwera danaco-shell-mcp: uruchamianie, stan, grupa procesów, limity i czyszczenie wyjścia.

Tylko biblioteka standardowa, bez mcp_core. Moduł jest też procesem nadzorującym zadanie: shell_jobs.py run KATALOG.
Runner uruchamia polecenie w osobnej sesji (jeden killpg zabija całą grupę), pilnuje limitu czasu i zapisuje result.json,
więc zadanie przeżywa serwer MCP. Stan wynika z plików katalogu zadania: running, done, failed, stopped, lost.
"""
from __future__ import annotations

import contextlib
import dataclasses
import json
import os
import re
import select
import shutil
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from typing import Any, Required, TypedDict, Unpack

sys.dont_write_bytecode = True

SIGNAL_NAMES = {"TERM": signal.SIGTERM, "INT": signal.SIGINT, "HUP": signal.SIGHUP, "KILL": signal.SIGKILL}
STATE_LABELS = {"running": "RUN", "done": "DONE", "failed": "FAIL", "stopped": "STOP", "lost": "FAIL"}
TIMEOUT_EXIT = 124
TERM_GRACE_S = 5
STARTUP_GRACE_S = 30                # Tyle czasu zadanie bez PID runnera jest uznawane za startujące.
PROGRESS_VARIABLE = "DANACO_CODE_MCP_SHELL_JOB_PROGRESS"
READ_CAP = 4 * 1024 * 1024          # Ile bajtów wyjścia czyta jedno wywołanie w całości.
READ_HEAD = 1024 * 1024             # Stała ogranicza początek wyjścia, który odczyt zachowuje przy większym wyjściu.
CWD_VARIABLE = "__DANACO_CWD_FILE"  # Stała nazywa zmienną powłoki (nie środowiska) z plikiem stanu katalogu.


# Poniżej leżą pliki pomocnicze.

def atomic_write(path: str, text: str, mode: int = 0o600) -> None:
    """Zapis atomowy: plik tymczasowy w tym samym katalogu i `os.replace`; po błędzie plik tymczasowy jest usuwany."""
    tmp = f"{path}.tmp{os.getpid()}.{threading.get_ident()}"
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(text)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def write_json(path: str, data: dict, mode: int = 0o600) -> None:
    atomic_write(path, json.dumps(data, ensure_ascii=False), mode)


def read_json(path: str) -> dict | None:
    try:
        with open(path, encoding="utf-8") as stream:
            data = json.load(stream)
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def safe_name(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", value or "")[:80].strip(".")
    return cleaned or "session"


def process_start(pid: int) -> str:
    """Zwraca czas startu procesu w jednostkach jądra (pole 22 `/proc/<pid>/stat`); pusty napis, gdy brak procesu."""
    try:
        with open(f"/proc/{pid}/stat", encoding="utf-8", errors="replace") as stream:
            return stream.read().rsplit(")", 1)[1].split()[19]
    except (OSError, IndexError):
        return ""


def process_alive(pid: int, start: str = "") -> bool:
    """Czy proces żyje (nie zombie) i jest tym samym procesem (porównanie czasu startu chroni przed ponownym użyciem PID)."""
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    try:
        with open(f"/proc/{pid}/stat", encoding="utf-8", errors="replace") as stream:
            fields = stream.read().rsplit(")", 1)[1].split()
    except (OSError, IndexError):
        return True
    if fields and fields[0] == "Z":
        return False
    return not start or len(fields) <= 19 or fields[19] == start


def file_size(path: str) -> int:
    try:
        return os.stat(path).st_size
    except OSError:
        return 0


def file_mtime(path: str) -> float:
    try:
        return os.stat(path).st_mtime
    except OSError:
        return 0.0


def count_newlines(path: str, start: int = 0, end: int | None = None) -> int:
    total = 0
    try:
        with open(path, "rb") as stream:
            stream.seek(start)
            remaining = None if end is None else max(0, end - start)
            while remaining is None or remaining > 0:
                chunk = stream.read(1 << 20 if remaining is None else min(1 << 20, remaining))
                if not chunk:
                    break
                total += chunk.count(b"\n")
                if remaining is not None:
                    remaining -= len(chunk)
    except OSError:
        return 0
    return total


def file_lines(path: str) -> int:
    """Liczba wierszy pliku (ostatni bez `\\n` też się liczy)."""
    size = file_size(path)
    if size == 0:
        return 0
    try:
        with open(path, "rb") as stream:
            stream.seek(size - 1)
            last = stream.read(1)
    except OSError:
        last = b"\n"
    return count_newlines(path) + (0 if last == b"\n" else 1)


# Poniżej leży czyszczenie wyjścia.

ANSI_RE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)?|\x1b[()][A-Za-z0-9]|\x1b[@-Z\\-_=>]")


def strip_ansi(text: str) -> str:
    """Usuwa sekwencje sterujące terminala (kolory, kursor, tytuł okna)."""
    return ANSI_RE.sub("", text) if "\x1b" in text else text


def collapse_cr(text: str) -> str:
    """Zwija przerysowania `\\r` jak terminal: późniejszy odcinek nadpisuje początek wiersza (paski postępu, `curl`)."""
    if "\r" not in text:
        return text
    lines = []
    for line in text.replace("\r\n", "\n").split("\n"):
        if "\r" in line:
            current = ""
            for part in line.split("\r"):
                current = part + current[len(part):]
            line = current
        lines.append(line)
    return "\n".join(lines)


def collapse_repeats(text: str, minimum: int = 2) -> str:
    """Zamienia kolejne identyczne wiersze (niepuste) na `wiersz (×N)`."""
    lines = text.split("\n")
    out: list[str] = []
    index = 0
    while index < len(lines):
        line, end = lines[index], index + 1
        if line.strip():
            while end < len(lines) and lines[end] == line:
                end += 1
        if end - index >= minimum:
            out.append(f"{line} (×{end - index})")
        else:
            out.extend(lines[index:end])
        index = end
    return "\n".join(out)


def clean_text(text: str, *, ansi: bool = True, cr: bool = True, repeats: bool = True) -> str:
    if ansi:
        text = strip_ansi(text)
    if cr:
        text = collapse_cr(text)
    return collapse_repeats(text) if repeats else text


def format_duration_compact(milliseconds: float) -> str:
    """Zwraca czas trwania do wiersza wyniku: jedno miejsce po kropce i sufiks `s`, poniżej 0,05 s `<0.1s`.
    Dziennik aktywności używa polskiego zapisu z activity.format_duration."""
    return "<0.1s" if milliseconds < 50 else f"{milliseconds / 1000:.1f}s"


# Poniżej leży ucięcie wyjścia: głowa i ogon.

def split_head_tail(text: str, limit: int, head_ratio: float = 0.375) -> tuple[str, str, int]:
    """Zwraca krotkę (głowa, ogon, liczba pominiętych wierszy); tekst w granicach `limit` daje (text, '', 0). Cięcie odbywa się na granicach wierszy."""
    if len(text) <= limit:
        return text, "", 0
    head_size = int(limit * head_ratio)
    tail_size = limit - head_size
    head = text[:head_size]
    if head_size < len(text) and text[head_size] != "\n" and "\n" in head:
        head = head[: head.rfind("\n")]
    start = len(text) - tail_size
    tail = text[start:]
    if start > 0 and text[start - 1] != "\n" and "\n" in tail:
        tail = tail[tail.find("\n") + 1:]
    middle = text[len(head): len(text) - len(tail)].strip("\n")
    return head, tail, (len(middle.split("\n")) if middle else 0)


# Poniżej leży wybór wierszy.

ERROR_RE = re.compile(r"\b(error|errors|fail|failed|failure|fatal|exception|traceback|panic|denied|cannot|unable|"
                      r"błąd|błędy|niepowodzenie)\b|\bnot found\b|command not found|No such file", re.IGNORECASE)


def error_lines(text: str) -> list[str]:
    return [line for line in text.split("\n") if ERROR_RE.search(line)]


def filter_text(text: str, pattern: re.Pattern[str], context: int = 0, max_lines: int = 2000) -> str:
    """Wiersze pasujące do wzorca z kontekstem; odcinki rozdziela wiersz `--`."""
    lines = text.split("\n")
    keep: set[int] = set()
    for index, line in enumerate(lines):
        if pattern.search(line) and len(keep) < max_lines:
            keep.update(range(max(0, index - context), min(len(lines), index + context + 1)))
    out: list[str] = []
    previous = -2
    for index in sorted(keep):
        if context and out and index != previous + 1:
            out.append("--")
        out.append(lines[index])
        previous = index
    return "\n".join(out)


# Poniżej leży odczyt strumieni.

def read_chunk(path: str, offset: int, limit_bytes: int, final: bool) -> tuple[str, int]:
    """Odczyt od `offset`: zwraca (tekst, nowe przesunięcie). Przy trwającym zadaniu (`final=False`) kończy na ostatnim pełnym
    wierszu, żeby niedokończony wiersz trafił do następnego odczytu."""
    size = file_size(path)
    if offset >= size:
        return "", size
    try:
        with open(path, "rb") as stream:
            stream.seek(offset)
            data = stream.read(min(limit_bytes, size - offset))
    except OSError:
        return "", offset
    if not final and not data.endswith(b"\n"):
        cut = data.rfind(b"\n")
        if cut >= 0:
            data = data[: cut + 1]
        elif len(data) < limit_bytes:
            return "", offset
    return data.decode("utf-8", "replace"), offset + len(data)


def read_window(path: str, offset: int, final: bool, cap: int = READ_CAP) -> tuple[str, int, int]:
    """Jak `read_chunk`, ale przy wyjściu większym niż `cap` zwraca początek i koniec (środek pominięty).
    Zwraca (tekst, nowe przesunięcie, liczba pominiętych wierszy)."""
    size = file_size(path)
    if size - offset <= cap:
        text, new_offset = read_chunk(path, offset, cap, final)
        return text, new_offset, 0
    head, head_end = read_chunk(path, offset, READ_HEAD, True)
    tail_start = size - (cap - READ_HEAD)
    tail, new_offset = read_chunk(path, tail_start, cap - READ_HEAD, final)
    if tail and tail_start > 0:  # Pierwszy wiersz ogona jest prawdopodobnie niepełny.
        tail = tail[tail.find("\n") + 1:] if "\n" in tail else tail
    skipped = count_newlines(path, head_end, tail_start)
    return head.rstrip("\n") + "\n" + tail, new_offset, skipped


def parse_cursor(value: str) -> tuple[int, int]:
    """Rozbiera kursor odczytu przyrostowego `<stdout>.<stderr>` (przesunięcia w bajtach)."""
    match = re.fullmatch(r"(\d+)\.(\d+)", (value or "").strip())
    if not match:
        raise ValueError(value)
    return int(match.group(1)), int(match.group(2))


def format_cursor(stdout_offset: int, stderr_offset: int) -> str:
    return f"{stdout_offset}.{stderr_offset}"


@dataclasses.dataclass
class OutputOptions:
    mode: str = "auto"              # Auto|head_tail|head|tail|stderr|errors|summary|none.
    limit: int = 4000
    head_ratio: float = 0.375
    pattern: re.Pattern[str] | None = None
    context: int = 0
    ansi: bool = True
    cr: bool = True
    repeats: bool = True
    summary_lines: int = 8


@dataclasses.dataclass
class Output:
    text: str = ""
    truncated: bool = False
    stdout_offset: int = 0
    stderr_offset: int = 0
    stdout_lines: int = 0
    stderr_lines: int = 0
    error_count: int = 0


HEAD_RATIO_BY_MODE = {"head": 1.0, "tail": 0.0}


def compose_output(stdout_path: str, stderr_path: str, merged: bool, options: OutputOptions, *, offsets: tuple[int, int] = (0, 0),
                   final: bool = True) -> Output:
    """Zwraca tekst wyjścia według trybu: odczyt od przesunięć, czyszczenie, wybór wierszy i ucięcie na głowę i ogon.
    W miejscu cięcia stoi jeden wiersz `…[+<N>L, plik=<ścieżka>]`, a pliki wyjścia nie są zmieniane."""
    out = Output(stdout_offset=offsets[0], stderr_offset=offsets[1], stdout_lines=file_lines(stdout_path),
                 stderr_lines=0 if merged else file_lines(stderr_path))
    skipped_lines = 0
    texts = {"stdout": "", "stderr": ""}
    streams = [("stdout", stdout_path, offsets[0])] + ([] if merged else [("stderr", stderr_path, offsets[1])])
    for name, path, start in streams:
        text, new_offset, skipped = read_window(path, start, final)
        skipped_lines += skipped
        texts[name] = clean_text(text, ansi=options.ansi, cr=options.cr, repeats=False).strip("\n")
        if name == "stdout":
            out.stdout_offset = new_offset
        else:
            out.stderr_offset = new_offset
    out_text, err_text = texts["stdout"], texts["stderr"]
    out.error_count = len(error_lines(out_text)) + len(error_lines(err_text))
    mode = options.mode
    if mode == "none":
        return out
    if mode == "stderr":
        combined = out_text if merged else err_text
    elif mode == "errors":
        combined = "\n".join(part for part in (err_text, "\n".join(error_lines(out_text))) if part)
    else:
        combined = "\n".join(part for part in (out_text, err_text) if part)
    if options.pattern is not None:
        combined = filter_text(combined, options.pattern, options.context)
    if options.repeats:
        combined = collapse_repeats(combined)
    combined = combined.strip("\n")
    if mode == "summary":
        lines = combined.split("\n") if combined else []
        out.text = "\n".join(lines[-options.summary_lines:])
        out.truncated = len(lines) > options.summary_lines
        return out
    head, tail, omitted = split_head_tail(combined, options.limit, HEAD_RATIO_BY_MODE.get(mode, options.head_ratio))
    omitted += skipped_lines
    if omitted:
        shown = [(out_text and mode != "stderr", stdout_path), (err_text and not merged, stderr_path)]
        files = ",".join(path for used, path in shown if used) or stdout_path
        marker = f"…[+{omitted}L, plik={files}]"
        out.text = "\n".join(part for part in (head, marker, tail) if part)
        out.truncated = True
    else:
        out.text = combined
    return out


def percent_from(*texts: str) -> float | None:
    """Zwraca postęp w procentach z ostatniego wiersza zawierającego `NN%` (plik `progress`, potem koniec wyjścia)."""
    for text in texts:
        for line in reversed([x for x in (text or "").replace("\r", "\n").split("\n") if x.strip()][-5:]):
            found = re.findall(r"(\d{1,3}(?:\.\d+)?)\s*%", line)
            if found:
                value = float(found[-1])
                if 0 <= value <= 100:
                    return value
    return None


def tail_of(path: str, size: int = 4096) -> str:
    total = file_size(path)
    try:
        with open(path, "rb") as stream:
            stream.seek(max(0, total - size))
            return strip_ansi(collapse_cr(stream.read().decode("utf-8", "replace")))
    except OSError:
        return ""


# Poniżej leży postęp z wyrażenia regularnego (pole `progress_regex`).

PROGRESS_REGEX_MAX = 200            # Stała określa najdłuższe wyrażenie `progress_regex` (w znakach).
PROGRESS_WINDOW = 16 * 1024         # Ile końcowych bajtów wyjścia przeszukuje procent (tanio, bez czytania całego pliku).
NOTIFY_MODES = ("none", "exit", "error")
_NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)?")


def compile_progress_regex(source: str) -> re.Pattern[str] | None:
    """Zwraca wyrażenie `progress_regex` skompilowane albo None (puste, za długie, niepoprawne)."""
    if not source or len(source) > PROGRESS_REGEX_MAX:
        return None
    try:
        return re.compile(source)
    except re.error:
        return None


def regex_percent(text: str, pattern: re.Pattern[str]) -> float | None:
    """Procent z ostatniego trafienia wzorca w tekście: grupa 1 musi być liczbą (inne trafienia są ignorowane), wartość powyżej 100 daje 100."""
    last = None
    for match in pattern.finditer(text):
        try:
            raw = match.group(1)
        except IndexError:
            return None  # Wzorzec bez grupy 1 nie niesie procentu.
        if raw is not None and _NUMBER_RE.fullmatch(raw.strip()):
            last = min(100.0, float(raw.strip().replace(",", ".")))
    return last


def _raw_tail(path: str, size: int) -> str:
    """Zwraca koniec pliku do przeszukania wzorcem: bez sekwencji sterujących, a `\\r` (paski postępu) traktowany jak koniec wiersza."""
    total = file_size(path)
    try:
        with open(path, "rb") as stream:
            stream.seek(max(0, total - size))
            return strip_ansi(stream.read().decode("utf-8", "replace")).replace("\r", "\n")
    except OSError:
        return ""


def output_percent(stdout_path: str, stderr_path: str, pattern: re.Pattern[str], window: int = PROGRESS_WINDOW) -> float | None:
    """Procent z wyjścia: ostatnie trafienie w stdout albo stderr (wygrywa strumień zapisany później)."""
    best: tuple[float, float] | None = None
    for path in dict.fromkeys((stdout_path, stderr_path)):
        value = regex_percent(_raw_tail(path, window), pattern)
        if value is not None and (best is None or file_mtime(path) >= best[0]):
            best = (file_mtime(path), value)
    return None if best is None else best[1]


# Poniżej leży runner, czyli proces nadzorujący zadanie.

def _decode_status(status: int) -> tuple[int, str]:
    if os.WIFSIGNALED(status):
        number = os.WTERMSIG(status)
        try:
            name = signal.Signals(number).name[3:]
        except ValueError:
            name = str(number)
        return 128 + number, name
    return os.WEXITSTATUS(status), ""


def _wait_child(pid: int, pidfd: int | None, timeout: float | None) -> tuple[int, Any] | None:
    """(status, rusage) po zakończeniu dziecka albo None po upływie `timeout`; zbiera zombie przez `wait4` (zużycie zasobów)."""
    if pidfd is not None:
        ready, _, _ = select.select([pidfd], [], [], timeout)
        if not ready:
            return None
        _, status, usage = os.wait4(pid, 0)
        return status, usage
    end = None if timeout is None else time.monotonic() + timeout
    while True:
        done, status, usage = os.wait4(pid, os.WNOHANG)
        if done:
            return status, usage
        if end is not None and time.monotonic() >= end:
            return None
        time.sleep(0.02)


def _limits_applier(limits: dict):
    def apply() -> None:
        import resource  # Moduł istnieje tylko w systemach Linux i Unix; kod wywołuje go w potomku przed exec.
        if limits.get("max_mem_mb"):
            size = int(limits["max_mem_mb"]) * 1024 * 1024
            resource.setrlimit(resource.RLIMIT_AS, (size, size))
        if limits.get("max_cpu_s"):
            resource.setrlimit(resource.RLIMIT_CPU, (int(limits["max_cpu_s"]), int(limits["max_cpu_s"])))
        if limits.get("nice"):
            os.nice(int(limits["nice"]))
    return apply


def _spawn(spec: dict[str, Any]) -> subprocess.Popen[bytes]:
    """Uruchamia polecenie z `spec.json` w nowej sesji, z wyjściem w plikach zadania i opcjonalnymi limitami zasobów."""
    stdout_fd = os.open(spec["stdout"], os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    stderr_fd = stdout_fd if spec.get("merge") else os.open(spec["stderr"], os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    stdin_fd = os.open(spec["stdin"], os.O_RDONLY) if spec.get("stdin") else os.open(os.devnull, os.O_RDONLY)
    limits = spec.get("limits") or {}
    # Runner jest procesem jednowątkowym, więc preexec_fn (limity zasobów przed exec) nie grozi zakleszczeniem po fork.
    argv = list(spec.get("argv") or ["bash", "-c"])
    return subprocess.Popen([*argv, spec["script"]], cwd=spec.get("cwd") or None, stdin=stdin_fd, stdout=stdout_fd,
                            stderr=stderr_fd, start_new_session=True, close_fds=True,
                            preexec_fn=_limits_applier(limits) if any(limits.values()) else None)  # noqa: PLW1509


def _forward_signals(pgid: int, flags: dict[str, bool]) -> None:
    """Sygnały TERM, INT i HUP dla runnera są przekazywane grupie procesów polecenia (zadanie zostaje oznaczone jako przerwane)."""
    def forward(number: int, _frame: Any) -> None:
        flags["interrupted"] = True
        with contextlib.suppress(ProcessLookupError):
            os.killpg(pgid, number)

    for number in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(number, forward)


def _await_child(child: subprocess.Popen[bytes], timeout: float | None, result: dict[str, Any]) -> tuple[int, Any]:
    """Czeka na koniec polecenia; po limicie czasu TERM dla grupy, po TERM_GRACE_S KILL (`result["timedOut"]`)."""
    try:
        pidfd: int | None = os.pidfd_open(child.pid)
    except (AttributeError, OSError):
        pidfd = None
    waited = _wait_child(child.pid, pidfd, timeout)
    if waited is None:
        result["timedOut"] = True
        _kill_group(child.pid, signal.SIGTERM)
        waited = _wait_child(child.pid, pidfd, TERM_GRACE_S)
        if waited is None:
            _kill_group(child.pid, signal.SIGKILL)
            waited = _wait_child(child.pid, pidfd, None)
    if waited is None:
        raise OSError("Oczekiwanie na zakończenie polecenia nie zwróciło wyniku.")
    return waited


def runner_main(directory: str) -> int:
    """Proces nadzorujący zadanie: uruchamia polecenie w osobnej sesji, pilnuje limitu czasu, zapisuje `result.json`."""
    spec = read_json(os.path.join(directory, "spec.json")) or {}
    started = time.time()
    result: dict = {"exitCode": 127, "signal": "", "timedOut": False, "stopped": False, "usage": {}}
    flags = {"interrupted": False}
    try:
        child = _spawn(spec)
        pgid = child.pid
        write_json(os.path.join(directory, "pgid"), {"pgid": pgid})
        _forward_signals(pgid, flags)
        status, usage = _await_child(child, spec.get("timeout_s") or None, result)
        code, name = _decode_status(status)
        child.returncode = code
        result.update(exitCode=TIMEOUT_EXIT if result["timedOut"] else code, signal=name,
                      usage={"user_s": round(usage.ru_utime, 3), "system_s": round(usage.ru_stime, 3), "maxrss_kb": usage.ru_maxrss})
        stopped = os.path.exists(os.path.join(directory, "stop"))
        result["stopped"] = stopped or (flags["interrupted"] and not result["timedOut"])
        if result["timedOut"] or result["stopped"]:
            _kill_group(pgid, signal.SIGKILL)  # Potomki, które przeżyły TERM.
    except Exception as error:  # noqa: BLE001 — runner nie może zginąć bez wyniku: każdy błąd trafia do result.json
        result.update(exitCode=127, runnerError=f"{error.__class__.__name__}: {error}")
    ended = time.time()
    result.update(ended=ended, durationMs=int((ended - started) * 1000))
    write_json(os.path.join(directory, "result.json"), result)
    return 0


def _kill_group(pgid: int, number: int) -> None:
    try:
        os.killpg(pgid, number)
    except (ProcessLookupError, PermissionError):
        pass


# Zadania.

#: Sprawdzenie anulowania bieżącego wywołania narzędzia (ustawia program Shell); runner zadań działa bez niego.
CANCEL_CHECK: Callable[[], bool] = lambda: False


class JobNotFound(KeyError):
    pass


class JobLimit(RuntimeError):
    pass


@dataclasses.dataclass
class Job:
    job_id: str
    directory: str
    session: str
    command: str
    cwd: str
    label: str = ""
    background: bool = False
    started: float = 0.0
    timeout_s: int = 0
    merge_stderr: bool = False
    limits: dict = dataclasses.field(default_factory=dict)
    extra_env: dict = dataclasses.field(default_factory=dict)
    rerun_of: str = ""
    runner_pid: int = 0
    runner_start: str = ""
    track_cwd: bool = False
    stdin_path: str = ""
    result: dict | None = None
    lost: bool = False
    progress_regex: str = ""   # Pole zawiera wyrażenie z grupą 1 liczbową (pole `progress_regex` albo DANACO_CODE_MCP_SHELL_PROGRESS_REGEX przy starcie).
    notify: str = ""           # Pole przyjmuje none, error albo exit i określa powiadomienie o końcu zadania w tle (pole `notify` albo DANACO_CODE_MCP_SHELL_JOBS_NOTIFY przy starcie).
    handed_off: bool = False   # Polecenie pierwszego planu przekazane w tło po upływie `timeout_s` (wtedy `timeout_s` nie jest limitem zadania).
    internal: bool = False     # Pole oznacza wywołanie narzędzia przeniesione w tło przez rdzeń (wątek procesu serwera, bez własnego procesu i sygnałów).

    @property
    def progress_pct(self) -> float | None:
        """Zwraca procent postępu z ostatniego trafienia `progress_regex` w wyjściu zadania (0–100) albo None; liczony z końca plików, nie zapisywany."""
        pattern = compile_progress_regex(self.progress_regex)
        return None if pattern is None else output_percent(self.stdout_path, self.stderr_path, pattern)

    @property
    def stdout_path(self) -> str:
        return os.path.join(self.directory, "stdout.txt")

    @property
    def stderr_path(self) -> str:
        return os.path.join(self.directory, "stderr.txt") if not self.merge_stderr else self.stdout_path

    @property
    def progress_path(self) -> str:
        return os.path.join(self.directory, "progress")

    @property
    def finished(self) -> bool:
        return self.result is not None or self.lost

    @property
    def state(self) -> str:
        if self.result is None:
            return "lost" if self.lost else "running"
        if self.result.get("stopped"):
            return "stopped"
        return "done" if self.result.get("exitCode") == 0 and not self.result.get("timedOut") else "failed"

    @property
    def exit_code(self) -> int | None:
        return None if self.result is None else self.result.get("exitCode")

    @property
    def runner_error(self) -> str:
        return (self.result or {}).get("runnerError", "")

    @property
    def signal_name(self) -> str:
        return (self.result or {}).get("signal", "")

    @property
    def timed_out(self) -> bool:
        return bool((self.result or {}).get("timedOut"))

    @property
    def ended(self) -> float | None:
        return (self.result or {}).get("ended")

    @property
    def duration_ms(self) -> int:
        if self.result and "durationMs" in self.result:
            return int(self.result["durationMs"])
        end = self.ended or time.time()
        return int((end - self.started) * 1000)

    @property
    def usage(self) -> dict:
        return (self.result or {}).get("usage") or {}

    def idle_s(self, now: float | None = None) -> int:
        now = now or time.time()
        last = max(self.started, file_mtime(self.stdout_path), file_mtime(self.stderr_path), file_mtime(self.progress_path))
        return max(0, int(now - last))

    def age_s(self, now: float | None = None) -> int:
        return max(0, int((self.ended if self.finished and self.ended else (now or time.time())) - self.started))

    def to_meta(self) -> dict:
        return {k: getattr(self, k) for k in ("job_id", "session", "command", "cwd", "label", "background", "started", "timeout_s",
                                              "merge_stderr", "limits", "extra_env", "rerun_of", "runner_pid", "runner_start",
                                              "track_cwd", "stdin_path", "progress_regex", "notify", "handed_off", "internal")}


def job_from_directory(directory: str) -> Job | None:
    meta = read_json(os.path.join(directory, "meta.json"))
    if not meta:
        return None
    fields = {f.name for f in dataclasses.fields(Job)} - {"directory", "result", "lost"}
    job = Job(directory=directory, **{k: v for k, v in meta.items() if k in fields})
    return job


class ManagerOptions(TypedDict, total=False):
    """Klasa opisuje opcje `JobManager` (argumenty nazwane)."""

    jobs_max: int
    keep_days: float
    stall_s: int
    python: str | None
    on_finish: Callable[[Job], None] | None
    on_change: Callable[[str], None] | None
    on_state: Callable[[Job, str], None] | None


class StartOptions(TypedDict, total=False):
    """Argumenty nazwane `JobManager.start`; `cwd` i `env` są wymagane."""

    cwd: Required[str]
    env: Required[dict[str, str]]
    timeout_s: int
    stdin_text: str | None
    stdin_file: str | None
    merge_stderr: bool
    label: str
    limits: dict[str, int] | None
    background: bool
    track_cwd: bool
    extra_env: dict[str, str] | None
    rerun_of: str
    progress_regex: str
    notify: str
    prelude: str                # Skrypt przed poleceniem (odtworzenie stanu sesji powłoki); nie trafia do `command` zadania.
    argv: list[str] | None      # Interpreter zamiast `bash -c` (na przykład pwsh); skrypt jest ostatnim argumentem.


class JobManager:
    """Zadania jednej sesji w jej podkatalogu katalogu zadań; bezpieczne wątkowo (identyfikator przydziela atomowy `mkdir`)."""

    def __init__(self, jobs_dir: str, session: str, **options: Unpack[ManagerOptions]) -> None:
        self.jobs_dir, self.session = jobs_dir, session
        self.jobs_max, self.keep_days, self.stall_s = options.get("jobs_max", 8), options.get("keep_days", 2), options.get("stall_s", 300)
        self.python = options.get("python") or sys.executable
        self.on_finish = options.get("on_finish")
        self.on_change = options.get("on_change")  # Powiadomienie o zmianie stanu zadania (pulpit sesji); jego błąd jest pomijany.
        self.on_state = options.get("on_state")    # (zadanie, powód): start, exit, stop, stall — zasób stanu zadania; jego błąd jest pomijany.
        self.session_dir = os.path.join(jobs_dir, safe_name(session))
        self._events: dict[str, threading.Event] = {}
        self._cancels: dict[str, Callable[[], None]] = {}  # Słownik przypisuje zadaniom wewnętrznym anulowanie wywołania narzędzia (Jobs action=stop).
        self._lock = threading.Lock()

    def _changed(self, reason: str) -> None:
        """Zgłasza zmianę stanu zadania (`start`, `exit`, `stop`) wywołaniu zwrotnemu `on_change`, jeśli ustawiono."""
        if self.on_change is not None:
            with contextlib.suppress(Exception):  # Dodatek pulpitu sesji: błąd nie zmienia przebiegu zadania.
                self.on_change(reason)

    def _state_changed(self, job: Job, reason: str) -> None:
        """Zgłasza zmianę stanu konkretnego zadania (`job-start`, `job-exit`, `job-stop`, `job-stall`) wywołaniu zwrotnemu `on_state`."""
        if self.on_state is not None:
            with contextlib.suppress(Exception):  # Dodatek zasobów: błąd nie zmienia przebiegu zadania.
                self.on_state(job, reason)

    def _watch_stall(self, job: Job, event: threading.Event) -> None:
        """Wątek-demon zadania w tle: raz na okres bezczynności zgłasza `job-stall`, gdy brak wyjścia trwa dłużej niż `stall_s`."""
        announced = False
        while not event.is_set():
            limit = self.stall_s
            if limit <= 0:
                wait = 5.0
            elif job.idle_s() >= limit:
                if not announced:
                    announced = True
                    self._state_changed(job, "job-stall")
                wait = min(float(limit), 5.0)
            else:
                announced = False
                wait = min(max(0.2, limit - job.idle_s() + 0.2), 30.0)
            event.wait(wait)

    # Poniżej leżą katalog sesji i stan katalogu roboczego.
    def ensure_dirs(self) -> None:
        os.makedirs(self.jobs_dir, mode=0o700, exist_ok=True)
        os.makedirs(self.session_dir, mode=0o700, exist_ok=True)

    @property
    def cwd_state_path(self) -> str:
        return os.path.join(self.session_dir, "cwd")

    def get_cwd(self, default: str) -> str:
        """Zwraca katalog zapamiętany z poprzedniego wywołania (istniejący), inaczej `default`."""
        try:
            with open(self.cwd_state_path, encoding="utf-8") as stream:
                value = stream.read().strip()
        except OSError:
            value = ""
        return value if value and os.path.isdir(value) else default

    def set_cwd(self, path: str) -> None:
        self.ensure_dirs()
        atomic_write(self.cwd_state_path, path)

    # Poniżej leży uruchamianie.
    def _allocate(self) -> tuple[str, str]:
        self.ensure_dirs()
        number = 1 + max([int(x[4:]) for x in os.listdir(self.session_dir) if re.fullmatch(r"job-\d+", x)] or [0])
        while True:
            directory = os.path.join(self.session_dir, f"job-{number}")
            try:
                os.mkdir(directory, 0o700)
                return f"job-{number}", directory
            except FileExistsError:
                number += 1
            except FileNotFoundError:
                self.ensure_dirs()

    def running_background(self) -> list[Job]:
        return [j for j in self.list_jobs(background_only=True) if not j.finished]

    def _reserve(self, command: str, options: StartOptions) -> Job:
        """Przydziela katalog i identyfikator zadania i zapisuje `meta.json` bez PID pod blokadą (limit zadań w tle)."""
        background = options.get("background", False)
        with self._lock:
            if background and len(self.running_background()) >= self.jobs_max:
                raise JobLimit(f"Działa już {self.jobs_max} zadań w tle (limit DANACO_CODE_MCP_SHELL_JOBS_MAX).")
            job_id, directory = self._allocate()
            stdin_path = os.path.join(directory, "stdin.txt") if options.get("stdin_text") is not None else (options.get("stdin_file") or "")
            job = Job(job_id=job_id, directory=directory, session=self.session, command=command, cwd=options["cwd"],
                      label=options.get("label", ""), background=background, started=time.time(),
                      timeout_s=options.get("timeout_s", 0), merge_stderr=options.get("merge_stderr", False),
                      limits=dict(options.get("limits") or {}), extra_env=dict(options.get("extra_env") or {}),
                      rerun_of=options.get("rerun_of", ""), track_cwd=options.get("track_cwd", False), stdin_path=stdin_path,
                      progress_regex=options.get("progress_regex", ""), notify=options.get("notify", ""))
            write_json(os.path.join(directory, "meta.json"), job.to_meta())
        return job

    def _write_spec(self, job: Job, options: StartOptions) -> None:
        """Zapisuje pliki wyjścia, wejście z `stdin_text` i `spec.json` dla runnera."""
        for name in ("stdout.txt", "stderr.txt", "progress"):
            os.close(os.open(os.path.join(job.directory, name), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600))
        stdin_text = options.get("stdin_text")
        if stdin_text is not None:
            atomic_write(job.stdin_path, stdin_text)
        script = with_cwd_tracking(job.command, f"{self.cwd_state_path}.{job.job_id}") if job.track_cwd else job.command
        if options.get("prelude"):
            script = options["prelude"] + "\n" + script
        write_json(os.path.join(job.directory, "spec.json"), {"argv": list(options.get("argv") or []),
            "script": script, "cwd": job.cwd, "timeout_s": job.timeout_s, "stdout": job.stdout_path,
            "stderr": os.path.join(job.directory, "stderr.txt"), "merge": job.merge_stderr, "stdin": job.stdin_path,
            "limits": job.limits})

    def start(self, command: str, **options: Unpack[StartOptions]) -> Job:
        """Uruchamia zadanie (runner w tle) i zwraca je bez czekania. Przy przekroczeniu liczby zadań w tle zgłasza `JobLimit`.
        Kod rezerwuje zadanie w tle pod blokadą (zapis meta.json bez PID), więc równoległe starty nie przekroczą limitu."""
        job = self._reserve(command, options)
        directory = job.directory
        self._write_spec(job, options)
        child_env = dict(options["env"])
        child_env[PROGRESS_VARIABLE] = job.progress_path
        runner_log = os.open(os.path.join(directory, "runner.log"), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        try:
            proc = subprocess.Popen([self.python, "-I", os.path.realpath(__file__), "run", directory], env=child_env,
                                    stdin=subprocess.DEVNULL, stdout=runner_log, stderr=runner_log, start_new_session=True,
                                    close_fds=True)
        except OSError as error:
            write_json(os.path.join(directory, "result.json"), {
                "exitCode": 127, "signal": "", "timedOut": False, "stopped": False, "usage": {}, "ended": time.time(),
                "durationMs": 0, "runnerError": f"{error.__class__.__name__}: {error}"})
            self.refresh(job)
            self._changed("job-exit")
            self._state_changed(job, "job-exit")
            return job
        finally:
            os.close(runner_log)
        job.runner_pid, job.runner_start = proc.pid, process_start(proc.pid)
        write_json(os.path.join(directory, "meta.json"), job.to_meta())
        event = threading.Event()
        self._events[job.job_id] = event
        threading.Thread(target=self._await_runner, args=(proc, job, event), daemon=True).start()
        if job.background:
            threading.Thread(target=self._watch_stall, args=(job, event), daemon=True).start()
        self._changed("job-start")
        self._state_changed(job, "job-start")
        return job

    # Poniżej leżą zadania zewnętrzne: polecenia trwałej sesji powłoki (proces bash sesji pełni rolę runnera).
    def begin_external(self, command: str, *, pid: int, **options: Unpack[StartOptions]) -> Job:
        """Rejestruje polecenie wykonywane przez proces zewnętrzny (`pid`, własna grupa procesów) jako zadanie: katalog, meta.json, pliki
        wyjścia i `pgid`; wynik `result.json` zapisuje proces zewnętrzny albo `finish_external`."""
        job = self._reserve(command, options)
        for name in ("stdout.txt", "stderr.txt", "progress"):
            os.close(os.open(os.path.join(job.directory, name), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600))
        if options.get("stdin_text") is not None:
            atomic_write(job.stdin_path, options["stdin_text"] or "")
        job.runner_pid, job.runner_start = pid, process_start(pid)
        write_json(os.path.join(job.directory, "meta.json"), job.to_meta())
        write_json(os.path.join(job.directory, "pgid"), {"pgid": pid})
        self._events[job.job_id] = threading.Event()
        self._changed("job-start")
        self._state_changed(job, "job-start")
        return job

    def detach_external(self, job: Job) -> None:
        """Polecenie zewnętrzne przekracza czas pierwszego planu: zadanie staje się zadaniem w tle (Jobs, powiadomienie o końcu)."""
        job.background, job.handed_off = True, True
        write_json(os.path.join(job.directory, "meta.json"), job.to_meta())
        event = self._events.setdefault(job.job_id, threading.Event())
        threading.Thread(target=self._watch_stall, args=(job, event), daemon=True).start()
        self._changed("job-background")
        self._state_changed(job, "job-background")

    # Poniżej leżą zadania wewnętrzne: wywołanie narzędzia przeniesione w tło przez rdzeń po 3 s (mcp_detach); runnerem jest proces serwera.
    def begin_internal(self, tool: str, cancel: Callable[[], None] | None = None) -> Job:
        """Zakłada zadanie w tle dla trwającego wywołania narzędzia `tool`; limit zadań w tle go nie dotyczy (wywołanie już trwa)."""
        job = self._reserve(f"{tool} (wywołanie narzędzia)", {"cwd": os.getcwd(), "env": {}, "label": tool})
        for name in ("stdout.txt", "stderr.txt", "progress"):
            os.close(os.open(os.path.join(job.directory, name), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600))
        job.background, job.handed_off, job.internal = True, True, True
        job.runner_pid, job.runner_start = os.getpid(), process_start(os.getpid())
        write_json(os.path.join(job.directory, "meta.json"), job.to_meta())
        self._events[job.job_id] = threading.Event()
        if cancel is not None:
            self._cancels[job.job_id] = cancel
        self._changed("job-background")
        self._state_changed(job, "job-background")
        return job

    def finish_internal(self, job: Job, text: str, failed: bool) -> None:
        """Wynik wywołania przeniesionego w tło: treść do stdout.txt i `result.json`; zadanie zatrzymane wcześniej zostaje bez zmian."""
        self._cancels.pop(job.job_id, None)
        path = os.path.join(job.directory, "result.json")
        if read_json(path) is None:
            with open(job.stdout_path, "a", encoding="utf-8") as stream:
                stream.write(text if text.endswith("\n") or not text else text + "\n")
            ended = time.time()
            write_json(path, {"exitCode": 1 if failed else 0, "signal": "", "timedOut": False, "stopped": False, "usage": {},
                              "ended": ended, "durationMs": int((ended - job.started) * 1000)})
        self.finish_external(job)

    def _stop_internal(self, job: Job, signal_name: str) -> Job:
        """Zatrzymuje zadanie wewnętrzne: anulowanie wywołania (jak `notifications/cancelled`), bez sygnałów do procesu serwera."""
        cancel = self._cancels.pop(job.job_id, None)
        if cancel is not None:
            with contextlib.suppress(Exception):
                cancel()
        path = os.path.join(job.directory, "result.json")
        if read_json(path) is None:
            ended = time.time()
            write_json(path, {"exitCode": None, "signal": signal_name, "timedOut": False, "stopped": True, "usage": {}, "ended": ended,
                              "durationMs": int((ended - job.started) * 1000)})
        job.result = None
        self.refresh(job)
        self._events.setdefault(job.job_id, threading.Event()).set()
        self._changed("job-stop")
        self._state_changed(job, "job-stop")
        return job

    def finish_external(self, job: Job, fallback: dict | None = None) -> None:
        """Koniec polecenia zewnętrznego: brakujący `result.json` uzupełnia `fallback`; zdarzenia jak przy końcu runnera."""
        path = os.path.join(job.directory, "result.json")
        if fallback is not None and read_json(path) is None:
            write_json(path, fallback)
        job.result = None
        self.refresh(job)
        event = self._events.setdefault(job.job_id, threading.Event())
        event.set()
        self._changed("job-exit")
        self._state_changed(job, "job-exit")
        if self.on_finish is not None:
            with contextlib.suppress(Exception):
                self.on_finish(job)

    def _await_runner(self, proc: subprocess.Popen[bytes], job: Job, event: threading.Event) -> None:
        proc.wait()
        self.refresh(job)
        event.set()
        self._changed("job-exit")
        self._state_changed(job, "job-exit")
        if self.on_finish is not None:
            with contextlib.suppress(Exception):  # Błąd wywołania zwrotnego (dowolnego rodzaju) nie może zatrzymać obsługi zadania.
                self.on_finish(job)

    def consume_cwd(self, job: Job) -> str:
        """Katalog końcowy polecenia z pliku stanu (`pwd -P` w pułapce EXIT) albo pusty napis; plik jest usuwany."""
        path = self.cwd_state_path + "." + job.job_id
        try:
            with open(path, encoding="utf-8") as stream:
                value = stream.read().strip()
            os.unlink(path)
        except OSError:
            return ""
        return value if value and os.path.isdir(value) else ""

    # Poniżej leży stan zadań.
    def refresh(self, job: Job) -> Job:
        """Odczytuje stan z plików: wynik runnera albo wykrywa zaginionego runnera."""
        if job.result is not None:
            return job
        job.result = read_json(os.path.join(job.directory, "result.json"))
        starting = job.runner_pid == 0 and time.time() - job.started < STARTUP_GRACE_S
        if job.result is None and not starting and not process_alive(job.runner_pid, job.runner_start):
            job.result = read_json(os.path.join(job.directory, "result.json"))  # Występuje wyścig: runner zapisał wynik tuż przed końcem.
            job.lost = job.result is None
        return job

    def get(self, job_id: str) -> Job:
        if not re.fullmatch(r"job-\d+", job_id or ""):
            raise JobNotFound(job_id)
        job = job_from_directory(os.path.join(self.session_dir, job_id))
        if job is None:
            raise JobNotFound(job_id)
        return self.refresh(job)

    def list_jobs(self, background_only: bool = False) -> list[Job]:
        try:
            names = sorted((x for x in os.listdir(self.session_dir) if re.fullmatch(r"job-\d+", x)), key=lambda x: int(x[4:]))
        except OSError:
            return []
        jobs = []
        for name in names:
            job = job_from_directory(os.path.join(self.session_dir, name))
            if job is not None and (job.background or not background_only):
                jobs.append(self.refresh(job))
        return jobs

    def display_state(self, job: Job) -> str:
        """Zwraca etykietę stanu: RUN, STALL (brak wyjścia dłużej niż `stall_s`), DONE, FAIL, STOP."""
        if job.state == "running" and self.stall_s > 0 and job.idle_s() >= self.stall_s:
            return "STALL"
        return STATE_LABELS[job.state]

    # Poniżej leży oczekiwanie na zadania.
    def wait_done(self, job: Job, timeout: float, honor_cancel: bool = True) -> Job:
        """Czeka do zakończenia zadania albo upływu `timeout` s (albo anulowania wywołania, gdy `honor_cancel`)."""
        end = time.monotonic() + max(0.0, timeout)
        event = self._events.get(job.job_id)
        while True:
            self.refresh(job)
            if job.finished:
                return job
            remaining = end - time.monotonic()
            if remaining <= 0 or (honor_cancel and CANCEL_CHECK()):
                return job
            if event is not None:
                event.wait(min(remaining, 0.2))
            else:
                time.sleep(min(remaining, 0.1))

    def wait_any(self, jobs: list[Job], timeout: float) -> Job | None:
        """Czeka do `timeout` s na zakończenie któregokolwiek z `jobs`; zwraca najwcześniej zakończone albo None po upływie czasu."""
        end = time.monotonic() + max(0.0, timeout)
        while True:
            done = [job for job in jobs if self.refresh(job).finished]
            if done:
                return min(done, key=lambda job: (job.ended or float("inf"), job.started))
            remaining = end - time.monotonic()
            if remaining <= 0 or CANCEL_CHECK():
                return None
            time.sleep(min(remaining, 0.05))

    @staticmethod
    def _poll(job: Job, positions: list[int], paths: list[str], pattern: re.Pattern[str] | None) -> tuple[bool, tuple[int, ...]]:
        """Jeden odczyt nowego wyjścia (przesuwa `positions`): (czy jest zdarzenie, przesunięcia początku odczytu)."""
        begin = tuple(positions)
        chunks = []
        for index, path in enumerate(paths):
            chunk, positions[index] = read_chunk(path, positions[index], READ_CAP, job.finished)
            chunks.append(clean_text(chunk, repeats=False))
        if pattern is not None:
            return any(pattern.search(line) for chunk in chunks for line in chunk.split("\n")), begin
        return any(chunk.strip() for chunk in chunks), begin

    def wait_event(self, job: Job, offsets: tuple[int, int], *, timeout: float, until: str = "any",
                   pattern: re.Pattern[str] | None = None) -> tuple[int, int]:
        """Czeka na koniec zadania, na nowe wyjście (`until` = output albo any) albo na wiersz pasujący do wzorca.
        Każdy bajt jest czytany raz: przesunięcia lokalne rosną po każdym odczycie. Zwraca przesunięcia, od których
        warto czytać wynik: początek porcji z trafieniem albo przesunięcia wejściowe."""
        end = time.monotonic() + max(0.0, timeout)
        event = self._events.get(job.job_id)
        positions = list(offsets)
        paths = [job.stdout_path] + ([] if job.merge_stderr else [job.stderr_path])
        while True:
            self.refresh(job)
            if pattern is not None or until in ("output", "any"):
                found, begin = self._poll(job, positions, paths, pattern)
                if found:
                    return (begin[0], begin[1]) if pattern is not None else offsets
            if job.finished:
                return offsets
            remaining = end - time.monotonic()
            if remaining <= 0 or CANCEL_CHECK():
                return offsets
            if event is not None:
                event.wait(min(remaining, 0.2))
            else:
                time.sleep(min(remaining, 0.1))

    # Poniżej leżą zatrzymanie i sprzątanie.
    def stop(self, job: Job, signal_name: str = "TERM", grace_s: float = TERM_GRACE_S) -> Job:
        """Zatrzymuje całą grupę procesów polecenia; po `grace_s` bez zakończenia — KILL."""
        self.refresh(job)
        if job.finished:
            return job
        if job.internal:
            return self._stop_internal(job, signal_name)
        number = SIGNAL_NAMES.get(signal_name, signal.SIGTERM)
        with open(os.path.join(job.directory, "stop"), "w", encoding="utf-8") as stream:
            stream.write(signal_name)
        info = None
        for _ in range(50):  # Runner zapisuje `pgid` zaraz po starcie polecenia.
            info = read_json(os.path.join(job.directory, "pgid"))
            if info or job.finished:
                break
            time.sleep(0.02)
            self.refresh(job)
        pgid = int((info or {}).get("pgid") or 0)
        if pgid:
            _kill_group(pgid, number)
        self.wait_done(job, grace_s, honor_cancel=False)
        if not job.finished and pgid:
            _kill_group(pgid, signal.SIGKILL)
            self.wait_done(job, 3, honor_cancel=False)
        if not job.finished and process_alive(job.runner_pid, job.runner_start):
            try:
                os.kill(job.runner_pid, signal.SIGKILL)
            except OSError:
                pass
            self.wait_done(job, 2, honor_cancel=False)
        self._changed("job-stop")
        self._state_changed(job, "job-stop")
        return job

    def purge(self, older_than_s: float = 0) -> int:
        """Usuwa zakończone zadania sesji starsze niż `older_than_s` (liczone od końca)."""
        removed, now = 0, time.time()
        for job in self.list_jobs():
            if job.finished and now - (job.ended or file_mtime(job.directory)) >= older_than_s:
                shutil.rmtree(job.directory, ignore_errors=True)
                self._events.pop(job.job_id, None)
                removed += 1
        return removed

    @staticmethod
    def _prune_shells(path: str, limit: float) -> None:
        """Usuwa katalogi migawek stanu powłok (`shells/<nazwa>`), w których żaden plik nie był zmieniany od `limit`; pusty `shells` też."""
        for name in os.listdir(path):
            directory = os.path.join(path, name)
            if not os.path.isdir(directory):
                continue
            newest = max([os.stat(directory).st_mtime] + [file_mtime(os.path.join(directory, item)) for item in os.listdir(directory)])
            if newest < limit:
                shutil.rmtree(directory, ignore_errors=True)
        with contextlib.suppress(OSError):
            os.rmdir(path)

    def _prune_entry(self, path: str, name: str, limit: float) -> int:
        """Usuwa jeden wpis katalogu sesji starszy niż `limit`: pliki pomocnicze oraz zakończone albo uszkodzone zadania; zwraca liczbę usuniętych zadań."""
        if name == "shells" and os.path.isdir(path):
            self._prune_shells(path, limit)
            return 0
        if not re.fullmatch(r"job-\d+", name):
            if os.path.isfile(path) and os.stat(path).st_mtime < limit:
                os.unlink(path)
            return 0
        job = job_from_directory(path)
        if job is None:
            expired = file_mtime(path) < limit
        else:
            self.refresh(job)
            expired = job.finished and (job.ended or file_mtime(path)) < limit
        if expired:
            shutil.rmtree(path, ignore_errors=True)
        return int(expired)

    def prune_old(self) -> int:
        """Sprzątanie po `keep_days`: usuwa zakończone zadania wszystkich sesji z tego katalogu (własne katalogi konta)."""
        if self.keep_days <= 0:
            return 0
        removed, limit = 0, time.time() - self.keep_days * 86400
        try:
            sessions = os.listdir(self.jobs_dir)
        except OSError:
            return 0
        for session_name in sessions:
            session_path = os.path.join(self.jobs_dir, session_name)
            try:
                if not os.path.isdir(session_path) or os.stat(session_path).st_uid != os.geteuid():
                    continue
                for name in os.listdir(session_path):
                    removed += self._prune_entry(os.path.join(session_path, name), name, limit)
                if session_name != safe_name(self.session) and not os.listdir(session_path):
                    os.rmdir(session_path)
            except OSError:
                continue
        return removed


def _last_line(text: str, limit: int) -> str | None:
    lines = [line.strip() for line in text.replace("\r", "\n").split("\n") if line.strip()]
    return lines[-1][:limit] if lines else None


def read_state(jobs_dir: str, session: str) -> list[dict[str, Any]]:
    """Zwraca zadania sesji z plików katalogu `jobs_dir` (bez uruchamiania czegokolwiek i bez zmiany plików): lista
    {id, label, state, since, exit_code, progress_pct, last_progress}; `state` jak w `Job.state` (running, done, failed, stopped, lost),
    `since` to czas startu w ISO UTC, `last_progress` to ostatni niepusty wiersz pliku postępu (do 80 znaków). Brak katalogu daje pustą listę.
    Funkcja nie importuje rdzenia, a korzysta z niej pulpit sesji (`session_summary.py`)."""
    manager = JobManager(jobs_dir, session)
    rows: list[dict[str, Any]] = []
    for job in manager.list_jobs():
        progress = tail_of(job.progress_path, 1024)
        percent = None
        if job.state == "running":
            percent = job.progress_pct if job.progress_regex else None
            if percent is None:
                percent = percent_from(progress, tail_of(job.stdout_path, 1024))
        rows.append({"id": job.job_id, "label": job.label, "state": job.state,
                     "since": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(job.started)), "exit_code": job.exit_code,
                     "progress_pct": percent, "last_progress": _last_line(progress, 80)})
    return rows


def with_cwd_tracking(command: str, state_file: str) -> str:
    """Skrypt zapisujący katalog końcowy polecenia do pliku stanu w pułapce EXIT (działa po `cd` i po `exit`)."""
    quoted = "'" + state_file.replace("'", "'\"'\"'") + "'"
    return f"{CWD_VARIABLE}={quoted}\ntrap 'pwd -P > \"${CWD_VARIABLE}\" 2>/dev/null' EXIT\n{command}"


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "run":
        sys.exit(runner_main(sys.argv[2]))
    print("Użycie: shell_jobs.py run <katalog zadania>", file=sys.stderr)
    sys.exit(2)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
