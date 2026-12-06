# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/remote/tests/test_service_runs.py
# Responsibility:   Testy integracyjne usługi zdalnej.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy integracyjne usługi zdalnej: przekazywanie plików, uruchamianie programów w maszynie, usuwanie, limity i rozliczenie."""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path

import pytest

from remote_support import ServiceProcess


@pytest.fixture(scope="module")
def service(tmp_path_factory):
    base = tmp_path_factory.mktemp("runs")
    orphan = base / "transfers" / "tr_osierocony0123456789abcd"
    (orphan / "stage" / "in").mkdir(parents=True)
    (orphan / "stage" / "in" / "stary.txt").write_text("stare", encoding="utf-8")
    process = ServiceProcess(base)
    process.orphan = orphan
    yield process
    process.stop()


def text_of(result: dict) -> str:
    return "\n".join(block["text"] for block in result["content"])


def run(service, user, command, transfer=None, files=(), **extra):
    arguments = {"command": command, **extra}
    if transfer is not None:
        arguments["results_dir"] = transfer["resultsDir"]
        arguments["files"] = [f"{transfer['inputDir']}/{name}" for name in files]
    return service.tool(user, "ProgramsRun", arguments)


def results_url(transfer, path=""):
    return f"/v1/code/files/transfers/{transfer['id']}/results" + (f"/{path}" if path else "")


def test_orphaned_transfer_directories_are_removed_at_start(service):
    assert not service.orphan.exists()


def test_run_roundtrip_uploads_files_runs_in_the_machine_and_returns_results(service):
    transfer = service.open_transfer("a")
    assert transfer["inputDir"] == transfer["input_dir"] and transfer["resultsDir"] == transfer["results_dir"]
    assert service.put("a", transfer, "dane.txt", b"jeden\ndwa\ntrzy\n") == 204
    assert service.put("a", transfer, "podkatalog/tajna-nazwa-pliku.txt", b"SEKRET-WYNIK") == 204
    result = run(service, "a", 'wc -l < "$INPUT_DIR/dane.txt" > wynik.txt; echo gotowe; cat "$INPUT_DIR/podkatalog/tajna-nazwa-pliku.txt" > kopia.txt',
                 transfer, ["dane.txt", "podkatalog"])
    assert not result["isError"], text_of(result)
    data = result["structuredContent"]
    assert data["type"] == "success" and data["exitCode"] == 0 and data["resultsDir"] == transfer["resultsDir"]
    assert data["files"] and all(path.startswith(transfer["resultsDir"] + "/") for path in data["files"])
    assert "gotowe" in text_of(result) and "maszyna wróciła do stanu pierwotnego" in text_of(result)
    status, _, body = service.request("GET", results_url(transfer), key=True, user="a")
    listed = {entry["path"]: entry["size"] for entry in json.loads(body)["files"]}
    assert status == 200 and listed["wynik.txt"] == 2 and listed["kopia.txt"] == len(b"SEKRET-WYNIK")
    assert service.request("GET", results_url(transfer, "wynik.txt"), key=True, user="a")[2].strip() == b"3"
    job_lines = [line for line in service.vm_calls() if line.split()[0].startswith("zdalne-") and " linux " in line]
    operations = [line.split()[2] for line in job_lines]
    assert operations[-6:] == ["start", "przeslij", "shell", "shell", "pobierz", "stop"]  # Drugie wywołanie shell mierzy wyniki przed pobraniem.
    upload_source = [line for line in job_lines if " przeslij " in line][-1].split()[3]
    assert upload_source.startswith(str(service.transfers)) and upload_source.endswith("stage")
    assert not list((service.machines / "sessions").iterdir())
    service.request("DELETE", f"/v1/code/files/transfers/{transfer['id']}", key=True, user="a")


