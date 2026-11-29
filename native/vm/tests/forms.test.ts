// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { ManualClock } from "../../core/testing.ts";
import { tools } from "../index.ts";
import { POOLS } from "../names.ts";
import { loadState } from "../state.ts";
import { commandOf, createVmHarness, temporaryDirectory, writeTree } from "./helpers.ts";
import type { VmHarness } from "./helpers.ts";

let harness: VmHarness;
afterEach(async () => {
  await harness?.executor.shutdown();
  harness?.cleanup();
});

const QUIET = { DANACO_TOOLS_VM_SKILL_GUARD: "0" };

function registry(): Record<string, { form: string; pool: string; vmSession: string; profile: string }> {
  return JSON.parse(readFileSync(join(harness.sessionDir, "native", "vm", "sessions.json"), "utf8")) as Record<string, { form: string; pool: string; vmSession: string; profile: string }>;
}

async function stopAll(tool: string, input: Record<string, unknown> = {}): Promise<{ text: string; isError: boolean }> {
  const plan = await harness.call(tool, input);
  return harness.call(tool, { ...input, plan_id: /plan-\d+/.exec(plan.text)?.[0] ?? "" });
}

/** Zdarzenie wyniku z kodem wyjścia i danymi. */
function event(tool: string, input: Record<string, unknown> = {}): ReturnType<VmHarness["channel"]["result"]> {
  return harness.channel.result(harness.executor.submit(tool, input).id);
}

function studioProject(): string {
  const project = temporaryDirectory("danaco-vm-project-");
  writeTree(project, { "a.txt": "alfa" });
  return project;
}

test("pole form jest w schemacie każdego narzędzia Vm* poza VmCatalog", () => {
  for (const tool of tools) {
    const form = tool.inputSchema.properties["form"];
    if (tool.name === "VmCatalog") expect(form).toBeUndefined();
    else expect(form).toMatchObject({ type: "string", enum: ["local", "cloud"] });
  }
});

test("auto wybiera formę lokalną, gdy host obsłuży środowisko, a w przeciwnym razie chmurę", async () => {
  harness = createVmHarness({ env: QUIET });
  await harness.call("VmLinuxExec", { command: "uname" });
  expect(harness.local.of("exec")).toHaveLength(1);
  expect(harness.cloud.requests).toHaveLength(0);
  harness.local.unavailable("brak /dev/kvm");
  await harness.call("VmWindowsExec", { command: "dir" });
  expect(harness.cloud.of("exec")[0]).toMatchObject({ environment: "windows", operation: { command: "dir" } });
  expect(harness.local.of("exec")).toHaveLength(1);
});

test("pole form ma pierwszeństwo przed wartością domyślną, a wartość domyślna local albo cloud nie sprawdza drugiej formy", async () => {
  harness = createVmHarness({ env: { ...QUIET, DANACO_TOOLS_VM_FORM_DEFAULT: "cloud" } });
  await harness.call("VmLinuxExec", { command: "a" });
  expect(harness.cloud.of("exec")).toHaveLength(1);
  expect(harness.local.probes).toEqual([]);
  await harness.call("VmLinuxExec", { command: "b", form: "local" });
  expect(harness.local.of("exec")[0]?.operation.command).toBe("b");
  expect((await harness.call("VmLinuxExec", { command: "c", form: "lokalna" })).state).toBe("rejected");
});

test("rejestr sesji: start zapisuje formę, wywołania bez pola form trafiają do niej, zatrzymanie usuwa wpis", async () => {
  harness = createVmHarness({ env: QUIET });
  const started = await harness.call("VmLinuxStart", { form: "cloud" });
  expect(started.text).toStartWith("gotowa: linux/abcd1234 (cloud) po ");
  expect(started.data).toMatchObject({ form: "cloud" });
  expect(registry()["linux/abcd1234"]).toMatchObject({ form: "cloud", pool: "linux", vmSession: "abcd1234", profile: "" });
  await harness.call("VmLinuxExec", { command: "make" });
  expect(harness.cloud.of("exec").map((request) => request.operation.command)).toEqual(["make"]);
  harness.cloud.on("status", { stdout: JSON.stringify({ gniazda: 2, sesje: [], kolejka: [] }) });
  expect((await harness.call("VmLinuxStatus")).data).toMatchObject({ form: "cloud" });
  const stopped = await stopAll("VmLinuxStop");
  expect(stopped.text).toStartWith("zatrzymano linux/abcd1234");
  expect(harness.cloud.of("stop")).toHaveLength(1);
  expect(registry()).toEqual({});
  await harness.call("VmLinuxExec", { command: "po" });
  expect(harness.local.of("exec").map((request) => request.operation.command)).toEqual(["po"]);
});

