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
import { ManualClock } from "../../core/testing.ts";
import { commandOf, createVmHarness, hostPath, temporaryDirectory, writeTree } from "./helpers.ts";
import type { VmHarness } from "./helpers.ts";

let harness: VmHarness;
afterEach(async () => {
  await harness?.executor.shutdown();
  harness?.cleanup();
});

const STATE = { strefa: "linux", gniazda: 2, wolne_gb: 120.5, sesje: [{ zadanie: "abcd1234", gotowa: true, gniazdo: 1, trwa_s: 125 }], kolejka: [{ zadanie: "inne", czeka_s: 3 }] };

test("start bez odczytanego skilla jest odrzucany, po Info przechodzi", async () => {
  harness = createVmHarness();
  const refused = await harness.call("VmLinuxStart");
  expect(refused.text).toBe("ERR skill_required: Skill maszyny maszyna-linux nie został odczytany w tej sesji. Najpierw wywołaj VmLinuxInfo.");
  expect((await harness.call("VmLinuxExec", { command: "ls" })).text).toStartWith("ERR skill_required");
  expect(harness.backend.requests).toHaveLength(0);
  await harness.call("VmLinuxInfo");
  harness.backend.on("start", { stdout: "klonowanie wzorca\nrozruch\n\nmaszyna gotowa\nadres 10.0.0.5\n" });
  const started = await harness.call("VmLinuxStart");
  expect(started.text).toBe("gotowa: linux/abcd1234 (local) po 1.2 s\nrozruch\nmaszyna gotowa\nadres 10.0.0.5");
  expect(harness.backend.of("start")[0]).toEqual({ environment: "linux", vmSession: "abcd1234", profile: "", timeoutS: 21900, operation: { op: "start", queueS: 21600, device: "", project: "" } });
});

test("projekt sandboxa studia z plikami chronionymi jest odrzucany przed startem w obu formach, bez wywołania backendu", async () => {
  harness = createVmHarness({ env: { DANACO_TOOLS_VM_SKILL_GUARD: "0" } });
  const project = temporaryDirectory("danaco-vm-project-");
  writeTree(project, { "scena.blend": "BLENDER", ".env": "SEKRET=1\n", "konfiguracja/.env": "SEKRET=2\n" });
  for (const form of ["local", "cloud"]) {
    const refused = await harness.call("VmDesignStudioStart", { form, profile: "graphics", project });
    expect(refused.text).toBe("ERR protected_path: Projekt " + project + " zawiera pliki chronione (.env, konfiguracja/.env), które sandbox widziałby w katalogu projektu. Przenieś pliki chronione poza katalog projektu albo wskaż katalog bez nich.");
  }
  expect(harness.local.requests).toHaveLength(0);
  expect(harness.cloud.requests).toHaveLength(0);
});

test("host bez katalogu wzorców: Info z dokumentacją środowiska spełnia wymóg skilla, a Start i Exec formy lokalnej docierają do backendu", async () => {
  harness = createVmHarness({ env: { DANACO_VM_LOCAL_CATALOG_DIR: "/nie/ma", DANACO_VM_LOCAL_CATALOG_HOST: "host-bez-katalogu" } });
  expect((await harness.call("VmLinuxStart", { form: "local" })).text).toStartWith("ERR skill_required");
  const skipped = await harness.call("VmLinuxInfo", { form: "local", include_skill: false });
  expect(skipped.text).toStartWith("katalog wzorców niedostępny: ");
  expect((await harness.call("VmLinuxStart", { form: "local" })).text).toStartWith("ERR skill_required");
  expect((await harness.call("VmLinuxInfo", { form: "local" })).text).toContain("dokumentacja środowiska linux (local): ");
  harness.backend.on("start", { stdout: "maszyna gotowa\n" });
  expect((await harness.call("VmLinuxStart", { form: "local" })).text).toStartWith("gotowa: linux/abcd1234 (local)");
  await harness.call("VmLinuxExec", { command: "uname -a" });
  expect(harness.backend.of("start")).toHaveLength(1);
  expect(harness.backend.of("exec")).toHaveLength(1);
});

test("gotowość maszyny jest doręczana zdarzeniem, a długi start rejestruje timer i postęp", async () => {
  const clock = new ManualClock();
  harness = createVmHarness({ clock });
  await harness.call("VmLinuxInfo");
  let release: (value: object) => void = () => undefined;
  harness.backend.on("start", (_request, call) => {
    call.progress("pozycja w kolejce 2");
    return new Promise((resolve) => {
      release = resolve;
    });
  });
  const receipt = harness.executor.submit("VmLinuxStart", {});
  expect(receipt.accepted).toBe(true);
  expect(receipt.state).toBe("running");
  for (let turn = 0; turn < 20 && harness.backend.of("start").length === 0; turn += 1) await new Promise((resolve) => setImmediate(resolve));
  clock.advance(60_000);
  expect(harness.channel.of("timer")).toHaveLength(1);
  clock.advance(60_000);
  expect(harness.channel.of("status").at(-1)?.text).toContain("pozycja w kolejce 2");
  release({ stdout: "gotowa" });
  const event = await harness.channel.result(receipt.id);
  expect(event.text).toStartWith("gotowa: linux/abcd1234");
});

