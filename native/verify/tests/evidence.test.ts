// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, describe, expect, test } from "bun:test";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname } from "node:path";
import type { ToolContext } from "../../core/index.ts";
import { verifyService } from "../api.ts";
import { evaluate, findEvidence } from "../evidence.ts";
import type { TasksApi } from "../evidencetools.ts";
import { codeFingerprint, fingerprintDelta, manifestFiles } from "../fingerprint.ts";
import { makeBench, makeProject } from "./helpers.ts";
import type { Bench, Project } from "./helpers.ts";

let bench: Bench | null = null;
let project: Project | null = null;

function setup(files: Record<string, string>, options: { git?: boolean; services?: Record<string, unknown>; env?: Record<string, string> } = {}): { bench: Bench; project: Project } {
  project = makeProject(files, { git: options.git ?? false });
  bench = makeBench(project.dir, { ...(options.services === undefined ? {} : { services: options.services }), ...(options.env === undefined ? {} : { env: options.env }) });
  return { bench, project };
}

/** Kontekst wywołania do testów interfejsu usługi; odpowiada kontekstowi narzędzia w katalogu projektu. */
function serviceContext(current: Bench, cwd: string): ToolContext {
  const sessionRoot = current.harness.sessionDir + "/native";
  const write = (relative: string, text: string): string => {
    const target = sessionRoot + "/" + relative;
    mkdirSync(dirname(target), { recursive: true });
    writeFileSync(target, text);
    return target;
  };
  return {
    env: current.harness.env,
    cwd,
    clock: { now: () => 1, monotonicNow: () => 1, setTimeout: () => () => undefined },
    signal: new AbortController().signal,
    settings: {} as ToolContext["settings"],
    session: { dir: current.harness.sessionDir, id: "t", area: (program: string) => sessionRoot + "/" + program, path: (...segments: string[]) => [sessionRoot, ...segments].join("/"), write },
    call: { id: "work-900", tool: "Probe", command: null },
    guard: { check: (_op: string, path: unknown) => String(path), isProtected: () => false, partition: (paths: Iterable<string>) => [[...paths], 0], exclusionGlobs: () => [] },
    work: { list: () => [], get: () => undefined, stop: (id: string) => ({ id, found: false, stopping: false, state: null }) },
    emit: () => undefined,
    permission: async () => ({ behavior: "allow" }),
    audit: () => undefined,
    spawn: () => Promise.reject(new Error("poza repozytorium")),
    service: () => {
      throw new Error("brak");
    },
  } as unknown as ToolContext;
}

afterEach(async () => {
  await bench?.close();
  project?.remove();
  bench = null;
  project = null;
});

