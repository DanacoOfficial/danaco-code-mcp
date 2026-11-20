// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { ManualClock } from "../../core/testing.ts";
import { tools } from "../index.ts";
import { loadState } from "../state.ts";
import { createVmHarness, temporaryDirectory, writeTree } from "./helpers.ts";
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

test("start w drugiej formie zastępuje wpis rejestru, a zatrzymanie w formie spoza rejestru nie usuwa stanu maszyny", async () => {
  harness = createVmHarness({ env: QUIET });
  await harness.call("VmLinuxStart");
  expect(registry()["linux/abcd1234"]?.form).toBe("local");
  await harness.call("VmLinuxStart", { form: "cloud" });
  expect(registry()["linux/abcd1234"]?.form).toBe("cloud");
  await stopAll("VmLinuxStop", { form: "local" });
  expect(harness.local.of("stop")).toHaveLength(1);
  expect(registry()["linux/abcd1234"]?.form).toBe("cloud");
  expect(Object.keys(loadState({ session: { area: () => join(harness.sessionDir, "native", "vm") } } as never).machines)).toEqual(["linux/abcd1234"]);
  await harness.call("VmLinuxExec", { command: "ls" });
  expect(harness.cloud.of("exec")).toHaveLength(1);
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