test("start tej samej maszyny w drugiej formie jest odrzucany bez wywołania backendu, a zatrzymanie w formie spoza rejestru nie usuwa stanu maszyny", async () => {
  harness = createVmHarness({ env: QUIET });
  await harness.call("VmLinuxStart", { ttl_min: 30 });
  expect(registry()["linux/abcd1234"]?.form).toBe("local");
  const refused = await harness.call("VmLinuxStart", { form: "cloud" });
  expect(refused.text).toBe('ERR form_conflict: Maszyna linux/abcd1234 działa w formie local. Zatrzymaj ją narzędziem VmLinuxStop z form="local" albo podaj inną vm_session.');
  expect(harness.cloud.of("start")).toHaveLength(0);
  expect(registry()["linux/abcd1234"]?.form).toBe("local");
  expect(loadState({ session: { area: () => join(harness.sessionDir, "native", "vm") } } as never).machines["linux/abcd1234"]?.ttlMin).toBe(30);
  await harness.call("VmLinuxStart", { form: "cloud", vm_session: "druga" });
  expect(registry()["linux/druga"]?.form).toBe("cloud");
  expect(Object.keys(loadState({ session: { area: () => join(harness.sessionDir, "native", "vm") } } as never).machines).sort()).toEqual(["linux/abcd1234", "linux/druga"]);
  await stopAll("VmLinuxStop", { form: "cloud" });
  expect(harness.cloud.of("stop")).toHaveLength(1);
  expect(registry()["linux/abcd1234"]?.form).toBe("local");
  expect(Object.keys(loadState({ session: { area: () => join(harness.sessionDir, "native", "vm") } } as never).machines).sort()).toEqual(["linux/abcd1234", "linux/druga"]);
  await harness.call("VmLinuxExec", { command: "ls" });
  expect(harness.local.of("exec")).toHaveLength(1);
});

test("forma niedostępna: powody, stan drugiej formy i kod niedostępności bez wywołania backendu", async () => {
  harness = createVmHarness({ env: QUIET });
  harness.local.unavailable("brak /dev/kvm", "za mało pamięci: 2048 MB z 16384 MB");
  const receipt = harness.executor.submit("VmLinuxExec", { command: "ls", form: "local" });
  const refused = await harness.channel.result(receipt.id);
  expect(refused.text).toBe('forma local niedostępna dla puli linux (pole form):\n- brak /dev/kvm\n- za mało pamięci: 2048 MB z 16384 MB\nforma cloud dostępna: wywołaj VmLinuxExec ponownie z form="cloud"');
  expect(refused.isError).toBe(true);
  expect(refused.exitCode).toBe(69);
  expect(refused.data).toMatchObject({ form: "local", available: false, other: { form: "cloud", available: true, details: { host: "stub-cloud" } } });
  expect(harness.local.requests).toHaveLength(0);
  expect(harness.cloud.requests).toHaveLength(0);
  harness.cloud.unavailable("brak pliku tokenu");
  const both = await harness.call("VmAndroidStatus");
  expect(both.text).toBe("forma cloud niedostępna dla puli android (wartość domyślna):\n- brak pliku tokenu\nforma local również niedostępna:\n- brak /dev/kvm\n- za mało pamięci: 2048 MB z 16384 MB");
  expect(harness.cloud.requests).toHaveLength(0);
});

