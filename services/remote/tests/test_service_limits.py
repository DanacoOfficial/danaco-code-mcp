# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/remote/tests/test_service_limits.py
# Responsibility:   Checks the result size limit of runs, the chunked body reader and the idle connection timeout of the remote service.
# Dependencies:     services/remote/tests/remote_support.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy limitów usługi zdalnej: rozmiar wyników przed pobraniem, treść kodowana fragmentami i bezczynne połączenia."""
from __future__ import annotations

import json
import socket
import time

import pytest
from remote_support import KEY_HEADER, SERVICE_KEY, USER_HEADER, ServiceProcess

LIMIT = 1000


@pytest.fixture(scope="module")
def service(tmp_path_factory):
    process = ServiceProcess(tmp_path_factory.mktemp("limits"), max_results_bytes=LIMIT, socket_timeout_s=1, max_workers=2)
    yield process
    process.stop()


def text_of(result: dict) -> str:
    return "\n".join(block["text"] for block in result["content"])


def raw_request(service, payload: bytes, wait_s: float = 10) -> bytes:
    """Funkcja wysyła surowe bajty do usługi i zwraca wszystko, co usługa odeśle przed zamknięciem połączenia."""
    with socket.create_connection(("127.0.0.1", service.port), timeout=wait_s) as connection:
        connection.sendall(payload)
        received = b""
        while True:
            data = connection.recv(65536)
            if not data:
                return received
            received += data


def test_results_over_the_limit_are_not_downloaded(service):
    transfer = service.open_transfer("a")
    arguments = {"command": f"head -c {LIMIT * 5} /dev/zero > duzy.bin", "results_dir": transfer["resultsDir"], "files": []}
    result = service.tool("a", "ProgramsRun", arguments)
    assert result["isError"], text_of(result)
    assert "nie zostały pobrane" in text_of(result)
    job_lines = [line for line in service.vm_calls() if line.split()[0].startswith("zdalne-") and " linux " in line]
    assert [line.split()[2] for line in job_lines][-4:] == ["start", "shell", "shell", "stop"]
    status, _, body = service.request("GET", f"/v1/code/files/transfers/{transfer['id']}/results", key=True, user="a")
    assert status == 200 and json.loads(body)["files"] == []
    assert not (service.transfers / transfer["id"] / "fetch").exists()


def test_results_within_the_limit_are_downloaded(service):
    transfer = service.open_transfer("a")
    result = service.tool("a", "ProgramsRun", {"command": "echo maly > maly.txt", "results_dir": transfer["resultsDir"], "files": []})
    assert not result["isError"], text_of(result)
    status, _, body = service.request("GET", f"/v1/code/files/transfers/{transfer['id']}/results", key=True, user="a")
    assert status == 200 and [entry["path"] for entry in json.loads(body)["files"]] == ["maly.txt"]


@pytest.mark.parametrize("size_line", [b"-1", b"+5", b"0x10", b"zz", b""])
def test_invalid_chunk_size_is_rejected_without_blocking(service, size_line):
    request = (b"POST /v1/code/mcp HTTP/1.1\r\nHost: test\r\nTransfer-Encoding: chunked\r\nContent-Type: application/json\r\n"
               + f"{KEY_HEADER}: {SERVICE_KEY}\r\n{USER_HEADER}: a\r\n\r\n".encode() + size_line + b"\r\n{}\r\n")
    began = time.monotonic()
    answer = raw_request(service, request)
    assert answer.startswith(b"HTTP/1.1 400"), answer[:200]
    assert time.monotonic() - began < 5


def test_idle_connection_is_closed_after_the_socket_timeout(service):
    began = time.monotonic()
    assert raw_request(service, b"") == b""
    assert time.monotonic() - began < 5

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
