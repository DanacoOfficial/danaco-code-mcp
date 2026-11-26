# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Narzędzie Nurt programu Shell: programy języka Danaco Nurt wykonywane przez trwały proces `nurt serve --stdio` (protokół nurt-rpc/1).

Jeden proces na serwer MCP sesji; żądania idą kolejno, więc zmiana i jej cofnięcie nie mijają się w kolejności. Proces, który zakończył pracę,
jest uruchamiany ponownie przy następnym wywołaniu; dziennik Nurt leży na dysku, więc cofanie działa także po ponownym uruchomieniu.
"""
from __future__ import annotations

import json
import os
import queue
import re
import subprocess
import tempfile
import threading
import time
from typing import Any

from danaco_core import mcp_core as core

AREA = "SHELL"
PROTOCOL = "nurt-rpc/1"
ENVELOPE = "1.0"
NURT_FALLBACK = "/danaco-nexus/danaco-programs/code/narzedzia/nurt/current/nurt"
START_TIMEOUT_S = 20.0
DEFAULT_TIMEOUT_S = 120.0
CANCEL_GRACE_S = 10.0
INPUTS = ("program", "accept", "cursor")
OPTIONS = ("preview", "base", "limit", "diff", "diff_context", "max_chars", "timeout", "script", "language")
DURATION = re.compile(r"(\d+)(ms|s|m|h|d)")
UNIT_S = {"ms": 0.001, "s": 1.0, "m": 60.0, "h": 3600.0, "d": 86400.0}


class NurtUnavailable(Exception):
    """Proces `nurt serve` nie wystartował albo przestał odpowiadać."""


def nurt_binary() -> str:
    """Zwraca ścieżkę programu nurt ze zmiennej DANACO_TOOLS_SHELL_NURT_PATH albo z katalogu programów Danaco; brak pliku daje pusty napis."""
    configured = str(core.setting(AREA, "NURT_PATH", default="") or "")
    for candidate in (configured, NURT_FALLBACK):
        if candidate and os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    return ""


def duration_s(text: str) -> float:
    """Zamienia czas w zapisie Nurt (`90s`, `2m`, `1h30m`) na sekundy; zapis nieczytelny daje czas domyślny."""
    parts = DURATION.findall(text or "")
    if not parts or "".join(f"{n}{u}" for n, u in parts) != text:
        return DEFAULT_TIMEOUT_S
    return sum(int(number) * UNIT_S[unit] for number, unit in parts)


def log_path() -> str:
    """Zwraca plik, do którego proces nurt serve zapisuje wyjście błędów, w katalogu tymczasowym konta."""
    directory = os.path.join(os.environ.get("TMPDIR") or tempfile.gettempdir(), "danaco-tools", "nurt")
    os.makedirs(directory, exist_ok=True)
    return os.path.join(directory, f"serve-{os.getpid()}.log")


class NurtServer:
    """Trwały proces `nurt serve --stdio` z odczytem odpowiedzi w osobnym wątku."""

    def __init__(self, binary: str) -> None:
        self.binary = binary
        self.process: subprocess.Popen[str] | None = None
        self.replies: dict[str, queue.Queue[dict[str, Any]]] = {}
        self.replies_lock = threading.Lock()
        self.call_lock = threading.Lock()
        self.next_id = 0
        self.info: dict[str, Any] = {}

    def alive(self) -> bool:
        return self.process is not None and self.process.poll() is None

    def start(self) -> None:
        environment = dict(os.environ, NO_COLOR="1")
        runtime = f"/run/user/{os.getuid()}"
        if not environment.get("XDG_RUNTIME_DIR") and os.path.isdir(runtime):
            environment["XDG_RUNTIME_DIR"] = runtime  # Bez tej zmiennej nurt nie widzi działającej usługi konta (nurt service).
        stderr = open(log_path(), "a", encoding="utf-8")  # noqa: SIM115 - plik przechodzi na własność procesu potomnego
        try:
            self.process = subprocess.Popen([self.binary, "serve", "--stdio"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                            stderr=stderr, text=True, encoding="utf-8", bufsize=1, env=environment,
                                            start_new_session=True)
        finally:
            stderr.close()
        threading.Thread(target=self.read_loop, args=(self.process,), name="nurt-serve-reader", daemon=True).start()
        self.info = self.exchange("initialize", {"protocol": PROTOCOL, "client": {"name": "danaco-shell", "version": "1"}},
                                  START_TIMEOUT_S)

    def read_loop(self, process: subprocess.Popen[str]) -> None:
        assert process.stdout is not None
        for line in process.stdout:
            try:
                message = json.loads(line)
            except ValueError:
                continue
            key = message.get("id")
            if key is None:
                continue  # Zdarzenia nurt/event nie trafiają do wyniku.
            with self.replies_lock:
                box = self.replies.get(str(key))
            if box is not None:
                box.put(message)

    def send(self, message: dict[str, Any]) -> None:
        assert self.process is not None and self.process.stdin is not None
        self.process.stdin.write(json.dumps(message, ensure_ascii=False) + "\n")
        self.process.stdin.flush()

    def exchange(self, method: str, params: dict[str, Any] | None, wait_s: float) -> dict[str, Any]:
        """Wysyła jedno żądanie i czeka na odpowiedź; po czasie wysyła `cancel` i czeka jeszcze CANCEL_GRACE_S."""
        self.next_id += 1
        key = str(self.next_id)
        box: queue.Queue[dict[str, Any]] = queue.Queue()
        with self.replies_lock:
            self.replies[key] = box
        try:
            message: dict[str, Any] = {"jsonrpc": "2.0", "id": key, "method": method}
            if params is not None:
                message["params"] = params
            try:
                self.send(message)
            except (BrokenPipeError, OSError) as error:
                raise NurtUnavailable(f"proces nurt serve nie przyjmuje żądań: {error}") from None
            try:
                return box.get(timeout=wait_s)
            except queue.Empty:
                pass
            try:
                self.send({"jsonrpc": "2.0", "id": f"{key}-cancel", "method": "cancel", "params": {"request_id": key}})
            except (BrokenPipeError, OSError):
                pass
            try:
                return box.get(timeout=CANCEL_GRACE_S)
            except queue.Empty:
                self.stop()
                raise NurtUnavailable(f"nurt serve nie odpowiedział w {wait_s + CANCEL_GRACE_S:.0f} s; proces zatrzymany") from None
        finally:
            with self.replies_lock:
                self.replies.pop(key, None)

    def call(self, method: str, params: dict[str, Any], wait_s: float) -> dict[str, Any]:
        """Żądanie w kolejce wywołań; martwy proces jest uruchamiany ponownie przed wysłaniem."""
        with self.call_lock:
            if not self.alive():
                self.start()
            return self.exchange(method, params, wait_s)

    def stop(self) -> None:
        process, self.process = self.process, None
        if process is None or process.poll() is not None:
            return
        try:
            process.kill()
            process.wait(timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            pass


_SERVER: NurtServer | None = None
_SERVER_LOCK = threading.Lock()


def server() -> NurtServer:
    """Proces nurt serve tego serwera MCP; brak programu nurt daje błąd `unavailable`."""
    global _SERVER
    binary = nurt_binary()
    if not binary:
        raise core.ToolError("unavailable", "Brak programu nurt na hoście sesji.",
                             "Zainstaluj nurt w /danaco-nexus/danaco-programs/code/narzedzia/nurt/current albo wskaż DANACO_TOOLS_SHELL_NURT_PATH.")
    with _SERVER_LOCK:
        if _SERVER is None or _SERVER.binary != binary:
            if _SERVER is not None:
                _SERVER.stop()
            _SERVER = NurtServer(binary)
        return _SERVER


def build_request(arg: dict[str, Any], session: str) -> dict[str, Any]:
    """Buduje kopertę nurt-request/1, w której wejście (program, accept albo cursor) leży na górnym poziomie, a opcje w `options`."""
    given = [name for name in INPUTS if arg.get(name) not in (None, "")]
    if len(given) != 1:
        raise core.ToolError("invalid_argument", "Podaj dokładnie jedno z pól program, accept albo cursor.",
                             'Przykład: program „find "/srv/app" type: file |> count”.')
    request: dict[str, Any] = {"nurt": ENVELOPE, given[0]: str(arg[given[0]])}
    options = {name: arg[name] for name in OPTIONS if arg.get(name) not in (None, "")}
    if session:
        options["session"] = session
    if options:
        request["options"] = options
    return request


def summary_data(report: dict[str, Any]) -> dict[str, Any]:
    """Zwraca dane strukturalne wyniku, czyli stan, rodzaj, numer operacji, liczbę celów i kod błędu."""
    error = report.get("error") or {}
    data: dict[str, Any] = {"status": report.get("status", ""), "kind": report.get("kind", "")}
    if report.get("op") is not None:
        data["op"] = report["op"]
    targets = report.get("targets")
    if isinstance(targets, dict) and "count" in targets:
        data["targets"] = targets["count"]
    if report.get("irreversible"):
        data["irreversible"] = len(report["irreversible"])
    if error:
        data["error"] = error.get("code", "")
    return data


def tool_nurt(arg: dict, ctx: core.Context) -> core.ToolResult:
    request = build_request(arg, ctx.session)
    wait_s = duration_s(str(arg.get("timeout") or "")) + CANCEL_GRACE_S
    target = str(arg.get("program") or arg.get("accept") or arg.get("cursor") or "")
    try:
        reply = server().call("run", request, wait_s)
    except NurtUnavailable as error:
        raise core.ToolError("unavailable", f"Nurt: {error}.", "Ponów wywołanie; proces nurt serve uruchomi się od nowa.") from None
    if "error" in reply and "result" not in reply:
        failure = reply["error"] or {}
        response = (failure.get("data") or {}).get("response")
        if not response:
            raise core.ToolError("internal", f"Nurt: {failure.get('message', 'błąd protokołu')} ({failure.get('code')}).")
    else:
        response = reply.get("result") or {}
    report = response.get("report") or {}
    rendered = (response.get("rendered") or {}).get("text") or json.dumps(report, ensure_ascii=False, indent=1)
    data = summary_data(report)
    failed = bool(report.get("error")) or report.get("status") == "failed"
    digest = f"Nurt {data.get('kind') or 'program'}: {data.get('status') or 'brak stanu'}"
    return core.ToolResult(data=data, text=rendered, verbatim=rendered, target=target[:200], is_error=failed, digest=digest,
                           status="error" if failed else "")


NURT_TEXT = """Wykonuje program języka Danaco Nurt na plikach, treści, procesach, git i sieci; każda zmiana trafia do dziennika i daje się cofnąć.

