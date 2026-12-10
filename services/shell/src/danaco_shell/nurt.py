# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           danaco_shell.nurt
# Responsibility:   Nurt tool of the Shell program: runs Danaco Nurt programs through a persistent nurt serve --stdio process.
# Dependencies:     json, os, re, shutil, subprocess, threading; danaco_core (mcp_core, mcp_environment, config); danaco_shell.nurt_process; the nurt program.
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
import re
import shutil
import subprocess
import threading
from typing import Any

from danaco_core import mcp_core as core
from danaco_core import mcp_environment
from danaco_core import config
from danaco_shell.nurt_process import CANCEL_GRACE_S, NurtCancelled, NurtServer, NurtUnavailable

AREA = "SHELL"
ENVELOPE = "1.0"
#: Krotka podaje położenie programu nurt w katalogu programów Danaco względem `mcp_environment.programs_root()`.
NURT_CATALOG_PATH = ("code", "narzedzia", "nurt", "current", "nurt")
DEFAULT_TIMEOUT_S = 120.0
SCHEMA_TIMEOUT_S = 10.0
INPUTS = ("program", "ast", "accept", "cursor")
OPTIONS = ("preview", "approve", "base", "limit", "diff", "diff_context", "max_chars", "timeout", "script", "language")
HOST_FIELDS = ("session", "verbosity", "save_to")  # Wrapper ustawia session sam, a verbosity i save_to są polami wspólnymi rdzenia.
VERBOSITY = {"quiet": "quiet", "verbose": "detailed"}  # Poziom normal jest wartością domyślną Nurt i nie trafia do opcji.
DURATION = re.compile(r"(\d+)(ms|s|m|h|d)")
UNIT_S = {"ms": 0.001, "s": 1.0, "m": 60.0, "h": 3600.0, "d": 86400.0}
RUN_WAIT_MARGIN_S = 10  # Zapas limitu wywołania ponad czas pierwszego planu etapu run: program przechodzi w tło, zanim limit go zatrzyma.


def nurt_binary() -> str:
    """Funkcja zwraca ścieżkę programu nurt albo pusty napis, gdy nie ma pliku wykonywalnego.

    Kolejność wyszukiwania to zmienna DANACO_CODE_MCP_SHELL_NURT_PATH, potem PATH, potem katalog programów Danaco."""
    configured = str(core.setting(AREA, "NURT_PATH", default="") or "")
    catalog = os.path.join(mcp_environment.programs_root(), *NURT_CATALOG_PATH)
    for candidate in (configured, shutil.which("nurt") or "", catalog):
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
        definition = host_definition(tool)
        _DEFINITION = (real, stamp, definition)
        return definition


def host_definition(tool: Any) -> dict[str, Any] | None:
    """Zwraca opis i parametry narzędzia z definicji `nurt schema tool` po zmianach serwera; definicja bez opisu albo bez `program` daje None.

    Opis traci akapit CALL PARAMETERS i dostaje HOST_INSTRUCTIONS, a parametry tracą pola wrappera (HOST_FIELDS) i dostają wartość domyślną w opisie.
    """
    schema = tool.get("inputSchema") if isinstance(tool, dict) else None
    properties = schema.get("properties") if isinstance(schema, dict) else None
    if not isinstance(tool, dict) or not isinstance(tool.get("description"), str) or not isinstance(properties, dict) or "program" not in properties:
        return None
    return {"description": without_call_parameters(tool["description"]).rstrip() + HOST_INSTRUCTIONS,
            "properties": {name: with_default(spec) for name, spec in properties.items() if name not in HOST_FIELDS}}


HOST_INSTRUCTIONS = """

# Instructions
- The tool sets session; save_to writes the result to a file.

Do NOT run nurt through Bash or PowerShell."""
#: Wzorzec akapitu opisu Nurt z wykazem parametrów wywołania; te same parametry opisuje schemat wejścia narzędzia.
CALL_PARAMETERS = re.compile(r"\n\nCALL PARAMETERS:.*?(?=\n\n)", re.DOTALL)


