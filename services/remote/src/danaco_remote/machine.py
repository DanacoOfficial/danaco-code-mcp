# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/remote/src/danaco_remote/machine.py
# Responsibility:   Narzędzia maszyn wirtualnych Danaco dla użytkowników zdalnych oraz zdalne uruchamianie programów w maszynie Linux.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Narzędzia maszyn wirtualnych Danaco dla użytkowników zdalnych oraz zdalne uruchamianie programów w maszynie Linux.

Praca użytkownika zdalnego odbywa się w jednej z czterech maszyn wirtualnych Danaco (pule `linux`, `windows`, `android` i
`design-studio`) przez istniejący mechanizm maszyn: polecenie `danaco-vm` wywoływane tak samo jak w narzędziach `Vm*` programu Vm.
Sesja maszyny startuje z czystego wzorca i po `stop` znika razem z danymi, więc maszyna wraca do stanu pierwotnego. Usługa
wymusza identyfikator zadania (`--zadanie`) wyliczany z użytkownika, dzięki czemu każdy użytkownik ma osobną sesję, a nazwa
zadania nie pochodzi od modelu. Ścieżki plików w narzędziach przesyłania i pobierania wskazują wyłącznie katalogi otwartego
transferu użytkownika, a nie dysk serwera.
"""
from __future__ import annotations

import copy
import os
import re
import secrets
import shlex
import time
from collections.abc import Callable
from typing import Any

from danaco_remote.config import Settings
from danaco_remote.program_modules import Modules
from danaco_remote.tool_types import Definition, Identity, Outcome, text_handler
from danaco_remote.transfers import Transfer, TransferError, TransferStore
from danaco_remote.usage import RunGate, UsageLedger

RUN_POOL = "linux"
CORE_OPERATIONS = ("info", "status", "start", "stop", "exec", "upload", "get")
JOB_UNSAFE = re.compile(r"[^a-z0-9-]")
LISTED_RESULTS = 20
STOP_TIMEOUT_S = 180
MEASURE_TIMEOUT_S = 120  # Stała ogranicza czas pomiaru rozmiaru wyników w maszynie w sekundach.
# Skrypt sumuje rozmiary zwykłych plików katalogu `out` (bez katalogów i dowiązań, tak jak liczy je limit po pobraniu).
MEASURE_SCRIPT = "find out -type f -printf '%s\\n' | awk '{s+=$1} END {print s+0, \"out\"}'"
MEASURED_SIZE = re.compile(r"^(\d+)\s+out\s*$", re.MULTILINE)
TRANSFER_NOTE = ("W usłudze zdalnej pole {field} wskazuje katalog otwartego transferu plików ({kind}), a nie katalog dysku serwera; "
                 "klient Danaco Code otwiera transfer i przesyła do niego pliki.")


def blocked(message: str, **fields: Any) -> Outcome:
    """Buduje wynik uruchomienia o rodzaju `blocked` (odmowa przed wykonaniem polecenia)."""
    return Outcome(message, True, {"type": "blocked", "message": message, "exitCode": None, "durationMs": 0, "bytes": 0,
                                   "truncated": False, "stdoutPath": None, "stderrPath": None, "resultsDir": None, "files": [],
                                   "job": None, **fields})


class MachineTools:
    """Klasa dostarcza narzędzia maszyn wirtualnych i zdalne uruchamianie programów, z limitami i rozliczeniem zużycia."""

    def __init__(self, settings: Settings, modules: Modules, store: TransferStore, ledger: UsageLedger, gate: RunGate) -> None:
        self.settings = settings
        self.modules = modules
        self.store = store
        self.ledger = ledger
        self.gate = gate

    def job(self, identity: Identity, suffix: Any = "") -> str:
        """Zwraca identyfikator zadania maszyny: przedrostek usługi, skrót użytkownika i opcjonalny bezpieczny przyrostek."""
        clean = JOB_UNSAFE.sub("", str(suffix or "").lower())[:24].strip("-")
        base = f"{self.settings.vm_job_prefix}-{identity.key}"
        return f"{base}-{clean}" if clean else base

    def pools(self) -> list[str]:
        """Zwraca pule maszyn dostępne użytkownikom zdalnym: przecięcie konfiguracji usługi i przydziału maszyn profilu."""
        allowed = set(self.modules.zones.allowed_pools(self.modules.pools.POOLS))
        return [pool for pool in self.modules.pools.POOLS if pool in allowed and pool in self.settings.vm_pools]

    def definitions(self) -> dict[str, Definition]:
        """Buduje definicje narzędzi `VmCatalog` i `Vm<Pula><Operacja>` dla dozwolonych pul i podstawowych operacji pracy."""
        pools, catalog = self.modules.pools, self.modules.vm_catalog
        handler, title, description, schema, hints, output = catalog.catalog_definition()
        result = {catalog.CATALOG_TOOL: Definition(catalog.CATALOG_TOOL, title, description, schema, hints, output, text_handler(handler))}
        for pool in self.pools():
            names = {pools.tool_name(pool, operation): operation for operation in CORE_OPERATIONS if operation in pools.OPERATIONS[pool]}
            for name, entry in pools.pool_definitions(pool).items():
                operation = names.get(name)
                if operation is None:
                    continue
                _, title, description, schema, annotations, output = entry
                schema = self._adapt_schema(copy.deepcopy(schema), pool, operation)
                note = self._note(pool, operation)
                result[name] = Definition(name, title, description + (f"\n\n{note}" if note else ""), schema, annotations, output,
                                          self._handler(pool, operation))
        return result

    @staticmethod
    def _note(pool: str, operation: str) -> str:
        if operation == "upload":
            return TRANSFER_NOTE.format(field="`source_dir`", kind="input")
        if operation == "get":
            return TRANSFER_NOTE.format(field="`target_dir`", kind="results")
        if operation == "start" and pool == "design-studio":
            return TRANSFER_NOTE.format(field="`project`", kind="input")
        return ""

    @staticmethod
    def _adapt_schema(schema: dict[str, Any], pool: str, operation: str) -> dict[str, Any]:
        properties = schema.get("properties", {})
        replacements = {("upload", "source_dir"): "Ścieżka katalogu wejściowego otwartego transferu plików (inputDir).",
                        ("get", "target_dir"): "Ścieżka katalogu wyników otwartego transferu plików (resultsDir).",
                        ("start", "project"): "Ścieżka katalogu wejściowego otwartego transferu plików z projektem (inputDir)."}
        for (op, field), text in replacements.items():
            if op == operation and field in properties:
                properties[field] = {**properties[field], "description": text}
        if "job" in properties:
            properties["job"] = {**properties["job"], "description": "Opcjonalny przyrostek nazwy zadania (litery, cyfry i myślniki); "
                                                                     "pozwala prowadzić kilka osobnych sesji tego samego użytkownika."}
        return schema

    def _handler(self, pool: str, operation: str):
        original = self.modules.pools.HANDLERS[operation]

        def handle(identity: Identity, arg: dict[str, Any]) -> Outcome:
            prepared = {**arg, "job": self.job(identity, arg.get("job"))}
            if operation == "exec":
                return self._exec(identity, pool, prepared, original)
            if operation == "upload":
                return self._upload(identity, pool, prepared)
            if operation == "get":
                return self._get(identity, pool, prepared)
            if operation == "start":
                return self._start(identity, pool, prepared, original)
            text, failed = original(pool, prepared)
            return Outcome(text, bool(failed))
        return handle

    def _budget(self, identity: Identity, requested: int | None) -> tuple[int, str]:
        """Zwraca dozwolony czas polecenia w sekundach albo zero i komunikat, gdy dzienny limit jest wyczerpany."""
        remaining = self.ledger.remaining_seconds(identity.user)
        if remaining < 5:
            return 0, f"Dzienny limit czasu uruchomień użytkownika ({self.settings.daily_run_seconds_per_user} s) jest wyczerpany."
        wanted = requested or self.settings.run_timeout_default_s
        return int(min(wanted, self.settings.run_timeout_max_s, remaining)), ""

    def _exec(self, identity: Identity, pool: str, arg: dict[str, Any], original) -> Outcome:
        pools = self.modules.pools
        limit, refusal = self._budget(identity, pools.int_arg(arg, "timeout_s", None, 1, 7200))
        if not limit:
            return Outcome(refusal, True)
        with self.gate.slot(identity.user) as granted:
            if not granted:
                return Outcome(f"Przekroczono limit równoczesnych uruchomień użytkownika ({self.settings.max_concurrent_runs_per_user}).", True)
            began = time.monotonic()
            text, failed = original(pool, {**arg, "timeout_s": limit})
            self.ledger.record_run(identity.user, {"kind": "error" if failed else "success", "tool": "exec", "pool": pool,
                                                   "seconds": round(time.monotonic() - began, 2)})
        return Outcome(text, bool(failed))

    def _start(self, identity: Identity, pool: str, arg: dict[str, Any], original) -> Outcome:
        if pool == "design-studio" and arg.get("project"):
            try:
                transfer, parts = self.store.resolve_virtual(identity.user, str(arg["project"]), "input")
                arg = {**arg, "project": self.store.host_directory(transfer, "input", parts)}
            except TransferError as error:
                return Outcome(f"Pole project: {error.message}", True)
        text, failed = original(pool, arg)
        if not failed:
            self.ledger.add(identity.user, machine_starts=1)
        return Outcome(text, bool(failed))

    def _upload(self, identity: Identity, pool: str, arg: dict[str, Any]) -> Outcome:
        pools = self.modules.pools
        try:
            transfer, parts = self.store.resolve_virtual(identity.user, pools.text_arg(arg, "source_dir", required=True), "input")
            source = self.store.host_directory(transfer, "input", parts)
        except TransferError as error:
            return Outcome(f"Pole source_dir: {error.message}", True)
        operation = [pools.legacy.OP_UPLOAD, source]
        if pools.bool_arg(arg, "replace", False):
            operation.append(pools.legacy.FLAG_REPLACE)
        if pool == "design-studio":
            operation += pools.profile_args(arg)
        text, failed = pools.outcome(pool, *pools.run_vm(pool, arg, operation, 1800), "upload")
        return Outcome(text, failed)

    def _get(self, identity: Identity, pool: str, arg: dict[str, Any]) -> Outcome:
        pools = self.modules.pools
        paths = arg.get("paths")
        if not isinstance(paths, list) or not paths or len(paths) > 100:
            raise pools.ArgumentError("Pole paths musi być listą od 1 do 100 ścieżek.")
        try:
            transfer, parts = self.store.resolve_virtual(identity.user, pools.text_arg(arg, "target_dir", required=True), "results")
            target = self.store.host_directory(transfer, "results", parts, create=True)
        except TransferError as error:
            return Outcome(f"Pole target_dir: {error.message}", True)
        operation = [pools.legacy.OP_DOWNLOAD, *[pools.path_arg(path, "paths") for path in paths], pools.legacy.FLAG_TARGET, target]
        if pool == "design-studio":
            operation += pools.profile_args(arg)
        code, output = pools.run_vm(pool, arg, operation, 1800, abort=self._limit_watch(lambda: self.store.directory_bytes(transfer.results_path)))
        if code == pools.ABORTED:
            self.store.clear_results(transfer)
            return Outcome(output.strip().rsplit("\n", 1)[-1] + " Pobrane części wyników zostały usunięte.", True)
        text, failed = pools.outcome(pool, code, output, "get")
        count, size = self.store.results_summary(transfer)
        if size > self.settings.max_results_bytes:
            self.store.clear_results(transfer)
            return Outcome(f"Wyniki ({size} B) przekraczają limit {self.settings.max_results_bytes} B i zostały usunięte.", True)
        self.ledger.add(identity.user, machine_out_bytes=size)
        return Outcome(text, failed)

    def vm_step(self, job: str, operation: list[str], timeout: int, abort: Callable[[], str] | None = None) -> tuple[int, str]:
        """Wykonuje jedną operację polecenia `danaco-vm` dla zadania i zwraca kod wyjścia oraz połączone wyjście; `abort` przerywa operację."""
        if abort is None:
            return self.modules.pools.run_vm(RUN_POOL, {"job": job}, operation, timeout)
        return self.modules.pools.run_vm(RUN_POOL, {"job": job}, operation, timeout, abort=abort)

    def _limit_watch(self, measure: Callable[[], int]) -> Callable[[], str]:
        """Zwraca warunek przerwania pobierania: komunikat, gdy zmierzony rozmiar przekracza limit wyników, a w przeciwnym razie pusty napis."""
        limit = self.settings.max_results_bytes

        def check() -> str:
            size = measure()
            return f"Pobieranie przerwane: wyniki ({size} B) przekroczyły limit {limit} B." if size > limit else ""
        return check

    def _machine_bytes(self, job: str) -> int | None:
        """Mierzy w maszynie łączny rozmiar plików katalogu wyników `out`; None oznacza, że pomiar się nie udał."""
        legacy = self.modules.pools.legacy
        code, output = self.vm_step(job, [legacy.OP_SHELL_EXEC, MEASURE_SCRIPT, legacy.FLAG_TIME, str(MEASURE_TIMEOUT_S)], MEASURE_TIMEOUT_S + 60)
        found = MEASURED_SIZE.search(output) if code == 0 else None
        return int(found.group(1)) if found else None

    def _input_files(self, arg: dict[str, Any]) -> list[str]:
        raw = arg.get("files") or []
        if not isinstance(raw, list) or not all(isinstance(item, str) and item.strip() for item in raw) or len(raw) > 100:
            raise self.modules.server.ArgumentError("Pole files musi być listą najwyżej 100 niepustych ścieżek.")
        return raw

    def _transfer_for_run(self, identity: Identity, files: list[str], results_dir: str) -> tuple[Transfer | None, str]:
        """Ustala transfer wskazany przez `files` i `results_dir`; zwraca transfer albo None i komunikat błędu."""
        found: dict[str, Transfer] = {}
        try:
            for path in files:
                transfer, parts = self.store.resolve_virtual(identity.user, path, "input")
                if not parts or not self.store.input_exists(transfer, parts):
                    return None, "Nie ma plików wejściowych w transferze: " + path.rsplit("/", 1)[-1] + "."
                found[transfer.transfer_id] = transfer
            if results_dir:
                transfer, parts = self.store.resolve_virtual(identity.user, results_dir, "results")
                if parts:
                    return None, "Pole results_dir musi wskazywać katalog wyników transferu, bez podkatalogu."
                found[transfer.transfer_id] = transfer
        except TransferError as error:
            return None, error.message
        if len(found) > 1:
            return None, "Pola files i results_dir muszą pochodzić z jednego transferu."
        return (next(iter(found.values())) if found else None), ""

    def run_program(self, identity: Identity, arg: dict[str, Any]) -> Outcome:
        """Wykonuje polecenie z programami katalogu w jednorazowej maszynie Linux i zwraca wynik zgodny ze schematem ProgramsRun.

        Przebieg: start sesji maszyny z czystego wzorca, przesłanie plików wejściowych transferu, wykonanie polecenia w katalogu
        wyników maszyny, pobranie wyników do katalogu wyników transferu i zatrzymanie sesji, po którym maszyna wraca do stanu
        pierwotnego."""
        server = self.modules.server
        command = server.text_argument(arg, "command", required=True, high=20000)
        if RUN_POOL not in self.pools():
            return blocked(f"Maszyna {RUN_POOL} nie jest udostępniana przez tę usługę, więc ProgramsRun jest niedostępne.")
        server.INDEX.refresh()
        outside = server.ASSIGNMENT.outside_assignment(command, {name: entry["_category"] for name, entry in server.INDEX.full_entries.items()},
                                                       server.INDEX.aliases)
        if outside:
            return blocked("Polecenie używa programów spoza przydziału tego profilu: " + ", ".join(outside) + ".")
        files = self._input_files(arg)
        requested = server.integer_argument(arg, "timeout_s", self.settings.run_timeout_default_s, 10, 86400)
        server.boolean_argument(arg, "keep_job", False)
        results_dir = server.text_argument(arg, "results_dir", high=4096)
        transfer, problem = self._transfer_for_run(identity, files, results_dir)
        if problem:
            return blocked(problem)
        limit, refusal = self._budget(identity, requested)
        if not limit:
            return blocked(refusal)
        with self.gate.slot(identity.user) as granted:
            if not granted:
                return blocked(f"Przekroczono limit równoczesnych uruchomień użytkownika ({self.settings.max_concurrent_runs_per_user}).")
            ephemeral = None
            if transfer is None:
                try:
                    ephemeral = transfer = self.store.create(identity.user)
                except TransferError as error:
                    return blocked(error.message)
            try:
                return self._run_on_machine(identity, transfer, command, limit, bool(results_dir))
            finally:
                if ephemeral is not None:
                    self.store.discard(ephemeral)

    def _run_on_machine(self, identity: Identity, transfer: Transfer, command: str, limit: int, keep_results: bool) -> Outcome:
        pools, server = self.modules.pools, self.modules.server
        legacy = pools.legacy
        settings = self.settings
        job = f"{self.job(identity, 'run')}-{secrets.token_hex(3)}"
        began = time.monotonic()
        files_in, bytes_in = self.store.input_summary(transfer)
        started = False
        ready_at = began
        problem, output, code = "", "", 0
        try:
            code, output = self.vm_step(job, [legacy.OP_START, legacy.FLAG_WAIT, str(settings.vm_wait_s)], settings.vm_wait_s + 300)
            started = code == 0
            if not started:
                problem = f"Nie udało się uruchomić maszyny {RUN_POOL} (kod {code}): " + output.strip()[-400:]
                output = ""
            else:
                ready_at = time.monotonic()
                self.ledger.add(identity.user, machine_starts=1, machine_in_bytes=bytes_in)
            if started and files_in:
                up_code, up_output = self.vm_step(job, [legacy.OP_UPLOAD, transfer.stage_path], 1800)
                if up_code != 0:
                    problem = "Przesłanie plików do maszyny nie powiodło się: " + up_output.strip()[-400:]
            if started and not problem:
                script = ('mkdir -p in out && export INPUT_DIR="$PWD/in" OUTPUT_DIR="$PWD/out" && cd out && '
                          f"timeout -k 10 {limit} bash -c {shlex.quote(command)}")
                code, output = self.vm_step(job, [legacy.OP_SHELL_EXEC, script, legacy.FLAG_TIME, str(limit + 30)], limit + 120)
                if keep_results:
                    measured = self._machine_bytes(job)
                    if measured is not None and measured > settings.max_results_bytes:
                        problem = f"Wyniki w maszynie ({measured} B) przekraczają limit {settings.max_results_bytes} B i nie zostały pobrane."
                    else:
                        get_code, get_output = self.vm_step(job, [legacy.OP_DOWNLOAD, "out", legacy.FLAG_TARGET, transfer.fetch_path], 1800,
                                                            abort=self._limit_watch(lambda: self.store.directory_bytes(transfer.fetch_path)))
                        if get_code != 0:
                            problem = "Pobranie wyników z maszyny nie powiodło się: " + get_output.strip()[-400:]
        finally:
            stopped = False
            if started or code == 124:
                stop_code, _ = self.vm_step(job, [legacy.OP_STOP], STOP_TIMEOUT_S)
                stopped = stop_code == 0
        finished = time.monotonic()
        if keep_results and not problem:
            self.store.adopt_fetched(transfer)
        elif keep_results:
            self.store.discard_fetched(transfer)
        billable = finished - ready_at if started else 0.0
        return self._report(identity, transfer, job, command, output, code, problem, (finished - began, billable), keep_results, stopped,
                            started=started, server=server)

    def _report(self, identity: Identity, transfer: Transfer, job: str, command: str, output: str, code: int, problem: str,
                times: tuple[float, float], keep_results: bool, stopped: bool, started: bool, server: Any) -> Outcome:
        helpers = self.modules.run_helpers
        elapsed, billable = times
        count, size = self.store.results_summary(transfer) if keep_results else (0, 0)
        if size > self.settings.max_results_bytes:
            self.store.clear_results(transfer)
            problem = problem or f"Wyniki ({size} B) przekraczają limit {self.settings.max_results_bytes} B i zostały usunięte."
            count, size = 0, 0
        virtual = transfer.virtual_results
        stdout_path = ""
        if keep_results and len(output) > helpers.MAX_OUTPUT and not problem:
            if helpers.save_output(transfer.results_path, "output-stdout.txt", output):
                stdout_path = f"{virtual}/output-stdout.txt"
                count, size = self.store.results_summary(transfer)
        if problem:
            kind = "error"
        elif code == 124:
            kind = "timeout"
        else:
            kind = "success" if code == 0 else "error"
        listed = [f"{virtual}/{path}" for path, _ in (self.store.list_results(transfer) if keep_results else [])[:LISTED_RESULTS]]
        parts = [f"Zadanie {job} w maszynie {RUN_POOL} (usługa zdalna): kod wyjścia {code}, czas {elapsed:.1f} s."]
        if output.strip():
            parts.append("--- wyjście ---\n" + helpers.truncate(output, stdout_path))
        if problem:
            parts.append("UWAGA: " + problem)
        if keep_results:
            parts.append(f"Wyniki: {count} plików, {size / 1e6:.1f} MB w {virtual}" + "".join(f"\n- {path}" for path in listed)
                         + ("\n- …" if count > LISTED_RESULTS else ""))
        else:
            parts.append("Wyniki nie zostały zachowane, ponieważ nie podano katalogu wyników (results_dir).")
        if started:
            parts.append("Sesja maszyny została zakończona" + ("; maszyna wróciła do stanu pierwotnego." if stopped
                                                                     else ", ale zatrzymanie nie zostało potwierdzone."))
        text = server.deliver("\n\n".join(parts), "run")
        self.ledger.record_run(identity.user, {"kind": kind, "tool": "run", "pool": RUN_POOL, "job": job, "seconds": round(billable, 2),
                                               "exit": code, "result_bytes": size, "programs": self._programs_in(command)})
        outcome = server.run_outcome(kind, text, exitCode=code, durationMs=int(elapsed * 1000), bytes=size, truncated=bool(stdout_path),
                                     stdoutPath=stdout_path or None, resultsDir=virtual if keep_results else None, files=listed, job=job)
        return Outcome(outcome[0], kind in ("error", "blocked"), outcome[1])

    def _programs_in(self, command: str) -> list[str]:
        """Zwraca nazwy programów katalogu użytych w poleceniu; treść polecenia nie trafia do rozliczenia."""
        server = self.modules.server
        names = set(server.INDEX.full_entries) | set(server.INDEX.aliases)
        words = {os.path.basename(word) for word in re.split(r"[\s;&|()<>`'\"$]+", command) if word}
        return sorted(words & names)[:20]

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