test("kod niedostępności z ustawień i wyjątek zdolności jako powód", async () => {
  harness = createVmHarness({ env: { ...QUIET, DANACO_TOOLS_VM_UNAVAILABLE_CODE: "75", DANACO_TOOLS_VM_FORM_DEFAULT: "local" } });
  harness.local.capability = async () => {
    throw new Error("odczyt /proc/meminfo nieudany");
  };
  const receipt = harness.executor.submit("VmLinuxStatus", {});
  const refused = await harness.channel.result(receipt.id);
  expect(refused.exitCode).toBe(75);
  expect(refused.text).toStartWith("forma local niedostępna dla puli linux (wartość domyślna):\n- odczyt /proc/meminfo nieudany\nforma cloud dostępna");
});

test("Info podaje stan obu form i formę wywołania bez odmowy, także dla formy niedostępnej", async () => {
  harness = createVmHarness();
  harness.local.unavailable("brak środowiska kontenerów (docker, podman)");
  const info = await harness.call("VmLinuxInfo");
  const lines = info.text.split("\n");
  expect(lines.at(-2)).toBe("formy pracy: local niedostępna: brak środowiska kontenerów (docker, podman); cloud dostępna (host stub-cloud)");
  expect(lines.at(-1)).toBe("forma wywołania: cloud (wartość domyślna)");
  expect(info.data).toMatchObject({ pools: ["linux"], form: "cloud", form_source: "default", forms: [{ form: "local", available: false }, { form: "cloud", available: true }] });
  const forced = await harness.call("VmLinuxInfo", { form: "local" });
  expect(forced.isError).toBe(false);
  expect(forced.text.split("\n").at(-1)).toBe("forma wywołania: local (pole form)");
  expect(harness.local.requests).toHaveLength(0);
  expect((await harness.call("VmLinuxInfo", { section: "pułapki" })).text).toBe("## Pułapki\n\nUwaga na dane.");
});

test("zatrzymanie po bezczynności używa formy sesji z rejestru", async () => {
  const clock = new ManualClock();
  harness = createVmHarness({ clock, env: QUIET });
  await harness.call("VmLinuxStart", { form: "cloud", ttl_min: 1 });
  expect(harness.executor.deferred()[0]).toMatchObject({ tool: "VmLinuxStop", input: { idle_stop: true } });
  clock.advance(60_000);
  const stopped = await harness.channel.next((event) => event.type === "result" && event.text.startsWith("samoczynnie zatrzymano"));
  expect(stopped.text).toBe("samoczynnie zatrzymano linux/abcd1234 (bezczynność ponad 1 min)");
  expect(harness.cloud.of("stop")).toHaveLength(1);
  expect(harness.local.of("stop")).toHaveLength(0);
  expect(registry()).toEqual({});
});

test("tor zapasowy zatrzymuje sesję po limicie w jej formie, nawet gdy bieżące wywołanie ma inną formę", async () => {
  const clock = new ManualClock();
  harness = createVmHarness({ clock, env: { ...QUIET, DANACO_TOOLS_CORE_DEFERRED_MAX: "1" } });
  await harness.call("VmLinuxStart", { ttl_min: 5 });
  const unarmed = await harness.call("VmWindowsStart", { form: "cloud", ttl_min: 1 });
  expect(unarmed.text).toContain("bez zegara (deferred_limit)");
  clock.advance(61_000);
  const other = await harness.call("VmLinuxStatus");
  expect(other.text.split("\n")[0]).toBe("samoczynnie zatrzymano windows/abcd1234 (bezczynność ponad 1 min)");
  expect(harness.cloud.of("stop")[0]).toMatchObject({ environment: "windows" });
  expect(harness.local.of("stop")).toHaveLength(0);
  expect(harness.local.of("status")).toHaveLength(1);
});

test("studio: wpis rejestru idzie za zmianą profilu, a wywołanie bez profilu trafia do jedynego sandboxa", async () => {
  harness = createVmHarness({ env: QUIET });
  const project = temporaryDirectory("danaco-vm-project-");
  writeTree(project, { "a.txt": "alfa" });
  await harness.call("VmDesignStudioStart", { profile: "web", project, form: "cloud" });
  expect(registry()["design-studio/abcd1234/web"]).toMatchObject({ form: "cloud", profile: "web" });
  harness.cloud.on("status", { stdout: JSON.stringify({ sesje: [{ zadanie: "abcd1234", gotowa: true }] }) });
  expect((await harness.call("VmDesignStudioProfile", { profile: "web", new_profile: "video" })).text).toBe("profil zmieniony na video; sesja gotowa");
  expect(Object.keys(registry())).toEqual(["design-studio/abcd1234/video"]);
  await harness.call("VmDesignStudioExec", { command: "ls" });
  expect(harness.cloud.of("exec")[0]).toMatchObject({ environment: "design-studio", operation: { command: "ls" } });
  expect(harness.local.requests).toHaveLength(0);
});