test("start: profil android, wymagania studia, limity Operatora, wysyłka po starcie", async () => {
  harness = createVmHarness({ env: { DANACO_TOOLS_VM_MAX_SESSIONS: "1", DANACO_TOOLS_VM_MAX_TTL_MIN: "30", DANACO_TOOLS_VM_SKILL_GUARD: "0" } });
  const project = temporaryDirectory("danaco-vm-project-");
  writeTree(project, { "a.txt": "alfa" });
  expect((await harness.call("VmDesignStudioStart", { profile: "web" })).text).toBe("ERR invalid_argument: project: wymagane");
  expect((await harness.call("VmAndroidStart", { get_on_stop: ["a"] })).text).toContain("get_on_stop wymaga");
  const started = await harness.call("VmAndroidStart", { profile: "tablet", ttl_min: 5, upload_dir: project });
  expect(started.text).toContain("gotowa: android/abcd1234 (local) po 1.2 s, samoczynne zatrzymanie po 5 min bezczynności");
  expect(started.text).toContain("wysłano 1 plików (4 B)");
  expect(harness.backend.of("start")[0]?.operation).toEqual({ op: "start", queueS: 21600, device: "tablet", project: "" });
  expect(harness.backend.of("upload")[0]?.operation).toEqual({ op: "upload", sourceDir: project, replace: false });
  const limited = await harness.call("VmDesignStudioStart", { profile: "web", project });
  expect(limited.text).toStartWith("ERR session_limit");
  expect(limited.text).toContain("android/abcd1234");
  await harness.executor.shutdown();
  harness.cleanup();
  harness = createVmHarness({ env: { DANACO_TOOLS_VM_SKILL_GUARD: "0" } });
  harness.backend.on("start", { code: 1, stderr: "danaco-vm: brak wzorca" });
  await harness.call("VmDesignStudioStart", { profile: "web", project, vm_session: "s-2" });
  expect(harness.backend.of("start")[0]).toMatchObject({ vmSession: "s-2", profile: "web", operation: { op: "start", queueS: 21600, device: "", project } });
  expect((await harness.call("VmLinuxStart", { vm_session: "-x" })).text).toStartWith("ERR invalid_argument");
  const failed = await harness.call("VmLinuxStart");
  expect(failed.text).toBe("EXIT 1 1.2 s\ndanaco-vm: brak wzorca");
  expect(failed.isError).toBe(true);
});

test("status: trzy wiersze, etag i wynik bez zmian", async () => {
  harness = createVmHarness();
  harness.backend.on("status", { stdout: JSON.stringify(STATE, null, 2) });
  const status = await harness.call("VmLinuxStatus");
  const etag = /\[etag ([0-9a-f]{8})\]/.exec(status.text)?.[1] ?? "";
  expect(status.text).toBe("gniazda: wolne 1/2, wolne miejsce 120.5 GB [etag " + etag + "]\nkolejka: 1\nsesja abcd1234: gotowa, gniazdo 1, trwa 2 min 5 s");
  expect((await harness.call("VmLinuxStatus", { unchanged_since: etag })).text).toBe("bez zmian [etag " + etag + "]");
  harness.backend.on("status", { stdout: JSON.stringify({ ...STATE, sesje: [], kolejka: [{ zadanie: "abcd1234" }] }) });
  const queued = await harness.call("VmLinuxStatus", { unchanged_since: etag });
  expect(queued.text).toContain("kolejka: 1 (pozycja własna 1)");
  expect(queued.text).toContain("sesja abcd1234: brak");
  const note = "gniazdo 1 zwolnione: maszyna sesji b nie działa (kontener usunięty); katalog sesji zostaje do Stop albo ponownego Start tej sesji";
  harness.backend.on("status", { stdout: JSON.stringify(STATE), stderr: note });
  expect((await harness.call("VmLinuxStatus", { unchanged_since: etag })).text).toBe(status.text + "\n" + note);
  harness.backend.on("status", { stdout: "tekst zwykły" });
  expect((await harness.call("VmWindowsStatus")).text).toBe("tekst zwykły");
  harness.backend.on("status", { code: 1, stderr: "danaco-vm: usługa nie działa" });
  expect((await harness.call("VmDesignStudioStatus", { profile: "3d" })).text).toBe("EXIT 1 1.2 s\ndanaco-vm: usługa nie działa");
  expect(harness.backend.of("status").at(-1)).toMatchObject({ environment: "design-studio", profile: "3d", operation: { op: "status" } });
});

