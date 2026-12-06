# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/vm/src/danaco_vm/pools.py
# Responsibility:   Narzędzia pul maszyn wirtualnych Danaco.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Narzędzia pul maszyn wirtualnych Danaco: windows, android, linux, design-studio (Vm<Pula><Operacja>).

Backend: polecenie `danaco-vm [--zadanie ID] <pula> <operacja> ...`. Stan sesji (Start, Stop, Status, Screenshot, Sheet, Preview) trafia
do panelu maszyn podglądu operatora.
"""
from __future__ import annotations

import base64
import json
import os
import pathlib
import re
import secrets
import signal
import subprocess
import tempfile
import time
from collections.abc import Callable

from danaco_core import mcp_core as core, mcp_environment, mcp_guard, naming, preview
from danaco_vm import catalog, legacy_names as legacy, zones
from danaco_core import config

POOLS = tuple(legacy.POOL_SKILLS)
GUI_POOLS = ("windows", "android", "design-studio")
RESULT_LIMIT = 10000  # Stała ogranicza liczbę znaków wyniku narzędzia; reszta trafia do pliku.
IMAGE_LIMIT = 3_000_000  # Stała ogranicza liczbę bajtów zrzutu dołączanego jako obraz.
SUMMARY_CHARS = 160  # Stała ogranicza liczbę znaków opisu zdarzenia podglądu.
PREVIEW_OPERATIONS = ("status", "start", "stop", "screenshot", "sheet", "preview")
URL_PATTERN = re.compile(r"https?://[^\s\"'<>]+")
SCREENSHOT_PATTERN = re.compile(r"^zrzut: (.+)$", re.MULTILINE)
SYSTEMS = {"windows": "Windows 11", "android": "Android 15", "linux": "Debian 13", "design-studio": "sandbox projektowy"}
OPERATIONS = {
    "windows": ("info", "status", "start", "stop", "exec", "upload", "get", "screenshot", "input"),
    "android": ("info", "status", "start", "stop", "exec", "upload", "get", "screenshot", "input", "install", "run", "ui", "logcat"),
    "linux": ("info", "status", "start", "stop", "exec", "upload", "get"),
    "design-studio": ("info", "status", "start", "stop", "exec", "upload", "get", "screenshot", "input", "sheet", "render", "preview",
                      "profile"),
}
RENDER_FORMATS = ("png", "exr", "mp4", "webm", "mov")
RENDER_QUALITY = ("draft", "looks", "delivery")
VNC_ACTIONS = ("move", "click", "type", "paste", "key", "pause")
TOUCH_ACTIONS = ("tap", "swipe", "type", "key")
EXEC_VERBS = {"windows": legacy.OP_WINDOWS_EXEC, "android": legacy.OP_SHELL_EXEC, "linux": legacy.OP_SHELL_EXEC,
              "design-studio": legacy.OP_SHELL_EXEC}
VERSION = "1.1.0"


def tool_name(pool: str, operation: str) -> str:
    """Zwraca nazwę narzędzia po zbudowaniu: `Vm` + pula + operacja (na przykład `VmDesignStudioStart`)."""
    return naming.build_name(f"Vm {pool} {operation}")


def names_of(pool: str) -> dict[str, str]:
    return {operation: tool_name(pool, operation) for operation in OPERATIONS[pool]}


def ref(pool: str, operation: str) -> str:
    return f"`{tool_name(pool, operation)}`"


ArgumentError = core.ArgumentError


def schema(properties: dict, required: list[str] | None = None) -> dict:
    """Buduje schemat wejścia narzędzia: jeden płaski obiekt bez pól spoza `properties`."""
    return core.schema(properties, required, required_first=False)


def unique_path(pool: str, label: str, extension: str) -> pathlib.Path:
    """Nowa nazwa pliku w $TMPDIR (wspólnym dla sesji konta): znacznik czasu i losowy sufiks, więc równoległe operacje nie nadpisują się."""
    directory = pathlib.Path(config.raw("TMPDIR") or tempfile.gettempdir())
    return directory / f"danaco-vm-{pool}-{label}-{int(time.time())}-{secrets.token_hex(4)}.{extension}"


def clip_result(text: str, pool: str, label: str) -> str:
    if len(text) <= RESULT_LIMIT:
        return text
    path = unique_path(pool, label, "txt")
    try:
        path.write_text(text, encoding="utf-8")
    except OSError:
        return text[:RESULT_LIMIT] + "\n[wynik skrócony; zapis pełnego wyniku nie powiódł się]"
    return text[:RESULT_LIMIT] + f"\n[wynik skrócony do {RESULT_LIMIT} znaków; całość: {path}]"


def text_arg(arg: dict, name: str, required: bool = False, high: int = 4096) -> str:
    value = arg.get(name)
    if value is None or value == "":
        if required:
            raise ArgumentError(f"Pole {name} jest wymagane.")
        return ""
    if not isinstance(value, str):
        raise ArgumentError(f"Pole {name} musi być napisem.")
    if len(value) > high:
        raise ArgumentError(f"Pole {name} może mieć najwyżej {high} znaków; podano {len(value)}.")
    return value


def int_arg(arg: dict, name: str, default, low: int, high: int):
    value = arg.get(name, default)
    if value is None:
        return None
    if isinstance(value, str) and value.strip().lstrip("-").isdigit():
        value = int(value)
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise ArgumentError(f"Pole {name} musi być liczbą całkowitą od {low} do {high}.")
    return value


def bool_arg(arg: dict, name: str, default: bool = False) -> bool:
    value = arg.get(name, default)
    if not isinstance(value, bool):
        raise ArgumentError(f"Pole {name} musi mieć wartość true albo false.")
    return value


def path_arg(value, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ArgumentError(f"Pole {name} musi zawierać niepuste napisy.")
    if value.startswith("-"):
        raise ArgumentError(f"Pole {name}: ścieżka nie może zaczynać się od „-”.")
    return value


def server_path(value, name: str, operation: str) -> str:
    """Zwraca ścieżkę po stronie serwera (`path_arg`) po kontroli polityki ścieżek: `read` dla źródła wysyłki, `write` dla celu zapisu.

    Wynikiem jest ścieżka rozwiązana przez kontrolę (bez `..` i dowiązań symbolicznych), więc klient maszyny dostaje tę samą ścieżkę, którą sprawdziła polityka."""
    path = path_arg(value, name)
    try:
        return mcp_guard.check_path(operation, path, tool="Vm")
    except mcp_guard.PolicyDenied:
        raise ArgumentError(f"Pole {name}: ścieżka chroniona, dostęp odrzucony przez politykę. Nie należy szukać obejścia.") from None


def job_id(arg: dict) -> str:
    """Identyfikator zadania: pole `job`, a bez niego 8 pierwszych znaków identyfikatora sesji Code CLI (konwencja zadań studia)."""
    job = text_arg(arg, "job", high=120)
    return job or (mcp_environment.code_cli_session_id() or config.raw("CLAUDE_CODE_SESSION_ID") or "")[:8]


def job_prefix(arg: dict) -> list[str]:
    job = job_id(arg)
    return [legacy.FLAG_JOB, job] if job else []


def profile_args(arg: dict) -> list[str]:
    """Zwraca argumenty `--profil P` sandboxa studia (tylko design-studio)."""
    profile = text_arg(arg, "profile", high=40)
    if not profile:
        return []
    if profile not in legacy.STUDIO_PROFILES:
        raise ArgumentError(f"Pole profile przyjmuje wyłącznie wartości: {', '.join(legacy.STUDIO_PROFILES)}; podano {profile!r}.")
    return [legacy.FLAG_PROFILE, legacy.STUDIO_PROFILES[profile]]


ABORTED = 125  # Stała jest kodem wyjścia operacji przerwanej przez warunek `abort` funkcji `run_vm`.
WATCH_INTERVAL_S = 0.5  # Stała określa odstęp sprawdzania warunku `abort` w sekundach.


def run_vm(pool: str, arg: dict, operation: list[str], timeout: int, abort: Callable[[], str] | None = None) -> tuple[int, str]:
    """Wywołuje `danaco-vm [--zadanie ID] <pula> <operacja> ...`; zwraca (kod, stdout+stderr).

    Funkcja `abort` (opcjonalna) jest sprawdzana co `WATCH_INTERVAL_S` sekund w trakcie operacji; niepusty wynik przerywa polecenie
    (cała grupa procesów) i daje kod `ABORTED` z tym wynikiem jako komunikatem."""
    command = ["danaco-vm", *job_prefix(arg), pool, *operation]
    if abort is not None:
        return _run_watched(command, timeout, abort)
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL,
                              env=mcp_environment.command_environment())
    except subprocess.TimeoutExpired as error:
        partial = (error.stdout.decode("utf-8", "replace") if isinstance(error.stdout, bytes) else error.stdout) or ""
        return 124, f"{partial}\nPrzekroczono limit czasu klienta ({timeout} s)."
    except FileNotFoundError:
        return 127, "Nie znaleziono polecenia danaco-vm w PATH."
    out = done.stdout or ""
    if done.stderr:
        out += ("\n" if out and not out.endswith("\n") else "") + done.stderr
    return done.returncode, out


def _run_watched(command: list[str], timeout: int, abort: Callable[[], str]) -> tuple[int, str]:
    """Uruchamia polecenie z obserwacją warunku `abort`; wyjście trafia do plików tymczasowych, więc długa operacja nie blokuje potoku."""
    with tempfile.TemporaryFile() as stdout, tempfile.TemporaryFile() as stderr:
        try:
            process = subprocess.Popen(command, stdout=stdout, stderr=stderr, stdin=subprocess.DEVNULL, env=mcp_environment.command_environment(),
                                       start_new_session=True)
        except FileNotFoundError:
            return 127, "Nie znaleziono polecenia danaco-vm w PATH."
        deadline = time.monotonic() + timeout
        reason, code = "", None
        while code is None:
            try:
                code = process.wait(timeout=WATCH_INTERVAL_S)
            except subprocess.TimeoutExpired:
                if time.monotonic() >= deadline:
                    reason, stopped_code = f"Przekroczono limit czasu klienta ({timeout} s).", 124
                else:
                    reason, stopped_code = abort(), ABORTED
                if reason:
                    _stop_group(process)
                    code = stopped_code
        texts = []
        for stream in (stdout, stderr):
            stream.seek(0)
            texts.append(stream.read().decode("utf-8", "replace"))
    out = texts[0]
    if texts[1]:
        out += ("\n" if out and not out.endswith("\n") else "") + texts[1]
    if reason:
        out += ("\n" if out and not out.endswith("\n") else "") + reason
    return code, out


def _stop_group(process: subprocess.Popen) -> None:
    """Kończy grupę procesów polecenia: najpierw SIGTERM, po 5 s SIGKILL."""
    for signal_number, wait_s in ((signal.SIGTERM, 5), (signal.SIGKILL, 5)):
        try:
            os.killpg(process.pid, signal_number)
        except ProcessLookupError:
            break
        try:
            process.wait(timeout=wait_s)
            break
        except subprocess.TimeoutExpired:
            continue


def outcome(pool: str, code: int, out: str, label: str) -> tuple[str, bool]:
    body = clip_result(out.rstrip(), pool, label)
    return (f"kod wyjścia: {code}\n{body}" if code else (body or "kod wyjścia: 0")), code != 0


# Poniżej leżą narzędzia.

def tool_info(pool: str, arg: dict):
    include = bool_arg(arg, "include_skill", True)
    lines = []
    root = catalog.catalog_dir()
    skill = legacy.POOL_SKILLS[pool]
    try:
        data = json.loads((root / catalog.VMS_FILE).read_text(encoding="utf-8"))
        pools = (data.get("groups") or {}).get(pool) or [pool]
        for name in pools:
            machine = (data.get("vms") or {}).get(name)
            if not machine:
                continue
            lines.append(f"Pula {name}: {machine.get('system', '')}, gniazda: {machine.get('slots', '?')}, skill: {machine.get('skill')}")
            for key in ("description", "limits", "role_limits", "permissions"):
                if machine.get(key):
                    lines.append(f"  {key}: {machine[key]}")
            if machine.get("profiles"):
                lines.append(f"  profile: {', '.join(machine['profiles'])}")
    except (OSError, ValueError) as error:
        lines.append(f"Wykaz maszyn (vms.json) niedostępny: {error}")
    skill_file = root / "skills" / skill / "SKILL.md"
    lines.append(f"Skill maszyny: {skill_file}; zasady wspólne: skill {legacy.COMMON_SKILL}.")
    if include:
        try:
            lines += ["", "--- SKILL ---", skill_file.read_text(encoding="utf-8")]
        except OSError as error:
            lines.append(f"Skill nieczytelny: {error}")
    return clip_result("\n".join(lines), pool, "info"), False


def tool_status(pool: str, arg: dict):
    operation = [legacy.OP_STATUS, *profile_args(arg)] if pool == "design-studio" else [legacy.OP_STATUS]
    return outcome(pool, *run_vm(pool, arg, operation, 60), "status")


def tool_start(pool: str, arg: dict):
    wait = int_arg(arg, "wait_s", None, 0, 86400)
    operation = [legacy.OP_START]
    if wait is not None:
        operation += [legacy.FLAG_WAIT, str(wait)]
    if pool == "android":
        profile = text_arg(arg, "profile", high=20)
        if profile:
            if profile not in legacy.ANDROID_PROFILES:
                raise ArgumentError(f"Pole profile dla android przyjmuje wyłącznie wartości: {', '.join(legacy.ANDROID_PROFILES)}.")
            operation += [legacy.FLAG_PROFILE, legacy.ANDROID_PROFILES[profile]]
    elif pool == "design-studio":
        if not text_arg(arg, "profile") or not text_arg(arg, "project"):
            raise ArgumentError("Start design-studio wymaga pól profile i project.")
        operation += profile_args(arg) + [legacy.FLAG_PROJECT, path_arg(text_arg(arg, "project"), "project")]
    emit_preview(pool, "start", arg, "running", "uruchamianie sesji, oczekiwanie na gniazdo")
    return outcome(pool, *run_vm(pool, arg, operation, (wait or 0) + 300), "start")


def tool_stop(pool: str, arg: dict):
    return outcome(pool, *run_vm(pool, arg, [legacy.OP_STOP, *(profile_args(arg) if pool == "design-studio" else [])], 120), "stop")


def tool_exec(pool: str, arg: dict):
    command = text_arg(arg, "command", required=True, high=20000)
    seconds = int_arg(arg, "timeout_s", None, 1, 7200)
    operation = [EXEC_VERBS[pool], command]
    if seconds is not None:
        operation += [legacy.FLAG_TIME, str(seconds)]
    if pool == "windows" and bool_arg(arg, "desktop", False):
        operation.append(legacy.FLAG_DESKTOP)
    if pool == "design-studio":
        operation += profile_args(arg)
    return outcome(pool, *run_vm(pool, arg, operation, (seconds or 1800) + 60), "exec")


def tool_get(pool: str, arg: dict):
    paths = arg.get("paths")
    if not isinstance(paths, list) or not paths or len(paths) > 100:
        raise ArgumentError("Pole paths musi być listą od 1 do 100 ścieżek.")
    target = server_path(text_arg(arg, "target_dir", required=True), "target_dir", "write")
    operation = [legacy.OP_DOWNLOAD, *[path_arg(p, "paths") for p in paths], legacy.FLAG_TARGET, target]
    if pool == "design-studio":
        operation += profile_args(arg)
    return outcome(pool, *run_vm(pool, arg, operation, 1800), "get")


def tool_upload(pool: str, arg: dict):
    source = server_path(text_arg(arg, "source_dir", required=True), "source_dir", "read")
    operation = [legacy.OP_UPLOAD, source]
    if bool_arg(arg, "replace", False):
        operation.append(legacy.FLAG_REPLACE)
    if pool == "design-studio":
        operation += profile_args(arg)
    return outcome(pool, *run_vm(pool, arg, operation, 1800), "upload")


def tool_install(pool: str, arg: dict):
    return outcome(pool, *run_vm(pool, arg, [legacy.OP_INSTALL, path_arg(text_arg(arg, "file", required=True), "file")], 900), "install")


def tool_run(pool: str, arg: dict):
    operation = [legacy.OP_LAUNCH, path_arg(text_arg(arg, "package", required=True, high=300), "package")]
    activity = text_arg(arg, "activity", high=300)
    if activity:
        operation.append(path_arg(activity, "activity"))
    return outcome(pool, *run_vm(pool, arg, operation, 300), "run")


def tool_ui(pool: str, arg: dict):
    return outcome(pool, *run_vm(pool, arg, [legacy.OP_UI], 120), "ui")


def tool_logcat(pool: str, arg: dict):
    operation = [legacy.OP_LOGCAT]
    package = text_arg(arg, "package", high=300)
    if package:
        operation.append(path_arg(package, "package"))
    lines = int_arg(arg, "lines", None, 1, 100000)
    if lines is not None:
        operation += [legacy.FLAG_LINES, str(lines)]
    log_filter = text_arg(arg, "filter", high=500)
    if log_filter:
        operation += [legacy.FLAG_FILTER, log_filter]
    return outcome(pool, *run_vm(pool, arg, operation, 300), "logcat")


def tool_render(pool: str, arg: dict):
    """Obsługuje render finalny (zlecenie), listę, anulowanie albo odbiór wyniku; dokładnie jeden tryb."""
    path, cancel, fetch = text_arg(arg, "path", high=4096), text_arg(arg, "cancel_id", high=120), text_arg(arg, "fetch_id", high=120)
    listing = bool_arg(arg, "list", False)
    if [bool(path), bool(cancel), bool(fetch), listing].count(True) != 1:
        raise ArgumentError("Podaj dokładnie jedno z pól: path (zlecenie renderu), list, cancel_id, fetch_id.")
    operation = [legacy.OP_RENDER]
    if listing:
        operation.append(legacy.FLAG_LIST)
        if bool_arg(arg, "all", False):
            operation.append(legacy.FLAG_ALL)
        wait = int_arg(arg, "wait_s", None, 0, 86400)
        if wait is not None:
            operation += [legacy.FLAG_WAIT, str(wait)]
    elif cancel:
        operation += [legacy.FLAG_CANCEL, path_arg(cancel, "cancel_id")]
    elif fetch:
        operation += [legacy.FLAG_FETCH, path_arg(fetch, "fetch_id"), legacy.FLAG_TARGET,
                      server_path(text_arg(arg, "target_dir", required=True), "target_dir", "write")]
    else:
        operation.append(path_arg(path, "path"))
        samples, frames = int_arg(arg, "samples", None, 1, 100000), text_arg(arg, "frames", high=40)
        resolution, fmt, quality = text_arg(arg, "resolution", high=20), text_arg(arg, "format", high=10), text_arg(arg, "quality", high=20)
        fps, crf = int_arg(arg, "fps", None, 1, 240), int_arg(arg, "crf", None, 0, 63)
        if fmt and fmt not in RENDER_FORMATS:
            raise ArgumentError(f"Pole format przyjmuje wyłącznie wartości: {', '.join(RENDER_FORMATS)}.")
        if quality and quality not in RENDER_QUALITY:
            raise ArgumentError(f"Pole quality przyjmuje wyłącznie wartości: {', '.join(RENDER_QUALITY)}.")
        for flag, value in ((legacy.FLAG_SAMPLES, samples), (legacy.FLAG_RESOLUTION, resolution), (legacy.FLAG_FRAMES, frames),
                            (legacy.FLAG_FORMAT, fmt), (legacy.FLAG_QUALITY, quality), (legacy.FLAG_FPS, fps), (legacy.FLAG_CRF, crf)):
            if value not in (None, ""):
                operation += [flag, path_arg(str(value), flag)]
    operation += profile_args(arg)
    return outcome(pool, *run_vm(pool, arg, operation, 600), "render")


def tool_sheet(pool: str, arg: dict):
    """Zwraca bieżący arkusz podglądu (do katalogu albo pliku PNG) albo sam JSON stanu (`--stan`)."""
    state, target = bool_arg(arg, "state", False), text_arg(arg, "target", high=4096)
    if state == bool(target):
        raise ArgumentError("Podaj dokładnie jedno z pól: target (zapis arkusza, --do) albo state=true (sam JSON, --stan).")
    operation = [legacy.OP_SHEET, legacy.FLAG_STATE] if state else [legacy.OP_SHEET, legacy.FLAG_TARGET, server_path(target, "target", "write")]
    file = text_arg(arg, "file", high=4096)
    if file:
        operation += [legacy.FLAG_FILE, path_arg(file, "file")]
    wait = int_arg(arg, "wait_s", None, 0, 3600)
    if wait is not None:
        operation += [legacy.FLAG_WAIT, str(wait)]
    operation += profile_args(arg)
    code, out = run_vm(pool, arg, operation, (wait or 90) + 120)
    return outcome(pool, code, out, "sheet")


def tool_preview(pool: str, arg: dict):
    return outcome(pool, *run_vm(pool, arg, [legacy.OP_PREVIEW, *profile_args(arg)], 120), "preview")


def tool_profile(pool: str, arg: dict):
    new = text_arg(arg, "new_profile", required=True, high=40)
    if new not in legacy.STUDIO_PROFILES:
        raise ArgumentError(f"Pole new_profile przyjmuje wyłącznie wartości: {', '.join(legacy.STUDIO_PROFILES)}; podano {new!r}.")
    operation = [legacy.OP_CHANGE_PROFILE, legacy.STUDIO_PROFILES[new], *profile_args(arg)]
    return outcome(pool, *run_vm(pool, arg, operation, 300), "profile")


def tool_screenshot(pool: str, arg: dict):
    path = text_arg(arg, "path", high=4096)
    if not path:
        path = str(unique_path(pool, "screenshot", "png"))
    operation = [legacy.OP_SCREEN, server_path(path, "path", "write")]
    if pool == "design-studio":
        operation += profile_args(arg)
    code, out = run_vm(pool, arg, operation, 120)
    text, error = outcome(pool, code, out, "screenshot")
    if error:
        return text, True
    content = [{"type": "text", "text": f"{text}\nzrzut: {path}"}]
    try:
        raw = pathlib.Path(path).read_bytes()
        if len(raw) <= IMAGE_LIMIT:
            content.append({"type": "image", "data": base64.b64encode(raw).decode("ascii"), "mimeType": "image/png"})
    except OSError:
        pass
    return content, False


def vnc_tokens(actions: list) -> list[str]:
    tokens: list[str] = []
    for item in actions:
        kind = item.get("action") if isinstance(item, dict) else None
        if kind not in VNC_ACTIONS:
            raise ArgumentError(f"Akcja musi mieć pole action z wartością: {', '.join(VNC_ACTIONS)}.")
        if kind == "move":
            tokens += ["move", str(int_arg(item, "x", None, 0, 10000)), str(int_arg(item, "y", None, 0, 10000))]
        elif kind == "click":
            tokens += ["click", str(int_arg(item, "button", 1, 1, 3))]
        elif kind in ("type", "paste"):
            tokens += [kind, text_arg(item, "text", required=True, high=5000)]
        elif kind == "key":
            tokens += ["key", text_arg(item, "key", required=True, high=60)]
        else:
            tokens += ["pause", str(int_arg(item, "seconds", 1, 0, 60))]
    return tokens


def touch_commands(actions: list) -> list[list[str]]:
    commands = []
    for item in actions:
        kind = item.get("action") if isinstance(item, dict) else None
        if kind not in TOUCH_ACTIONS:
            raise ArgumentError(f"Akcja musi mieć pole action z wartością: {', '.join(TOUCH_ACTIONS)}.")
        if kind == "tap":
            commands.append([legacy.OP_TAP, str(int_arg(item, "x", None, 0, 10000)), str(int_arg(item, "y", None, 0, 10000))])
        elif kind == "swipe":
            commands.append([legacy.OP_SWIPE] + [str(int_arg(item, k, None, 0, 10000)) for k in ("x", "y", "x2", "y2")])
        elif kind == "type":
            commands.append([legacy.OP_TYPE, text_arg(item, "text", required=True, high=2000)])
        else:
            commands.append([legacy.OP_KEY, text_arg(item, "key", required=True, high=60)])
    return commands


def tool_input(pool: str, arg: dict):
    actions = arg.get("actions")
    if not isinstance(actions, list) or not actions or len(actions) > 50:
        raise ArgumentError("Pole actions musi być listą od 1 do 50 akcji.")
    if pool == "android":
        outputs, failed = [], False
        for command in touch_commands(actions):
            code, out = run_vm(pool, arg, command, 60)
            outputs.append(f"{' '.join(command[:1])}: kod {code}" + (f"\n{out.rstrip()}" if out.strip() else ""))
            if code:
                failed = True
                break
        return clip_result("\n".join(outputs), pool, "input"), failed
    operation = [legacy.OP_VNC, *vnc_tokens(actions)]
    if pool == "design-studio":
        operation += profile_args(arg)
    return outcome(pool, *run_vm(pool, arg, operation, 300), "input")


HANDLERS = {"info": tool_info, "status": tool_status, "start": tool_start, "stop": tool_stop, "exec": tool_exec, "upload": tool_upload,
            "get": tool_get, "screenshot": tool_screenshot, "input": tool_input, "install": tool_install, "run": tool_run, "ui": tool_ui,
            "logcat": tool_logcat, "sheet": tool_sheet, "render": tool_render, "preview": tool_preview, "profile": tool_profile}


# Poniżej leży podgląd operatora.

def summary_text(text: str) -> str:
    return catalog.clip(text, SUMMARY_CHARS)


def emit_preview(pool: str, operation: str, arg: dict, state: str, summary: str, **extra) -> None:
    """Zgłasza zdarzenie panelu maszyn podglądu: narzędzie Vm<Pula><Operacja>, cel `pula/zadanie`."""
    job = job_id(arg)
    preview.emit("vm", tool_name(pool, operation), state=state, target=f"{pool}/{job}" if job else pool, summary=summary, **extra)


def finish_preview(pool: str, operation: str, arg: dict, result, failed: bool) -> None:
    """Zgłasza zdarzenie po wykonaniu operacji: stan (error, stopped po Stop, inaczej ok), opis, ścieżka zrzutu, adres podglądu i plik arkusza."""
    text = result if isinstance(result, str) else result[0]["text"]
    extra: dict = {}
    if operation == "screenshot":
        found = SCREENSHOT_PATTERN.search(text)
        extra["screenshot"] = found.group(1).strip() if found else text_arg(arg, "path", high=4096)
    elif operation == "preview":
        found = URL_PATTERN.search(text)
        extra["url"] = found.group(0).rstrip(".,;)") if found else ""
    elif operation == "sheet":
        extra["sheet"] = text_arg(arg, "target", high=4096)
    state = "error" if failed else ("stopped" if operation == "stop" else "ok")
    emit_preview(pool, operation, arg, state, summary_text(text), **extra)


def tool_result(pool: str, operation: str):
    """Obsługa narzędzia w postaci rdzenia: `(tekst, dane)`; dane niosą stan błędu, a zrzut ekranu trafia do bloków po tekście."""
    handler = HANDLERS[operation]

    def run_tool(arg: dict):
        if not zones.is_allowed(pool, POOLS):
            return f"Pula {pool} nie należy do przydziału maszyn tego profilu.", {"failed": True}
        result, failed = handler(pool, arg)
        if operation in PREVIEW_OPERATIONS:
            finish_preview(pool, operation, arg, result, failed)
        if isinstance(result, list):  # Zrzut ekranu składa się z tekstu i obrazu.
            return result[0]["text"], {"failed": failed, "content_blocks": result[1:]}
        return result, {"failed": failed}
    run_tool.__name__ = f"tool_{pool.replace('-', '_')}_{operation}"
    return run_tool


# Poniżej leżą definicje.

READ_ONLY = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}
WRITE = {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": False}
DESTRUCTIVE = {"readOnlyHint": False, "destructiveHint": True, "idempotentHint": False, "openWorldHint": True}

JOB = {"type": "string", "maxLength": 120,
       "description": "Identyfikator zadania (--zadanie): osobna sesja. Domyślnie 8 pierwszych znaków CLAUDE_CODE_SESSION_ID; "
                      "dla kilku sandboxów studia użyj <sesja8>-<nazwa>. Podawaj ten sam w każdym wywołaniu pracy."}
PROFILE_STUDIO = {"type": "string", "enum": list(legacy.STUDIO_PROFILES),
                  "description": "Profil sandboxa: graphics, web, 3d, animation, video. "
                                 "Wymagany przy start; przy kilku otwartych sandboxach wskazuje właściwy."}


def with_job(props: dict) -> dict:
    return {"job": JOB, **props}


def base_definitions(pool: str) -> dict:
    """Zwraca słownik, który przypisuje operacji krotkę (tytuł, opis podstawowy, schemat wejścia, adnotacje) dla jednej puli."""
    studio = pool == "design-studio"
    n = {operation: tool_name(pool, operation) for operation in OPERATIONS[pool]}
    profile = {"profile": PROFILE_STUDIO} if studio else {}
    shell = {"windows": "PowerShell (ssh) w C:\\praca", "android": "powłoka urządzenia (root)",
             "linux": "bash w /home/danaco/praca", "design-studio": "bash w /praca sandboxa"}[pool]
    start_props = {"wait_s": {"type": "integer", "minimum": 0, "maximum": 86400,
                              "description": "Najdłuższe czekanie w kolejce w sekundach (--czekaj)."}}
    start_required: list[str] = []
    if pool == "android":
        start_props["profile"] = {"type": "string", "enum": list(legacy.ANDROID_PROFILES), "description": "Profil urządzenia (domyślnie phone)."}
    if studio:
        start_props["profile"] = PROFILE_STUDIO
        start_props["project"] = {"type": "string", "maxLength": 4096,
                                  "description": "Katalog projektu z /danaco-nexus/danaco-projects (widoczny w sandboksie jako /projekt, tylko do odczytu)."}
        start_required = ["profile", "project"]
    exec_props = {"command": {"type": "string", "minLength": 1, "maxLength": 20000, "description": f"Polecenie: {shell}."},
                  "timeout_s": {"type": "integer", "minimum": 1, "maximum": 7200, "description": "Limit czasu polecenia w maszynie w sekundach (--czas)."}}
    if pool == "windows":
        exec_props["desktop"] = {"type": "boolean", "default": False, "description": "Wykonaj w oknie sesji pulpitu (--pulpit)."}
    tools = {
        "info": ("Opis maszyny i skill", f"Zwraca opis puli {pool} i skill maszyny ({legacy.POOL_SKILLS[pool]}). Odczyt skilla jest "
                 f"obowiązkowy przed {n['start']} i {n['exec']} w sesji.", schema({"include_skill": {"type": "boolean", "default": True,
                 "description": "Czy dołączyć treść SKILL.md. Domyślnie true."}}), READ_ONLY),
        "status": ("Stan strefy", "Stan strefy: gniazda, sesje, kolejka, wzorzec, wolne miejsce (danaco-vm stan). "
                   "Nie uruchamia maszyny.", schema(with_job(profile)), READ_ONLY),
        "start": ("Start sesji", "Sesja z czystego wzorca (danaco-vm start); czeka w kolejce, gdy gniazda zajęte. "
                  "Zajmuje gniazdo do stop.", schema(with_job(start_props), start_required), WRITE),
        "stop": ("Koniec sesji", f"Kończy sesję: maszyna i wszystkie jej dane znikają. Najpierw pobierz wyniki ({n['get']}).",
                 schema(with_job(profile)), DESTRUCTIVE),
        "exec": ("Polecenie w maszynie", f"Wykonuje polecenie w maszynie: {shell}. Zwraca kod wyjścia i wyjście.",
                 schema(with_job({**exec_props, **profile}), ["command"]), DESTRUCTIVE),
        "get": ("Pobranie wyników", f"Pobiera pliki z katalogu pracy maszyny (ścieżki względne) do katalogu docelowego "
                f"(danaco-vm pobierz). Wykonaj przed {n['stop']}.", schema(with_job({
                    "paths": {"type": "array", "minItems": 1, "maxItems": 100, "items": {"type": "string", "minLength": 1},
                              "description": "Ścieżki względne wobec katalogu pracy maszyny (gwiazdka dozwolona w nazwie)."},
                    "target_dir": {"type": "string", "maxLength": 4096, "description": "Katalog docelowy na serwerze (--do)."},
                    **profile}), ["paths", "target_dir"]), WRITE),
    }
    if pool in GUI_POOLS:
        tools["screenshot"] = ("Zrzut ekranu", "Zrzut ekranu maszyny (danaco-vm ekran) zapisany do pliku PNG "
                               "i zwrócony jako obraz.", schema(with_job({"path": {"type": "string", "maxLength": 4096,
                               "description": "Plik PNG do zapisu. Domyślnie w $TMPDIR."}, **profile})), WRITE)
        if pool == "android":
            action_desc = ("Akcje: {action: tap, x, y} | {action: swipe, x, y, x2, y2} | {action: type, text (ASCII)} | "
                           "{action: key, key: wstecz|home|enter}.")
        else:
            action_desc = ("Akcje: {action: move, x, y} | {action: click, button: 1|3} | {action: type, text} | "
                           "{action: paste, text} | {action: key, key} | {action: pause, seconds}.")
        tools["input"] = ("Mysz, klawiatura, dotyk", "Wejście na ekran maszyny. " + action_desc,
                          schema(with_job({"actions": {"type": "array", "minItems": 1, "maxItems": 50,
                                                       "items": {"type": "object"}, "description": action_desc}, **profile}),
                                 ["actions"]), WRITE)
    tools["upload"] = ("Wysłanie plików do maszyny", "Wysyła zawartość katalogu serwera do katalogu pracy maszyny "
                       f"(danaco-vm przeslij; bez dowiązań). Para z {n['get']}.", schema(with_job({
                           "source_dir": {"type": "string", "maxLength": 4096, "description": "Katalog na serwerze do wysłania."},
                           "replace": {"type": "boolean", "default": False, "description": "Kopia lustrzana (--zastap)."},
                           **profile}), ["source_dir"]), WRITE)
    if pool == "android":
        tools["install"] = ("Instalacja APK/AAB", f"Instaluje plik APK albo AAB z katalogu wysłanego przez {n['upload']} "
                            "(danaco-vm instaluj).", schema(with_job({"file": {"type": "string", "maxLength": 4096,
                            "description": f"Nazwa pliku .apk lub .aab z katalogu wysłanego przez {n['upload']}."}}), ["file"]), WRITE)
        tools["run"] = ("Uruchomienie aplikacji", "Uruchamia aplikację (danaco-vm uruchom).", schema(with_job({
            "package": {"type": "string", "maxLength": 300, "description": "Nazwa pakietu."},
            "activity": {"type": "string", "maxLength": 300, "description": "Aktywność; domyślnie startowa."}}), ["package"]), WRITE)
        tools["ui"] = ("Drzewo interfejsu", f"Elementy interfejsu ze współrzędnymi środka do {n['input']} (danaco-vm ui).",
                       schema(with_job({})), READ_ONLY)
        tools["logcat"] = ("Dziennik logcat", "Dziennik i bufor awarii (danaco-vm logcat).", schema(with_job({
            "package": {"type": "string", "maxLength": 300, "description": "Zawęża do pakietu."},
            "lines": {"type": "integer", "minimum": 1, "maximum": 100000, "description": "Liczba linii (--linie)."},
            "filter": {"type": "string", "maxLength": 500, "description": "Znaczniki logcat, np. 'flutter:V *:S' (--filtr)."}})),
            READ_ONLY)
    if studio:
        tools["render"] = ("Render finalny", "Render finalny poza gniazdem (danaco-vm renderuj): zlecenie (path), list, cancel_id "
                           "albo fetch_id z target_dir; dokładnie jeden tryb. Opcje .blend: samples, resolution WxH, frames A-B, format "
                           "png|exr, fps, crf; HyperFrames: quality draft|looks|delivery, format mp4|webm|mov, fps; .kdenlive: crf.",
                           schema(with_job({
                               "path": {"type": "string", "maxLength": 4096, "description": "Plik albo katalog w /praca do renderu."},
                               "list": {"type": "boolean", "default": False, "description": "Lista renderów konta (--lista)."},
                               "all": {"type": "boolean", "default": False, "description": "Z list: także starsze (--wszystkie)."},
                               "wait_s": {"type": "integer", "minimum": 0, "maximum": 86400, "description": "Z list: czekanie na koniec (--czekaj)."},
                               "cancel_id": {"type": "string", "maxLength": 120, "description": "Identyfikator renderu do anulowania."},
                               "fetch_id": {"type": "string", "maxLength": 120, "description": "Identyfikator renderu do odbioru (z target_dir)."},
                               "target_dir": {"type": "string", "maxLength": 4096, "description": "Katalog docelowy odbioru (--do)."},
                               "samples": {"type": "integer", "minimum": 1, "maximum": 100000, "description": "Próbki (--probki)."},
                               "resolution": {"type": "string", "maxLength": 20, "description": "Rozdzielczość WxH."},
                               "frames": {"type": "string", "maxLength": 40, "description": "Zakres klatek A-B."},
                               "format": {"type": "string", "enum": list(RENDER_FORMATS), "description": "Format wyjścia."},
                               "quality": {"type": "string", "enum": list(RENDER_QUALITY), "description": "Jakość HyperFrames (--jakosc)."},
                               "fps": {"type": "integer", "minimum": 1, "maximum": 240},
                               "crf": {"type": "integer", "minimum": 0, "maximum": 63}, **profile})), WRITE)
        tools["sheet"] = ("Arkusz podglądu", "Bieżący arkusz podglądu profilu (danaco-vm arkusz): target zapisuje PNG "
                          "studio-arkusz-<id>.png do katalogu albo pliku i zwraca JSON (arkusz_id, ocena, plik); state=true zwraca sam JSON. "
                          f"Obejrzenie arkusza jest wymagane przed {n['get']}.", schema(with_job({
                              "target": {"type": "string", "maxLength": 4096, "description": "Katalog albo plik PNG (--do)."},
                              "state": {"type": "boolean", "default": False, "description": "Tylko JSON, bez pliku (--stan)."},
                              "file": {"type": "string", "maxLength": 4096, "description": "Ścieżka względna wobec /praca: arkusz tego pliku (--plik)."},
                              "wait_s": {"type": "integer", "minimum": 0, "maximum": 3600, "description": "Czekanie na budowę arkusza (--czekaj)."},
                              **profile})), WRITE)
        tools["preview"] = ("Podgląd sandboxa", "Tunel SSH i adres noVNC podglądu (danaco-vm podglad).",
                            schema(with_job(profile)), READ_ONLY)
        tools["profile"] = ("Zmiana profilu", "Zmienia narzędzie główne w obrębie rodzaju sandboxa; pliki w /praca zostają "
                            "(danaco-vm zmien-profil).", schema(with_job({"new_profile": PROFILE_STUDIO, **profile}), ["new_profile"]), WRITE)
    order = ["info", "status", "start", "stop", "exec", "upload", "get", "screenshot", "input", "install", "run", "ui", "logcat",
             "sheet", "render", "preview", "profile"]
    return {operation: tools[operation] for operation in order if operation in tools}


# Wskazówki do opisów przypisują operacji parę (pierwszy wiersz opisu, zdanie „NIE …” z nazwami narzędzi puli w nawiasach klamrowych).
GUIDES = {
    "info": ("Zwraca opis maszyny wirtualnej tej puli i jej skill; odczyt skilla jest obowiązkowy przed {start} i {exec}.",
             "NIE należy używać do operacji na maszynie; służą do tego pozostałe narzędzia tej puli."),
    "status": ("Pokazuje stan strefy maszyn: gniazda, sesje, kolejkę, wzorzec i wolne miejsce, bez uruchamiania maszyny.",
               "NIE należy używać do uruchomienia sesji; służy do tego {start}."),
    "start": ("Uruchamia sesję maszyny z czystego wzorca; przy zajętych gniazdach czeka w kolejce.",
              "NIE należy używać, gdy sesja już działa; jej stan pokazuje {status}."),
    "stop": ("Kończy sesję: maszyna i wszystkie jej dane znikają bezpowrotnie.",
             "NIGDY nie należy używać przed pobraniem wyników narzędziem {get}."),
    "exec": ("Wykonuje polecenie w maszynie i zwraca kod wyjścia oraz wyjście polecenia.",
             "NIE należy używać do wysyłania plików; służy do tego {upload}."),
    "upload": ("Wysyła zawartość katalogu serwera do katalogu pracy maszyny.",
               "NIE należy używać do pobierania wyników; służy do tego {get}."),
    "get": ("Pobiera pliki z katalogu pracy maszyny do katalogu na serwerze; wykonywane przed {stop}.",
            "NIE należy używać po {stop}; dane maszyny już nie istnieją."),
    "screenshot": ("Zapisuje zrzut ekranu maszyny do pliku PNG i zwraca go jako obraz.",
                   "NIE należy używać do sterowania maszyną; służy do tego {input}."),
    "input": ("Wysyła na ekran maszyny ruchy myszy, klawisze albo dotyk (lista do 50 akcji).",
              "NIE należy używać do poleceń powłoki; służy do tego {exec}."),
    "install": ("Instaluje plik APK albo AAB wysłany wcześniej narzędziem {upload}.",
                "NIE należy używać do uruchomienia aplikacji; służy do tego {run}."),
    "run": ("Uruchamia zainstalowaną aplikację na urządzeniu.",
            "NIE należy używać do instalacji pliku; służy do tego {install}."),
    "ui": ("Zwraca elementy interfejsu urządzenia ze współrzędnymi środka dla narzędzia {input}.",
           "NIE należy używać do odczytu dziennika; służy do tego {logcat}."),
    "logcat": ("Zwraca dziennik logcat i bufor awarii urządzenia, opcjonalnie dla jednego pakietu.",
               "NIE należy używać do odczytu elementów interfejsu; służy do tego {ui}."),
    "sheet": ("Zwraca bieżący arkusz podglądu profilu sandboxa jako plik PNG albo sam stan w JSON.",
              "NIE należy używać do pobierania wyników; służy do tego {get}, które wymaga obejrzenia arkusza."),
    "render": ("Zleca render finalny poza gniazdem albo wypisuje, anuluje i odbiera zlecone rendery.",
               "NIE należy używać do podglądu roboczego; służy do tego {preview}."),
    "preview": ("Zwraca tunel SSH i adres noVNC podglądu sandboxa.",
                "NIE należy używać do renderu finalnego; służy do tego {render}."),
    "profile": ("Zmienia narzędzie główne sandboxa w obrębie jego rodzaju; pliki w /praca zostają.",
                "NIE należy używać do zmiany projektu; wymaga to nowego {start}."),
}
GUIDE_COMMON = ("Pole `job` wskazuje sesję; domyślnie to 8 pierwszych znaków identyfikatora sesji Code CLI, a w pracy z kilkoma "
                "sandboxami studia należy podawać to samo `job` w każdym wywołaniu.")
FIELD_TEXT = {"fps": "Liczba klatek na sekundę. Domyślnie brak (wartość projektu).",
              "crf": "Współczynnik jakości CRF od 0 do 63 (mniejszy daje lepszą jakość). Domyślnie brak (wartość projektu)."}


def describe_tool(pool: str, operation: str, base: str) -> str:
    """Zwraca opis w układzie kontraktu: pierwszy wiersz, `# Instrukcje` (opis podstawowy i zasady wspólne), zdanie `NIE …`."""
    refs = {key: f"`{value}`" for key, value in names_of(pool).items()}
    summary, not_for = GUIDES[operation]
    points = [base.strip(), GUIDE_COMMON]
    if operation in ("start", "exec"):
        points.append(f"Przed pierwszym użyciem w sesji należy odczytać skill maszyny narzędziem {refs['info']} (include_skill=true).")
    return summary.format(**refs) + "\n\n# Instrukcje\n" + "\n".join(f"- {point}" for point in points) + "\n\n" + not_for.format(**refs)


def pool_definitions(pool: str) -> dict:
    """Zwraca narzędzia jednej puli: nazwa po zbudowaniu przypisana do krotki (obsługa, tytuł, opis, schemat wejścia, adnotacje, schemat wyniku albo None)."""
    result = {}
    for operation, (title, base, input_schema, annotations) in base_definitions(pool).items():
        for field, definition in input_schema["properties"].items():
            if not definition.get("description") and field in FIELD_TEXT:
                input_schema["properties"][field] = {**definition, "description": FIELD_TEXT[field]}
        result[tool_name(pool, operation)] = (tool_result(pool, operation), f"{title} ({pool})", describe_tool(pool, operation, base),
                                              input_schema, annotations, None)
    return result


def tool_definitions() -> dict:
    """Zwraca narzędzia programu Vm: VmCatalog, potem narzędzia pul z przydziału maszyn (zones) w kolejności POOLS."""
    result = {catalog.CATALOG_TOOL: catalog.catalog_definition()}
    for pool in zones.allowed_pools(POOLS):
        result.update(pool_definitions(pool))
    return result


INSTRUCTIONS_COMMON = (
    "Maszyny wirtualne Danaco (pule: windows — Windows 11, android — Android 15, linux — Debian 13, design-studio — sandbox projektowy): "
    "jednorazowa sesja z czystego wzorca, po `Vm<Pula>Stop` znika cała. Wykaz pul i ich skille daje `VmCatalog`. Przed pierwszym "
    "`Vm<Pula>Start` i `Vm<Pula>Exec` w sesji odczytaj skill maszyny narzędziem `Vm<Pula>Info` (include_skill=true); to wymóg procedury "
    "(hook konta blokuje bez odczytu skilla polecenie `danaco-vm` w `Bash`, narzędzi Vm nie). Kolejność: Status → Start → Upload → praca → Get wyników → Stop. Wyniki pobieraj PRZED Stop. "
    "Pole `job` (--zadanie) wskazuje sesję; domyślnie to 8 pierwszych znaków identyfikatora sesji Code CLI."
)
INSTRUCTIONS_POOL = {
    "windows": "`VmWindowsExec` wykonuje PowerShell w C:\\praca (desktop=true: w oknie sesji pulpitu); `VmWindowsScreenshot` 1280×800; "
               "`VmWindowsInput`: mysz i klawiatura.",
    "android": "`VmAndroidStart` przyjmuje profil phone|tablet; `VmAndroidExec` to powłoka urządzenia (root); `VmAndroidScreenshot` "
               "i `VmAndroidInput` (dotyk, przesunięcie, tekst ASCII, klawisze).",
    "linux": "Debian 13 bez grafiki, sudo bez hasła w maszynie; `VmLinuxExec` to bash w /home/danaco/praca; brak zrzutu ekranu i wejścia.",
    "design-studio": "Sandbox z ekranem; `VmDesignStudioStart` wymaga profilu (graphics|web|3d|animation|video) i katalogu projektu; "
                     "`VmDesignStudioExec` to bash w /praca; przy kilku sandboxach podawaj `profile`.",
}


def instructions() -> str:
    return " ".join([INSTRUCTIONS_COMMON, *INSTRUCTIONS_POOL.values()])


SERVER = core.Server(naming.SERVER_NAME, VERSION, tool_definitions, instructions, is_error=lambda data: bool(data.get("failed")),
                     lint_tools=(catalog.CATALOG_TOOL,))

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