# Instrukcje
- Pierwsze narzędzie do działań na plikach i w systemie; Bash i PowerShell są zapasowe.
- Ścieżki bezwzględne w cudzysłowie, bez cd, $, flag i ;. Wyrażenie regularne: /todo/i. Etapy łączy |> (rekordy, nie tekst).
- Jeden program ma najwyżej jedną zmianę, na końcu ciągu. Błąd zatrzymuje program przed zmianą i podaje poprawkę.
- undo cofa ostatnią zmianę sesji, undo id: N wskazaną; redo, history. preview true liczy skutek bez zmiany.
- E_AMBIGUOUS: wywołanie z samym accept (c1). Kolejna strona: cursor. Pomoc: help "replace", catalog.
- Odczyt: list "/a"; find "/a" glob: "**/*.go" type: file; read "/a/f" last: 20; read "/a/f" lines: 10..20.
- Szukanie: search /old/ "/a/src"; find "/a" glob: "*.rs" |> count.
- Zmiana: replace /old/ "new" in: ["/a/f.go"]; write "/a/f" "x\\n" mode: append; create "/a/out" type: directory.
- Pliki: copy "/a" to: "/b"; move "/a/f" to: "/b"; remove "/a/build"; find "/a" glob: "*.tmp" depth: 1 |> remove.
- Programy (bez powłoki): run ["make", "test"] cwd: "/a" timeout: 60s env: {"CI": "1"} background: true (klucze env w cudzysłowie).
- System: processes; disks; ports state: listen; git.status "/a"; http.request "https://example.com".

