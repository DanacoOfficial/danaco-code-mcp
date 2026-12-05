# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/remote/tests/test_service_tools.py
# Responsibility:   Testy integracyjne usługi zdalnej.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy integracyjne usługi zdalnej: punkt MCP, wykaz narzędzi, odmowa bez klucza, katalog programów i narzędzia maszyn."""
from __future__ import annotations

import json
import sys

import pytest

from remote_support import ROOT, SERVICE_KEY, ServiceProcess

sys.path.insert(0, str(ROOT / "services" / "programs" / "tests"))
import programs_support  # noqa: E402

PROGRAMS_NAMES = ("SearchPrograms", "ProgramsCatalog", "ProgramsDescribe", "ProgramsRun", "ProgramsData", "ProgramsVideo")
FORBIDDEN_PREFIXES = ("Bash", "Read", "Write", "Edit", "Git", "Agent", "Task", "Fetch", "Cron", "Lsp", "Jobs", "Monitor", "PowerShell",
                      "Stat", "SearchFile", "SearchContent", "SearchWeb", "SearchCode", "Report", "Status", "Notebook")


@pytest.fixture(scope="module")
def service(tmp_path_factory):
    process = ServiceProcess(tmp_path_factory.mktemp("service"))
    yield process
    process.stop()


def listing(service: ServiceProcess, user: str = "uzytkownik-a") -> dict[str, dict]:
    return {tool["name"]: tool for tool in service.call(user, "tools/list")["result"]["tools"]}


def text_of(result: dict) -> str:
    return "\n".join(block["text"] for block in result["content"])


def test_initialize_and_ping(service):
    reply = service.call("uzytkownik-a", "initialize", {"protocolVersion": "2025-06-18", "capabilities": {}})
    assert reply["result"]["serverInfo"]["name"] == "Danaco"
    assert reply["result"]["protocolVersion"] == "2025-06-18"
    assert "maszyn" in reply["result"]["instructions"]
    assert service.call("uzytkownik-a", "ping")["result"] == {}
    status, headers, body = service.request("POST", "/v1/code/mcp", json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}).encode(),
                                            key=True, user="uzytkownik-a")
    assert status == 202 and body == b""


def test_tool_list_contains_only_program_and_machine_tools(service):
    names = listing(service)
    for expected in (*PROGRAMS_NAMES, "VmCatalog", "VmLinuxStart", "VmLinuxExec", "VmLinuxUpload", "VmLinuxGet", "VmLinuxStop",
                     "VmWindowsStart", "VmAndroidStart", "VmDesignStudioStart"):
        assert expected in names, expected
    assert not [name for name in names if name.startswith(FORBIDDEN_PREFIXES)]
    assert all(name.startswith(("Programs", "SearchPrograms", "Vm")) for name in names)
    assert not [name for name in names if name.endswith(("Screenshot", "Input", "Render", "Sheet", "Preview", "Profile"))]


def test_programs_tools_have_the_same_names_and_schemas_as_the_local_server(service, tmp_path):
    local_root = tmp_path / "local"
    local_root.mkdir()
    environment = programs_support.base_environment(local_root, service.programs / "catalog")
    client = programs_support.Client(environment)
    try:
        local = {tool["name"]: tool for tool in client.request("tools/list")["result"]["tools"]}
    finally:
        client.close()
    remote = listing(service)
    local_programs = {name for name in local if name.startswith(("Programs", "SearchPrograms"))}
    remote_programs = {name for name in remote if name.startswith(("Programs", "SearchPrograms"))}
    assert remote_programs == local_programs and remote_programs >= set(PROGRAMS_NAMES)
    for name in remote_programs:
        assert remote[name]["inputSchema"] == local[name]["inputSchema"], name
    assert remote["ProgramsRun"]["outputSchema"]["required"] == ["type", "message", "durationMs", "truncated"]


def test_search_catalog_and_describe(service):
    found = service.tool("uzytkownik-a", "SearchPrograms", {"query": "wiersze"})
    assert not found["isError"] and "zliczaj" in text_of(found)
    categories = service.tool("uzytkownik-a", "ProgramsCatalog")
    assert "data" in text_of(categories) and "video" in text_of(categories)
    category = service.tool("uzytkownik-a", "ProgramsData")
    assert "zliczaj" in text_of(category) and "kodek" not in text_of(category)
    card = service.tool("uzytkownik-a", "ProgramsDescribe", {"name": "zliczaj"})
    assert "Treść skilla programu zliczaj." in text_of(card)


def test_long_results_are_cut_and_never_written_to_server_files(service):
    card = service.tool("uzytkownik-a", "ProgramsDescribe", {"name": "kodek"})
    assert not card["isError"]
    assert str(service.programs) not in text_of(card) and "danaco-programs-results" not in text_of(card)
    assert "catalog/skills/dlugi-skill/SKILL.md" in text_of(card)


def test_unknown_and_forbidden_tools_are_rejected(service):
    for name in ("Bash", "Read", "GitCommit", "AgentStart", "Write"):
        reply = service.call("uzytkownik-a", "tools/call", {"name": name, "arguments": {"command": "id"}})
        assert reply["error"]["code"] == -32602, name
    reply = service.call("uzytkownik-a", "resources/list")
    assert reply["error"]["code"] == -32601
    result = service.tool("uzytkownik-a", "SearchPrograms", {"query": "x", "polecenie": "id"})
    assert result["isError"] and "nie należą do narzędzia" in text_of(result)