describe("EvidenceRecord", () => {
  test("zapisuje dowód z kodem wyjścia, skrótem wyjścia i odciskiem; rewizja git go nie unieważnia", async () => {
    const { bench, project } = setup({ "a.txt": "jeden\n", "b.txt": "dwa\n" }, { git: true });
    project.write("a.txt", "zmiana\n");
    const event = await bench.call("EvidenceRecord", { claim: "plik a zawiera zmianę", command: "grep -c zmiana a.txt", taskId: "7", name: "tresc-a" });
    expect(event.isError).toBe(false);
    expect(event.text).toMatch(/^ev-\d+ POTWIERDZONY \[tresc-a\] „plik a zawiera zmianę” \| kod 0 \(oczekiwany 0\) \| wynik [0-9a-f]{12} \| odcisk [0-9a-f]{16} \| zadanie 7$/);
    const data = event.data as { evidence_id: string; output_sha256: string; output_path: string; fingerprint: string };
    expect(data.output_sha256).toHaveLength(64);
    expect(readFileSync(data.output_path, "utf8")).toBe("1\n");
    expect(data.output_path.startsWith(bench.harness.sessionDir)).toBe(true);

    project.commit("zmiana a");
    const fresh = await bench.call("EvidenceVerify", { evidence_id: data.evidence_id });
    expect(fresh.text).toBe("dowody: aktualne 1, nieaktualne 0, niepotwierdzone 0\n" + data.evidence_id + " [tresc-a] AKTUALNY „plik a zawiera zmianę”");
    expect(fresh.isError).toBe(false);

    project.write("b.txt", "trzy\n");
    project.write("nowy.txt", "x\n");
    const stale = await bench.call("EvidenceVerify", { taskId: "7" });
    expect(stale.isError).toBe(true);
    expect(stale.text).toContain("dowody: aktualne 0, nieaktualne 1, niepotwierdzone 0");
    expect(stale.text).toContain("NIEAKTUALNY „plik a zawiera zmianę” | zmieniono plików 2: b.txt, nowy.txt | odśwież: EvidenceVerify action=refresh evidence_id=" + data.evidence_id);

    const refreshed = await bench.call("EvidenceVerify", { action: "refresh", name: "tresc-a" });
    expect(refreshed.text).toMatch(/^odświeżono 1 z 1 nieaktualnych \(sprawdzono 1\), niepotwierdzone 0\nev-\d+ → ev-\d+ POTWIERDZONY „plik a zawiera zmianę”$/);
    const after = await bench.call("EvidenceVerify", { name: "tresc-a" });
    expect(after.text).toContain("aktualne 1, nieaktualne 0");
    const list = await bench.call("EvidenceRecord", { action: "list", taskId: "7" });
    expect(list.text.split("\n")).toHaveLength(2);
  });

  test("zakres paths: zmiana poza zakresem nie unieważnia dowodu", async () => {
    const { bench, project } = setup({ "src/a.txt": "a\n", "docs/b.txt": "b\n" });
    const event = await bench.call("EvidenceRecord", { claim: "źródła bez zmian", command: "true", paths: ["src"] });
    const id = (event.data as { evidence_id: string }).evidence_id;
    project.write("docs/b.txt", "inne\n");
    expect((await bench.call("EvidenceVerify", { evidence_id: id })).text).toContain("AKTUALNY");
    project.write("src/a.txt", "inne\n");
    expect((await bench.call("EvidenceVerify", { evidence_id: id })).text).toContain("NIEAKTUALNY „źródła bez zmian” | zmieniono plików 1: src/a.txt");
  });

  test("dowód niepotwierdzony jest błędem z końcem wyjścia; oczekiwany kod i wzorzec wyjścia", async () => {
    const { bench } = setup({ "a.txt": "x\n" });
    const failed = await bench.call("EvidenceRecord", { claim: "kompilacja przechodzi", command: "echo błąd w wierszu 5 >&2; exit 3" });
    expect(failed.isError).toBe(true);
    expect(failed.text).toMatch(/^ev-\d+ NIEPOTWIERDZONY „kompilacja przechodzi” \| kod 3 \(oczekiwany 0\)/);
    expect(failed.text).toContain("błąd w wierszu 5");
    expect(failed.text).toContain("wyjście: ");
    expect((await bench.call("EvidenceRecord", { claim: "kod trzy", command: "exit 3", expect_exit: 3 })).isError).toBe(false);
    expect((await bench.call("EvidenceRecord", { claim: "wynik zawiera liczbę", command: "echo razem 42", expect_output: "razem \\d+" })).isError).toBe(false);
    expect((await bench.call("EvidenceRecord", { claim: "wynik zawiera słowo", command: "echo razem 42", expect_output: "^brak$" })).text).toContain("NIEPOTWIERDZONY");
    expect((await bench.call("EvidenceRecord", { claim: "zły wzorzec", command: "true", expect_output: "(" })).text).toContain("ERR invalid_argument");
    const state = await bench.call("EvidenceVerify");
    expect(state.text).toContain("dowody: aktualne 2, nieaktualne 0, niepotwierdzone 2");
    expect(state.text).toMatch(/NIEPOTWIERDZONY „kompilacja przechodzi” \| kod 3, oczekiwany 0 \| wyjście: /);
    const refreshed = await bench.call("EvidenceVerify", { action: "refresh" });
    expect(refreshed.text).toMatch(/^odświeżono 2 z 2 nieaktualnych \(sprawdzono 4\), niepotwierdzone 2/);
    expect(refreshed.isError).toBe(true);
  });

  test("dowód wskazujący przebieg testów oraz odwołanie i naruszenie rekordu", async () => {
    const { bench } = setup({ "a.txt": "x\n" });
    const run = await bench.call("TestRun", { command: "echo ok 1 - a" });
    const runId = (run.data as { run_id: string }).run_id;
    const event = await bench.call("EvidenceRecord", { claim: "testy przechodzą", reference: runId });
    expect(event.text).toMatch(new RegExp("^ev-\\d+ POTWIERDZONY „testy przechodzą” \\| rekord " + runId + " \\| wynik"));
    const id = (event.data as { evidence_id: string }).evidence_id;
    expect((await bench.call("EvidenceRecord", { claim: "brak rekordu", reference: "gate-999" })).text).toContain("ERR not_found");
    expect((await bench.call("EvidenceRecord", { claim: "oba naraz", reference: runId, command: "true" })).text).toContain("ERR invalid_argument");
    expect((await bench.call("EvidenceRecord", { claim: "żadnego źródła" })).text).toContain("ERR invalid_argument");

    const revoked = await bench.call("EvidenceRecord", { action: "revoke", evidence_id: id, reason: "pomyłka w zakresie" });
    expect(revoked.text).toBe(id + " ODWOŁANY „testy przechodzą”: pomyłka w zakresie");
    expect((await bench.call("EvidenceVerify", { evidence_id: id })).text).toContain(id + " ODWOŁANY");
    expect((await bench.call("EvidenceRecord", { action: "list" })).text).toContain("ODWOŁANY: pomyłka w zakresie");
    expect((await bench.call("EvidenceRecord", { action: "revoke", evidence_id: "ev-999", reason: "brak takiego" })).text).toContain("ERR not_found");
    expect((await bench.call("EvidenceRecord", { action: "list", name: "nieznana" })).text).toBe("brak dowodów spełniających filtr");

    const second = await bench.call("EvidenceRecord", { claim: "plik istnieje", command: "test -f a.txt" });
    const secondId = (second.data as { evidence_id: string }).evidence_id;
    const path = bench.harness.sessionDir + "/native/verify/evidence/" + secondId + ".json";
    writeFileSync(path, readFileSync(path, "utf8").replace('"exitCode":0', '"exitCode":0,"claim":"podmienione"'));
    const tampered = await bench.call("EvidenceVerify", { evidence_id: secondId });
    expect(tampered.text).toContain("NARUSZONE 1");
    expect(tampered.text).toContain("NARUSZONY");
    expect(tampered.isError).toBe(true);
  });

  test("odrzuca polecenia czekające i zmieniające pliki oraz brak zgody", async () => {
    const { bench } = setup({ "a.txt": "x\n" });
    expect((await bench.call("EvidenceRecord", { claim: "czekanie", command: "sleep 30; true" })).text).toContain("ERR waiting_command");
    expect((await bench.call("EvidenceRecord", { claim: "usuwanie", command: "rm -rf ." })).text).toContain("ERR destructive_command");
    expect((await bench.call("EvidenceVerify")).text).toContain("brak dowodów spełniających filtr");
    expect((await bench.call("EvidenceVerify", { evidence_id: "ev-999" })).text).toContain("ERR not_found");
  });
});