test("stop: plan z niepobranymi plikami, potem wykonanie z pobraniem", async () => {
  const clock = new ManualClock();
  harness = createVmHarness({ clock, env: { DANACO_TOOLS_VM_SKILL_GUARD: "0" } });
  const target = temporaryDirectory("danaco-vm-target-");
  await harness.call("VmLinuxStart");
  clock.advance(125_000);
  harness.backend.on("exec", { stdout: "wynik/a.txt\t4\nwynik/b.bin\t2048\n" });
  harness.backend.on("download", (request) => {
    writeTree(hostPath(request), { "wynik/a.txt": "alfa" });
    return { stdout: "{}" };
  });
  expect((await harness.call("VmLinuxStop", { get_paths: ["wynik"] })).text).toStartWith("ERR invalid_argument: Pole get_paths działa razem z plan_id.");
  const plan = await harness.call("VmLinuxStop");
  expect(plan.text).toBe(
    "PLAN plan-1: zatrzymanie linux/abcd1234 po 2 min 5 s — maszyna i wszystkie jej dane znikają\nniepobrane pliki: 2 z 2 (2.0 KB): wynik/a.txt 4 B; wynik/b.bin 2.0 KB\nwykonanie: plan_id=plan-1 z get_paths i target_dir, aby pobrać pliki przed zatrzymaniem",
  );
  expect(harness.backend.of("stop")).toHaveLength(0);
  expect(harness.backend.of("exec")[0]?.operation.command).toContain("find . -type f");
  expect((await harness.call("VmLinuxStop", { plan_id: "plan-1", vm_session: "inna" })).text).toStartWith("ERR plan_mismatch");
  const done = await harness.call("VmLinuxStop", { plan_id: "plan-1", get_paths: ["wynik"], target_dir: target });
  expect(done.text).toBe("zatrzymano linux/abcd1234 po 2 min 5 s\npobrano 1 plików (4 B) do " + target);
  expect(readFileSync(join(target, "wynik/a.txt"), "utf8")).toBe("alfa");
  expect(harness.backend.of("stop")).toHaveLength(1);
  expect((await harness.call("VmLinuxStop", { plan_id: "plan-1" })).text).toStartWith("ERR plan_used");
});

test("stop: plan traci ważność po zmianie plików maszyny, a błąd pobrania wstrzymuje zatrzymanie", async () => {
  harness = createVmHarness();
  harness.backend.on("exec", { stdout: ".\\a.txt\t4\n" });
  const plan = await harness.call("VmWindowsStop");
  expect(plan.text).toContain("niepobrane pliki: 1 z 1 (4 B): a.txt 4 B");
  expect(harness.backend.of("exec")[0]?.operation.command).toContain("Get-ChildItem");
  harness.backend.on("exec", { stdout: ".\\a.txt\t4\n.\\nowy.txt\t1\n" });
  expect((await harness.call("VmWindowsStop", { plan_id: "plan-1" })).text).toStartWith("ERR plan_stale");
  const second = await harness.call("VmWindowsStop");
  harness.backend.on("download", { code: 1, stderr: "danaco-vm: brak sesji" });
  const blocked = await harness.call("VmWindowsStop", { plan_id: "plan-2", get_paths: ["a.txt"], target_dir: temporaryDirectory("danaco-vm-target-") });
  expect(second.text).toContain("plan-2");
  expect(blocked.text).toEndWith("maszyna NIE została zatrzymana; plan plan-2 pozostaje ważny");
  expect(harness.backend.of("stop")).toHaveLength(0);
  expect((await harness.call("VmWindowsStop", { plan_id: "plan-2", get_paths: ["a.txt"] })).text).toStartWith("ERR invalid_argument: Pole get_paths wymaga pola target_dir.");
  expect((await harness.call("VmWindowsStop", { plan_id: "plan-2", get_paths: ["a.txt"], target_dir: temporaryDirectory("danaco-vm-target-") })).text).not.toContain("plan_used");
  const android = await harness.call("VmAndroidStop");
  expect(android.text).toContain("wykaz plików maszyny niedostępny");
  harness.backend.on("stop", { code: 1, stderr: "danaco-vm: nie ma sesji" });
  expect((await harness.call("VmAndroidStop", { plan_id: "plan-3" })).text).toBe("EXIT 1 1.2 s\ndanaco-vm: nie ma sesji\nmaszyna NIE została zatrzymana; plan plan-3 pozostaje ważny");
});

/** Czeka na zdarzenie wyniku o treści zaczynającej się od podanego tekstu. */
async function resultStarting(prefix: string): Promise<{ text: string; isError: boolean; data: unknown }> {
  const event = await harness.channel.next((item) => item.type === "result" && item.text.startsWith(prefix));
  return event as unknown as { text: string; isError: boolean; data: unknown };
}

