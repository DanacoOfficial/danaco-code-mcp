# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/remote/tests/test_units.py
# Responsibility:   Testy jednostkowe usługi zdalnej.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy jednostkowe usługi zdalnej: konfiguracja, uwierzytelnianie, operacje na plikach, limity i księga zużycia."""
from __future__ import annotations

import io
import json
import os
import stat
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from remote_support import ROOT, SERVICE_KEY, build_programs
from danaco_remote import safefs
from danaco_remote.auth import AuthFailure, Authenticator
from danaco_remote.config import ConfigError, Settings, load_settings, problems
from danaco_remote.transfers import TransferError, TransferStore
from danaco_remote.usage import RunGate, UsageLedger


def settings_for(tmp_path: Path, **overrides) -> Settings:
    programs = build_programs(tmp_path)
    values = {"service_key": SERVICE_KEY, "programs_dir": str(programs), "transfers_dir": str(tmp_path / "transfers"),
              "state_dir": str(tmp_path / "state")}
    values.update(overrides)
    return Settings(**values)


def test_configuration_is_read_from_toml_and_environment(tmp_path):
    key_file = tmp_path / "service.key"
    key_file.write_text(SERVICE_KEY + "\n", encoding="utf-8")
    programs = build_programs(tmp_path)
    config = tmp_path / "remote.toml"
    config.write_text(f'programs_dir = "{programs}"\nservice_key_file = "{key_file}"\nlisten_port = 9001\nvm_pools = ["linux", "windows"]\n'
                      'introspect = false\ntransfer_ttl_s_nieznane = 1\n'.replace("transfer_ttl_s_nieznane = 1\n", ""), encoding="utf-8")
    settings = load_settings(str(config), {"DANACO_CODE_MCP_REMOTE_LISTEN_PORT": "9100", "DANACO_CODE_MCP_REMOTE_GATEWAY_URL": "https://brama.example"})
    assert settings.service_key == SERVICE_KEY and settings.listen_port == 9100 and settings.gateway_url == "https://brama.example"
    assert settings.vm_pools == ("linux", "windows") and settings.catalog_path == programs / "catalog"
    assert problems(settings) == []