describe("EvidenceVerify i done_when", () => {
  const tasks: TasksApi = {
    get: (taskId) => {
      if (taskId === "7") return { id: "7", subject: "moduł", done_when: [{ command: "test -f gotowe.txt", expect_exit: 0 }, { evidence: "przeglad" }] };
      if (taskId === "8") return { id: "8", done_when: "kod jest czytelny" };
      if (taskId === "9") return { id: "9" };
      return undefined;
    },
  };

  test("ocenia kryteria zadania: wykonuje polecenie, wymaga dowodu nazwanego, a zmiana kodu cofa spełnienie", async () => {
    const { bench, project } = setup({ "a.txt": "x\n" }, { services: { tasks } });
    const missing = await bench.call("EvidenceVerify", { taskId: "7" });
    expect(missing.isError).toBe(true);
    expect(missing.text).toMatch(/^zadanie 7: NIESPEŁNIONE 0\/2 \| dowody: aktualne 0, nieaktualne 0, niepotwierdzone 1/);
    expect(missing.text).toMatch(/BRAK polecenie „test -f gotowe\.txt” → kod 0: ev-\d+\.1 NIEPOTWIERDZONY: kod 1/);
    expect(missing.text).toContain("BRAK dowód „przeglad”: brak dowodu o tej nazwie (EvidenceRecord name=przeglad)");

    project.write("gotowe.txt", "ok\n");
    await bench.call("EvidenceRecord", { claim: "przegląd wykonany", command: "true", name: "przeglad", taskId: "7" });
    const done = await bench.call("EvidenceVerify", { taskId: "7" });
    expect(done.text).toMatch(/^zadanie 7: SPEŁNIONE 2\/2/);
    expect(done.text).toMatch(/OK polecenie „test -f gotowe\.txt” → kod 0: ev-\d+\.1 AKTUALNY \(wykonano\)/);
    expect(done.text).toMatch(/OK dowód „przeglad”: ev-\d+ AKTUALNY/);
    expect(done.isError).toBe(false);

    const cached = await bench.call("EvidenceVerify", { taskId: "7", execute: false });
    expect(cached.text).toMatch(/^zadanie 7: SPEŁNIONE 2\/2/);
    expect(cached.text).not.toContain("(wykonano)");

    project.write("a.txt", "zmiana\n");
    const stale = await bench.call("EvidenceVerify", { taskId: "7", execute: false });
    expect(stale.text).toMatch(/^zadanie 7: NIESPEŁNIONE 0\/2/);
    expect(stale.text).toContain("NIEAKTUALNY");
  });

  test("kryterium opisowe, zadanie bez done_when, brak zadania i brak usługi", async () => {
    const { bench } = setup({ "a.txt": "x\n" }, { services: { tasks } });
    const manual = await bench.call("EvidenceVerify", { taskId: "8" });
    expect(manual.text).toMatch(/^zadanie 8: NIEPEŁNE 0\/1/);
    expect(manual.text).toContain("NIESPRAWDZALNE opis „kod jest czytelny”");
    expect(manual.isError).toBe(true);
    expect((await bench.call("EvidenceVerify", { taskId: "9" })).text).toContain("uwaga: zadanie nie ma done_when");
    expect((await bench.call("EvidenceVerify", { taskId: "404" })).text).toContain("ERR not_found");
    const explicit = await bench.call("EvidenceVerify", { done_when: { command: "true" }, execute: false });
    expect(explicit.text).toMatch(/^done_when: NIESPEŁNIONE 0\/1/);
    expect(explicit.text).toContain("brak aktualnego dowodu");
    await bench.close();
    project?.remove();
    const alone = setup({ "a.txt": "x\n" });
    const event = await alone.bench.call("EvidenceVerify", { taskId: "7" });
    expect(event.text).toContain("uwaga: usługa tasks niepodłączona: kryteria podaj parametrem done_when");
  });
});

