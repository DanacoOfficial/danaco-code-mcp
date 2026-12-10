# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/programs/src/danaco_programs/programs_jobs.py
# Responsibility:   Zadania narzędzia ProgramsRun: katalog zadania na hoście programów, przesłanie plików, wykonanie, pobranie wyników i raport.
# Dependencies:     services/programs/src/danaco_programs/run.py, services/programs/src/danaco_programs/programs_settings.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Zadania narzędzia ProgramsRun programu Programs.

Zadanie ma katalog `<katalog wymiany>/<konto>/<host>/<nazwa>` na hoście programów z podkatalogami `input` i `output`. W trybie `remote`
polecenia wykonuje ssh, a pliki przesyła rsync; w trybie `local` polecenia działają na tym hoście. Obsługa narzędzia (`tool_run`) leży
w module `server`."""
from __future__ import annotations

import dataclasses
import os
import pathlib
import shlex
import subprocess
import time
from typing import Any

from danaco_core import mcp_core as core
from danaco_core import mcp_guard, mcp_notify, preview
from danaco_programs import programs_settings as settings
from danaco_programs import run as programs_run
from danaco_programs.programs_settings import (LOCAL, MAX_RESULT_FILES, NEXUS, PREVIEW_TARGET_CHARS, PROGRAMS_HOST, SSH, TOOL_NAMES, ArgumentError,
                                               clip, command_env)
from danaco_programs.run import save_output, truncate


def nexus_account() -> str | None:
    """Funkcja zwraca konto, jako które serwer pracuje na hoście programów (katalog wymiany należy do tego konta)."""
    return programs_run.nexus_account(LOCAL, SSH, NEXUS, command_env())


def run_outcome(kind: str, message: str, **fields) -> tuple[str, dict]:
    """Wynik ProgramsRun jako para: tekst dla modelu i obiekt `structuredContent` zgodny z RUN_OUTPUT_SCHEMA."""
    data: dict[str, Any] = {"type": kind, "message": message, "exitCode": None, "durationMs": 0, "bytes": 0, "truncated": False,
            "stdoutPath": None, "stderrPath": None, "resultsDir": None, "files": [], "job": None}
    data.update(fields)
    return message, data


@dataclasses.dataclass
class RunJob:
    """Klasa opisuje zadanie ProgramsRun: polecenie, pliki wejściowe, katalogi na hoście programów i lokalnie oraz środowisko podprocesów."""

    command: str
    files: list[str]
    timeout: int
    job: str
    job_dir: str
    results_dir: str
    remote: bool
    environment: dict[str, str]
    start: float = dataclasses.field(default_factory=time.time)


def input_files(arg: dict) -> list[str]:
    """Zwraca ścieżki bezwzględne plików wejściowych z pola `files` (najwyżej 100 niepustych napisów)."""
    raw_files = arg.get("files") or []
    if not isinstance(raw_files, list) or not all(isinstance(p, str) and p.strip() for p in raw_files) or len(raw_files) > 100:
        raise ArgumentError("Pole files musi być listą najwyżej 100 niepustych ścieżek.")
    paths = [os.path.abspath(os.path.expanduser(p)) for p in raw_files]
    names = [os.path.basename(p) for p in paths]
    repeated = sorted({n for n in names if names.count(n) > 1})
    if repeated:
        raise ArgumentError("Pliki wejściowe trafiają do jednego katalogu $INPUT_DIR, więc ich nazwy muszą być różne; powtórzone: "
                            + ", ".join(repeated) + ".")
    return paths


def on_nexus(job: RunJob, script: str, limit_s: int) -> subprocess.CompletedProcess[str]:
    """Wykonuje skrypt bash na hoście programów (przez ssh w trybie remote, lokalnie w trybie local)."""
    if job.remote:
        return subprocess.run([*SSH, NEXUS, "bash -lc " + shlex.quote(script)], stdin=subprocess.DEVNULL, capture_output=True,
                              text=True, timeout=limit_s, errors="replace", env=job.environment, check=False)
    return subprocess.run(["bash", "-lc", script], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=limit_s,
                          errors="replace", env=job.environment, check=False)


def stage_job(job: RunJob) -> tuple[str, dict] | None:
    """Zakłada katalog zadania i przekazuje pliki wejściowe; wynik błędu ProgramsRun albo None, gdy wszystko się udało."""
    # Umask 077: katalogi konta i zadania zakłada to konto we wspólnym korzeniu (sticky), bez wglądu dla innych kont.
    quoted = shlex.quote(job.job_dir)
    prepared = on_nexus(job, f"umask 077 && mkdir -p {quoted}/input {quoted}/output", 60)
    if prepared.returncode != 0:
        return run_outcome("error", f"Nie można założyć katalogu zadania na {PROGRAMS_HOST}: {prepared.stderr.strip()[-500:]}", job=job.job)
    if not job.files:
        return None
    total = len(job.files)
    many = total > 5  # Powyżej pięciu plików każdy plik jest wysyłany osobno i raportowany.
    if not job.remote:  # Na hoście programów wystarczą dowiązania, bez kopiowania dużych plików.
        for index, path in enumerate(job.files, 1):
            os.symlink(path, os.path.join(job.job_dir, "input", os.path.basename(path.rstrip("/"))))
            if many:
                mcp_notify.progress(1, 3, f"1/3 wysyłam pliki ({index}/{total})")
        return None
    for index, batch in enumerate([[path] for path in job.files] if many else [job.files], 1):
        sent = subprocess.run(["rsync", "-a", "-e", " ".join(SSH), *batch, f"{NEXUS}:{job.job_dir}/input/"],
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=job.timeout, env=job.environment,
                              check=False)
        if sent.returncode != 0:
            return run_outcome("error", f"Wysyłanie plików na {NEXUS} nie powiodło się: {sent.stderr.strip()[-800:]}", job=job.job)
        if many:
            mcp_notify.progress(1, 3, f"1/3 wysyłam pliki ({index}/{total})")
    return None


def execute_job(job: RunJob) -> tuple[int, str, str]:
    """Wykonuje polecenie w katalogu wyjściowym zadania; zwraca (kod wyjścia, stdout, stderr), kod 124 przy przekroczeniu czasu."""
    inp, out = f"{shlex.quote(job.job_dir)}/input", f"{shlex.quote(job.job_dir)}/output"
    script = f"cd {out} && export INPUT_DIR={inp} OUTPUT_DIR={out} && timeout {job.timeout} bash -c {shlex.quote(job.command)}"
    try:
        result = on_nexus(job, script, job.timeout + 120)
    except subprocess.TimeoutExpired:
        return 124, "", f"przekroczono limit {job.timeout} s"
    except OSError as error:
        return 127, "", f"nie można uruchomić polecenia: {error}"
    return result.returncode, result.stdout, result.stderr


def fetch_results(job: RunJob) -> str:
    """Pobiera zawartość $OUTPUT_DIR do katalogu wyników; zwraca opis błędu albo pusty napis."""
    try:
        os.makedirs(job.results_dir, exist_ok=True)
        if job.remote:
            fetched = subprocess.run(["rsync", "-a", "-e", " ".join(SSH), f"{NEXUS}:{job.job_dir}/output/", job.results_dir + "/"],
                                     stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=max(600, job.timeout),
                                     env=job.environment, check=False)
        else:
            fetched = subprocess.run(["cp", "-a", f"{job.job_dir}/output/.", job.results_dir + "/"], stdin=subprocess.DEVNULL,
                                     capture_output=True, text=True, env=job.environment, check=False)
    except (OSError, subprocess.TimeoutExpired) as error:
        return f"{error.__class__.__name__}: {error}"[-500:]
    return fetched.stderr.strip()[-500:] if fetched.returncode != 0 else ""


def _run_kind(code: int, fetch_error: str) -> str:
    """Zwraca rodzaj wyniku ProgramsRun: `timeout` (kod 124), `success` (kod 0 i pobrane wyniki) albo `error`."""
    if code == 124:
        return "timeout"
    return "success" if code == 0 and not fetch_error else "error"


def run_text(job: RunJob, code: int, streams: tuple[tuple[str, str, str], ...], fetch_error: str, fetched_files: list[pathlib.Path],
             size: int) -> str:
    """Funkcja zwraca tekst odpowiedzi ProgramsRun: wiersz stanu, strumienie (etykieta, treść, plik) i wykaz plików wyników."""
    where = "zdalnie" if job.remote else "lokalnie"
    parts = [f"Zadanie {job.job} na {PROGRAMS_HOST} ({where}): kod wyjścia {code}, czas {time.time() - job.start:.1f} s."]
    parts += [f"--- {label} ---\n" + truncate(text, path) for label, text, path in streams if text.strip()]
    if fetch_error:
        parts.append(f"UWAGA: pobieranie wyników nie powiodło się ({fetch_error}); katalog zadania zostaje na {PROGRAMS_HOST}: {job.job_dir}")
    parts.append(f"Wyniki: {len(fetched_files)} plików, {size / 1e6:.1f} MB w {job.results_dir}" +
                 ("".join(f"\n- {p}" for p in fetched_files[:MAX_RESULT_FILES])) +
                 ("\n- …" if len(fetched_files) > MAX_RESULT_FILES else ""))
    return "\n\n".join(parts)


def run_report(job: RunJob, code: int, stdout: str, stderr: str, fetch_error: str) -> tuple[str, dict]:
    """Funkcja buduje odpowiedź ProgramsRun: tekst (stdout, stderr, wykaz plików) i obiekt `structuredContent`."""
    stdout_path = save_output(job.results_dir, "output-stdout.txt", stdout)
    stderr_path = save_output(job.results_dir, "output-stderr.txt", stderr)
    fetched_files = sorted(p for p in pathlib.Path(job.results_dir).rglob("*") if p.is_file())
    size = sum(p.stat().st_size for p in fetched_files)
    text = run_text(job, code, (("stdout", stdout, stdout_path), ("stderr", stderr, stderr_path)), fetch_error, fetched_files, size)
    kind = _run_kind(code, fetch_error)
    listed = [str(p) for p in fetched_files[:MAX_RESULT_FILES]]
    extras: dict[str, Any] = {"links": programs_run.result_links(stdout_path, stderr_path, listed)}
    preview_files = programs_run.preview_entries(job.results_dir, listed)
    if preview_files:
        extras["log_extra"] = {"preview": preview_files}
    if kind == "success" and core.setting("PROGRAMS", "RUN_PREVIEW_IMAGES", default=False, kind="bool") is True:
        image = programs_run.preview_image_block(listed, int(core.setting("FILES", "READ_IMAGE_MAX_BYTES", default=3_500_000, kind="int")))
        if image:
            extras["content_blocks"] = [image]
    return run_outcome(kind, settings.deliver(text, "run"), exitCode=code, durationMs=int((time.time() - job.start) * 1000),
                       bytes=size, truncated=bool(stdout_path or stderr_path), stdoutPath=stdout_path or None,
                       stderrPath=stderr_path or None, resultsDir=job.results_dir, files=listed, job=job.job, **extras)


def emit_run_preview(job: RunJob, state: str, summary: str, **extra: Any) -> None:
    """Zdarzenie panelu procesów podglądu operatora dla ProgramsRun: cel to polecenie, `job` to identyfikator zadania na hoście programów."""
    preview.emit("process", "ProgramsRun", state=state, target=clip(job.command, PREVIEW_TARGET_CHARS), summary=summary, job=job.job,
                 elapsed_s=round(time.time() - job.start, 1), **extra)


def protected_paths(files: list[str], results_dir: str) -> str:
    """Funkcja zwraca pierwsze pole odrzucone przez politykę ścieżek (`mcp_guard`) albo pusty napis, gdy wszystkie ścieżki są dozwolone.

    Plik wejściowy jest sprawdzany do odczytu, a katalog wyników do zapisu."""
    for path in files:
        try:
            mcp_guard.check_path("read", path, tool=TOOL_NAMES["run"])
        except mcp_guard.PolicyDenied:
            return f"files: {os.path.basename(path.rstrip('/')) or path}"
    if results_dir:
        try:
            mcp_guard.check_path("write", os.path.abspath(os.path.expanduser(results_dir)), tool=TOOL_NAMES["run"])
        except mcp_guard.PolicyDenied:
            return "results_dir"
    return ""


def finish_job(job: RunJob, keep_job: bool) -> tuple[str, dict]:
    """Wykonuje zadanie, pobiera wyniki, sprząta katalog zadania i zgłasza końcowe zdarzenie podglądu (`ok` albo `error`)."""
    begin = time.monotonic()
    with mcp_notify.ticker(lambda: "2/3 wykonuję na " + PROGRAMS_HOST + " · " + time.strftime("%H:%M:%S", time.gmtime(time.monotonic() - begin)),
                           total=3):
        code, stdout, stderr = execute_job(job)
    fetch_error = fetch_results(job)
    fetched = [p for p in pathlib.Path(job.results_dir).rglob("*") if p.is_file()]
    mcp_notify.progress(3, 3, f"3/3 pobieram wyniki ({len(fetched)} plików, {sum(p.stat().st_size for p in fetched) / 1e6:.1f} MB)")
    if not keep_job and not fetch_error:
        on_nexus(job, f"/usr/bin/rm -rf -- {shlex.quote(job.job_dir)}", 300)  # Polecenie /usr/bin/rm sprząta katalog z pominięciem kosza.
    report = run_report(job, code, stdout, stderr, fetch_error)
    succeeded = report[1]["type"] == "success"
    emit_run_preview(job, "ok" if succeeded else "error", f"kod wyjścia {code}" + (f"; {fetch_error}" if fetch_error else ""),
                     exit_code=code, tail=programs_run.tail_lines(stdout, stderr))
    return report

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
