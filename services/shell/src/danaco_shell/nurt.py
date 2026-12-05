# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           danaco_shell.nurt
# Responsibility:   Nurt tool of the Shell program: runs Danaco Nurt programs through a persistent nurt serve --stdio process.
# Dependencies:     json, os, queue, re, subprocess, tempfile, threading, time; danaco_core (mcp_core, mcp_notify); the nurt program.
# Author:           Danaco Official
# Version:          see the release version of danaco-code-mcp
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Narzędzie Nurt programu Shell: programy języka Danaco Nurt wykonywane przez trwały proces `nurt serve --stdio` (protokół nurt-rpc/1).

Jeden proces na serwer MCP sesji; każde wywołanie czeka na własną odpowiedź, a anulowanie wywołania przerywa program w Nurt. Proces,
który zakończył pracę, jest uruchamiany ponownie przy następnym wywołaniu; dziennik Nurt leży na dysku, więc cofanie działa także po
ponownym uruchomieniu.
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
from danaco_core import mcp_notify
from danaco_core import config

AREA = "SHELL"
PROTOCOL = "nurt-rpc/1"
ENVELOPE = "1.0"
NURT_FALLBACK = "/danaco-nexus/danaco-programs/code/narzedzia/nurt/current/nurt"
START_TIMEOUT_S = 20.0
DEFAULT_TIMEOUT_S = 120.0
CANCEL_GRACE_S = 10.0
POLL_S = 0.25
SCHEMA_TIMEOUT_S = 10.0
INPUTS = ("program", "ast", "accept", "cursor")
OPTIONS = ("preview", "approve", "base", "limit", "diff", "diff_context", "max_chars", "timeout", "script", "language")
HOST_FIELDS = ("session", "verbosity", "save_to")  # Wrapper ustawia session sam, a verbosity i save_to są polami wspólnymi rdzenia.
VERBOSITY = {"quiet": "quiet", "verbose": "detailed"}  # Poziom normal jest wartością domyślną Nurt i nie trafia do opcji.
DURATION = re.compile(r"(\d+)(ms|s|m|h|d)")
UNIT_S = {"ms": 0.001, "s": 1.0, "m": 60.0, "h": 3600.0, "d": 86400.0}


class NurtUnavailable(Exception):
    """Proces `nurt serve` nie wystartował albo przestał odpowiadać."""


def nurt_binary() -> str:
    """Zwraca ścieżkę programu nurt ze zmiennej DANACO_CODE_MCP_SHELL_NURT_PATH albo z katalogu programów Danaco; brak pliku daje pusty napis."""
    configured = str(core.setting(AREA, "NURT_PATH", default="") or "")
    for candidate in (configured, NURT_FALLBACK):
        if candidate and os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    return ""


_DEFINITION: tuple[str, float, dict[str, Any] | None] | None = None
_DEFINITION_LOCK = threading.Lock()


def nurt_definition() -> dict[str, Any] | None:
    """Zwraca opis i parametry narzędzia z `nurt schema tool --format mcp --language en` bez pól wrappera (HOST_FIELDS).

    Wynik jest pamiętany do zmiany programu nurt (ścieżka po rozwinięciu dowiązań i czas modyfikacji). Brak programu, błąd
    polecenia albo wynik bez opisu lub bez parametru `program` daje None; narzędzie używa wtedy opisu zapasowego NURT_TEXT.
    """
    global _DEFINITION
    binary = nurt_binary()
    if not binary:
        return None
    real = os.path.realpath(binary)
    try:
        stamp = os.stat(real).st_mtime
    except OSError:
        return None
    with _DEFINITION_LOCK:
        if _DEFINITION is not None and _DEFINITION[0] == real and _DEFINITION[1] == stamp:
            return _DEFINITION[2]
        try:
            done = subprocess.run([real, "schema", "tool", "--format", "mcp", "--language", "en"], capture_output=True, text=True,
                                  encoding="utf-8", timeout=SCHEMA_TIMEOUT_S, env=dict(config.environment(), NO_COLOR="1"), check=False)
            tool = json.loads(done.stdout) if done.returncode == 0 else None
        except (OSError, subprocess.SubprocessError, ValueError):
            tool = None
        definition = None
        schema = tool.get("inputSchema") if isinstance(tool, dict) else None
        properties = schema.get("properties") if isinstance(schema, dict) else None
        if isinstance(tool, dict) and isinstance(tool.get("description"), str) and isinstance(properties, dict) and "program" in properties:
            definition = {"description": tool["description"].rstrip() + HOST_INSTRUCTIONS,
                          "properties": {name: with_default(spec) for name, spec in properties.items() if name not in HOST_FIELDS}}
        _DEFINITION = (real, stamp, definition)
        return definition