describe("interfejs usługi verify i odcisk kodu", () => {
  test("udostępnia dowody zadania, ocenę done_when bez wykonywania i ostatnie wyniki", async () => {
    const { bench, project } = setup({ "a.txt": "x\n" });
    await bench.call("EvidenceRecord", { claim: "gotowe", command: "true", taskId: "5", name: "gotowe" });
    await bench.call("TestRun", { command: "echo ok 1 - a" });
    await bench.call("CodeAnalyze", { checks: ["complexity"] });
    await bench.call("TestGate", { checks: ["analysis"] });
    const context = serviceContext(bench, project.dir);
    const evidence = await verifyService.taskEvidence(context, "5");
    expect(evidence.map((item) => [item.name, item.status])).toEqual([["gotowe", "AKTUALNY"]]);
    const done = await verifyService.doneWhen(context, "5", [{ evidence: "gotowe" }, { command: "make" }, "opis"]);
    expect(done).toMatchObject({ verdict: "NIESPEŁNIONE", met: 1, total: 3 });
    expect(done.missing).toHaveLength(2);
    expect(verifyService.lastTestRun(context)).toMatchObject({ status: "pass", framework: "custom", counts: { passed: 1 } });
    expect(verifyService.lastTestRun(context, "/inny")).toBeNull();
    expect(verifyService.lastAnalysis(context, project.dir)?.verdict).toBe("PASS");
    expect(verifyService.lastGate(context)?.verdict).toBe("INCOMPLETE");
    expect(verifyService.lastGate(context, "/inny")).toBeNull();
    const states = await evaluate(context, findEvidence(context, { latestPerName: true }));
    expect(states).toHaveLength(1);
  });

  test("poza repozytorium odcisk liczy treść plików i pomija katalogi zależności", async () => {
    const { bench, project } = setup({ "a.txt": "x\n", "node_modules/pkg/index.js": "1\n", "src/b.ts": "2\n" });
    const context = serviceContext(bench, project.dir);
    const first = await codeFingerprint(context, project.dir);
    expect(first.mode).toBe("files");
    expect(first.files).toBe(2);
    project.write("node_modules/pkg/index.js", "zmiana\n");
    expect((await codeFingerprint(context, project.dir)).id).toBe(first.id);
    project.write("src/b.ts", "3\n");
    const second = await codeFingerprint(context, project.dir, ["src"]);
    expect(second.id).not.toBe(first.id);
    expect(second.files).toBe(1);
    expect(fingerprintDelta(context, first.id, first.id)).toEqual({ known: true, changed: [] });
    expect(fingerprintDelta(context, "0000000000000000", first.id).known).toBe(false);
    expect(manifestFiles(context, { ...first, id: "0000000000000000" })).toBeNull();
  });
});
