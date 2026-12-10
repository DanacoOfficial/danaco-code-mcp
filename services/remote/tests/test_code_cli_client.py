# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/remote/tests/test_code_cli_client.py
# Responsibility:   Test integracyjny.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Test integracyjny: klient przekazywania plików i opakowanie ProgramsRun z repozytorium Code CLI wobec usługi zdalnej za próbną bramą."""
from __future__ import annotations

import json
import shutil
import subprocess

import pytest

from remote_support import CODE_CLI_ENGINE, TESTS, GatewayProxy, ServiceProcess

SCRIPT = TESTS / "code_cli_client_flow.ts"
BUN = shutil.which("bun")
pytestmark = pytest.mark.skipif(BUN is None or not (CODE_CLI_ENGINE / "src" / "programs" / "danaco-run.ts").is_file(),
                                reason="brak środowiska Bun albo pakietu packages/engine Danaco Code CLI (zmienna DANACO_CODE_MCP_CODE_CLI_ENGINE)")


@pytest.fixture(scope="module")
def stack(tmp_path_factory):
    base = tmp_path_factory.mktemp("client")
    service = ServiceProcess(base)
    gateway = GatewayProxy(service.port, {"token-jana": "jan"})
    yield service, gateway, base
    gateway.stop()
    service.stop()


def run_client(gateway: GatewayProxy, files_path: str, token: str, cwd, command: str, inputs: str) -> dict:
    base = f"http://127.0.0.1:{gateway.port}"
    done = subprocess.run([BUN, "run", str(SCRIPT), str(CODE_CLI_ENGINE), f"{base}/v1/code/mcp", f"{base}{files_path}", token, str(cwd), command, inputs],
                          capture_output=True, text=True, timeout=180, cwd=str(cwd), check=False)
    assert done.returncode == 0, done.stderr[-2000:]
    return json.loads(done.stdout.strip().splitlines()[-1])


@pytest.mark.parametrize("files_path", ["/v1/code/mcp/files", "/v1/code/files"])
def test_client_uploads_runs_downloads_and_closes_the_transfer(stack, files_path):
    service, gateway, base = stack
    cwd = base / ("cwd" + files_path.replace("/", "-"))
    cwd.mkdir()
    (cwd / "liczby.txt").write_text("a\nb\nc\n", encoding="utf-8")
    (cwd / "katalog").mkdir()
    (cwd / "katalog" / "wnetrze.txt").write_text("x", encoding="utf-8")
    command = 'wc -l < "$INPUT_DIR/liczby.txt" > wynik.txt; ls "$INPUT_DIR/katalog" >> wynik.txt; echo gotowe'
    outcome = run_client(gateway, files_path, "token-jana", cwd, command, "liczby.txt,katalog")
    assert not outcome["isError"], outcome["text"]
    assert "gotowe" in outcome["text"] and "/transfers/" not in outcome["text"]
    downloaded = sorted((cwd / "program-results").rglob("wynik.txt"))
    assert len(downloaded) == 1 and downloaded[0].read_text(encoding="utf-8").split() == ["3", "wnetrze.txt"]
    assert "Pliki wynikowe pobrano na tę maszynę" in outcome["text"] and str(cwd / "program-results") in outcome["text"]
    assert outcome["data"]["type"] == "success" and outcome["data"]["resultsDir"].startswith(str(cwd / "program-results"))
    assert not list(service.transfers.iterdir())
    assert not list((service.machines / "sessions").iterdir())
    methods = [method for method, path in gateway.seen if "/files/transfers" in path]
    assert methods[0] == "POST" and methods[-1] == "DELETE" and "PUT" in methods and "GET" in methods
    operations = [line.split()[2] for line in service.vm_calls() if line.split()[0].startswith("zdalne-")]
    assert operations[-6:] == ["start", "przeslij", "shell", "shell", "pobierz", "stop"]  # Drugie wywołanie shell mierzy wyniki przed pobraniem.


def test_client_without_a_valid_token_gets_a_refusal_and_nothing_runs(stack):
    service, gateway, base = stack
    cwd = base / "cwd-bad-token"
    cwd.mkdir()
    (cwd / "liczby.txt").write_text("a\n", encoding="utf-8")
    before = len(service.vm_calls())
    outcome = run_client(gateway, "/v1/code/mcp/files", "zly-token", cwd, "echo nie", "liczby.txt")
    assert outcome["isError"] and "odrzucił poświadczenie" in outcome["text"]
    assert len(service.vm_calls()) == before and not list(service.transfers.iterdir())

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
