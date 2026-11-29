// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { createHash } from "node:crypto";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { createCloudBackend } from "../cloud/backend.ts";
import { cloudDirectory, CloudServer, removeCloudDirectories } from "./cloud-server.ts";
import { createVmHarness, packBytes, samplePng, StubBackend, writeTree } from "./helpers.ts";
import type { VmHarness } from "./helpers.ts";

let harness: VmHarness | undefined;
const servers: CloudServer[] = [];

afterEach(async () => {
  await harness?.executor.shutdown();
  harness?.cleanup();
  harness = undefined;
  for (const server of servers.splice(0)) server.stop();
  removeCloudDirectories();
});

const SESSION = "abcd1234";
const STATE = { strefa: "linux", gniazda: 2, wolne_gb: 80, sesje: [{ zadanie: SESSION, gotowa: true, gniazdo: 1, trwa_s: 30 }], kolejka: [] };

/** Narzędzia z wbudowanym backendem chmury na gniazdach uniksowych w `$TMPDIR` i formą lokalną niedostępną. */
function cloudHarness(): { linux: CloudServer; studio: CloudServer; local: StubBackend } {
  const directory = cloudDirectory();
  const linux = new CloudServer({ unix: join(directory, "linux.sock") });
  const studio = new CloudServer({ unix: join(directory, "studio.sock") });
  servers.push(linux, studio);
  const local = new StubBackend("local").unavailable("brak /dev/kvm");
  harness = createVmHarness({
    env: { DANACO_VM_CLOUD_LINUX_ENDPOINT: linux.endpoint, DANACO_VM_CLOUD_DESIGN_STUDIO_ENDPOINT: studio.endpoint, DANACO_VM_CLOUD_WINDOWS_ENDPOINT: "unix://" + join(directory, "brak.sock") },
    services: { vm_backends: { local, cloud: createCloudBackend() } },
  });
  return { linux, studio, local };
}

function call(tool: string, input: Record<string, unknown> = {}): ReturnType<VmHarness["call"]> {
  return (harness as VmHarness).call(tool, input);
}

test("cykl pracy linux w formie cloud przez narzędzia: start, polecenie, stan, wysyłka, pobranie i zatrzymanie z planem", async () => {
  const { linux, local } = cloudHarness();
  linux.on("start", { frames: [{ typ: "postep", tekst: "W kolejce: pozycja 1" }], wynik: { gniazdo: 1, katalog_pracy: "/home/danaco/praca" } });
  linux.on("stan", { wynik: STATE });
  const digest = createHash("sha256").update("gotowe").digest("hex");
  const answers: Record<string, string> = { find: "wynik.txt\t6\t1700000000.0\n", sha256sum: digest + "  ./wynik.txt\n", echo: "hej\n" };
  linux.on("polecenie", (header) => ({ frames: [{ typ: "wyjscie", tekst: answers[String(header["polecenie"]).split(" ")[0] ?? ""] ?? "" }], wynik: { kod: 0, czas_s: 0.1 } }));
  linux.on("przeslij", { wynik: { plikow: 1 } });
  const results = cloudDirectory();
  writeTree(results, { "wynik.txt": "gotowe" });
  const archive = await packBytes(results, { maxBytes: 1000, maxFiles: 10 });
  linux.on("pobierz", { data: [archive.data], wynik: { plikow: 1, bajtow: 6 } });
  linux.on("koniec", { wynik: { zakonczono: true, gniazdo: 1 } });
  await call("VmLinuxInfo");
  const started = await call("VmLinuxStart", { form: "cloud" });
  expect(started.text).toStartWith("gotowa: linux/abcd1234 (cloud) po ");
  expect(started.text).toContain("gniazdo 1, katalog pracy /home/danaco/praca");
  expect(linux.of("start")[0]?.header).toEqual({ strefa: "linux", zadanie: SESSION, op: "start", tryb: "praca", czekaj_s: 21600, profil: "" });
  const exec = await call("VmLinuxExec", { command: "echo hej" });
  expect(exec.text).toMatch(/^OK 0 .+\nhej$/);
  expect(linux.of("polecenie")[0]?.header).toMatchObject({ op: "polecenie", polecenie: "echo hej", czas_s: 1800, pulpit: false });
  const status = await call("VmLinuxStatus");
  expect(status.text).toContain("sesja abcd1234: gotowa, gniazdo 1");
  expect(status.data).toMatchObject({ form: "cloud" });
  const source = cloudDirectory();
  writeTree(source, { "plan.txt": "plan" });
  expect((await call("VmLinuxUpload", { source_dir: source })).text).toStartWith("wysłano 1 plików");
  const target = cloudDirectory();
  const got = await call("VmLinuxGet", { paths: ["wynik.txt"], target_dir: target });
  expect(got.text).toStartWith("pobrano 1 plików");
  expect(readFileSync(join(target, "wynik.txt"), "utf8")).toBe("gotowe");
  const plan = await call("VmLinuxStop");
  const planId = String((plan.data as { plan_id: string }).plan_id);
  expect(plan.text).toContain("niepobrane pliki: 0 z 1");
  const stopped = await call("VmLinuxStop", { plan_id: planId });
  expect(stopped.text).toStartWith("zatrzymano linux/abcd1234");
  expect(linux.of("koniec")[0]?.header).toEqual({ strefa: "linux", zadanie: SESSION, op: "koniec", wymus: false, gniazdo: 0 });
  expect(local.requests).toHaveLength(0);
  const billing = readFileSync(join((harness as VmHarness).sessionDir, "native", "vm", "cloud-billing.jsonl"), "utf8").trim().split("\n").map((row) => JSON.parse(row) as { operacja: string });
  expect(billing.map((entry) => entry.operacja)).toContain("start");
});