test("ttl_min ponad limit Operatora jest obniżany do limitu z uwagą, a limit 0 wyłącza samoczynne zatrzymanie bez utraty wywołania", async () => {
  harness = createVmHarness({ env: { DANACO_TOOLS_VM_MAX_TTL_MIN: "30", DANACO_TOOLS_VM_SKILL_GUARD: "0" } });
  const lowered = await harness.call("VmAndroidStart", { ttl_min: 300 });
  expect(lowered.text).toBe("gotowa: android/abcd1234 (local) po 1.2 s, samoczynne zatrzymanie po 30 min bezczynności\nttl_min: 300 obniżono do limitu Operatora 30");
  expect(lowered.data).toMatchObject({ ttl_min: 30, limits: ["ttl_min: 300 obniżono do limitu Operatora 30"] });
  expect((await harness.call("VmAndroidStop", { idle_stop: true })).text).toContain("samoczynne zatrzymanie za 30 min");
  await harness.executor.shutdown();
  harness.cleanup();
  harness = createVmHarness({ env: { DANACO_TOOLS_VM_MAX_TTL_MIN: "0", DANACO_TOOLS_VM_SKILL_GUARD: "0" } });
  const disabled = await harness.call("VmLinuxStart", { ttl_min: 5, get_on_stop: ["out"], target_dir: temporaryDirectory("danaco-vm-target-") });
  expect(disabled.text).toBe("gotowa: linux/abcd1234 (local) po 1.2 s\nttl_min i get_on_stop: pominięto, samoczynne zatrzymanie wyłączone przez Operatora (limit 0)");
  expect(disabled.data).toMatchObject({ ttl_min: null });
  expect((await harness.call("VmLinuxStop", { idle_stop: true })).text).toStartWith("ERR invalid_argument: Pole idle_stop dotyczy wyłącznie sesji uruchomionej z ttl_min.");
});

test("bezczynna sesja z ttl_min jest zatrzymywana zegarem rdzenia bez kolejnego wywołania, wraz z pobraniem", async () => {
  const clock = new ManualClock();
  harness = createVmHarness({ clock, env: { DANACO_TOOLS_VM_SKILL_GUARD: "0" } });
  const target = temporaryDirectory("danaco-vm-target-");
  await harness.call("VmLinuxStart", { ttl_min: 2, get_on_stop: ["out"], target_dir: target });
  expect(harness.executor.deferred()).toMatchObject([{ tool: "VmLinuxStop", input: { vm_session: "abcd1234", idle_stop: true }, delivery: "all", dueAt: clock.now() + 120_000 }]);
  harness.backend.on("status", { stdout: JSON.stringify(STATE) });
  clock.advance(60_000);
  expect((await harness.call("VmLinuxStatus")).text).toContain("samoczynne zatrzymanie za 1 min 0 s");
  await harness.call("VmLinuxExec", { command: "true" });
  expect((await harness.call("VmLinuxStatus")).text).toContain("samoczynne zatrzymanie za 2 min 0 s");
  clock.advance(119_000);
  expect(harness.backend.of("stop")).toHaveLength(0);
  harness.backend.on("download", (request) => {
    writeTree(hostPath(request), { "out/r.txt": "raport" });
    return {};
  });
  clock.advance(1_000);
  const stopped = await resultStarting("samoczynnie zatrzymano");
  expect(stopped.text).toBe("samoczynnie zatrzymano linux/abcd1234 (bezczynność ponad 2 min); pobrano 1 plików (6 B) do " + target);
  expect(stopped.data).toEqual({ pool: "linux", vm_session: "abcd1234", state: "stopped", reason: "idle" });
  expect(existsSync(join(target, "out/r.txt"))).toBe(true);
  expect(harness.backend.of("stop")).toHaveLength(1);
  expect(harness.backend.of("stop")[0]).toMatchObject({ environment: "linux", vmSession: "abcd1234" });
  expect(readFileSync(join(harness.sessionDir, "native", "audit.jsonl"), "utf8")).toContain("vm_idle_stop");
  expect(harness.executor.deferred()).toEqual([]);
  await harness.call("VmWindowsStatus");
  expect(harness.backend.of("stop")).toHaveLength(1);
});

test("zatrzymanie zegarem: operacja w toku odracza je, a nieudane pobranie zostawia maszynę", async () => {
  const clock = new ManualClock();
  harness = createVmHarness({ clock, env: { DANACO_TOOLS_VM_SKILL_GUARD: "0" } });
  await harness.call("VmLinuxStart", { ttl_min: 1, get_on_stop: ["out"], target_dir: temporaryDirectory("danaco-vm-target-") });
  let release: (value: object) => void = () => undefined;
  harness.backend.on("exec", () => new Promise((resolve) => (release = resolve)));
  const running = harness.executor.submit("VmLinuxExec", { command: "make" });
  for (let turn = 0; turn < 20 && harness.backend.of("exec").length === 0; turn += 1) await new Promise((resolve) => setImmediate(resolve));
  clock.advance(60_000);
  const deferred = await resultStarting("sesja linux/abcd1234 nie jest bezczynna");
  expect(deferred.text).toBe("sesja linux/abcd1234 nie jest bezczynna (trwa operacja); samoczynne zatrzymanie za 1 min 0 s");
  expect(harness.backend.of("stop")).toHaveLength(0);
  expect(harness.executor.deferred()).toHaveLength(1);
  release({ stdout: "ok" });
  await harness.channel.result(running.id);
  harness.backend.on("download", { code: 1, stderr: "blad" });
  clock.advance(60_000);
  const failed = await resultStarting("sesja linux/abcd1234 po limicie");
  expect(failed.text).toBe("sesja linux/abcd1234 po limicie bezczynności: pobranie nieudane, maszyna działa nadal");
  expect(failed.isError).toBe(true);
  expect(harness.backend.of("stop")).toHaveLength(0);
});