def test_requests_without_the_service_key_are_refused(service):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}).encode()
    assert service.request("POST", "/v1/code/mcp", body, user="uzytkownik-a")[0] == 401
    assert service.request("POST", "/v1/code/mcp", body, {"X-Danaco-Service-Key": "zly-klucz-" + SERVICE_KEY}, user="uzytkownik-a")[0] == 401
    assert service.request("POST", "/v1/code/mcp", body, {"X-Danaco-Service-Key": SERVICE_KEY[:-1]}, user="uzytkownik-a")[0] == 401
    assert service.request("POST", "/v1/code/mcp", body, {"Authorization": f"Bearer {SERVICE_KEY}"}, user="uzytkownik-a")[0] == 401
    assert service.request("POST", "/v1/code/files/transfers", b"{}", user="uzytkownik-a")[0] == 401
    assert service.request("POST", "/v1/code/mcp", body, key=True)[0] == 400
    assert service.request("POST", "/v1/code/mcp", body, key=True, user="zly uzytkownik")[0] == 400
    assert service.request("GET", "/v1/code/mcp", key=True, user="uzytkownik-a")[0] == 405
    assert service.request("GET", "/healthz")[0] == 200
    assert service.request("GET", "/v1/code/nieznany", key=True, user="uzytkownik-a")[0] == 404
    assert service.request("POST", "/v1/code/mcp", b"{niepoprawny", key=True, user="uzytkownik-a")[0] == 400


def test_machine_tools_use_a_job_derived_from_the_user_and_return_to_the_pristine_state(service):
    hostile = {"job": "../../zly job; id"}
    started = service.tool("uzytkownik-a", "VmLinuxStart", hostile)
    assert not started["isError"], started
    first = [line for line in service.vm_calls() if " linux start" in line][-1]
    job = first.split()[0]
    assert job.startswith("zdalne-") and ";" not in job and "/" not in job and " " not in job
    other = service.tool("uzytkownik-b", "VmLinuxStart")
    assert not other["isError"]
    other_job = [line for line in service.vm_calls() if " linux start" in line][-1].split()[0]
    assert other_job != job
    executed = service.tool("uzytkownik-a", "VmLinuxExec", {"command": "echo dane > plik.txt; ls", **hostile})
    assert not executed["isError"] and "plik.txt" in text_of(executed)
    other_view = service.tool("uzytkownik-b", "VmLinuxExec", {"command": "ls"})
    assert "plik.txt" not in text_of(other_view)
    assert service.tool("uzytkownik-b", "VmLinuxStop")["isError"] is False
    assert service.tool("uzytkownik-a", "VmLinuxStop", hostile)["isError"] is False
    assert not list((service.machines / "sessions").iterdir())
    again = service.tool("uzytkownik-a", "VmLinuxStart", hostile)
    assert not again["isError"]
    assert "plik.txt" not in text_of(service.tool("uzytkownik-a", "VmLinuxExec", {"command": "ls", **hostile}))
    service.tool("uzytkownik-a", "VmLinuxStop", hostile)


def test_machine_files_move_only_through_the_transfer_directories(service):
    transfer = service.open_transfer("uzytkownik-a")
    assert service.put("uzytkownik-a", transfer, "dokument.txt", b"jeden\ndwa\n") == 204
    service.tool("uzytkownik-a", "VmLinuxStart")
    uploaded = service.tool("uzytkownik-a", "VmLinuxUpload", {"source_dir": transfer["inputDir"]})
    assert not uploaded["isError"], uploaded
    run = service.tool("uzytkownik-a", "VmLinuxExec", {"command": "wc -l < dokument.txt > wynik.txt; cat wynik.txt"})
    assert "2" in text_of(run)
    fetched = service.tool("uzytkownik-a", "VmLinuxGet", {"paths": ["wynik.txt"], "target_dir": transfer["resultsDir"]})
    assert not fetched["isError"], fetched
    status, _, body = service.request("GET", f"/v1/code/files/transfers/{transfer['id']}/results/wynik.txt", key=True, user="uzytkownik-a")
    assert status == 200 and body.strip() == b"2"
    service.tool("uzytkownik-a", "VmLinuxStop")
    assert service.request("DELETE", f"/v1/code/files/transfers/{transfer['id']}", key=True, user="uzytkownik-a")[0] == 204
    assert not (service.transfers / transfer["id"]).exists()


def test_machine_tools_refuse_server_paths_and_foreign_transfers(service):
    foreign = service.open_transfer("uzytkownik-b")
    cases = [("VmLinuxUpload", {"source_dir": "/etc"}), ("VmLinuxUpload", {"source_dir": str(service.transfers)}),
             ("VmLinuxUpload", {"source_dir": foreign["inputDir"]}), ("VmLinuxUpload", {"source_dir": foreign["resultsDir"]}),
             ("VmLinuxGet", {"paths": ["x"], "target_dir": "/tmp"}), ("VmLinuxGet", {"paths": ["x"], "target_dir": foreign["resultsDir"]}),
             ("VmLinuxGet", {"paths": ["x"], "target_dir": foreign["inputDir"]})]
    before = len(service.vm_calls())
    for name, arguments in cases:
        result = service.tool("uzytkownik-a", name, arguments)
        assert result["isError"], (name, arguments)
        assert "/etc" not in text_of(result) or "transferu" in text_of(result)
    assert len(service.vm_calls()) == before
    service.request("DELETE", f"/v1/code/files/transfers/{foreign['id']}", key=True, user="uzytkownik-b")


def test_start_failure_is_reported_without_a_session(service):
    marker = service.machines / "fail-start"
    marker.write_text("1", encoding="utf-8")
    try:
        result = service.tool("uzytkownik-c", "ProgramsRun", {"command": "echo x"})
    finally:
        marker.unlink()
    assert result["isError"] and result["structuredContent"]["type"] == "error"
    assert "Nie udało się uruchomić maszyny" in text_of(result)
    assert not [line for line in service.vm_calls() if " stop" in line and "uzytkownik" in line]

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
