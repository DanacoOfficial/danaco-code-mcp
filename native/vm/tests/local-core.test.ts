// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { createHash } from "node:crypto";
import { chmodSync, writeFileSync } from "node:fs";
import { availableParallelism } from "node:os";
import { join } from "node:path";
import { containerName, execInContainer, labelArguments, labelMap, publishArguments, templateName } from "../local/containers.ts";
import { jsonResult, waitUntil } from "../local/machine.ts";
import { allocate, requirementReasons } from "../local/host.ts";
import type { HostMeasure } from "../local/host.ts";
import { runtimeOrder } from "../local/runtime.ts";
import { argumentsOf, filled, readLocalSettings, settingsOf, signalOf, storageRoot } from "../local/settings.ts";
import type { LocalStack } from "../local/stack.ts";
import { LOCAL_STACKS } from "../local/stacks.ts";
import { createLocalBackend } from "../local/backend.ts";
import { createVmHarness, StubBackend, temporaryDirectory } from "./helpers.ts";
import type { VmHarness } from "./helpers.ts";
import { localHarness } from "./local-helpers.ts";
import type { LocalHarness } from "./local-helpers.ts";

const settings = readLocalSettings({});
let current: LocalHarness | null = null;
let vm: VmHarness | null = null;

afterEach(async () => {
  await current?.close();
  current = null;
  await vm?.executor.shutdown();
  vm?.cleanup();
  vm = null;
});

function missingPath(name: string): string {
  return join(temporaryDirectory("danaco-vm-missing-"), name);
}

test("ustawienia rdzenia: katalog stanu z XDG albo HOME, pola wartości i argumenty z ustawień", () => {
  expect(storageRoot({ HOME: "/home/a" }, settings)).toBe("/home/a/.local/share/danaco-code/vm");
  expect(storageRoot({ HOME: "/home/a", XDG_DATA_HOME: "/dane" }, settings)).toBe("/dane/danaco-code/vm");
  expect(storageRoot({}, readLocalSettings({ DANACO_VM_LOCAL_STORAGE_DIR: "/srv/vm" }))).toBe("/srv/vm");
  expect(filled("{uid}:{gid} {brak}", { uid: 10, gid: 20 })).toBe("10:20 {brak}");
  expect(argumentsOf("  --group-add {kvm_gid}\t--x ", { kvm_gid: 991 })).toEqual(["--group-add", "991", "--x"]);
  expect(readLocalSettings({ DANACO_VM_LOCAL_SLOTS: "3", DANACO_VM_LOCAL_CPU_SHARE_PCT: "-1" })).toMatchObject({ SLOTS: 3, CPU_SHARE_PCT: 75 });
  const task = new AbortController().signal;
  const call = { context: { env: { DANACO_VM_LOCAL_SLOTS: "5" }, signal: task } } as unknown as Parameters<typeof settingsOf>[0]["call"];
  expect(settingsOf({ call }).SLOTS).toBe(5);
  expect(settingsOf({ call, settings }).SLOTS).toBe(2);
  expect(signalOf({ call })).toBe(task);
});

test("kolejność środowisk kontenerów: auto według RUNTIME_ORDER, wskazany rodzaj, wartość nieznana jak auto", () => {
  expect(runtimeOrder(settings)).toEqual(["docker", "podman"]);
  expect(runtimeOrder(readLocalSettings({ DANACO_VM_LOCAL_RUNTIME: "Podman" }))).toEqual(["podman"]);
  expect(runtimeOrder(readLocalSettings({ DANACO_VM_LOCAL_RUNTIME: "lxc", DANACO_VM_LOCAL_RUNTIME_ORDER: "podman docker" }))).toEqual(["podman", "docker"]);
  expect(runtimeOrder(readLocalSettings({ DANACO_VM_LOCAL_RUNTIME_ORDER: "nerdctl" }))).toEqual(["docker", "podman"]);
});