test("idle_stop nie omija planu zatrzymania, a ręczne zatrzymanie usuwa zadanie zegara", async () => {
  const clock = new ManualClock();
  harness = createVmHarness({ clock, env: { DANACO_TOOLS_VM_SKILL_GUARD: "0" } });
  expect((await harness.call("VmLinuxStop", { idle_stop: true })).text).toStartWith("ERR invalid_argument: Pole idle_stop dotyczy wyłącznie sesji uruchomionej z ttl_min.");
  await harness.call("VmLinuxStart", { ttl_min: 5 });
  expect((await harness.call("VmLinuxStop", { idle_stop: true, plan_id: "plan-1" })).text).toStartWith("ERR invalid_argument: Pole idle_stop wyklucza");
  clock.advance(60_000);
  expect((await harness.call("VmLinuxStop", { idle_stop: true })).text).toBe("sesja linux/abcd1234 nie jest bezczynna (użyta 1 min 0 s temu); samoczynne zatrzymanie za 4 min 0 s");
  expect(harness.backend.of("stop")).toHaveLength(0);
  expect(harness.executor.deferred()).toMatchObject([{ dueAt: clock.now() + 240_000 }]);
  const plan = await harness.call("VmLinuxStop");
  await harness.call("VmLinuxStop", { plan_id: /plan-\d+/.exec(plan.text)?.[0] ?? "" });
  expect(harness.backend.of("stop")).toHaveLength(1);
  expect(harness.executor.deferred()).toEqual([]);
});

test("tor zapasowy: bez miejsca na zadanie zegara sesję po limicie zatrzymuje kolejne wywołanie", async () => {
  const clock = new ManualClock();
  harness = createVmHarness({ clock, env: { DANACO_TOOLS_VM_SKILL_GUARD: "0", DANACO_TOOLS_CORE_DEFERRED_MAX: "1" } });
  await harness.call("VmLinuxStart", { ttl_min: 2 });
  const second = await harness.call("VmWindowsStart", { ttl_min: 1 });
  expect(second.text).toContain("samoczynne zatrzymanie windows/abcd1234 bez zegara (deferred_limit)");
  clock.advance(61_000);
  const other = await harness.call("VmAndroidStatus");
  expect(other.text.split("\n")[0]).toBe("samoczynnie zatrzymano windows/abcd1234 (bezczynność ponad 1 min)");
  expect(harness.backend.of("stop")).toHaveLength(1);
  expect(harness.backend.of("stop")[0]).toMatchObject({ environment: "windows" });
});

test("start: odpowiedź JSON klienta daje gniazdo i katalog pracy, a sesja wznowiona zachowuje znaczniki wysyłki", async () => {
  harness = createVmHarness({ env: { DANACO_TOOLS_VM_SKILL_GUARD: "0" } });
  const project = temporaryDirectory("danaco-vm-project-");
  writeTree(project, { "a.txt": "alfa" });
  harness.backend.on("start", { stdout: JSON.stringify({ sesja: { zadanie: "abcd1234", gniazdo: 2 }, start_s: 41.5, katalog_pracy: "C:\\praca", tryb: "praca", gniazdo: 2 }, null, 2), stderr: "uwaga: wzorzec sprzed 30 dni\n" });
  const first = await harness.call("VmWindowsStart", { upload_dir: project });
  expect(first.text.split("\n").slice(0, 3)).toEqual(["gotowa: windows/abcd1234 (local) po 1.2 s", "gniazdo 2, katalog pracy C:\\praca", "uwaga: wzorzec sprzed 30 dni"]);
  expect(first.data).toMatchObject({ pool: "windows", vm_session: "abcd1234", state: "running", slot: 2 });
  harness.backend.on("start", { stdout: JSON.stringify({ sesja: { gniazdo: 2 }, juz_trwala: true }) });
  const again = await harness.call("VmWindowsStart", { upload_dir: project });
  expect(again.text).toBe("gotowa: windows/abcd1234 (local) po 1.2 s\ngniazdo 2, sesja już działała — bez ponownego startu z wzorca\nbez zmian: 0 z 1 plików do wysłania");
  expect(again.data).toMatchObject({ resumed: true });
  expect(harness.backend.of("upload")).toHaveLength(1);
});