def test_close_removes_the_transfer_directory_immediately(service):
    transfer = service.open_transfer("a")
    service.put("a", transfer, "plik.txt", b"x")
    directory = service.transfers / transfer["id"]
    assert directory.exists()
    assert service.request("DELETE", f"/v1/code/files/transfers/{transfer['id']}", key=True, user="a")[0] == 204
    assert not directory.exists()
    assert service.request("DELETE", f"/v1/code/files/transfers/{transfer['id']}", key=True, user="a")[0] == 404
    assert service.request("GET", results_url(transfer), key=True, user="a")[0] == 404
    assert service.put("a", transfer, "plik.txt", b"x") == 404


def test_each_run_starts_from_a_pristine_machine(service):
    transfer = service.open_transfer("a")
    first = run(service, "a", "echo trwaly > ../marker.txt; ls -A ..", transfer)
    assert "marker.txt" in text_of(first)
    second = run(service, "a", "ls -A ..", transfer)
    assert "marker.txt" not in text_of(second)
    service.request("DELETE", f"/v1/code/files/transfers/{transfer['id']}", key=True, user="a")


def test_failed_command_still_returns_results_and_the_exit_code(service):
    transfer = service.open_transfer("a")
    result = run(service, "a", "echo zapisane > czesc.txt; exit 7", transfer)
    assert result["isError"] and result["structuredContent"]["type"] == "error" and result["structuredContent"]["exitCode"] == 7
    assert service.request("GET", results_url(transfer, "czesc.txt"), key=True, user="a")[2].strip() == b"zapisane"
    service.request("DELETE", f"/v1/code/files/transfers/{transfer['id']}", key=True, user="a")


def test_run_without_results_dir_keeps_nothing_on_the_server(service):
    before = sorted(path.name for path in service.transfers.iterdir())
    result = service.tool("a", "ProgramsRun", {"command": "echo tylko-wyjscie"})
    assert not result["isError"] and "tylko-wyjscie" in text_of(result) and "Wyniki nie zostały zachowane" in text_of(result)
    assert sorted(path.name for path in service.transfers.iterdir()) == before


def test_long_output_is_saved_in_the_results_directory(service):
    transfer = service.open_transfer("a")
    result = run(service, "a", "seq 1 3000", transfer)
    data = result["structuredContent"]
    assert data["truncated"] and data["stdoutPath"] == transfer["resultsDir"] + "/output-stdout.txt"
    body = service.request("GET", results_url(transfer, "output-stdout.txt"), key=True, user="a")[2].decode()
    assert body.splitlines()[-1] == "3000"
    service.request("DELETE", f"/v1/code/files/transfers/{transfer['id']}", key=True, user="a")


def test_timeout_is_reported_as_timeout(service):
    result = run(service, "a", "sleep 40", timeout_s=10)
    assert result["structuredContent"]["type"] == "timeout" and result["structuredContent"]["exitCode"] == 124
    assert not list((service.machines / "sessions").iterdir())


def test_paths_leaving_the_transfer_directory_are_rejected(service):
    transfer = service.open_transfer("a")
    base = f"/v1/code/files/transfers/{transfer['id']}/input/"
    attempts = ["..%2F..%2Fescape.txt", "%2e%2e/escape.txt", "a/../../escape.txt", "%2e%2e%2fescape.txt", "a%5Cb.txt", ".danaco-part-x",
                "x%00y.txt", "%2Fetc%2Fescape.txt", "a" * 300, "./escape.txt", "a//escape.txt", "..", "a/..", "%ff%fe.txt"]
    for attempt in attempts:
        status = service.request("PUT", base + attempt, b"zawartosc", key=True, user="a")[0]
        assert status in (400, 413), (attempt, status)
    assert service.request("PUT", base, b"x", key=True, user="a")[0] == 400
    assert not list(service.transfers.parent.rglob("escape.txt"))
    assert service.request("GET", results_url(transfer, "..%2F..%2Fstage%2Fin%2Fescape.txt"), key=True, user="a")[0] in (400, 404)
    assert service.request("GET", results_url(transfer, "../stage"), key=True, user="a")[0] in (400, 404)
    service.request("DELETE", f"/v1/code/files/transfers/{transfer['id']}", key=True, user="a")