def test_configuration_reports_every_problem(tmp_path):
    config = tmp_path / "remote.toml"
    config.write_text('service_key = "krotki"\nrun_timeout_default_s = 500\nrun_timeout_max_s = 100\nvm_pools = ["nieznana"]\n'
                      'introspect = true\nlisten_port = 70000\n', encoding="utf-8")
    found = " ".join(problems(load_settings(str(config), {})))
    for fragment in ("Klucz usługi", "listen_port", "gateway_url", "run_timeout_default_s", "vm_pools", "programs_dir"):
        assert fragment in found, fragment
    config.write_text("nieznane_pole = 1\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="Nieznane pola"):
        load_settings(str(config), {})
    config.write_text("to nie jest toml", encoding="utf-8")
    with pytest.raises(ConfigError, match="TOML"):
        load_settings(str(config), {})


def test_example_configuration_file_is_valid_and_check_mode_reports_the_result(tmp_path):
    from danaco_remote.__main__ import main

    example = ROOT / "deploy" / "remote" / "remote.example.toml"
    programs = build_programs(tmp_path)
    key_file = tmp_path / "service.key"
    key_file.write_text(SERVICE_KEY, encoding="utf-8")
    environment = {"DANACO_CODE_MCP_REMOTE_PROGRAMS_DIR": str(programs), "DANACO_CODE_MCP_REMOTE_SERVICE_KEY_FILE": str(key_file),
                   "DANACO_CODE_MCP_REMOTE_TRANSFERS_DIR": str(tmp_path / "t"), "DANACO_CODE_MCP_REMOTE_STATE_DIR": str(tmp_path / "s")}
    assert problems(load_settings(str(example), environment)) == []
    for name, value in environment.items():
        os.environ[name] = value
    try:
        assert main(["--config", str(example), "--check"]) == 0
        os.environ["DANACO_CODE_MCP_REMOTE_SERVICE_KEY_FILE"] = str(tmp_path / "brak.key")
        assert main(["--config", str(example), "--check"]) == 2
        os.environ["DANACO_CODE_MCP_REMOTE_SERVICE_KEY_FILE"] = str(key_file)
        os.environ["DANACO_CODE_MCP_REMOTE_LISTEN_PORT"] = "99999"
        assert main(["--config", str(example), "--check"]) == 2
    finally:
        for name in [*environment, "DANACO_CODE_MCP_REMOTE_LISTEN_PORT"]:
            os.environ.pop(name, None)


def test_transfers_and_state_directories_must_not_contain_each_other(tmp_path):
    inside = settings_for(tmp_path, state_dir=str(tmp_path / "transfers" / "state"))
    assert any("nie mogą się zawierać" in item for item in problems(inside))
    assert problems(settings_for(tmp_path)) == []


def test_service_never_writes_into_the_programs_directory(tmp_path):
    programs = build_programs(tmp_path)
    for name in ("transfers_dir", "state_dir"):
        for location in (programs / "zapis", programs / "catalog" / "zapis", programs, tmp_path):
            found = " ".join(problems(settings_for(tmp_path, **{name: str(location)})))
            assert "tylko odczytuje katalog programów" in found, (name, location)
    settings = settings_for(tmp_path)
    before = sorted(str(path.relative_to(programs)) + str(path.stat().st_mtime_ns) for path in programs.rglob("*"))
    store = TransferStore(settings)
    store.put_file(store.create("a"), ["x.txt"], Body(b"x"), 1)
    UsageLedger(str(tmp_path / "state"), 10).record_run("a", {"kind": "success", "seconds": 1})
    assert sorted(str(path.relative_to(programs)) + str(path.stat().st_mtime_ns) for path in programs.rglob("*")) == before


def test_service_code_does_not_contain_server_specific_locations():
    forbidden = ("/danaco-nexus", "danaco-nexus", "danaco-kvm", "gra2")
    for path in [*(ROOT / "services" / "remote" / "src" / "danaco_remote").glob("*.py"), ROOT / "services" / "remote" / "src" / "remote_server.py", *(ROOT / "deploy" / "remote").glob("*")]:
        text = path.read_text(encoding="utf-8")
        assert not [item for item in forbidden if item in text], (path.name, forbidden)


def test_safe_path_parsing_rejects_dangerous_components():
    assert safefs.parse_url_path("a/b%20c.txt") == (["a", "b c.txt"], False)
    assert safefs.parse_url_path("katalog/", allow_trailing_slash=True) == (["katalog"], True)
    for raw in ("..", "a/../b", "a//b", ".", "%2e%2e/x", "a%2Fb/../c", "x%00", "a%5Cb", "%ff", "", "a" * 300, ".danaco-part-1", "/".join("d" * 3 for _ in range(40))):
        with pytest.raises(safefs.PathRejected):
            safefs.parse_url_path(raw)
    with pytest.raises(safefs.PathRejected):
        safefs.parse_url_path("a/")


def test_safe_file_operations_do_not_follow_links(tmp_path):
    root = tmp_path / "root"
    outside = tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    (outside / "tajemnica.txt").write_text("x", encoding="utf-8")
    (root / "zwykly.txt").write_text("ok", encoding="utf-8")
    os.symlink(outside, root / "katalog-link")
    os.symlink(outside / "tajemnica.txt", root / "plik-link")
    descriptor = os.open(root, safefs.DIRECTORY_FLAGS)
    try:
        assert [parts for parts, _ in safefs.walk_files(descriptor)] == [("zwykly.txt",)]
        with pytest.raises(safefs.PathRejected):
            safefs.open_regular_file(descriptor, ["plik-link"])
        with pytest.raises(safefs.PathRejected):
            safefs.open_regular_file(descriptor, ["katalog-link", "tajemnica.txt"])
        with pytest.raises(safefs.PathRejected):
            safefs.open_directory_chain(descriptor, ["katalog-link", "nowy"], create=True)
        assert not (outside / "nowy").exists()
        os.mkfifo(root / "kolejka")
        with pytest.raises(safefs.PathRejected):
            safefs.open_regular_file(descriptor, ["kolejka"])
        assert safefs.purge_unsafe(descriptor) == 3
        assert sorted(os.listdir(root)) == ["zwykly.txt"]
    finally:
        os.close(descriptor)
    assert (outside / "tajemnica.txt").exists()


def test_remove_tree_unlocks_directories_without_following_links(tmp_path):
    base = tmp_path / "base"
    (base / "zablokowany" / "wewnatrz").mkdir(parents=True)
    (base / "zablokowany" / "wewnatrz" / "plik").write_text("x", encoding="utf-8")
    outside = tmp_path / "poza"
    outside.mkdir()
    (outside / "zostaje.txt").write_text("x", encoding="utf-8")
    os.symlink(outside, base / "zablokowany" / "link")
    os.chmod(base / "zablokowany" / "wewnatrz", 0)
    os.chmod(base / "zablokowany", stat.S_IRUSR | stat.S_IXUSR)
    parent = os.open(tmp_path, safefs.DIRECTORY_FLAGS)
    try:
        safefs.remove_tree(parent, "base")
    finally:
        os.close(parent)
    assert not base.exists() and (outside / "zostaje.txt").exists()


class Body:
    def __init__(self, data: bytes) -> None:
        self.stream = io.BytesIO(data)

    def read(self, size: int) -> bytes:
        return self.stream.read(size)


def test_transfer_store_enforces_limits_and_ownership(tmp_path):
    store = TransferStore(settings_for(tmp_path, max_file_bytes=10, max_transfer_bytes=15, max_transfer_entries=3, max_open_transfers_per_user=1))
    transfer = store.create("a")
    with pytest.raises(TransferError) as limit:
        store.create("a")
    assert limit.value.status == 429
    assert store.put_file(transfer, ["x.bin"], Body(b"12345"), 5) == 5
    with pytest.raises(TransferError) as too_big:
        store.put_file(transfer, ["y.bin"], Body(b"x" * 11), None)
    assert too_big.value.status == 413
    with pytest.raises(TransferError) as short:
        store.put_file(transfer, ["z.bin"], Body(b"123"), 6)
    assert short.value.status == 400
    assert store.put_file(transfer, ["x.bin"], Body(b"1234567890"), 10) == 10 and transfer.total_bytes == 10
    with pytest.raises(TransferError) as total:
        store.put_file(transfer, ["w.bin"], Body(b"123456"), 6)
    assert total.value.status == 413
    store.put_directory(transfer, ["pusty"])
    with pytest.raises(TransferError) as entries:
        store.put_directory(transfer, ["a", "b"])
    assert entries.value.status == 413
    assert sorted(os.listdir(transfer.input_path)) == ["pusty", "x.bin"]
    with pytest.raises(TransferError) as foreign:
        store.get("b", transfer.transfer_id)
    assert foreign.value.status == 404
    store.delete("a", transfer.transfer_id)
    assert not os.path.exists(transfer.path)
    with pytest.raises(TransferError):
        store.get("a", transfer.transfer_id)


def test_virtual_paths_accept_only_own_transfer_directories(tmp_path):
    store = TransferStore(settings_for(tmp_path))
    transfer = store.create("a")
    resolved, parts = store.resolve_virtual("a", transfer.virtual_input + "/dir/plik.txt", "input")
    assert resolved is transfer and parts == ["dir", "plik.txt"]
    for value, kind in (("/etc/passwd", "input"), (transfer.virtual_results, "input"), (transfer.virtual_input, "results"),
                        (transfer.virtual_input + "/../x", "input"), (str(tmp_path), "input"), ("", "input"), ("/transfers/tr_x/input", "input")):
        with pytest.raises(TransferError):
            store.resolve_virtual("a", value, kind)
    with pytest.raises(TransferError):
        store.resolve_virtual("b", transfer.virtual_input, "input")


def test_orphaned_directories_are_purged_but_foreign_entries_are_kept(tmp_path):
    settings = settings_for(tmp_path)
    orphan = Path(settings.transfers_dir) / "tr_abcdefghijklmnopqrstuvwx"
    (orphan / "stage" / "in").mkdir(parents=True)
    other = Path(settings.transfers_dir) / "inny-plik.txt"
    other.write_text("x", encoding="utf-8")
    assert TransferStore(settings).purge_orphans() == 1
    assert not orphan.exists() and other.exists()


def test_run_gate_limits_concurrency_per_user():
    gate = RunGate(2)
    assert gate.acquire("a") and gate.acquire("a") and not gate.acquire("a") and gate.acquire("b")
    gate.release("a")
    assert gate.acquire("a") and gate.active("a") == 2
    with gate.slot("c") as granted:
        assert granted and gate.active("c") == 1
    assert gate.active("c") == 0


def test_usage_ledger_counts_seconds_per_day_and_user(tmp_path):
    clock = [1_700_000_000.0]
    ledger = UsageLedger(str(tmp_path), 100, lambda: clock[0])
    ledger.record_run("a", {"kind": "success", "seconds": 60.0, "tool": "run"})
    ledger.record_run("a", {"kind": "error", "seconds": 30.0, "tool": "exec"})
    assert ledger.remaining_seconds("a") == 10 and ledger.remaining_seconds("b") == 100
    assert ledger.summary("a")["failed_runs"] == 1 and ledger.summary("a")["runs"] == 2
    ledger.add("a", upload_bytes=7)
    ledger.flush()
    clock[0] += 86_400
    assert ledger.remaining_seconds("a") == 100
    restarted = UsageLedger(str(tmp_path), 100, lambda: clock[0] - 86_400)
    assert restarted.used_seconds("a") == 90 and restarted.summary("a")["upload_bytes"] == 7
    assert len(list((tmp_path / "usage").glob("runs-*.jsonl"))) == 1


class Gateway:
    """Klasa udaje bramę, która potwierdza tożsamość użytkownika pod adresem `/v1/auth/introspect`."""

    def __init__(self, answers: dict[str, dict]) -> None:
        self.calls: list[tuple[str, str]] = []
        gateway = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                return

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                gateway.calls.append((self.path, self.headers.get("X-Danaco-Service-Key", "")))
                answer = answers.get(body["user"])
                data = json.dumps(answer or {"active": False}).encode()
                self.send_response(200 if answer is not None else 403)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def stop(self):
        self.server.shutdown()
        self.server.server_close()


def test_identity_is_confirmed_through_the_gateway_and_cached(tmp_path):
    gateway = Gateway({"jan": {"active": True, "user": "jan"}, "obcy": {"active": True, "user": "ktos-inny"}})
    try:
        authenticator = Authenticator(settings_for(tmp_path, introspect=True, gateway_url=gateway.url, introspect_cache_s=60))
        headers = {"X-Danaco-Service-Key": SERVICE_KEY, "X-Danaco-User": "jan"}
        assert authenticator.authenticate(headers).user == "jan"
        assert authenticator.authenticate(headers).user == "jan"
        assert gateway.calls == [("/v1/auth/introspect", SERVICE_KEY)]
        for user in ("obcy", "nieaktywny"):
            with pytest.raises(AuthFailure) as refused:
                authenticator.authenticate({**headers, "X-Danaco-User": user})
            assert refused.value.status == 401
    finally:
        gateway.stop()
    down = Authenticator(settings_for(tmp_path, introspect=True, gateway_url="http://127.0.0.1:9"))
    with pytest.raises(AuthFailure) as unavailable:
        down.authenticate({"X-Danaco-Service-Key": SERVICE_KEY, "X-Danaco-User": "jan"})
    assert unavailable.value.status == 503


def test_authenticator_rejects_missing_or_wrong_key_and_bad_identity(tmp_path):
    authenticator = Authenticator(settings_for(tmp_path))
    for headers, status in (({}, 401), ({"X-Danaco-Service-Key": "zly", "X-Danaco-User": "a"}, 401),
                            ({"X-Danaco-Service-Key": SERVICE_KEY}, 400), ({"X-Danaco-Service-Key": SERVICE_KEY, "X-Danaco-User": "a b"}, 400),
                            ({"X-Danaco-Service-Key": SERVICE_KEY, "X-Danaco-User": "a" * 129}, 400)):
        with pytest.raises(AuthFailure) as refused:
            authenticator.authenticate(headers)
        assert refused.value.status == status
    assert authenticator.authenticate({"X-Danaco-Service-Key": SERVICE_KEY, "X-Danaco-User": "jan.kowalski@example.pl"}).user == "jan.kowalski@example.pl"

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