test("status: sesja własna po nazwie i profilu, bezczynność z puli, inne sesje konta przy braku własnej", async () => {
  harness = createVmHarness();
  const sessions = [
    { zadanie: "inna", gotowa: true, gniazdo: 1, trwa_s: 5 },
    { zadanie: "abcd1234", profil: "grafika", gotowa: false, gniazdo: 3, trwa_s: 1 },
    { zadanie: "abcd1234", profil: "strony", gotowa: true, gniazdo: 2, trwa_s: 600, bezczynna_s: 185 },
    { rola: "agent", gniazdo: 4, gotowa: true, trwa_s: 9 },
  ];
  harness.backend.on("status", { stdout: JSON.stringify({ gniazda: 4, sesje: sessions, kolejka: [] }) });
  expect((await harness.call("VmDesignStudioStatus", { profile: "web" })).text.split("\n")[2]).toBe("sesja abcd1234: gotowa, gniazdo 2, trwa 10 min 0 s, bezczynna 3 min 5 s");
  expect((await harness.call("VmDesignStudioStatus")).text.split("\n")[2]).toBe("sesja abcd1234: startuje, gniazdo 3, trwa 1.0 s");
  expect((await harness.call("VmLinuxStatus", { vm_session: "nieznana" })).text.split("\n")[2]).toBe("sesja nieznana: brak (inne sesje konta: inna, abcd1234)");
});

test("kod wyjścia polecenia maszyny trafia do zdarzenia wyniku", async () => {
  harness = createVmHarness({ env: { DANACO_TOOLS_VM_SKILL_GUARD: "0" } });
  harness.backend.on("exec", { code: 3, stderr: "brak pliku" });
  const receipt = harness.executor.submit("VmLinuxExec", { command: "cat x" });
  const event = await harness.channel.result(receipt.id);
  expect(event.exitCode).toBe(3);
  expect(event.isError).toBe(true);
  harness.backend.on("stop", { code: 1, stderr: "danaco-vm: nie ma sesji" });
  const plan = await harness.call("VmLinuxStop");
  const stop = harness.executor.submit("VmLinuxStop", { plan_id: /plan-\d+/.exec(plan.text)?.[0] ?? "" });
  expect((await harness.channel.result(stop.id)).exitCode).toBe(1);
});

/** Zapis sesji maszyny w pliku stanu programu. */
function machineState(key: string): Record<string, unknown> {
  const state = JSON.parse(readFileSync(join(harness.sessionDir, "native", "vm", "state.json"), "utf8")) as { machines: Record<string, Record<string, unknown>> };
  return state.machines[key] ?? {};
}

test("ponowny start działającej sesji bez ttl_min zachowuje limit bezczynności i pobranie przed zatrzymaniem", async () => {
  harness = createVmHarness({ env: { DANACO_TOOLS_VM_SKILL_GUARD: "0" } });
  const target = temporaryDirectory("danaco-vm-target-");
  await harness.call("VmLinuxStart", { ttl_min: 30, get_on_stop: ["out"], target_dir: target });
  harness.backend.on("start", { stdout: JSON.stringify({ sesja: { gniazdo: 1 }, juz_trwala: true }) });
  const again = await harness.call("VmLinuxStart");
  expect(again.text).toBe("gotowa: linux/abcd1234 (local) po 1.2 s, samoczynne zatrzymanie po 30 min bezczynności (limit z poprzedniego startu)\ngniazdo 1, sesja już działała — bez ponownego startu z wzorca");
  expect(machineState("linux/abcd1234")).toMatchObject({ ttlMin: 30, getOnStop: ["out"], getTarget: target });
  const changed = await harness.call("VmLinuxStart", { ttl_min: 5 });
  expect(changed.text).toStartWith("gotowa: linux/abcd1234 (local) po 1.2 s, samoczynne zatrzymanie po 5 min bezczynności\n");
  expect(machineState("linux/abcd1234")).toMatchObject({ ttlMin: 5, getOnStop: [], getTarget: "" });
  harness.backend.on("start", { stdout: "maszyna gotowa\n" });
  const fresh = await harness.call("VmLinuxStart");
  expect(fresh.text).toBe("gotowa: linux/abcd1234 (local) po 1.2 s\nmaszyna gotowa");
  expect(machineState("linux/abcd1234")["ttlMin"]).toBeNull();
});