def test_chunked_uploads_and_directory_creation_are_supported(service):
    import http.client

    from remote_support import KEY_HEADER, SERVICE_KEY, USER_HEADER

    transfer = service.open_transfer("a")
    connection = http.client.HTTPConnection("127.0.0.1", service.port, timeout=30)
    try:
        connection.request("PUT", f"/v1/code/files/transfers/{transfer['id']}/input/fragmenty.bin", body=iter([b"ab", b"cde", b"f" * 70000]),
                           headers={KEY_HEADER: SERVICE_KEY, USER_HEADER: "a", "Transfer-Encoding": "chunked"}, encode_chunked=True)
        assert connection.getresponse().status == 204
    finally:
        connection.close()
    assert (service.transfers / transfer["id"] / "stage" / "in" / "fragmenty.bin").stat().st_size == 70005
    assert service.request("PUT", f"/v1/code/files/transfers/{transfer['id']}/input/pusty/podkatalog/", b"", key=True, user="a")[0] == 204
    assert (service.transfers / transfer["id"] / "stage" / "in" / "pusty" / "podkatalog").is_dir()
    service.request("DELETE", f"/v1/code/files/transfers/{transfer['id']}", key=True, user="a")


def test_symbolic_links_are_never_followed(service, tmp_path):
    transfer = service.open_transfer("a")
    outside = Path(service.transfers.parent) / "poza-transferem"
    outside.mkdir(exist_ok=True)
    directory = service.transfers / transfer["id"]
    os.symlink(outside, directory / "stage" / "in" / "dowiazanie")
    status = service.request("PUT", f"/v1/code/files/transfers/{transfer['id']}/input/dowiazanie/plik.txt", b"x", key=True, user="a")[0]
    assert status == 409 and not (outside / "plik.txt").exists()
    os.symlink("/etc/hostname", directory / "results" / "link.txt")
    (directory / "results" / "zwykly.txt").write_text("ok", encoding="utf-8")
    listed = json.loads(service.request("GET", results_url(transfer), key=True, user="a")[2])["files"]
    assert [entry["path"] for entry in listed] == ["zwykly.txt"]
    assert service.request("GET", results_url(transfer, "link.txt"), key=True, user="a")[0] == 404
    service.request("DELETE", f"/v1/code/files/transfers/{transfer['id']}", key=True, user="a")


def test_links_created_inside_the_machine_are_dropped_from_the_results(service):
    transfer = service.open_transfer("a")
    result = run(service, "a", "echo ok > ok.txt; ln -s /etc/hostname link.txt; mkdir d; ln -s /etc d/dir-link; echo w > d/w.txt", transfer)
    assert not result["isError"], text_of(result)
    listed = sorted(entry["path"] for entry in json.loads(service.request("GET", results_url(transfer), key=True, user="a")[2])["files"])
    assert listed == ["d/w.txt", "ok.txt"]
    assert not [path for path in (service.transfers / transfer["id"] / "results").rglob("*") if path.is_symlink()]
    service.request("DELETE", f"/v1/code/files/transfers/{transfer['id']}", key=True, user="a")


