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
"""Narzędzia pul maszyn wirtualnych Danaco: windows, windows-arm, android, linux, design-studio (Vm<Pula><Operacja>).

Backend: polecenie `danaco-vm [--zadanie ID] <pula> <operacja> ...`. Stan sesji (Start, Stop, Status, Screenshot, Sheet, Preview) trafia
do panelu maszyn podglądu operatora.
"""
from __future__ import annotations

import base64
import json
import os
import pathlib
import signal
import subprocess
import tempfile
import time
from collections.abc import Callable

from danaco_core import mcp_core as core, mcp_environment, naming
from danaco_vm import catalog, legacy_names as legacy, zones

# Nazwy tabeli pul i odczytu pól są dostępne także z modułu pools, bo korzystają z nich danaco_remote.machine i testy programu.
from danaco_vm.actions import touch_commands, vnc_tokens
from danaco_vm.arguments import bool_arg, clip_result, int_arg, job_id, job_prefix, path_arg, profile_args, server_path, text_arg, unique_path  # noqa: F401
from danaco_vm.definitions import FIELD_TEXT, base_definitions, describe_tool, instructions
from danaco_vm.pool_table import EXEC_VERBS, IMAGE_LIMIT, OPERATIONS, POOLS, PREVIEW_OPERATIONS, RENDER_FORMATS, RENDER_QUALITY  # noqa: F401
from danaco_vm.pool_table import RESULT_LIMIT, VERSION, WINDOWS_POOLS, ArgumentError, ref, schema, tool_name  # noqa: F401
from danaco_vm.preview_events import emit_preview, finish_preview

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
    """Wykonuje polecenie w maszynie (ssh w pulach Windows, shell w pozostałych) z limitem czasu, oknem pulpitu Windows i profilem studia."""
    command = text_arg(arg, "command", required=True, high=20000)
    seconds = int_arg(arg, "timeout_s", None, 1, 7200)
    operation = [EXEC_VERBS[pool], command]
    if seconds is not None:
        operation += [legacy.FLAG_TIME, str(seconds)]
    if pool in WINDOWS_POOLS and bool_arg(arg, "desktop", False):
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


def pool_definitions(pool: str) -> dict:
    """Zwraca narzędzia jednej puli: nazwa po zbudowaniu przypisana do krotki (obsługa, tytuł, opis, schemat wejścia, adnotacje, schemat wyniku albo None)."""
    result = {}
    for operation, (title, base, input_schema, hints) in base_definitions(pool).items():
        for field, definition in input_schema["properties"].items():
            if not definition.get("description") and field in FIELD_TEXT:
                input_schema["properties"][field] = {**definition, "description": FIELD_TEXT[field]}
        result[tool_name(pool, operation)] = (tool_result(pool, operation), f"{title} ({pool})", describe_tool(pool, operation, base),
                                              input_schema, hints, None)
    return result


def tool_definitions() -> dict:
    """Zwraca narzędzia programu Vm: VmCatalog, potem narzędzia pul z przydziału maszyn (zones) w kolejności POOLS."""
    result = {catalog.CATALOG_TOOL: catalog.catalog_definition()}
    for pool in zones.allowed_pools(POOLS):
        result.update(pool_definitions(pool))
    return result


SERVER = core.Server(naming.SERVER_NAME, VERSION, tool_definitions, instructions, is_error=lambda data: bool(data.get("failed")),
                     lint_tools=(catalog.CATALOG_TOOL,))

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