test("bez pola form wartość auto wybiera chmurę, gdy forma lokalna jest niedostępna; studio startuje w strefie profilu", async () => {
  const { studio } = cloudHarness();
  studio.on("strefy", { wynik: { "design-studio-3d": { strefa: "design-studio-3d", gniazda: 2, profile: ["3d", "animacja"], sesje: [{ zadanie: SESSION, gniazdo: 1, gotowa: true }], kolejka: [] } } });
  const png = samplePng(3, 2);
  studio.on("ekran", { data: [png], wynik: { bajtow: png.byteLength } });
  const project = cloudDirectory();
  await call("VmDesignStudioInfo");
  const started = await call("VmDesignStudioStart", { profile: "3d", project });
  expect(started.text).toStartWith("gotowa: design-studio/abcd1234 (cloud)");
  expect(studio.of("start")[0]?.header).toEqual({ strefa: "design-studio-3d", zadanie: SESSION, op: "start", tryb: "praca", czekaj_s: 21600, profil: "3d", projekt: project });
  const shot = await call("VmDesignStudioScreenshot", { profile: "3d" });
  expect(shot.text).toMatch(/^zrzut: .+\.png 3x2 [0-9a-f]{12}$/);
  const path = String((shot.data as { path: string }).path);
  expect(existsSync(path)).toBe(true);
  expect(studio.of("ekran")[0]?.header).toEqual({ strefa: "design-studio-3d", zadanie: SESSION, op: "ekran" });
});

test("forma cloud niedostępna dla środowiska: odmowa z powodem i stanem formy lokalnej, bez połączenia", async () => {
  cloudHarness();
  await call("VmWindowsInfo");
  const refused = await call("VmWindowsStatus", { form: "cloud" });
  expect(refused.isError).toBe(true);
  expect(refused.text).toMatch(/^forma cloud niedostępna dla puli windows \(pole form\):\n- brak gniazda .*brak\.sock \(DANACO_VM_CLOUD_WINDOWS_ENDPOINT\)\nforma local również niedostępna:\n- brak \/dev\/kvm$/);
  const info = await call("VmLinuxInfo");
  expect(info.text).toContain("cloud dostępna (połączenie unix://");
});