def test_run_refuses_server_paths_and_foreign_transfers(service):
    foreign = service.open_transfer("b")
    service.put("b", foreign, "cudzy.txt", b"cudze")
    own = service.open_transfer("a")
    cases = [{"files": ["/etc/passwd"]}, {"files": [str(service.transfers)]}, {"results_dir": "/tmp"}, {"results_dir": str(service.transfers)},
             {"files": [f"{foreign['inputDir']}/cudzy.txt"]}, {"results_dir": foreign["resultsDir"]},
             {"files": [f"{own['inputDir']}/../../{foreign['id']}/input/cudzy.txt"]}, {"files": [f"{own['inputDir']}/brak.txt"]},
             {"files": [f"{own['inputDir']}/x"], "results_dir": foreign["resultsDir"]}]
    before = len(service.vm_calls())
    for extra in cases:
        result = service.tool("a", "ProgramsRun", {"command": "cat /etc/passwd", **extra})
        assert result["isError"] and result["structuredContent"]["type"] == "blocked", extra
    assert len(service.vm_calls()) == before
    assert service.request("GET", results_url(foreign), key=True, user="a")[0] == 404
    assert service.request("PUT", f"/v1/code/files/transfers/{foreign['id']}/input/x.txt", b"x", key=True, user="a")[0] == 404
    assert service.request("DELETE", f"/v1/code/files/transfers/{foreign['id']}", key=True, user="a")[0] == 404
    assert (service.transfers / foreign["id"] / "stage" / "in" / "cudzy.txt").exists()
    for user, transfer in (("a", own), ("b", foreign)):
        service.request("DELETE", f"/v1/code/files/transfers/{transfer['id']}", key=True, user=user)


def test_usage_is_recorded_per_user_without_commands_names_or_results(service):
    transfer = service.open_transfer("uzytkownik-rozliczany")
    service.put("uzytkownik-rozliczany", transfer, "tajna-nazwa-pliku.txt", b"SEKRET-WYNIK")
    run(service, "uzytkownik-rozliczany", "true zliczaj; echo SEKRET-WYNIK > sekretny-wynik.txt", transfer, ["tajna-nazwa-pliku.txt"])
    service.request("GET", results_url(transfer, "sekretny-wynik.txt"), key=True, user="uzytkownik-rozliczany")
    service.request("DELETE", f"/v1/code/files/transfers/{transfer['id']}", key=True, user="uzytkownik-rozliczany")
    journals = list((service.state / "usage").glob("runs-*.jsonl"))
    assert journals
    records = [json.loads(line) for journal in journals for line in journal.read_text(encoding="utf-8").splitlines()]
    mine = [record for record in records if record["user"] == "uzytkownik-rozliczany"]
    assert len(mine) == 1 and mine[0]["tool"] == "run" and mine[0]["kind"] == "success" and mine[0]["seconds"] >= 0
    assert mine[0]["programs"] == ["zliczaj"] and mine[0]["pool"] == "linux" and mine[0]["exit"] == 0
    raw = "".join(journal.read_text(encoding="utf-8") for journal in journals)
    assert "SEKRET" not in raw and "tajna-nazwa" not in raw and "echo" not in raw
    log = service.log()
    assert "SEKRET-WYNIK" not in log and "tajna-nazwa-pliku" not in log and "sekretny-wynik" not in log
    assert "label=files:input" in log and "label=mcp" in log


def test_transfer_limits_reject_large_files_many_entries_and_too_many_transfers(tmp_path):
    process = ServiceProcess(tmp_path, max_file_bytes=1000, max_transfer_bytes=2500, max_transfer_entries=4, max_open_transfers_per_user=2)
    try:
        transfer = process.open_transfer("a")
        assert process.put("a", transfer, "za-duzy.bin", b"x" * 1001) == 413
        assert process.put("a", transfer, "jeden.bin", b"x" * 900) == 204
        assert process.put("a", transfer, "dwa.bin", b"x" * 900) == 204
        assert process.put("a", transfer, "trzy.bin", b"x" * 900) == 413
        assert process.put("a", transfer, "jeden.bin", b"y" * 500) == 204
        assert not list((process.transfers / transfer["id"]).rglob(".danaco-part-*"))
        assert not (process.transfers / transfer["id"] / "stage" / "in" / "trzy.bin").exists()
        assert process.put("a", transfer, "d1/a.bin", b"x") == 204
        assert process.put("a", transfer, "d2/b.bin", b"x") == 413
        assert process.open_transfer("a")["id"]
        status, _, _ = process.request("POST", "/v1/code/files/transfers", b"{}", key=True, user="a")
        assert status == 429
        assert process.open_transfer("b")["id"]
    finally:
        process.stop()