test("studio: sandboxy jednej sesji w obu formach wymagają pola form albo profile, a Info podaje formę domyślną", async () => {
  harness = createVmHarness({ env: QUIET });
  const project = studioProject();
  await harness.call("VmDesignStudioStart", { profile: "web", project, form: "cloud" });
  await harness.call("VmDesignStudioStart", { profile: "3d", project });
  expect(Object.values(registry()).map((entry) => entry.profile + ":" + entry.form)).toEqual(["web:cloud", "3d:local"]);
  const ambiguous = await harness.call("VmDesignStudioExec", { command: "ls" });
  expect(ambiguous.text).toBe("ERR invalid_argument: Sesja maszyny design-studio/abcd1234 ma sandboxy w obu formach pracy (local, cloud). Podaj pole form (local albo cloud) albo profile wskazujący sandbox.");
  expect([...harness.local.of("exec"), ...harness.cloud.of("exec")]).toEqual([]);
  await harness.call("VmDesignStudioExec", { command: "web", profile: "web" });
  await harness.call("VmDesignStudioExec", { command: "3d", profile: "3d" });
  await harness.call("VmDesignStudioExec", { command: "wskazana", form: "cloud" });
  expect(harness.cloud.of("exec").map(commandOf)).toEqual(["web", "wskazana"]);
  expect(harness.local.of("exec").map(commandOf)).toEqual(["3d"]);
  expect((await harness.call("VmDesignStudioInfo", { include_skill: false })).text.split("\n").at(-1)).toBe("forma wywołania: local (wartość domyślna)");
  await stopAll("VmDesignStudioStop", { profile: "web" });
  expect(Object.keys(registry())).toEqual(["design-studio/abcd1234/3d"]);
  await harness.call("VmDesignStudioExec", { command: "jedyny" });
  expect(harness.local.of("exec").map(commandOf).at(-1)).toBe("jedyny");
});

test("studio: kilka sandboxów sesji w jednej formie kieruje wywołanie bez profilu do tej formy", async () => {
  harness = createVmHarness({ env: { ...QUIET, DANACO_TOOLS_VM_FORM_DEFAULT: "local" } });
  const project = studioProject();
  await harness.call("VmDesignStudioStart", { profile: "web", project, form: "cloud" });
  await harness.call("VmDesignStudioStart", { profile: "video", project, form: "cloud" });
  expect((await harness.call("VmDesignStudioPreview")).isError).toBe(false);
  expect(harness.cloud.of("preview")).toMatchObject([{ environment: "design-studio", profile: "", operation: { op: "preview" } }]);
  expect(harness.local.requests).toEqual([]);
});

test("wartość domyślna local: bez sprawdzania chmury, a niedostępność formy lokalnej daje odmowę ze stanem chmury", async () => {
  harness = createVmHarness({ env: { ...QUIET, DANACO_TOOLS_VM_FORM_DEFAULT: "local" } });
  await harness.call("VmWindowsExec", { command: "dir" });
  expect(harness.local.of("exec")).toHaveLength(1);
  expect(harness.cloud.probes).toEqual([]);
  harness.local.unavailable("brak /dev/kvm");
  const refused = await event("VmWindowsExec", { command: "hostname" });
  expect(refused.text).toBe('forma local niedostępna dla puli windows (wartość domyślna):\n- brak /dev/kvm\nforma cloud dostępna: wywołaj VmWindowsExec ponownie z form="cloud"');
  expect(refused.exitCode).toBe(69);
  expect(refused.data).toMatchObject({ exit_code: 69, form: "local", environment: "windows", available: false, reasons: ["brak /dev/kvm"], other: { form: "cloud", environment: "windows", available: true } });
  expect(harness.local.of("exec")).toHaveLength(1);
  expect(harness.cloud.requests).toEqual([]);
});