test("nazwy kontenerów, etykiety pl.danaco.vm.* i porty efemeryczne wyłącznie na adresie pętli zwrotnej", () => {
  const state = "/home/ala/.local/share/danaco-code/vm/linux";
  const hash = createHash("sha256").update(state).digest("hex").slice(0, 8);
  expect(containerName(settings, { environment: "linux", vmSession: "abcd1234", profile: "" }, state)).toBe("danaco-vm-linux-" + hash + "-abcd1234");
  expect(containerName(settings, { environment: "design-studio", vmSession: "s1", profile: "3d" }, state)).toBe("danaco-vm-design-studio-" + hash + "-s1-3d");
  expect(containerName(settings, { environment: "linux", vmSession: "Budowa_1", profile: "" }, state)).toMatch(new RegExp("^danaco-vm-linux-" + hash + "-budowa-1-[0-9a-f]{6}$"));
  expect(containerName(settings, { environment: "linux", vmSession: "Budowa_1", profile: "" }, state)).not.toBe(containerName(settings, { environment: "linux", vmSession: "budowa-1", profile: "" }, state));
  expect(containerName(settings, { environment: "linux", vmSession: "ąę", profile: "" }, state)).toMatch(new RegExp("^danaco-vm-linux-" + hash + "-[0-9a-f]{6}$"));
  expect(containerName(settings, { environment: "linux", vmSession: "build", profile: "" }, "/home/ola/.local/share/danaco-code/vm/linux")).not.toBe(containerName(settings, { environment: "linux", vmSession: "build", profile: "" }, state));
  expect(templateName(settings, "windows", state)).toBe("danaco-vm-windows-" + hash + "-template");
  expect(labelArguments(labelMap(settings, { form: "local", session: "s1" }))).toEqual(["--label", "pl.danaco.vm.form=local", "--label", "pl.danaco.vm.session=s1"]);
  expect(publishArguments(settings, ["22", "3389/udp"])).toEqual(["-p", "127.0.0.1::22", "-p", "127.0.0.1::3389/udp"]);
});

test("przydział zasobów udziałami hosta w granicach stosu i powody niedostępności hosta", () => {
  const host = { cpus: 32, memoryMb: 131072, diskFreeGb: 300, kvm: true, programs: {} };
  const bounds = { minCpus: 2, maxCpus: 16, minMemoryMb: 2048, maxMemoryMb: 16384 };
  expect(allocate(host, settings, bounds)).toEqual({ cpus: 16, memoryMb: 16384 });
  expect(allocate({ ...host, cpus: 4, memoryMb: 6000 }, settings, bounds)).toEqual({ cpus: 3, memoryMb: 3000 });
  expect(allocate({ ...host, cpus: 1, memoryMb: 1000 }, settings, bounds)).toEqual({ cpus: 2, memoryMb: 2048 });
  const measure: HostMeasure = { host: { cpus: 2, memoryMb: 1024, diskFreeGb: 5, kvm: false, programs: {} }, missing: ["ssh"], kvmProblem: "brak urządzenia /dev/kvm" };
  expect(requirementReasons({ kvm: true, cpus: 4, memoryMb: 2048, diskGb: 20, programs: ["ssh"] }, measure, "/stan/linux")).toEqual([
    "wirtualizacja KVM niedostępna: brak urządzenia /dev/kvm",
    "za mało wątków procesora: host 2, wymagane 4",
    "za mało pamięci: host 1024 MB, wymagane 2048 MB",
    "za mało wolnego miejsca w /stan/linux: 5 GB, wymagane 20 GB",
    "brak programów hosta na PATH: ssh",
  ]);
  expect(requirementReasons({ kvm: false, cpus: 1, memoryMb: 1, diskGb: 0, programs: [] }, { ...measure, missing: [] }, "/stan")).toEqual([]);
});

test("zdolność: host z środowiskiem kontenerów, KVM i programami; próba info zapamiętana, szczegóły hosta w details", async () => {
  const local = (current = localHarness());
  const capability = await local.capability("linux");
  expect(capability).toMatchObject({ form: "local", environment: "linux", available: true, reasons: [] });
  expect(capability.details).toMatchObject({ runtime: "docker (" + join(local.root, "bin", "docker") + ")", cpus: String(availableParallelism()), state_dir: join(local.storage, "linux") });
  await local.capability("windows");
  expect(local.calls().filter((call) => call.args[0] === "info")).toHaveLength(1);
});