def test_pools_outside_the_configuration_are_not_offered_and_block_the_run(tmp_path):
    process = ServiceProcess(tmp_path, vm_pools=["windows"])
    try:
        names = {tool["name"] for tool in process.call("a", "tools/list")["result"]["tools"]}
        assert "VmWindowsStart" in names and not [name for name in names if name.startswith("VmLinux")]
        result = process.tool("a", "ProgramsRun", {"command": "echo x"})
        assert result["isError"] and result["structuredContent"]["type"] == "blocked" and not process.vm_calls()
    finally:
        process.stop()


def test_results_over_the_limit_are_removed(tmp_path):
    process = ServiceProcess(tmp_path, max_results_bytes=100)
    try:
        transfer = process.open_transfer("a")
        result = run(process, "a", "head -c 500 /dev/zero > duzy.bin", transfer)
        assert result["isError"] and "przekraczają limit" in text_of(result)
        assert json.loads(process.request("GET", results_url(transfer), key=True, user="a")[2])["files"] == []
    finally:
        process.stop()


def test_concurrent_runs_are_limited_per_user(tmp_path):
    process = ServiceProcess(tmp_path, max_concurrent_runs_per_user=1)
    try:
        outcomes = {}

        def slow():
            outcomes["slow"] = process.tool("a", "ProgramsRun", {"command": "sleep 4"})

        thread = threading.Thread(target=slow)
        thread.start()
        deadline = time.monotonic() + 20
        while not any(" linux shell" in line or " linux start" in line for line in process.vm_calls()) and time.monotonic() < deadline:
            time.sleep(0.1)
        time.sleep(0.5)
        blocked = process.tool("a", "ProgramsRun", {"command": "echo drugi"})
        other_user = process.tool("b", "ProgramsRun", {"command": "echo cudzy"})
        thread.join()
        assert blocked["isError"] and blocked["structuredContent"]["type"] == "blocked" and "równoczesnych" in text_of(blocked)
        assert not other_user["isError"] and "cudzy" in text_of(other_user)
        assert not outcomes["slow"]["isError"]
        assert not process.tool("a", "ProgramsRun", {"command": "echo trzeci"})["isError"]
    finally:
        process.stop()


def test_daily_run_time_limit_and_usage_summary(tmp_path):
    process = ServiceProcess(tmp_path, daily_run_seconds_per_user=8)
    try:
        transfer = process.open_transfer("a")
        process.put("a", transfer, "wejscie.txt", b"abcde")
        first = run(process, "a", "sleep 5", transfer, ["wejscie.txt"])
        assert not first["isError"]
        process.request("GET", results_url(transfer), key=True, user="a")
        second = run(process, "a", "echo nie-uruchomi-sie")
        assert second["isError"] and second["structuredContent"]["type"] == "blocked" and "Dzienny limit" in text_of(second)
        assert not any("nie-uruchomi-sie" in line for line in process.vm_calls())
        exec_refused = process.tool("a", "VmLinuxExec", {"command": "echo x"})
        assert exec_refused["isError"] and "Dzienny limit" in text_of(exec_refused)
        other = process.tool("b", "ProgramsRun", {"command": "echo inny"})
        assert not other["isError"]
    finally:
        process.stop()
    summaries = list((tmp_path / "state" / "usage").glob("summary-*.json"))
    assert len(summaries) == 1
    counters = json.loads(summaries[0].read_text(encoding="utf-8"))
    assert counters["a"]["runs"] == 1 and counters["a"]["run_seconds"] >= 5 and counters["a"]["upload_bytes"] == 5
    assert counters["a"]["machine_starts"] == 1 and counters["a"]["machine_in_bytes"] == 5 and counters["b"]["runs"] == 1

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
