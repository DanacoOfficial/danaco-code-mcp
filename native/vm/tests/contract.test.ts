// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { expect, test } from "bun:test";
import type { SpawnOutcome, ToolContext } from "../../core/index.ts";
import { ManualClock } from "../../core/testing.ts";
import { createBackends, FORMS, isForm, otherForm } from "../backend.ts";
import type { BackendCall } from "../backend.ts";
import { COMMON_PREFIX, CLOUD_PREFIX, LOCAL_PREFIX, readBranch } from "../branches.ts";
import { LOCAL_STACKS } from "../local/stacks.ts";
import type { ContainerRuntime } from "../local/stack.ts";
import { readLocalSettings } from "../local/settings.ts";
import { vncInput, vncScreenshot } from "../local/vnc.ts";
import { POOLS } from "../names.ts";
import { readVmSettings } from "../settings.ts";

const settings = readVmSettings({});
const context = {} as ToolContext;

function backendCall(environment: (typeof POOLS)[number]): BackendCall {
  return { request: { environment, vmSession: "s", profile: "", timeoutS: 1, operation: { op: "status" } }, context, settings, progress: () => undefined };
}

test("gałęzie konfiguracji: przedrostki form i odczyt wartości liczbowych, logicznych i tekstowych", () => {
  expect([COMMON_PREFIX, LOCAL_PREFIX, CLOUD_PREFIX]).toEqual(["DANACO_TOOLS_VM_", "DANACO_VM_LOCAL_", "DANACO_VM_CLOUD_"]);
  const defaults = { PORT: 7000, TLS: true, ADDRESS: "unix:///run/danaco-vm-broker/api.sock" } as const;
  expect(readBranch({}, CLOUD_PREFIX, defaults)).toEqual(defaults);
  expect(readBranch({ DANACO_VM_CLOUD_PORT: "7443", DANACO_VM_CLOUD_TLS: "nie", DANACO_VM_CLOUD_ADDRESS: " tls://vm.example:7443 " }, CLOUD_PREFIX, defaults)).toEqual({ PORT: 7443, TLS: false, ADDRESS: "tls://vm.example:7443" });
  expect(readBranch({ DANACO_VM_CLOUD_PORT: "x", DANACO_VM_CLOUD_TLS: "być może" }, CLOUD_PREFIX, defaults)).toMatchObject({ PORT: 7000, TLS: true });
});

test("formy: wykaz, rozpoznanie i forma przeciwna", () => {
  expect(FORMS).toEqual(["local", "cloud"]);
  expect(isForm("cloud")).toBe(true);
  expect(isForm("auto")).toBe(false);
  expect(otherForm("local")).toBe("cloud");
  expect(otherForm("cloud")).toBe("local");
});

test("backendy wbudowane: forma lokalna ma backend lokalny, a backend chmury tej rewizji zgłasza niedostępność z kodem niedostępności", async () => {
  const backends = createBackends();
  expect(FORMS.map((form) => backends[form].form)).toEqual(["local", "cloud"]);
  const capability = await backends.cloud.capability("linux", context, settings);
  expect(capability).toEqual({ form: "cloud", environment: "linux", available: false, reasons: ["cloud backend not built into this revision"], details: {} });
  expect(await backends.cloud.execute(backendCall("linux"))).toEqual({ code: 69, stdout: "", stderr: "cloud backend not built into this revision", timedOut: false, durationMs: 0 });
});

test("stosy formy lokalnej obejmują cztery środowiska; linux i windows wymagają KVM i programów SSH hosta", async () => {
  expect(Object.keys(LOCAL_STACKS)).toEqual([...POOLS]);
  for (const pool of POOLS) expect(LOCAL_STACKS[pool].environment).toBe(pool);
  expect(LOCAL_STACKS.linux.requirements({})).toEqual({ kvm: true, cpus: 2, memoryMb: 2048, diskGb: 20, programs: ["ssh", "ssh-keygen"] });
  expect(LOCAL_STACKS.windows.requirements({ DANACO_VM_LOCAL_SSH_PROGRAM: "/opt/ssh", DANACO_VM_LOCAL_WINDOWS_MIN_DISK_GB: "90" })).toEqual({ kvm: true, cpus: 2, memoryMb: 4096, diskGb: 90, programs: ["/opt/ssh", "ssh-keygen"] });
  const runtime: ContainerRuntime = { kind: "docker", program: "/usr/bin/docker", run: () => Promise.reject(new Error("bez procesów w teście")) as Promise<SpawnOutcome> };
  const host = { cpus: 4, memoryMb: 8192, diskFreeGb: 100, kvm: true, programs: {} };
  for (const pool of ["android", "design-studio"] as const) {
    const local = { call: backendCall(pool), runtime, host, stateDir: "/nie/ma", signal: new AbortController().signal, settings: readLocalSettings({}) };
    const result = await LOCAL_STACKS[pool].execute(local);
    expect(result.code).toBe(69);
    expect(result.stderr).toBe(pool + " local stack not built into this revision");
  }
});

test("klient VNC tej rewizji zgłasza niedostępność zrzutu i akcji", async () => {
  const target = { host: "127.0.0.1", port: 5901, password: "", timeoutMs: 1000, clock: new ManualClock(), signal: new AbortController().signal };
  expect(await vncScreenshot(target)).toEqual({ ok: false, reason: "VNC client not built into this revision (127.0.0.1:5901)" });
  expect(await vncInput(target, [{ action: "move", x: 1, y: 2 }])).toEqual({ ok: false, done: 0, reason: "VNC client not built into this revision (127.0.0.1:5901, 1)" });
});