test("zdolność: host bez wirtualizacji podaje wszystkie powody, a wykonanie zwraca kod niedostępności bez operacji", async () => {
  const kvm = missingPath("kvm");
  const local = (current = localHarness({
    programs: [],
    env: { DANACO_VM_LOCAL_KVM_DEVICE: kvm, DANACO_VM_LOCAL_LINUX_MIN_CPUS: "100000", DANACO_VM_LOCAL_LINUX_MIN_MEMORY_MB: "999999999", DANACO_VM_LOCAL_LINUX_MIN_DISK_GB: "999999999" },
  }));
  const capability = await local.capability("linux");
  expect(capability.available).toBe(false);
  expect(capability.details).toEqual({});
  expect(capability.reasons).toEqual([
    "środowisko kontenerów docker: brak programu na PATH",
    "środowisko kontenerów podman: brak programu na PATH",
    "wirtualizacja KVM niedostępna: brak urządzenia " + kvm,
    "za mało wątków procesora: host " + availableParallelism() + ", wymagane 100000",
    expect.stringMatching(/^za mało pamięci: host \d+ MB, wymagane 999999999 MB$/),
    expect.stringMatching(new RegExp("^za mało wolnego miejsca w " + join(local.storage, "linux") + ": [0-9.]+ GB, wymagane 999999999 GB$")),
    "brak programów hosta na PATH: ssh, ssh-keygen, scp",
  ]);
  const result = await local.run("linux", { op: "status" });
  expect(result.code).toBe(69);
  expect(result.stderr).toStartWith("forma local niedostępna dla puli linux: środowisko kontenerów docker: brak programu na PATH; ");
});

test("zdolność: niedziałające środowisko kontenerów, KVM bez prawa zapisu i wybór podman przy auto, gdy docker nie istnieje", async () => {
  let local = (current = localHarness({ env: { DANACO_VM_LOCAL_RUNTIME: "docker" } }));
  local.mark("info-fail");
  chmodSync(local.kvm, 0o400);
  const broken = await local.capability("windows");
  expect(broken.reasons).toEqual(["środowisko kontenerów docker (" + join(local.root, "bin", "docker") + " info): Cannot connect to the Docker daemon at unix:///var/run/docker.sock. Is the docker daemon running?"]);
  await local.close();
  local = current = localHarness({ programs: ["docker", "ssh", "scp", "ssh-keygen"] });
  chmodSync(local.kvm, 0o400);
  expect((await local.capability("linux")).reasons).toEqual([]);
  await local.close();
  local = current = localHarness({ programs: ["podman", "ssh", "scp", "ssh-keygen"] });
  chmodSync(local.kvm, 0o400);
  expect((await local.capability("linux")).reasons).toEqual(["wirtualizacja KVM niedostępna: brak dostępu do " + local.kvm + " (odczyt i zapis, EACCES)"]);
  chmodSync(local.kvm, 0o660);
  expect((await local.capability("linux")).details["runtime"]).toBe("podman (" + join(local.root, "bin", "podman") + ")");
});

test("limit operacji przerywa stos z kodem TIMEOUT_CODE, a błąd stosu jest wynikiem z kodem ERROR_CODE", async () => {
  const signals: AbortSignal[] = [];
  const hanging: LocalStack = {
    environment: "linux",
    requirements: () => ({ kvm: false, cpus: 0, memoryMb: 0, diskGb: 0, programs: [] }),
    execute: (local) => {
      signals.push(signalOf(local));
      return new Promise(() => undefined);
    },
  };
  const failing: LocalStack = { ...hanging, environment: "windows", execute: async () => Promise.reject(new Error("stos zepsuty")) };
  const local = (current = localHarness({ stacks: { ...LOCAL_STACKS, linux: hanging, windows: failing }, env: { DANACO_VM_LOCAL_ERROR_CODE: "3" } }));
  const limited = await local.run("linux", { op: "status" }, { timeoutS: 0.05 });
  expect(limited).toMatchObject({ code: 124, timedOut: true, stderr: "przekroczony limit operacji 0.05 s", stdout: "" });
  expect(limited.durationMs).toBeGreaterThanOrEqual(40);
  expect(signals[0]?.aborted).toBe(true);
  expect(await local.run("windows", { op: "status" })).toMatchObject({ code: 3, stderr: "stos zepsuty", timedOut: false });
});

