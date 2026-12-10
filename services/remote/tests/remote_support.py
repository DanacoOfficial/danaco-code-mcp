# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/remote/tests/remote_support.py
# Responsibility:   Wspólne elementy testów usługi zdalnej.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Wspólne elementy testów usługi zdalnej: próbny katalog programów, próbna maszyna `danaco-vm`, proces usługi i próbna brama."""
from __future__ import annotations

import http.client
import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parents[2]
ENTRY = ROOT / "services" / "remote" / "src" / "remote_server.py"
for entry in (ROOT / "packages" / "core" / "src", ROOT / "services" / "programs" / "src", ROOT / "services" / "vm" / "src", ROOT / "services" / "remote" / "src"):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

SERVICE_KEY = "klucz-uslugi-testowy-0123456789abcdef"
KEY_HEADER = "X-Danaco-Service-Key"
USER_HEADER = "X-Danaco-User"


def code_cli_engine() -> Path:
    """Zwraca katalog pakietu `packages/engine` repozytorium Code CLI, którego moduły programów i widoku wywołuje test klienta.

    Zmienna DANACO_CODE_MCP_CODE_CLI_ENGINE wskazuje katalog jawnie. Bez niej katalog leży w projekcie `danaco-code-cli`, który sąsiaduje
    z projektem tego repozytorium; projekt tego repozytorium to katalog nadrzędny głównego klonu."""
    configured = os.environ.get("DANACO_CODE_MCP_CODE_CLI_ENGINE")
    if configured:
        return Path(configured)
    try:
        common = subprocess.run(["git", "-C", str(TESTS), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                                capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return Path(os.devnull)
    return Path(common).parents[2] / "danaco-code-cli" / "repository" / "packages" / "engine"


CODE_CLI_ENGINE = code_cli_engine()
CATEGORIES = {"data": "Programy do danych.", "video": "Programy do wideo."}
SKILLS = {"zliczaj-skill": "Treść skilla programu zliczaj.\n", "dlugi-skill": "Wiersz skilla.\n" * 40}
TOOLS = [
    {"command": "zliczaj", "category": "data", "purpose": "liczy wiersze pliku tekstowego", "skill": "zliczaj-skill",
     "short_description": "Liczy wiersze pliku tekstowego i zapisuje wynik.", "path": "/opt/programy/bin/zliczaj"},
    {"command": "kodek", "category": "video", "purpose": "koduje wideo", "skill": "dlugi-skill", "short_description": "Koduje wideo."},
]

FAKE_VM = r'''#!/usr/bin/env python3
"""Próbny klient danaco-vm: sesje jednorazowe w katalogu, każda z własnym katalogiem pracy; stop usuwa sesję."""
import glob, os, shutil, subprocess, sys

ROOT = __ROOT__
args = sys.argv[1:]
job = "domyslne"
if args and args[0] == "--zadanie":
    job, args = args[1], args[2:]
pool, op, rest = args[0], args[1], args[2:]
session = os.path.join(ROOT, "sessions", job)
work = os.path.join(session, "praca")
with open(os.path.join(ROOT, "calls.log"), "a", encoding="utf-8") as log:
    log.write(" ".join([job, pool, op, *[item for item in rest if item.startswith("/") or not item.startswith("-")][:3]]) + "\n")


def need_session():
    if not os.path.isdir(work):
        print("danaco-vm: brak Twojej sesji w strefie " + pool, file=sys.stderr)
        sys.exit(1)


def option(name, default=None):
    return rest[rest.index(name) + 1] if name in rest else default


if op == "start":
    if os.path.exists(os.path.join(ROOT, "fail-start")):
        print("danaco-vm: strefa " + pool + " jest zajęta", file=sys.stderr)
        sys.exit(1)
    if os.path.isdir(session):
        print("danaco-vm: sesja już istnieje", file=sys.stderr)
        sys.exit(1)
    os.makedirs(work)
    print("Sesja uruchomiona z czystego wzorca.")
elif op == "stan":
    print("gniazda: 1 wolne")
elif op == "przeslij":
    need_session()
    source = rest[0]
    count = 0
    for base, _, names in os.walk(source):
        for name in names:
            target = os.path.join(work, os.path.relpath(os.path.join(base, name), source))
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.copy2(os.path.join(base, name), target)
            count += 1
    print(f"Przesłano {count} plików.")
elif op in ("shell", "ssh"):
    need_session()
    environment = {"PATH": "/usr/bin:/bin", "HOME": session, "LANG": "C.UTF-8"}
    done = subprocess.run(["bash", "-c", rest[0]], cwd=work, env=environment, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, timeout=int(option("--czas", "60")) + 5)
    sys.stdout.buffer.write(done.stdout)
    sys.stdout.flush()
    sys.exit(done.returncode)
elif op == "pobierz":
    need_session()
    target = option("--do", ".")
    paths = [item for index, item in enumerate(rest) if item != "--do" and (index == 0 or rest[index - 1] != "--do")]
    found = [match for path in paths for match in glob.glob(os.path.join(work, path))]
    if not found:
        print("danaco-vm: nie znaleziono żadnej ze wskazanych ścieżek", file=sys.stderr)
        sys.exit(1)
    for match in found:
        relative = os.path.relpath(match, work)
        destination = os.path.join(target, relative)
        os.makedirs(os.path.dirname(destination), exist_ok=True)
        if os.path.isdir(match):
            shutil.copytree(match, destination, symlinks=True, dirs_exist_ok=True)
        else:
            shutil.copy2(match, destination)
    print("Pobrano wyniki.")
elif op in ("stop", "koniec"):
    need_session()
    shutil.rmtree(session)
    print("Sesja zakończona; maszyna wróciła do stanu pierwotnego.")
else:
    print("danaco-vm: nieznana operacja " + op, file=sys.stderr)
    sys.exit(2)
'''


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def build_programs(base: Path) -> Path:
    """Tworzy próbny katalog programów z rejestrem, kategoriami i skillami; zwraca katalog programów."""
    programs = base / "programs"
    catalog = programs / "catalog"
    write_json(catalog / "registry" / "all.json", {"tools": TOOLS})
    write_json(catalog / "categories.json", CATEGORIES)
    for name, body in SKILLS.items():
        path = catalog / "skills" / name / "SKILL.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"---\nname: {name}\ndescription: opis {name}\n---\n{body}", encoding="utf-8")
    return programs


def install_fake_vm(base: Path) -> tuple[Path, Path]:
    """Instaluje próbne polecenie `danaco-vm`; zwraca katalog z poleceniem i katalog stanu próbnych maszyn."""
    state = base / "machines"
    state.mkdir(parents=True, exist_ok=True)
    bin_dir = base / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    script = bin_dir / "danaco-vm"
    script.write_text(FAKE_VM.replace("__ROOT__", repr(str(state))), encoding="utf-8")
    script.chmod(0o755)
    return bin_dir, state


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def write_config(path: Path, values: dict) -> None:
    lines = []
    for key, value in values.items():
        if isinstance(value, bool):
            lines.append(f"{key} = {str(value).lower()}")
        elif isinstance(value, (int, float)):
            lines.append(f"{key} = {value}")
        elif isinstance(value, (list, tuple)):
            lines.append(f"{key} = [" + ", ".join(json.dumps(item) for item in value) + "]")
        else:
            lines.append(f"{key} = {json.dumps(str(value))}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


class ServiceProcess:
    """Klasa uruchamia usługę zdalną jako osobny proces z konfiguracją w katalogu tymczasowym i próbnym `danaco-vm` w PATH."""

    def __init__(self, base: Path, **overrides) -> None:
        self.base = base
        self.programs = build_programs(base)
        self.bin_dir, self.machines = install_fake_vm(base)
        self.port = free_port()
        self.transfers = base / "transfers"
        self.state = base / "state"
        values = {"listen_host": "127.0.0.1", "listen_port": self.port, "service_key": SERVICE_KEY, "programs_dir": str(self.programs),
                  "transfers_dir": str(self.transfers), "state_dir": str(self.state), "vm_wait_s": 5, "run_timeout_default_s": 60,
                  "run_timeout_max_s": 120}
        values.update(overrides)
        self.config = base / "remote.toml"
        write_config(self.config, values)
        self.log_path = base / "service.log"
        environment = {"PATH": f"{self.bin_dir}:/usr/bin:/bin", "HOME": str(base), "LANG": "C.UTF-8", "PYTHONDONTWRITEBYTECODE": "1"}
        self.log_file = self.log_path.open("wb")
        self.process = subprocess.Popen([sys.executable, str(ENTRY), "--config", str(self.config)], env=environment,
                                        stdout=self.log_file, stderr=subprocess.STDOUT)
        self.url = f"http://127.0.0.1:{self.port}"
        self._wait_ready()

    def _wait_ready(self) -> None:
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            if self.process.poll() is not None:
                raise RuntimeError("usługa zakończyła działanie: " + self.log_path.read_text(errors="replace")[-2000:])
            try:
                status, _, _ = self.request("GET", "/healthz")
                if status == 200:
                    return
            except OSError:
                time.sleep(0.1)
        raise RuntimeError("usługa nie uruchomiła się w czasie")

    def request(self, method: str, path: str, body: bytes | None = None, headers: dict | None = None, key: bool = False,
                user: str | None = None) -> tuple[int, dict, bytes]:
        """Wysyła żądanie do usługi; z `key` dołącza klucz usługi, a z `user` nagłówek tożsamości."""
        sent = dict(headers or {})
        if key:
            sent[KEY_HEADER] = SERVICE_KEY
        if user is not None:
            sent[USER_HEADER] = user
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        try:
            connection.request(method, path, body=body, headers=sent)
            response = connection.getresponse()
            return response.status, dict(response.getheaders()), response.read()
        finally:
            connection.close()

    def call(self, user: str, method: str, params: dict | None = None, request_id: int = 1) -> dict:
        """Wysyła żądanie JSON-RPC do punktu MCP i zwraca odpowiedź jako słownik."""
        payload = {"jsonrpc": "2.0", "id": request_id, "method": method, **({"params": params} if params is not None else {})}
        status, _, data = self.request("POST", "/v1/code/mcp", json.dumps(payload).encode(), {"Content-Type": "application/json"},
                                       key=True, user=user)
        assert status == 200, (status, data)
        return json.loads(data)

    def tool(self, user: str, name: str, arguments: dict | None = None) -> dict:
        """Wywołuje narzędzie i zwraca pole `result` odpowiedzi."""
        reply = self.call(user, "tools/call", {"name": name, "arguments": arguments or {}})
        assert "result" in reply, reply
        return reply["result"]

    def open_transfer(self, user: str) -> dict:
        status, _, data = self.request("POST", "/v1/code/files/transfers", b"{}", {"Content-Type": "application/json"}, key=True, user=user)
        assert status == 201, (status, data)
        return json.loads(data)

    def put(self, user: str, transfer: dict, path: str, content: bytes) -> int:
        quoted = urllib.parse.quote(path)
        return self.request("PUT", f"/v1/code/files/transfers/{transfer['id']}/input/{quoted}", content, key=True, user=user)[0]

    def log(self) -> str:
        self.log_file.flush()
        return self.log_path.read_text(errors="replace")

    def stop(self) -> None:
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=20)
            except subprocess.TimeoutExpired:
                self.process.kill()
        self.log_file.close()

    def vm_calls(self) -> list[str]:
        log = self.machines / "calls.log"
        return log.read_text(encoding="utf-8").splitlines() if log.exists() else []


class GatewayProxy:
    """Próbna brama: sprawdza token Bearer, dopisuje klucz usługi i tożsamość użytkownika i przekazuje żądanie do usługi."""

    def __init__(self, upstream_port: int, tokens: dict[str, str]) -> None:
        proxy = self
        self.upstream_port, self.tokens, self.seen = upstream_port, tokens, []

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):
                return

            def handle_any(self):
                token = (self.headers.get("Authorization") or "").removeprefix("Bearer ")
                user = proxy.tokens.get(token)
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length) if length else b""
                proxy.seen.append((self.command, self.path))
                if user is None:
                    data = b'{"error":"unauthorized"}'
                    self.send_response(401)
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                    return
                headers = {KEY_HEADER: SERVICE_KEY, USER_HEADER: user, "Content-Type": self.headers.get("Content-Type", "application/json")}
                connection = http.client.HTTPConnection("127.0.0.1", proxy.upstream_port, timeout=120)
                try:
                    connection.request(self.command, self.path, body=body, headers=headers)
                    response = connection.getresponse()
                    data = response.read()
                finally:
                    connection.close()
                self.send_response(response.status)
                self.send_header("Content-Type", response.getheader("Content-Type", "application/octet-stream"))
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_GET = do_POST = do_PUT = do_DELETE = handle_any

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def stop(self) -> None:
        self.server.shutdown()
        self.server.server_close()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