NIE należy zmieniać plików przez Bash, gdy Nurt ma polecenie. NIE należy łączyć kilku zmian w jednym programie.

Przykład: program „search /oldName/ "/a/src"”, potem „replace /oldName/ "newName" in: ["/a/src/x.go"]”, przy pomyłce „undo”."""

NURT_PROPERTIES = {
    "program": {"type": "string", "minLength": 1, "maxLength": 100000,
                "description": "Program języka Nurt. Domyślnie brak; podaje się dokładnie jedno z program, accept, cursor."},
    "accept": {"type": "string", "minLength": 1, "description": "Identyfikator kandydata z błędu E_AMBIGUOUS (np. c1). Domyślnie brak."},
    "cursor": {"type": "string", "minLength": 1, "description": "Kursor kolejnej strony wcześniejszego wyniku. Domyślnie brak."},
    "preview": {"type": "boolean", "default": False, "description": "Liczy cele i skutek bez zmiany. Domyślnie false."},
    "base": {"type": "string", "description": "Katalog bezwzględny, względem którego rozwiązywane są ścieżki względne. Domyślnie brak."},
    "limit": {"type": "integer", "minimum": 1, "maximum": 5000, "description": "Rekordy albo zmiany na stronę wyniku. Domyślnie 50."},
    "diff": {"type": "string", "enum": ["none", "stat", "unified"], "description": "Postać różnic w wyniku zmiany. Domyślnie unified."},
    "diff_context": {"type": "integer", "minimum": 0, "description": "Wiersze kontekstu różnic. Domyślnie 3."},
    "max_chars": {"type": "integer", "minimum": 0, "description": "Najwyższa liczba znaków jednego pola tekstowego; 0 bez limitu. Domyślnie 0."},
    "timeout": {"type": "string", "pattern": "^([0-9]+(ms|s|m|h|d))+$", "description": "Limit czasu całego programu (np. 90s, 10m). Domyślnie 120s."},
    "script": {"type": "boolean", "default": False, "description": "Tryb skryptu: kilka ciągów, każdy jako osobna operacja. Domyślnie false."},
    "language": {"type": "string", "enum": ["en", "pl"], "description": "Język komunikatów i pomocy Nurt. Domyślnie en."},
}

NURT_RESULT = {
    "status": {"type": "string"}, "kind": {"type": "string"}, "op": {"type": "integer"}, "targets": {"type": "integer"},
    "irreversible": {"type": "integer"}, "error": {"type": "string"},
}


def tool_spec() -> core.ToolSpec:
    """Definicja narzędzia Nurt; pola wspólne rdzenia ograniczone do verbosity, meta i save_to (pozostałe nazwy należą do Nurt)."""
    return core.ToolSpec(
        "Nurt", tool_nurt, "Nurt", NURT_TEXT, NURT_PROPERTIES, [],
        {"readOnlyHint": False, "destructiveHint": True, "idempotentHint": False, "openWorldHint": True}, NURT_RESULT, "exec",
        common=["verbosity", "meta", "save_to"], target=lambda arg: str(arg.get("program") or arg.get("accept") or arg.get("cursor") or "-"),
        mask_output=True)
