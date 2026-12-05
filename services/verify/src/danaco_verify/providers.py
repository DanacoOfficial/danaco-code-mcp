# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/verify/src/danaco_verify/providers.py
# Responsibility:   Program providers: local (PATH and directories) and remote (MCP server over HTTPS), chained, with an explicit error when a program is missing.
# Dependencies:     danaco_verify/settings.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Dostawca programów: lokalny (PATH, katalogi ze zmiennej, katalogi projektu) i zdalny (serwer MCP Danaco po HTTPS, odpowiednik ProgramsRun). Łańcuch próbuje źródeł po kolei;
brak programu w obu to ProgramMissing z instrukcją, nigdy ciche pominięcie."""
from __future__ import annotations

import base64
import json
import os
import shutil
import subprocess
import urllib.request
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from danaco_verify.settings import PREFIX, Settings


class ProgramMissing(Exception):
    """Wyjątek ProgramMissing: program nie jest dostępny w żadnym źródle; komunikat zawiera instrukcję uzupełnienia."""

    def __init__(self, name: str, tried: Sequence[str]) -> None:
        self.name, self.tried = name, tuple(tried)
        super().__init__(f"brak programu {name}: sprawdzono {'; '.join(self.tried) or 'żadnego źródła'}. Zainstaluj program i dodaj go do PATH, wskaż katalog zmienną {PREFIX}PROGRAMS_DIR "
                         f"albo skonfiguruj dostawcę zdalnego zmiennymi {PREFIX}REMOTE_URL i {PREFIX}REMOTE_TOKEN_FILE.")


class ProviderError(Exception):
    """Wyjątek ProviderError: program jest dostępny, ale wywołanie nie powiodło się (limit czasu, błąd sieci, odpowiedź niezgodna z oczekiwaną)."""


@dataclass
class RunResult:
    """Klasa RunResult opisuje zakończone uruchomienie programu: kod wyjścia, wyjścia, pliki wynikowe (ścieżka względna na zawartość) i źródło."""

    code: int
    stdout: str
    stderr: str
    files: dict[str, bytes] = field(default_factory=dict)
    source: str = "local"


class LocalProvider:
    """Klasa LocalProvider uruchamia program z katalogów wskazanych przez ustawienia i z PATH."""

    name = "local"

    def __init__(self, directories: Sequence[str] = (), timeout: int = 900) -> None:
        self.directories, self.timeout = tuple(directories), timeout

    def locate(self, program: str, extra: Sequence[str] = ()) -> str | None:
        """Zwraca ścieżkę programu z katalogów dodatkowych, katalogów ustawień albo PATH; None, gdy go nie ma."""
        path = os.pathsep.join([*extra, *self.directories, os.environ.get("PATH", "")])
        return shutil.which(program, path=path)

    def available(self, program: str, extra: Sequence[str] = ()) -> bool:
        """Zwraca prawdę, gdy program jest dostępny lokalnie."""
        return self.locate(program, extra) is not None

    def run(self, program: str, arguments: Sequence[str], cwd: str, *, extra: Sequence[str] = (), env: Mapping[str, str] | None = None, stdin: str | None = None, timeout: int | None = None) -> RunResult:
        """Uruchamia program lokalnie w katalogu cwd; przekroczenie czasu to ProviderError."""
        executable = self.locate(program, extra)
        if executable is None:
            raise ProgramMissing(program, [f"PATH i katalogi lokalne ({', '.join(self.directories) or 'brak katalogów w ' + PREFIX + 'PROGRAMS_DIR'})"])
        environment = {key: value for key, value in os.environ.items() if not key.startswith("GIT_") or key == "GIT_INDEX_FILE"}
        environment.update(env or {})
        try:
            done = subprocess.run([executable, *arguments], cwd=cwd, capture_output=True, text=True, input=stdin, env=environment, timeout=timeout or self.timeout, check=False, errors="replace")
        except subprocess.TimeoutExpired:
            raise ProviderError(f"program {program} przekroczył limit czasu {timeout or self.timeout} s") from None
        return RunResult(done.returncode, done.stdout, done.stderr, {}, "local")


class RemoteProvider:
    """Dostawca zdalny: serwer MCP Danaco po HTTPS; wysyła pliki wejściowe, uruchamia program narzędziem ProgramsRun i odbiera wyniki.

    Adres i plik tokenu pochodzą z ustawień. Postać argumentów i wyniku narzędzia jest zebrana w remote_arguments i remote_result (jedno miejsce do dostosowania do serwera)."""

    name = "remote"

    def __init__(self, url: str, token_file: str, tool: str = "ProgramsRun", timeout: int = 900, opener=urllib.request.urlopen) -> None:  # noqa: ANN001
        self.url, self.token_file, self.tool, self.timeout, self.opener = url, token_file, tool, timeout, opener
        self._session = ""
        self._counter = 0

    def _token(self) -> str:
        try:
            with open(self.token_file, encoding="utf-8") as stream:
                token = stream.read().strip()
        except OSError as error:
            raise ProviderError(f"nie można odczytać pliku tokenu {self.token_file}: {error.strerror}") from None
        if not token:
            raise ProviderError(f"plik tokenu {self.token_file} jest pusty")
        return token

    def _post(self, payload: dict, expect_reply: bool = True) -> dict:
        body = json.dumps(payload).encode("utf-8")
        headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream", "Authorization": "Bearer " + self._token()}
        if self._session:
            headers["Mcp-Session-Id"] = self._session
        request = urllib.request.Request(self.url, data=body, headers=headers, method="POST")
        try:
            with self.opener(request, timeout=self.timeout) as reply:
                self._session = reply.headers.get("Mcp-Session-Id") or self._session
                text = reply.read().decode("utf-8", "replace")
        except OSError as error:
            raise ProviderError(f"serwer zdalny {self.url} nie odpowiedział: {error}") from None
        if not expect_reply or not text.strip():
            return {}
        data = [line[5:].strip() for line in text.splitlines() if line.startswith("data:")] if text.lstrip().startswith(("event:", "data:")) else [text]
        try:
            message = json.loads(data[-1])
        except (ValueError, IndexError):
            raise ProviderError("odpowiedź serwera zdalnego nie jest poprawnym JSON") from None
        if "error" in message:
            raise ProviderError(f"serwer zdalny zwrócił błąd: {message['error'].get('message', message['error'])}")
        return message.get("result", {})

    def _call(self, method: str, params: dict, expect_reply: bool = True) -> dict:
        self._counter += 1
        payload = {"jsonrpc": "2.0", "method": method, "params": params}
        if expect_reply:
            payload["id"] = self._counter
        return self._post(payload, expect_reply)

    def handshake(self) -> None:
        """Otwiera sesję MCP (initialize i powiadomienie initialized), jeśli jeszcze nie jest otwarta."""
        if self._session:
            return
        self._call("initialize", {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "danaco-verify", "version": "1.0.0"}})
        self._call("notifications/initialized", {}, expect_reply=False)

    def remote_arguments(self, program: str, arguments: Sequence[str], files: Mapping[str, bytes], timeout: int) -> dict:
        """Buduje argumenty narzędzia uruchamiającego program: nazwa, argumenty, pliki wejściowe (base64) i limit czasu."""
        return {"program": program, "args": list(arguments), "timeout": timeout, "files": [{"path": path, "content_base64": base64.b64encode(content).decode("ascii")} for path, content in files.items()]}

    def remote_result(self, result: dict) -> RunResult:
        """Czyta wynik narzędzia: structuredContent albo JSON w pierwszej treści tekstowej (exit_code, stdout, stderr, files)."""
        data = result.get("structuredContent")
        if data is None:
            texts = [item.get("text", "") for item in result.get("content", []) if item.get("type") == "text"]
            try:
                data = json.loads(texts[0]) if texts else {}
            except ValueError:
                raise ProviderError("wynik narzędzia zdalnego nie ma postaci JSON z polami exit_code, stdout i stderr") from None
        if result.get("isError") or "exit_code" not in data:
            raise ProviderError("narzędzie zdalne zwróciło błąd: " + str(data.get("message") or data.get("error") or "brak pola exit_code"))
        files = {item["path"]: base64.b64decode(item["content_base64"]) for item in data.get("files", [])}
        return RunResult(int(data["exit_code"]), str(data.get("stdout", "")), str(data.get("stderr", "")), files, "remote")

    def available(self, program: str, extra: Sequence[str] = ()) -> bool:
        """Zwraca prawdę: zdalna dostępność programu wychodzi dopiero z wywołania; brak programu na serwerze to ProgramMissing przy run."""
        return True

    def run(self, program: str, arguments: Sequence[str], cwd: str, *, files: Mapping[str, bytes] | None = None, timeout: int | None = None, **_: object) -> RunResult:
        """Uruchamia program na serwerze zdalnym z plikami wejściowymi i zwraca wynik z plikami wynikowymi."""
        self.handshake()
        result = self._call("tools/call", {"name": self.tool, "arguments": self.remote_arguments(program, arguments, files or {}, timeout or self.timeout)})
        try:
            return self.remote_result(result)
        except ProviderError as error:
            if "not found" in str(error).lower() or "nie znaleziono" in str(error).lower():
                raise ProgramMissing(program, [f"serwer zdalny {self.url}"]) from None
            raise


class ProviderChain:
    """Klasa ProviderChain próbuje dostawców po kolei: lokalnego, potem zdalnego (gdy skonfigurowany); program znaleziony lokalnie nigdy nie idzie na serwer zdalny."""

    def __init__(self, local: LocalProvider, remote: RemoteProvider | None = None) -> None:
        self.local, self.remote = local, remote

    @classmethod
    def from_settings(cls, settings: Settings) -> ProviderChain:
        """Buduje łańcuch z ustawień: dostawca zdalny powstaje tylko przy ustawionym adresie."""
        remote = RemoteProvider(settings.remote_url, settings.remote_token_file, settings.remote_tool, settings.remote_timeout) if settings.remote_url else None
        return cls(LocalProvider(settings.programs_dir, settings.step_timeout), remote)

    def locate(self, program: str, extra: Sequence[str] = ()) -> str | None:
        """Zwraca ścieżkę lokalną programu albo None."""
        return self.local.locate(program, extra)

    def run(self, program: str, arguments: Sequence[str], cwd: str, *, extra: Sequence[str] = (), env: Mapping[str, str] | None = None, stdin: str | None = None,
            timeout: int | None = None, files: Mapping[str, bytes] | None = None) -> RunResult:
        """Uruchamia program w pierwszym źródle, które go ma; bez żadnego źródła zgłasza ProgramMissing z instrukcją."""
        if self.local.available(program, extra):
            return self.local.run(program, arguments, cwd, extra=extra, env=env, stdin=stdin, timeout=timeout)
        if self.remote is None:
            raise ProgramMissing(program, [f"PATH i katalogi lokalne ({', '.join(self.local.directories) or 'brak katalogów w ' + PREFIX + 'PROGRAMS_DIR'})", f"dostawca zdalny nieskonfigurowany ({PREFIX}REMOTE_URL)"])
        return self.remote.run(program, arguments, cwd, files=files, timeout=timeout)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