test("pomocnicy rdzenia dla stosów: polecenie w kontenerze z danymi wejścia i oczekiwanie zakończone limitem czasu", async () => {
  const helpers: LocalStack = {
    environment: "android",
    requirements: () => ({ kvm: false, cpus: 0, memoryMb: 0, diskGb: 0, programs: [] }),
    execute: async (local) => {
      await local.runtime.run(["run", "-d", "--name", "emulator", "obraz"]);
      const listed = await execInContainer(local, "emulator", ["adb", "devices"]);
      const typed = await execInContainer(local, "emulator", ["adb", "shell", "input"], { stdin: "tekst" });
      const missing = await execInContainer(local, "brak", ["adb"]);
      let checks = 0;
      const waited = await waitUntil(local, { timeoutMs: 30, intervalMs: 10, check: async () => (checks += 1) < 0 });
      return jsonResult({ listed: listed.stdout.trim(), typed: typed.stdout.trim(), missing: missing.exitCode, waited, checks: checks > 1 });
    },
  };
  const local = (current = localHarness({ stacks: { ...LOCAL_STACKS, android: helpers } }));
  const reply = await local.run("android", { op: "status" });
  expect(JSON.parse(reply.stdout)).toEqual({ listed: "exec adb devices", typed: "exec adb shell input < tekst", missing: 1, waited: false, checks: true });
  expect(local.calls().find((call) => call.args.includes("input"))?.args).toEqual(["exec", "-i", "emulator", "adb", "shell", "input"]);
});

test("pula bez sesji: stan z etykiet kontenerów, wolne miejsce katalogu stanu i wykaz pul środowiska", async () => {
  const local = (current = localHarness({ env: { DANACO_VM_LOCAL_SLOTS: "0" } }));
  const status = JSON.parse((await local.run("windows", { op: "status" })).stdout) as Record<string, unknown>;
  expect(status).toMatchObject({ strefa: "windows", forma: "local", gniazda: 1, sesje: [], sesja: null, kolejka: [], maszyny: {}, wzorzec: { jest: false } });
  expect(typeof status["wolne_gb"]).toBe("number");
  expect(local.calls().find((call) => call.args[0] === "ps")?.args).toEqual(["ps", "-a", "-q", "--filter", "label=pl.danaco.vm.environment=windows", "--filter", "label=pl.danaco.vm.root=" + join(local.storage, "windows")]);
});

test("forma auto: host bez wirtualizacji wybiera chmurę, Info podaje powody formy lokalnej, a form=local odmawia z podpowiedzią", async () => {
  const cloud = new StubBackend("cloud");
  cloud.on("status", { stdout: JSON.stringify({ gniazda: 2, sesje: [], kolejka: [] }) });
  const empty = temporaryDirectory("danaco-vm-empty-path-");
  vm = createVmHarness({ env: { PATH: empty, DANACO_VM_LOCAL_KVM_DEVICE: missingPath("kvm") }, services: { vm_backends: { local: createLocalBackend(), cloud } } });
  const info = await vm.call("VmLinuxInfo");
  expect(info.text).toContain("formy pracy: local niedostępna: środowisko kontenerów docker: brak programu na PATH; środowisko kontenerów podman: brak programu na PATH; wirtualizacja KVM niedostępna: brak urządzenia ");
  expect(info.text).toContain("cloud dostępna (host stub-cloud)");
  expect(info.text).toContain("forma wywołania: cloud (wartość domyślna)");
  const status = await vm.call("VmLinuxStatus");
  expect(status.isError).toBe(false);
  expect(cloud.of("status")).toHaveLength(1);
  const forced = await vm.call("VmLinuxStatus", { form: "local" });
  expect(forced.isError).toBe(true);
  expect(forced.text).toStartWith("forma local niedostępna dla puli linux (pole form):\n- środowisko kontenerów docker: brak programu na PATH\n");
  expect(forced.text).toEndWith('forma cloud dostępna: wywołaj VmLinuxStatus ponownie z form="cloud"');
});

test("forma auto: host z wirtualizacją wybiera formę lokalną i pyta backend lokalny o stan puli", async () => {
  const local = localHarness();
  current = local;
  const cloud = new StubBackend("cloud");
  vm = createVmHarness({ env: { PATH: String(local.harness.env["PATH"]), DANACO_TEST_VM_ROOT: local.root, DANACO_VM_LOCAL_STORAGE_DIR: local.storage, DANACO_VM_LOCAL_KVM_DEVICE: local.kvm }, services: { vm_backends: { local: createLocalBackend(), cloud } } });
  const status = await vm.call("VmWindowsStatus");
  expect(status.text).toContain("gniazda: wolne 2/2");
  expect(cloud.requests).toHaveLength(0);
  writeFileSync(join(local.root, "info-fail"), "");
  expect((await vm.call("VmWindowsStatus")).text).toContain("gniazda: wolne 2/2");
});