def without_call_parameters(description: str) -> str:
    """Zwraca opis Nurt bez akapitu CALL PARAMETERS, który powtarza schemat wejścia; zdanie o stronicowaniu wyniku zostaje."""
    return CALL_PARAMETERS.sub(lambda match: "\n\n" + "\n".join(line for line in match.group(0).strip().splitlines()[1:]), description)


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


def run_wait_s() -> int:
    """Zwraca czas pierwszego planu etapu `run` w sekundach dla procesu nurt serve; 0 zostawia wartość Nurt (3 s).

    Klient, który sam przenosi wywołanie w tło i dostarcza wynik powiadomieniem (`host_background_s`), dostaje wynik programu
    zamiast numeru zadania Nurt, gdy program kończy się w czasie DANACO_CODE_MCP_SHELL_NURT_HOST_WAIT_S (domyślnie 600 s).
    """
    if core.host_background_s() <= 0:
        return 0
    try:
        return max(0, int(core.setting(AREA, "NURT_HOST_WAIT_S", default=600, kind="int")))
    except (TypeError, ValueError):
        return 600


def call_timeout(given: str, wait: int) -> str:
    """Zwraca limit czasu wywołania dla Nurt: podany albo domyślny, a przy czasie pierwszego planu `wait` co najmniej wait + RUN_WAIT_MARGIN_S.

    Limit krótszy od czasu pierwszego planu zatrzymałby program etapu `run` błędem E_TIMEOUT, zanim przejdzie w tło.
    """
    if wait <= 0 or duration_s(given) >= wait + RUN_WAIT_MARGIN_S:
        return given
    return f"{wait + RUN_WAIT_MARGIN_S}s"


_SERVER: NurtServer | None = None
_SERVER_LOCK = threading.Lock()


def server() -> NurtServer:
    """Proces nurt serve tego serwera MCP; brak programu nurt daje błąd `unavailable`."""
    global _SERVER
    binary = nurt_binary()
    if not binary:
        raise core.ToolError("unavailable", "Brak programu nurt na hoście sesji.",
                             "Zainstaluj nurt w katalogu z PATH albo wskaż plik programu zmienną DANACO_CODE_MCP_SHELL_NURT_PATH.")
    wait = run_wait_s()
    with _SERVER_LOCK:
        if _SERVER is None or _SERVER.binary != binary or _SERVER.run_wait_s != wait:
            if _SERVER is not None:
                _SERVER.stop()
            _SERVER = NurtServer(binary, wait)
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
                             'Przykład: program „find "/var/app" type: file |> count”.')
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


def nurt_response(request: dict[str, Any], wait_s: float) -> dict[str, Any]:
    """Wysyła żądanie `run` do procesu nurt serve i zwraca odpowiedź Nurt (raport i jego tekst).

    Anulowanie wywołania daje ToolError `timeout`, niedostępny proces daje `unavailable`, a błąd protokołu bez odpowiedzi Nurt daje `internal`.
    """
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
        return response
    return reply.get("result") or {}


def tool_nurt(arg: dict, ctx: core.Context) -> core.ToolResult:
    """Wykonuje program Nurt wywołania i zwraca wynik z tekstem raportu Nurt; błąd programu daje wynik z błędem, a nie wyjątek.

    Przy kliencie, który sam przenosi wywołania w tło, limit czasu wywołania obejmuje czas pierwszego planu etapu `run` (`call_timeout`).
    """
    request = build_request(arg, ctx.session, ctx.verbosity, option_names())
    timeout = call_timeout(str(arg.get("timeout") or ""), run_wait_s())
    if timeout:
        request.setdefault("options", {})["timeout"] = timeout
    target = str(arg.get("program") or arg.get("accept") or arg.get("cursor") or "")
    response = nurt_response(request, duration_s(timeout) + CANCEL_GRACE_S)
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
