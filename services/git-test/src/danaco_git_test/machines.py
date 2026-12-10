# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/machines.py
# Responsibility:   The vm variant: runs danaco_git_test in test sessions of the machine broker for every platform of the project and returns their results.
# Dependencies:     danaco_git_test/runs.py, danaco_git_test/finding.py, danaco_git_test/scheduler.py, danaco_git_test/settings.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Wariant `vm`: każda platforma projektu (pole `platforms` pliku `.github/git-test.json`, domyślnie `["linux"]`) jest jednostką przebiegu
wykonywaną w sesji testowej brokera maszyn (gniazdo `DANACO_CODE_MCP_GIT_TEST_BROKER_SOCKET`, domyślnie `/run/danaco-vm-broker/api.sock`).

Przebieg jednostki: `start` z polem `test` (pakiet testowy strefy i ciepła pamięć projektu), `przeslij` archiwum drzewa commita HEAD z kodem
pakietu `danaco_git_test` w katalogu `.danaco-git-test/engine`, `polecenie` uruchamiające pakiet w maszynie (`--mode report --no-run-log --json`)
i zawsze `koniec`, także po błędzie. Raport maszyny wraca jako wyniki kroków z polem `machine` ustaleń. Brak brokera, strefy albo pakietu
daje krok `missing` z ustaleniem `environment.machine-unavailable`; wariant vm liczy `missing` jako niepowodzenie w każdym zakresie."""
from __future__ import annotations

import dataclasses
import io
import json
import os
import socket
import subprocess
import tarfile
import time
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from danaco_git_test import runs, settings
from danaco_git_test.finding import MISSING, AreaResult, Finding
from danaco_git_test.scheduler import Scheduler

if TYPE_CHECKING:
    from danaco_git_test.recorder import Recorder

DEFAULT_SOCKET = "/run/danaco-vm-broker/api.sock"
SOCKET_VARIABLE = settings.PREFIX + "BROKER_SOCKET"
PLATFORM_POOLS = {"linux": "linux", "windows-x64": "windows", "windows-arm64": "windows-arm", "android": "android"}
DEFAULT_PLATFORMS = ("linux",)
SCOPES = ("full", "release")
CODE_DIRECTORY = ".danaco-git-test/engine"
REPORT_MARK = "@@danaco-git-test-report@@"
WORK_DIRECTORY = "~/praca"  # Katalog przesłanych plików sesji brokera w katalogu domowym konta danaco maszyny; powłoka maszyny rozwija znak ~.
KIT_ENVIRONMENT = "/opt/danaco-test/env.sh"
REPORT_FILE = "/tmp/git-test-report.json"
EXCLUDED_DIRECTORY = ".danaco-git-test/"
BROKER_EXPECTED = "działający broker maszyn i zbudowany pakiet testowy strefy albo inna lista w polu platforms"
START_WAIT_SECONDS = 3600
COMMAND_SECONDS = 21600
MAX_FRAME = 64 * 1024
PACKAGE_DIRECTORY = os.path.dirname(os.path.abspath(__file__))


class BrokerError(Exception):
    """Wyjątek BrokerError opisuje niedostępny broker albo odmowę operacji; komunikat pochodzi z ramki `koniec` brokera."""


@dataclasses.dataclass(frozen=True)
class Machine:
    """Klasa Machine opisuje jednostkę przebiegu wariantu vm: platformę projektu (`id`) i strefę brokera (`pool`)."""

    id: str
    pool: str


class BrokerClient:
    """Klasa BrokerClient wysyła żądania do gniazda brokera (wiersz JSON, opcjonalnie dane) i czyta ramki odpowiedzi do ramki `koniec`."""

    def __init__(self, path: str, task: str, timeout: float = COMMAND_SECONDS + 600.0) -> None:
        """Tworzy klienta gniazda `path` dla osobnej sesji brokera `task` (pole `zadanie` żądań protokołu brokera)."""
        self.path, self.task, self.timeout = path, task, timeout

    def request(self, header: dict[str, Any], data: bytes | None = None, on_output: Callable[[str], None] | None = None) -> Any:
        """Wysyła żądanie i zwraca pole `wynik` ramki `koniec`; odmowa albo brak brokera to BrokerError."""
        try:
            connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            connection.settimeout(self.timeout)
            connection.connect(self.path)
        except OSError as error:
            raise BrokerError(f"broker maszyn niedostępny ({self.path}): {error.strerror or error}") from None
        with connection, connection.makefile("rb") as stream:
            frame = {**header, "zadanie": self.task, **({"rozmiar": len(data)} if data is not None else {})}
            connection.sendall((json.dumps(frame, ensure_ascii=False) + "\n").encode("utf-8") + (data or b""))
            return self._replies(stream, on_output)

    @staticmethod
    def _replies(stream: io.BufferedReader, on_output: Callable[[str], None] | None) -> Any:
        """Czyta ramki odpowiedzi: `wyjscie` przekazuje do `on_output`, `dane` pomija, `koniec` kończy odczyt wynikiem albo BrokerError."""
        while row := stream.readline(MAX_FRAME + 1):
            reply = json.loads(row)
            kind = reply.get("typ")
            if kind == "dane":
                stream.read(int(reply.get("rozmiar", 0)))
            elif kind == "wyjscie" and on_output is not None:
                on_output(str(reply.get("tekst", "")))
            elif kind == "koniec":
                if not reply.get("ok"):
                    raise BrokerError(str(reply.get("blad") or "odmowa brokera"))
                return reply.get("wynik")
        raise BrokerError("połączenie z brokerem przerwane przed ramką koniec")


def socket_path() -> str:
    """Funkcja zwraca ścieżkę gniazda brokera ze zmiennej `DANACO_CODE_MCP_GIT_TEST_BROKER_SOCKET` albo ścieżkę domyślną."""
    return (settings.read(SOCKET_VARIABLE) or "").strip() or DEFAULT_SOCKET


def available() -> bool:
    """Funkcja zwraca prawdę, gdy gniazdo brokera istnieje; tylko wtedy wariant vm jest dostępny w narzędziu GitTest."""
    return os.path.exists(socket_path())


def plan(config: dict, targets: dict[str, str] | None = None) -> list[Machine]:
    """Funkcja zwraca maszyny projektu z pola `platforms` konfiguracji z celem z mapy `targets` (domyślnie strefy brokera); nieznana platforma to ValueError."""
    targets = PLATFORM_POOLS if targets is None else targets
    chosen = config.get("platforms") or list(DEFAULT_PLATFORMS)
    if not isinstance(chosen, list) or not all(isinstance(name, str) for name in chosen):
        raise ValueError("pole platforms w .github/git-test.json musi być listą nazw platform")
    unknown = [name for name in chosen if name not in targets]
    if unknown:
        raise ValueError(f"nieznane platformy {', '.join(unknown)}; dozwolone: {', '.join(targets)}")
    return [Machine(name, targets[name]) for name in dict.fromkeys(chosen)]


def archive(root: str, commit: str = "HEAD") -> bytes:
    """Funkcja zwraca archiwum tar.gz drzewa commita repozytorium `root` z kodem pakietu `danaco_git_test` w katalogu `.danaco-git-test/engine`."""
    tree = subprocess.run(["git", "-C", root, "archive", "--format=tar", commit], capture_output=True, check=False, env=settings.child_environment())
    if tree.returncode != 0:
        raise BrokerError(f"git archive {commit}: {tree.stderr.decode('utf-8', 'replace').strip()[-300:]}")
    buffer = io.BytesIO()
    with tarfile.open(fileobj=io.BytesIO(tree.stdout), mode="r:") as source, tarfile.open(fileobj=buffer, mode="w:gz") as target:
        for member in source.getmembers():
            target.addfile(member, source.extractfile(member) if member.isfile() else None)
        target.add(PACKAGE_DIRECTORY, arcname=f"{CODE_DIRECTORY}/danaco_git_test", filter=lambda item: None if "__pycache__" in item.name else item)
    return buffer.getvalue()


def remote_command(scope: str, areas: list[str] | None) -> str:
    """Funkcja zwraca polecenie powłoki maszyny: repozytorium git z przesłanego drzewa, środowisko pakietu testowego i przebieg z raportem JSON za znacznikiem.

    Katalog `.danaco-git-test/` trafia do `.git/info/exclude` przed `git add`, więc kod pakietu nie jest częścią sprawdzanej migawki."""
    selected = f" --areas {','.join(areas)}" if areas else ""
    return (f"cd {WORK_DIRECTORY} && {{ [ -f {KIT_ENVIRONMENT} ] && . {KIT_ENVIRONMENT}; true; }} && "
            f"git init -q && echo {EXCLUDED_DIRECTORY} >> .git/info/exclude && git add -A && "
            "git -c user.name=git-test -c user.email=git-test@localhost -c commit.gpgsign=false commit -q -m snapshot && "
            f"{settings.EXECUTION_PLACE_VARIABLE}=machine PYTHONPATH={CODE_DIRECTORY} python3 -m danaco_git_test.cli --path . --scope {scope}{selected} --mode report --no-run-log --json"
            f" > {REPORT_FILE}; echo {REPORT_MARK}; cat {REPORT_FILE}")


def mark_results(data: dict, machine: str) -> list[AreaResult]:
    """Funkcja zwraca wyniki kroków raportu JSON `data` z polem `machine` ustaleń i nazwą kroku poprzedzoną nazwą maszyny."""
    results = []
    for item in data.get("results", []):
        result = runs.result_from_dict(item)
        result.findings = [dataclasses.replace(finding, machine=machine) for finding in result.findings]
        result.name = f"{machine}: {result.name}"
        result.area = result.area or machine
        results.append(result)
    return results


def parse_report(output: str, machine: str) -> list[AreaResult]:
    """Funkcja zwraca wyniki kroków z raportu JSON za znacznikiem, z polem `machine` ustaleń i nazwą kroku poprzedzoną nazwą maszyny."""
    if REPORT_MARK not in output:
        raise BrokerError("przebieg w maszynie nie zwrócił raportu: " + output.strip()[-300:])
    try:
        data = json.loads(output.split(REPORT_MARK, 1)[1])
    except ValueError as error:
        raise BrokerError(f"raport przebiegu w maszynie nie jest JSON: {error}") from None
    return mark_results(data, machine)


def unavailable(machine: str, reason: str, seconds: float = 0.0, expected: str = BROKER_EXPECTED) -> list[AreaResult]:
    """Funkcja zwraca krok `missing` maszyny z ustaleniem środowiskowym: platforma niesprawdzona, nigdy zaliczona."""
    finding = Finding("environment.machine-unavailable", ".", 0, 0, f"maszyna {machine} niesprawdzona: {reason}", expected, "machines", machine=machine)
    return [AreaResult(machine, f"{machine}: maszyna", MISSING, seconds, [finding.render()], [finding])]


def run_machine(machine: Machine, root: str, scope: str, areas: list[str] | None, project: str, client: BrokerClient) -> list[AreaResult]:
    """Funkcja wykonuje przebieg na maszynie `machine` w sesji testowej brokera i zwraca wyniki kroków; sesja kończy się zawsze."""
    started = time.monotonic()
    try:
        client.request({"op": "start", "strefa": machine.pool, "tryb": "praca", "czekaj_s": START_WAIT_SECONDS, "test": {"project": project}})
    except BrokerError as error:
        return unavailable(machine.id, str(error), time.monotonic() - started)
    try:
        client.request({"op": "przeslij", "strefa": machine.pool, "zastap": True}, archive(root))
        captured: list[str] = []
        client.request({"op": "polecenie", "strefa": machine.pool, "polecenie": remote_command(scope, areas), "czas_s": COMMAND_SECONDS},
                       on_output=captured.append)
        return parse_report("".join(captured), machine.id)
    except BrokerError as error:
        return unavailable(machine.id, str(error), time.monotonic() - started)
    finally:
        try:
            client.request({"op": "koniec", "strefa": machine.pool})
        except BrokerError:
            pass


def project_name(root: str) -> str:
    """Funkcja zwraca nazwę projektu dla ciepłej pamięci brokera: katalog nad `repository` albo nazwę katalogu repozytorium."""
    real = os.path.realpath(root)
    name = os.path.basename(os.path.dirname(real)) if os.path.basename(real) == "repository" else os.path.basename(real)
    return name or "repository"


def check_scope(scope: str, variant: str) -> None:
    """Funkcja zgłasza ValueError dla zakresu innego niż full i release: maszyna dostaje drzewo commita bez historii i gałęzi bazowej."""
    if scope not in SCOPES:
        raise ValueError(f"wariant {variant} obsługuje zakresy {' i '.join(SCOPES)}; podano {scope}")


def run_units(planned: list[Machine], run_one: Callable[[Machine], list[AreaResult]], recorder: Recorder | None) -> list[AreaResult]:
    """Funkcja wykonuje maszyny planu naraz jako jednostki dziennika i zwraca wyniki w kolejności planu.

    Przy wznowieniu maszyny przeniesione z poprzedniego przebiegu (pole `carried` zapisu) nie są wykonywane ponownie."""
    selected = [machine for machine in planned if recorder is None or machine.id not in recorder.carried]
    if recorder is not None:
        recorder.plan([machine.id for machine in selected])
    results: list[AreaResult] = []
    by_id = {machine.id: machine for machine in selected}

    def unit(item: object) -> list[AreaResult]:
        """Wykonuje jednostkę harmonogramu: przebieg na jednej maszynie planu."""
        return run_one(item if isinstance(item, Machine) else by_id[str(item)])
    Scheduler(unit, results, recorder, None, len(selected) or 1).run(selected)
    order = {machine.id: index for index, machine in enumerate(planned)}
    results.sort(key=lambda result: order.get(result.name.split(":", 1)[0], len(order)))
    return results


def run_all(root: str, scope: str, areas: list[str] | None, config: dict, recorder: Recorder | None = None, run_id: str = "") -> list[AreaResult]:
    """Funkcja wykonuje przebieg wariantu vm na wszystkich maszynach planu naraz i zwraca wyniki w kolejności planu; zakres spoza full i release to ValueError."""
    check_scope(scope, "vm")
    project, path = project_name(root), socket_path()

    def run_one(machine: Machine) -> list[AreaResult]:
        """Wykonuje przebieg na maszynie w osobnej sesji brokera (pole `zadanie` zawiera przebieg i maszynę)."""
        task = f"git-test-{run_id or os.getpid()}-{machine.id}"
        return run_machine(machine, root, scope, areas, project, BrokerClient(path, task))
    return run_units(plan(config), run_one, recorder)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