test("wartość domyślna auto, nierozpoznana albo pusta wybiera formę lokalną po jednym sprawdzeniu zdolności", async () => {
  for (const [index, value] of ["auto", "AUTO", "chmura", ""].entries()) {
    if (index > 0) {
      await harness.executor.shutdown();
      harness.cleanup();
    }
    harness = createVmHarness({ env: { ...QUIET, DANACO_TOOLS_VM_FORM_DEFAULT: value } });
    await harness.call("VmLinuxExec", { command: "uname" });
    expect({ value, local: harness.local.of("exec").length, probes: harness.local.probes, cloud: harness.cloud.probes }).toEqual({ value, local: 1, probes: ["linux"], cloud: [] });
  }
});

test("auto przy niedostępnej formie lokalnej wybiera chmurę, a obie niedostępne dają odmowę z powodami obu form", async () => {
  harness = createVmHarness({ env: QUIET });
  harness.local.unavailable("brak środowiska kontenerów (docker, podman)");
  await harness.call("VmAndroidUi");
  expect(harness.cloud.of("ui")).toHaveLength(1);
  harness.cloud.unavailable();
  const both = await event("VmAndroidUi");
  expect(both.text).toBe("forma cloud niedostępna dla puli android (wartość domyślna):\n- backend nie podał powodu\nforma local również niedostępna:\n- brak środowiska kontenerów (docker, podman)");
  expect(both.isError).toBe(true);
  expect(both.exitCode).toBe(69);
  expect(both.data).toMatchObject({ form: "cloud", available: false, reasons: [], other: { form: "local", available: false, reasons: ["brak środowiska kontenerów (docker, podman)"] } });
  expect(harness.cloud.of("ui")).toHaveLength(1);
  expect(harness.local.requests).toEqual([]);
});

test("forma z rejestru ma pierwszeństwo przed wartością domyślną tylko dla swojej sesji maszyny, a jej niedostępność wskazuje źródło", async () => {
  harness = createVmHarness({ env: { ...QUIET, DANACO_TOOLS_VM_FORM_DEFAULT: "local" } });
  await harness.call("VmAndroidStart", { form: "cloud" });
  await harness.call("VmAndroidUi");
  await harness.call("VmAndroidUi", { vm_session: "inna" });
  await harness.call("VmAndroidUi", { form: "local" });
  expect(harness.cloud.of("ui").map((request) => request.vmSession)).toEqual(["abcd1234"]);
  expect(harness.local.of("ui").map((request) => request.vmSession)).toEqual(["inna", "abcd1234"]);
  harness.cloud.unavailable("limit konta wyczerpany");
  const refused = await event("VmAndroidUi");
  expect(refused.text).toBe('forma cloud niedostępna dla puli android (rejestr sesji):\n- limit konta wyczerpany\nforma local dostępna: wywołaj VmAndroidUi ponownie z form="local"');
  const info = (await harness.call("VmAndroidInfo", { include_skill: false })).text.split("\n");
  expect(info.slice(-2)).toEqual(["formy pracy: local dostępna (host stub-local); cloud niedostępna: limit konta wyczerpany", "forma wywołania: cloud (rejestr sesji)"]);
  expect(harness.cloud.of("ui")).toHaveLength(1);
});

test("nieudany start nie zapisuje formy, a nieudane zatrzymanie zostawia wpis rejestru", async () => {
  harness = createVmHarness({ env: { ...QUIET, DANACO_TOOLS_VM_FORM_DEFAULT: "cloud" } });
  harness.cloud.on("start", { code: 1, stderr: "brak wolnego gniazda" });
  expect((await harness.call("VmLinuxStart")).isError).toBe(true);
  expect(existsSync(join(harness.sessionDir, "native", "vm", "sessions.json"))).toBe(false);
  await harness.call("VmLinuxStart", { form: "local" });
  harness.local.on("stop", { code: 1, stderr: "zatrzymanie przerwane" });
  const failed = await stopAll("VmLinuxStop");
  expect(failed.isError).toBe(true);
  expect(failed.text).toContain("maszyna NIE została zatrzymana");
  expect(registry()["linux/abcd1234"]?.form).toBe("local");
  await harness.call("VmLinuxExec", { command: "po" });
  expect(harness.local.of("exec").map(commandOf).at(-1)).toBe("po");
  expect(harness.cloud.of("exec")).toEqual([]);
});

