// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { expect, test } from "bun:test";
import type { SpawnOutcome, ToolContext } from "../../core/index.ts";
import { createBackends, FORMS, isForm, otherForm } from "../backend.ts";
import type { BackendCall } from "../backend.ts";
import { COMMON_PREFIX, CLOUD_PREFIX, LOCAL_PREFIX, readBranch } from "../branches.ts";
import { LOCAL_STACKS } from "../local/stacks.ts";
import type { ContainerRuntime } from "../local/stack.ts";
import { readLocalSettings } from "../local/settings.ts";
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

test("backendy wbudowane: każda forma ma własny backend", () => {
  const backends = createBackends();
  expect(FORMS.map((form) => backends[form].form)).toEqual(["local", "cloud"]);
});

test("stosy formy lokalnej obejmują cztery środowiska; linux, windows i android wymagają KVM", async () => {
  expect(Object.keys(LOCAL_STACKS)).toEqual([...POOLS]);
  for (const pool of POOLS) expect(LOCAL_STACKS[pool].environment).toBe(pool);
  expect(LOCAL_STACKS.linux.requirements({})).toEqual({ kvm: true, cpus: 2, memoryMb: 2048, diskGb: 20, programs: ["ssh", "ssh-keygen"] });
  expect(LOCAL_STACKS.windows.requirements({ DANACO_VM_LOCAL_SSH_PROGRAM: "/opt/ssh", DANACO_VM_LOCAL_WINDOWS_MIN_DISK_GB: "90" })).toEqual({ kvm: true, cpus: 2, memoryMb: 4096, diskGb: 90, programs: ["/opt/ssh", "ssh-keygen"] });
  expect(LOCAL_STACKS.android.requirements({})).toEqual({ kvm: true, cpus: 4, memoryMb: 4096, diskGb: 24, programs: [] });
  const runtime: ContainerRuntime = { kind: "docker", program: "/usr/bin/docker", run: () => Promise.reject(new Error("bez procesów w teście")) as Promise<SpawnOutcome> };
  const host = { cpus: 4, memoryMb: 8192, diskFreeGb: 100, kvm: true, programs: {} };
  const local = { call: backendCall("design-studio"), runtime, host, stateDir: "/nie/ma", signal: new AbortController().signal, settings: readLocalSettings({}) };
  const result = await LOCAL_STACKS["design-studio"].execute(local);
  expect(result.code).toBe(69);
  expect(result.stderr).toBe("design-studio local stack not built into this revision");
});