HOST_INSTRUCTIONS = """

# Instructions
- Fields of the Danaco tool: verbosity (quiet, normal, verbose) goes to Nurt as quiet, normal or detailed; save_to writes the result to a file.
- The tool sets session itself, so undo and history belong to this session.

Do NOT run the nurt program through Bash or PowerShell; this tool runs it with the journal and undo."""


def with_default(spec: dict[str, Any]) -> dict[str, Any]:
    """Zwraca kopię schematu parametru Nurt z opisem kończącym się wartością domyślną (`Default: ….`), jak wymaga kontrakt narzędzi.

    Parametr bez opisu dostaje opis z dozwolonych wartości; brak `default` w schemacie daje `Default: none.`.
    """
    result = dict(spec)
    text = str(result.get("description") or "").strip()
    if not text and isinstance(result.get("enum"), list):
        text = "One of: " + ", ".join(str(value) for value in result["enum"]) + "."
    if text and not text.endswith((".", ")")):
        text += "."
    if "Default" not in text:
        default = json.dumps(result["default"], ensure_ascii=False) if "default" in result else "none"
        text = f"{text} Default: {default}.".strip()
    result["description"] = text
    return result


def option_names() -> tuple[str, ...]:
    """Zwraca opcje wywołania, które trafiają do Nurt: parametry definicji Nurt poza wejściem albo, bez definicji, OPTIONS."""
    definition = nurt_definition()
    if definition is None:
        return OPTIONS
    return tuple(name for name in definition["properties"] if name not in INPUTS)


def duration_s(text: str) -> float:
    """Zamienia czas w zapisie Nurt (`90s`, `2m`, `1h30m`) na sekundy; zapis nieczytelny daje czas domyślny."""
    parts = DURATION.findall(text or "")
    if not parts or "".join(f"{n}{u}" for n, u in parts) != text:
        return DEFAULT_TIMEOUT_S
    return sum(int(number) * UNIT_S[unit] for number, unit in parts)


def log_path() -> str:
    """Zwraca plik, do którego proces nurt serve zapisuje wyjście błędów, w katalogu tymczasowym konta."""
    directory = os.path.join(config.raw("TMPDIR") or tempfile.gettempdir(), "danaco-tools", "nurt")
    os.makedirs(directory, exist_ok=True)
    return os.path.join(directory, f"serve-{os.getpid()}.log")


class NurtCancelled(Exception):
    """Klient anulował wywołanie, a Nurt potwierdził przerwanie programu albo nie zdążył odpowiedzieć."""


