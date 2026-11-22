// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { expect, test } from "bun:test";
import { createBackends, FORMS, isForm, otherForm } from "../backend.ts";
import { COMMON_PREFIX, CLOUD_PREFIX, LOCAL_PREFIX, readBranch } from "../branches.ts";
import { LOCAL_STACKS } from "../local/stacks.ts";
import { POOLS } from "../names.ts";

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

test("stosy formy lokalnej obejmują cztery środowiska, a wymagania wobec hosta pochodzą z ustawień stosu", () => {
  expect(Object.keys(LOCAL_STACKS)).toEqual([...POOLS]);
  for (const pool of POOLS) expect(LOCAL_STACKS[pool].environment).toBe(pool);
  expect(LOCAL_STACKS.linux.requirements({})).toEqual({ kvm: true, cpus: 2, memoryMb: 2048, diskGb: 20, programs: ["ssh", "ssh-keygen", "scp"] });
  expect(LOCAL_STACKS.windows.requirements({ DANACO_VM_LOCAL_SSH_PROGRAM: "/opt/ssh", DANACO_VM_LOCAL_WINDOWS_MIN_DISK_GB: "90" })).toEqual({ kvm: true, cpus: 2, memoryMb: 4096, diskGb: 90, programs: ["/opt/ssh", "ssh-keygen"] });
  expect(LOCAL_STACKS.android.requirements({})).toEqual({ kvm: true, cpus: 4, memoryMb: 4096, diskGb: 24, programs: [] });
  expect(LOCAL_STACKS["design-studio"].requirements({})).toEqual({ kvm: false, cpus: 2, memoryMb: 4096, diskGb: 20, programs: [] });
});