test("stop: plik zmieniony po pobraniu bez zmiany rozmiaru jest niepobrany, a zgodny skrót treści zalicza pobranie", async () => {
  harness = createVmHarness({ env: { DANACO_TOOLS_VM_SKILL_GUARD: "0" } });
  const target = temporaryDirectory("danaco-vm-target-");
  const sha = (text: string): string => createHash("sha256").update(text).digest("hex");
  const remote = { content: "alfa" };
  await harness.call("VmLinuxStart");
  harness.backend.on("exec", (request) => {
    const hashing = commandOf(request).startsWith("sha256sum ");
    return { stdout: hashing ? sha(remote.content) + "  ./wynik/a.txt\n" : "wynik/a.txt\t4\t1700000000.5\nwynik/b.bin\t2048\t1700000001.0\n" };
  });
  harness.backend.on("download", (request) => {
    writeTree(hostPath(request), { "wynik/a.txt": "alfa" });
    return { stdout: "{}" };
  });
  await harness.call("VmLinuxGet", { paths: ["wynik/a.txt"], target_dir: target });
  const same = await harness.call("VmLinuxStop");
  expect(same.text).toContain("niepobrane pliki: 1 z 2 (2.0 KB): wynik/b.bin 2.0 KB");
  expect(harness.backend.of("exec").map(commandOf)).toContain("sha256sum -- './wynik/a.txt'");
  remote.content = "beta";
  const changed = await harness.call("VmLinuxStop");
  expect(changed.text).toContain("niepobrane pliki: 2 z 2 (2.0 KB): wynik/a.txt 4 B; wynik/b.bin 2.0 KB");
  expect(changed.data).toMatchObject({ unfetched: ["wynik/a.txt", "wynik/b.bin"] });
  harness.backend.on("exec", { stdout: "wynik/a.txt\t4\t1700000000.5\n" });
  expect((await harness.call("VmLinuxStop")).text).toContain("niepobrane pliki: 1 z 1 (4 B): wynik/a.txt 4 B");
});

test("stop: skrót treści w maszynie Windows i plan nieaktualny po zmianie czasu modyfikacji pliku", async () => {
  harness = createVmHarness();
  const target = temporaryDirectory("danaco-vm-target-");
  const sha = createHash("sha256").update("alfa").digest("hex");
  const listing = { stamp: "638000000000000000" };
  harness.backend.on("exec", (request) => {
    const hashing = commandOf(request).startsWith("Get-FileHash ");
    return { stdout: hashing ? sha + "\t.\\wynik\\a.txt\r\n" : ".\\wynik\\a.txt\t4\t" + listing.stamp + "\r\n" };
  });
  harness.backend.on("download", (request) => {
    writeTree(hostPath(request), { "wynik/a.txt": "alfa" });
    return { stdout: "{}" };
  });
  await harness.call("VmWindowsGet", { paths: ["wynik"], target_dir: target });
  const plan = await harness.call("VmWindowsStop");
  expect(plan.text).toContain("niepobrane pliki: 0 z 1 (0 B)");
  expect(harness.backend.of("exec").map(commandOf)).toContain("Get-FileHash -Algorithm SHA256 -LiteralPath 'wynik/a.txt' | ForEach-Object { $_.Hash.ToLower() + \"`t\" + (Resolve-Path -Relative -LiteralPath $_.Path) }");
  listing.stamp = "638000000990000000";
  expect((await harness.call("VmWindowsStop", { plan_id: "plan-1" })).text).toStartWith("ERR plan_stale");
  expect(harness.backend.of("stop")).toHaveLength(0);
});

test("start: brak katalogu upload_dir jest błędem przed startem maszyny", async () => {
  harness = createVmHarness({ env: { DANACO_TOOLS_VM_SKILL_GUARD: "0" } });
  const missing = join(temporaryDirectory("danaco-vm-missing-"), "brak");
  const result = await harness.call("VmLinuxStart", { upload_dir: missing });
  expect(result.text).toStartWith("ERR invalid_argument: Katalog do wysłania nie istnieje albo nie jest katalogiem: " + missing);
  expect(harness.backend.of("start")).toHaveLength(0);
});

test("start: błąd wysyłki po starcie zachowuje wiersz gotowości uruchomionej sesji", async () => {
  harness = createVmHarness({ env: { DANACO_TOOLS_VM_SKILL_GUARD: "0", DANACO_TOOLS_VM_UPLOAD_MAX_FILES: "1" } });
  const project = temporaryDirectory("danaco-vm-project-");
  writeTree(project, { "a.txt": "alfa", "b.txt": "beta" });
  const result = await harness.call("VmLinuxStart", { upload_dir: project });
  expect(result.text).toStartWith("gotowa: linux/abcd1234 (local) po 1.2 s");
  expect(result.text).toContain("ERR too_many_files");
  expect(result.isError).toBe(true);
  expect(harness.backend.of("start")).toHaveLength(1);
});

test("stop: plan przeterminowany jest błędem przed pobraniem plików", async () => {
  const clock = new ManualClock();
  harness = createVmHarness({ clock, env: { DANACO_TOOLS_VM_SKILL_GUARD: "0" } });
  const target = temporaryDirectory("danaco-vm-target-");
  await harness.call("VmLinuxStart");
  harness.backend.on("exec", { stdout: "wynik/a.txt\t4\n" });
  harness.backend.on("download", (request) => {
    writeTree(hostPath(request), { "wynik/a.txt": "alfa" });
    return { stdout: "{}" };
  });
  await harness.call("VmLinuxStop");
  clock.advance(901_000);
  const expired = await harness.call("VmLinuxStop", { plan_id: "plan-1", get_paths: ["wynik"], target_dir: target });
  expect(expired.text).toStartWith("ERR plan_expired");
  expect(harness.backend.of("download")).toHaveLength(0);
  expect(existsSync(join(target, "wynik/a.txt"))).toBe(false);
});