class NurtServer:
    """Trwały proces `nurt serve --stdio` z odczytem odpowiedzi w osobnym wątku i współbieżnymi żądaniami.

    Każde wywołanie narzędzia czeka tylko na własną odpowiedź, więc wolny program nie blokuje odczytu, pomocy ani innych programów.
    Anulowanie wywołania przez klienta (`notifications/cancelled`, zatrzymanie zadania job-N) i przekroczenie czasu wysyłają do
    Nurt żądanie `cancel`; proces jest zatrzymywany dopiero wtedy, gdy nie odpowie także na nie.
    """

    def __init__(self, binary: str) -> None:
        self.binary = binary
        self.process: subprocess.Popen[str] | None = None
        self.replies: dict[str, queue.Queue[dict[str, Any]]] = {}
        self.replies_lock = threading.Lock()
        self.start_lock = threading.Lock()
        self.send_lock = threading.Lock()
        self.next_id = 0
        self.info: dict[str, Any] = {}

    def alive(self) -> bool:
        return self.process is not None and self.process.poll() is None

    def start(self) -> None:
        environment = dict(config.environment(), NO_COLOR="1")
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
        with self.send_lock:
            assert self.process is not None and self.process.stdin is not None
            self.process.stdin.write(json.dumps(message, ensure_ascii=False) + "\n")
            self.process.stdin.flush()

    def wait_reply(self, box: queue.Queue[dict[str, Any]], wait_s: float, watch_cancel: bool) -> dict[str, Any] | None:
        """Czeka na odpowiedź do `wait_s`; przy `watch_cancel` kończy wcześniej, gdy klient anulował wywołanie (wynik None)."""
        deadline = time.monotonic() + wait_s
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                return None
            try:
                return box.get(timeout=min(left, POLL_S))
            except queue.Empty:
                if watch_cancel and mcp_notify.cancelled():
                    return None

    def exchange(self, method: str, params: dict[str, Any] | None, wait_s: float, watch_cancel: bool = False) -> dict[str, Any]:
        """Wysyła jedno żądanie i czeka na odpowiedź; po czasie albo po anulowaniu wysyła `cancel` i czeka jeszcze CANCEL_GRACE_S."""
        with self.replies_lock:
            self.next_id += 1
            key = str(self.next_id)
            box: queue.Queue[dict[str, Any]] = queue.Queue()
            self.replies[key] = box
        try:
            message: dict[str, Any] = {"jsonrpc": "2.0", "id": key, "method": method}
            if params is not None:
                message["params"] = params
            try:
                self.send(message)
            except (BrokenPipeError, OSError) as error:
                raise NurtUnavailable(f"proces nurt serve nie przyjmuje żądań: {error}") from None
            reply = self.wait_reply(box, wait_s, watch_cancel)
            if reply is not None:
                return reply
            cancelled = watch_cancel and mcp_notify.cancelled()
            try:
                self.send({"jsonrpc": "2.0", "id": f"{key}-cancel", "method": "cancel", "params": {"request_id": key}})
            except (BrokenPipeError, OSError):
                pass
            reply = self.wait_reply(box, CANCEL_GRACE_S, False)
            if reply is None:
                self.stop()
                if cancelled:
                    raise NurtCancelled("Nurt nie przerwał programu po anulowaniu; proces nurt serve zatrzymany")
                raise NurtUnavailable(f"nurt serve nie odpowiedział w {wait_s + CANCEL_GRACE_S:.0f} s; proces zatrzymany")
            if cancelled:
                raise NurtCancelled("program przerwany po anulowaniu wywołania")
            return reply
        finally:
            with self.replies_lock:
                self.replies.pop(key, None)

    def call(self, method: str, params: dict[str, Any], wait_s: float) -> dict[str, Any]:
        """Wysyła żądanie bez czekania na inne wywołania; martwy proces jest uruchamiany ponownie przed wysłaniem."""
        with self.start_lock:
            if not self.alive():
                self.start()
        return self.exchange(method, params, wait_s, watch_cancel=True)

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
                             "Zainstaluj nurt w /danaco-nexus/danaco-programs/code/narzedzia/nurt/current albo wskaż DANACO_CODE_MCP_SHELL_NURT_PATH.")
    with _SERVER_LOCK:
        if _SERVER is None or _SERVER.binary != binary:
            if _SERVER is not None:
                _SERVER.stop()
            _SERVER = NurtServer(binary)
        return _SERVER