test("rejestr sesji: nazwa pliku z ustawień, a wpisy uszkodzone i plik nieczytelny są pomijane", async () => {
  harness = createVmHarness({ env: { ...QUIET, DANACO_TOOLS_VM_SESSIONS_FILE: "formy.json" } });
  await harness.call("VmLinuxStart", { form: "cloud" });
  const area = join(harness.sessionDir, "native", "vm");
  const path = join(area, "formy.json");
  expect(JSON.parse(readFileSync(path, "utf8"))).toMatchObject({ "linux/abcd1234": { form: "cloud", pool: "linux", vmSession: "abcd1234", profile: "" } });
  expect(existsSync(join(area, "sessions.json"))).toBe(false);
  const entry = { vmSession: "abcd1234", profile: "", startedAt: 1 };
  writeFileSync(path, JSON.stringify({ "linux/abcd1234": { ...entry, form: "chmura", pool: "linux" }, "windows/abcd1234": { ...entry, form: "cloud", pool: "windows" }, "android/abcd1234": { form: "cloud", pool: "android" } }));
  await harness.call("VmLinuxExec", { command: "a" });
  await harness.call("VmWindowsExec", { command: "b" });
  await harness.call("VmAndroidExec", { command: "c" });
  expect(harness.cloud.of("exec").map(commandOf)).toEqual(["b"]);
  expect(harness.local.of("exec").map(commandOf)).toEqual(["a", "c"]);
  for (const [index, content] of ["{zepsuty", "[]", "null"].entries()) {
    writeFileSync(path, content);
    await harness.call("VmWindowsExec", { command: "plik" + index });
  }
  expect(harness.local.of("exec").map(commandOf).slice(2)).toEqual(["plik0", "plik1", "plik2"]);
});

test("VmCatalog: stan obu form każdego środowiska z nazwą środowiska w danych, wyjątek zdolności jako powód, bez wywołania backendu", async () => {
  harness = createVmHarness();
  harness.cloud.capability = async () => {
    throw new Error("połączenie z chmurą maszyn odrzucone");
  };
  const catalog = await harness.call("VmCatalog");
  expect(catalog.text.split("\n").slice(-4)).toEqual(POOLS.map((pool) => "formy " + pool + ": local dostępna (host stub-local); cloud niedostępna: połączenie z chmurą maszyn odrzucone"));
  const forms = (catalog.data as { forms: Record<string, unknown>[] }).forms;
  expect(forms.map((item) => item["environment"] + "/" + item["form"] + "/" + item["available"])).toEqual(POOLS.flatMap((pool) => [pool + "/local/true", pool + "/cloud/false"]));
  expect(harness.local.probes).toEqual([...POOLS]);
  expect(harness.local.requests).toEqual([]);
  const described = await harness.call("VmCatalog", { pools: ["linux", "design-studio"], include_skill: false });
  expect((described.data as { forms: Record<string, unknown>[] }).forms.map((item) => item["environment"] + "/" + item["form"])).toEqual(["linux/local", "linux/cloud", "design-studio/local", "design-studio/cloud"]);
});

test("Info: dane obu form z nazwą środowiska, a forma wybrana przez auto jest sprawdzana raz", async () => {
  harness = createVmHarness();
  const info = await harness.call("VmWindowsInfo", { include_skill: false });
  expect(info.data).toMatchObject({
    form: "local",
    form_source: "default",
    forms: [
      { form: "local", environment: "windows", available: true, reasons: [], details: { host: "stub-local" } },
      { form: "cloud", environment: "windows", available: true, reasons: [], details: { host: "stub-cloud" } },
    ],
  });
  expect(harness.local.probes).toEqual(["windows"]);
  expect(harness.cloud.probes).toEqual(["windows"]);
  expect([...harness.local.requests, ...harness.cloud.requests]).toEqual([]);
});