test("stop: nieudane zatrzymanie zachowuje podsumowanie pobrania i ważność planu", async () => {
  harness = createVmHarness({ env: { DANACO_TOOLS_VM_SKILL_GUARD: "0" } });
  const target = temporaryDirectory("danaco-vm-target-");
  await harness.call("VmLinuxStart");
  harness.backend.on("exec", { stdout: "wynik/a.txt\t4\n" });
  harness.backend.on("download", (request) => {
    writeTree(hostPath(request), { "wynik/a.txt": "alfa" });
    return { stdout: "{}" };
  });
  await harness.call("VmLinuxStop");
  harness.backend.on("stop", { code: 1, stderr: "danaco-vm: maszyna zajęta" });
  const failed = await harness.call("VmLinuxStop", { plan_id: "plan-1", get_paths: ["wynik"], target_dir: target });
  expect(failed.isError).toBe(true);
  expect(failed.text).toBe("EXIT 1 1.2 s\ndanaco-vm: maszyna zajęta\npobrano 1 plików (4 B) do " + target + "\nmaszyna NIE została zatrzymana; plan plan-1 pozostaje ważny");
  harness.backend.on("stop", {});
  const retried = await harness.call("VmLinuxStop", { plan_id: "plan-1" });
  expect(retried.text).toStartWith("zatrzymano linux/abcd1234");
  expect((await harness.call("VmLinuxStop", { plan_id: "plan-1" })).text).toStartWith("ERR plan_used");
});

test("studio: stan narzędzi jest prowadzony osobno dla każdego profilu sandboxa", async () => {
  const clock = new ManualClock();
  harness = createVmHarness({ clock, env: { DANACO_TOOLS_VM_SKILL_GUARD: "0" } });
  const project = temporaryDirectory("danaco-vm-project-");
  writeTree(project, { "a.txt": "alfa" });
  await harness.call("VmDesignStudioStart", { profile: "web", project, ttl_min: 60 });
  await harness.call("VmDesignStudioUpload", { profile: "web", source_dir: project });
  await harness.call("VmDesignStudioStart", { profile: "3d", project });
  const sandboxes = [
    { zadanie: "abcd1234", gotowa: true, gniazdo: 1, trwa_s: 5, profil: "strony" },
    { zadanie: "abcd1234", gotowa: true, gniazdo: 2, trwa_s: 5, profil: "3d" },
  ];
  harness.backend.on("status", { stdout: JSON.stringify({ gniazda: 4, sesje: sandboxes, kolejka: [] }) });
  expect((await harness.call("VmDesignStudioStatus", { profile: "web" })).text).toContain("samoczynne zatrzymanie za 60 min");
  expect((await harness.call("VmDesignStudioUpload", { profile: "web", source_dir: project })).text).toBe("bez zmian: 0 z 1 plików do wysłania");
  harness.backend.on("exec", { stdout: "" });
  const plan = await harness.call("VmDesignStudioStop", { profile: "3d" });
  const stopped = await harness.call("VmDesignStudioStop", { profile: "3d", plan_id: /plan-\d+/.exec(plan.text)?.[0] ?? "" });
  expect(stopped.text).toStartWith("zatrzymano design-studio/abcd1234");
  expect(harness.backend.of("stop").at(-1)).toMatchObject({ environment: "design-studio", profile: "3d", operation: { op: "stop" } });
  expect((await harness.call("VmDesignStudioStatus", { profile: "web" })).text).toContain("samoczynne zatrzymanie za 60 min");
  expect((await harness.call("VmDesignStudioStatus")).text).toContain("samoczynne zatrzymanie za 60 min");
  expect(harness.executor.deferred()).toHaveLength(1);
});

test("studio: zmiana profilu przenosi stan sandboxa i zegar bezczynności", async () => {
  harness = createVmHarness({ env: { DANACO_TOOLS_VM_SKILL_GUARD: "0" } });
  const project = temporaryDirectory("danaco-vm-project-");
  writeTree(project, { "a.txt": "alfa" });
  await harness.call("VmDesignStudioStart", { profile: "web", project, ttl_min: 30 });
  await harness.call("VmDesignStudioUpload", { profile: "web", source_dir: project });
  harness.backend.on("status", { stdout: JSON.stringify({ gniazda: 4, sesje: [{ zadanie: "abcd1234", gotowa: true, gniazdo: 1, trwa_s: 5, profil: "wideo" }], kolejka: [] }) });
  expect((await harness.call("VmDesignStudioProfile", { profile: "web", new_profile: "video" })).text).toStartWith("profil zmieniony na video");
  expect((await harness.call("VmDesignStudioUpload", { profile: "video", source_dir: project })).text).toBe("bez zmian: 0 z 1 plików do wysłania");
  expect(harness.executor.deferred()).toHaveLength(1);
  expect(harness.executor.deferred()[0]).toMatchObject({ input: { profile: "video" } });
});