def build_request(arg: dict[str, Any], session: str, verbosity: str = "normal",
                  names: tuple[str, ...] = OPTIONS) -> dict[str, Any]:
    """Buduje kopertę nurt-request/1, w której wejście (program, ast, accept albo cursor) leży na górnym poziomie, a opcje `names` w `options`.

    `verbosity` to poziom szczegółowości wywołania z rdzenia (quiet, normal, verbose); Nurt dostaje go jako własną opcję
    (quiet, detailed), więc skraca albo rozszerza sam raport, a nie tylko jego oprawę.
    """
    given = [name for name in INPUTS if arg.get(name) not in (None, "")]
    if len(given) != 1:
        raise core.ToolError("invalid_argument", "Podaj dokładnie jedno z pól program, ast, accept albo cursor.",
                             'Przykład: program „find "/srv/app" type: file |> count”.')
    if given[0] == "ast" and not isinstance(arg["ast"], dict):
        raise core.ToolError("invalid_argument", "Pole ast musi być obiektem drzewa nurt-ast/1.", "Podaj tekst programu w polu program.")
    value = arg["ast"] if given[0] == "ast" else str(arg[given[0]])
    request: dict[str, Any] = {"nurt": ENVELOPE, given[0]: value}
    options = {name: arg[name] for name in names if name not in HOST_FIELDS and arg.get(name) not in (None, "")}
    if VERBOSITY.get(verbosity):
        options["verbosity"] = VERBOSITY[verbosity]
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
    request = build_request(arg, ctx.session, ctx.verbosity, option_names())
    wait_s = duration_s(str(arg.get("timeout") or "")) + CANCEL_GRACE_S
    target = str(arg.get("program") or arg.get("accept") or arg.get("cursor") or "")
    try:
        reply = server().call("run", request, wait_s)
    except NurtCancelled as error:
        raise core.ToolError("timeout", f"Nurt: {error}.", "Sprawdź skutek programem history; przerwana zmiana jest wycofana.") from None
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
- Podstawowe narzędzie pracy agenta na plikach, treści, procesach, programach, git i sieci.
- Ścieżki bezwzględne w cudzysłowie, bez cd, $, flag i ;. Wyrażenie regularne: /todo/i. Etapy łączy |> (rekordy, nie tekst).
- Jeden program ma najwyżej jedną zmianę, na końcu ciągu. Błąd zatrzymuje program przed zmianą i podaje poprawkę.
- undo cofa ostatnią zmianę sesji, undo id: N wskazaną; redo, history. preview true liczy skutek bez zmiany.
- E_AMBIGUOUS: wywołanie z samym accept (c1). Kolejna strona: cursor.
- E_APPROVAL_REQUIRED: ten sam program z approve true, gdy zmiana jest zamierzona; approve false odmawia zatwierdzenia.
- Pomoc: help "replace" (polecenie), help "core" kind: group (wykaz poleceń), help "" kind: syntax (składnia), help search: "git".
- Odczyt: list "/a"; find "/a" glob: "**/*.go" type: file; read "/a/f" last: 20; read "/a/f" lines: 10..20.
- Szukanie: search /old/ "/a/src"; find "/a" glob: "*.rs" |> count.
- Zmiana: replace /old/ "new" in: ["/a/f.go"]; write "/a/f" "x\\n" mode: append; create "/a/out" type: directory.
- Pliki: copy "/a" to: "/b"; move "/a/f" to: "/b"; remove "/a/build"; find "/a" glob: "*.tmp" depth: 1 |> remove.
- Programy (bez powłoki): run ["make", "test"] cwd: "/a" timeout: 60s env: {"CI": "1"} background: true (klucze env w cudzysłowie); w dużym katalogu (cwd "/") track_changes: none.
- System: processes; disks; ports state: listen; git.status "/a"; http.request "https://example.com".

NIE należy uruchamiać programu nurt przez powłokę; służy do tego to narzędzie. NIE należy łączyć kilku zmian w jednym programie.

Przykład: program „search /oldName/ "/a/src"”, potem „replace /oldName/ "newName" in: ["/a/src/x.go"]”, przy pomyłce „undo”."""

NURT_PROPERTIES = {
    "program": {"type": "string", "minLength": 1, "maxLength": 100000,
                "description": "Program języka Nurt. Domyślnie brak; podaje się dokładnie jedno z program, accept, cursor."},
    "accept": {"type": "string", "minLength": 1, "description": "Identyfikator kandydata z błędu E_AMBIGUOUS (np. c1). Domyślnie brak."},
    "cursor": {"type": "string", "minLength": 1, "description": "Kursor kolejnej strony wcześniejszego wyniku. Domyślnie brak."},
    "preview": {"type": "boolean", "default": False, "description": "Liczy cele i skutek bez zmiany. Domyślnie false."},
    "approve": {"type": "boolean",
                "description": "Zatwierdza zmianę, której Nurt bez zgody nie wykona (E_APPROVAL_REQUIRED); false odmawia zatwierdzenia. "
                               "Domyślnie brak."},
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
    """Zwraca definicję narzędzia Nurt; opis i parametry pochodzą z programu nurt (`nurt schema tool`), a bez nich z NURT_TEXT.

    Pola wspólne rdzenia są ograniczone do verbosity, meta i save_to; pozostałe nazwy, także format i fields, należą do Nurt.
    """
    definition = nurt_definition()
    text = definition["description"] if definition else NURT_TEXT
    properties = definition["properties"] if definition else NURT_PROPERTIES
    return core.ToolSpec(
        "Nurt", tool_nurt, "Danaco Nurt", text, properties, [],
        {"readOnlyHint": False, "destructiveHint": True, "idempotentHint": False, "openWorldHint": True}, NURT_RESULT, "exec",
        common=["verbosity", "meta", "save_to"], target=lambda arg: str(arg.get("program") or arg.get("accept") or arg.get("cursor") or "-"),
        mask_output=True)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
