// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, describe, expect, test } from "bun:test";
import { existsSync, readFileSync } from "node:fs";
import { makeBench, makeProject } from "./helpers.ts";
import type { Bench, Project } from "./helpers.ts";

const BUN_TEST = `import { describe, expect, test } from "bun:test";
import { value } from "./lib.ts";
describe("grupa", () => {
  test("dobry", () => { expect(1).toBe(1); });
  test("zmienny", () => { expect(value()).toBe(1); });
  test.skip("pominięty", () => {});
});
`;

let bench: Bench | null = null;
let project: Project | null = null;

function setup(files: Record<string, string>, git = false): { bench: Bench; project: Project } {
  project = makeProject(files, { git });
  bench = makeBench(project.dir);
  return { bench, project };
}

afterEach(async () => {
  await bench?.close();
  project?.remove();
  bench = null;
  project = null;
});

describe("TestRun z frameworkiem bun", () => {
  test("zwraca liczniki, odcisk i treść awarii, a potem wykrywa naprawę i regresję", async () => {
    const { bench, project } = setup({ "bunfig.toml": "", "lib.ts": "export const value = () => 2;\n", "a.test.ts": BUN_TEST }, true);
    const first = await bench.call("TestRun");
    expect(first.isError).toBe(true);
    expect(first.text).toMatch(/^FAIL run-\d+ bun: 1 ok, 1 fail, 1 skip w [0-9.]+s \| kod 1 \| odcisk [0-9a-f]{16}/);
    expect(first.text).toContain("FAIL a.test.ts > grupa > zmienny");
    expect(first.text).toContain("Expected: 1");
    expect(first.text).toContain("ponowienie nieudanych: TestRun action=failed run_id=");
    expect(first.text).not.toContain("REGRESJE");

    project.write("lib.ts", "export const value = () => 1;\n");
    const second = await bench.call("TestRun");
    expect(second.isError).toBe(false);
    expect(second.text).toMatch(/^PASS run-\d+ bun: 2 ok, 0 fail, 1 skip/);
    expect(second.text).toContain("naprawione (1): a.test.ts > grupa > zmienny");

    project.write("lib.ts", "export const value = () => 3;\n");
    const third = await bench.call("TestRun", { slowest: 1 });
    expect(third.text).toContain("REGRESJE (1) względem run-");
    const data = third.data as { regressions: string[]; fingerprint: string; counts: { failed: number } };
    expect(data.regressions).toEqual(["a.test.ts::grupa::zmienny"]);
    expect(data.counts.failed).toBe(1);
    expect(data.fingerprint).not.toBe((second.data as { fingerprint: string }).fingerprint);
  });

  test("ponawia wyłącznie nieudane testy", async () => {
    const { bench } = setup({ "bunfig.toml": "", "lib.ts": "export const value = () => 2;\n", "a.test.ts": BUN_TEST });
    const first = await bench.call("TestRun", { framework: "bun" });
    const runId = (first.data as { run_id: string }).run_id;
    const again = await bench.call("TestRun", { action: "failed", run_id: runId });
    expect(again.text).toMatch(/^ponowiono 1 z run-\d+: nadal nieudane 1\nFAIL run-\d+ bun: 0 ok, 1 fail, [0-9]+ skip/);
    expect((again.data as { rerun_of: string }).rerun_of).toBe(runId);
    const latest = await bench.call("TestRun", { action: "failed" });
    expect(latest.text).toContain("ponowiono 1 z run-");
  });

  test("wynik potwierdzony pojawia się przed zakończeniem procesu, a pełny wynik trafia do pliku sesji", async () => {
    const { bench } = setup({ "bunfig.toml": "", "lib.ts": "export const value = () => 1;\n", "a.test.ts": BUN_TEST });
    const receipt = bench.harness.executor.submit("TestRun", {});
    expect(receipt.accepted).toBe(true);
    expect(["running", "queued"]).toContain(receipt.state);
    expect(bench.harness.channel.of("result")).toHaveLength(0);
    const event = await bench.harness.channel.result(receipt.id);
    expect(event.resultPath.startsWith(bench.harness.sessionDir)).toBe(true);
    expect(readFileSync(event.resultPath, "utf8")).toContain("PASS run-");
    expect(existsSync(bench.harness.sessionDir + "/native/verify/runs/" + (event.data as { run_id: string }).run_id + ".json")).toBe(true);
  });
});

describe("TestRun z własnym poleceniem", () => {
  test("czyta wyjście TAP i pokazuje zapisany przebieg", async () => {
    const { bench } = setup({ "README.md": "x\n" });
    const event = await bench.call("TestRun", { command: "printf 'ok 1 - pierwszy\\nnot ok 2 - drugi\\nok 3 - trzeci # SKIP brak\\n'; exit 1" });
    expect(event.text).toMatch(/^FAIL run-\d+ custom: 1 ok, 1 fail, 1 skip/);
    expect(event.text).toContain("FAIL drugi");
    const shown = await bench.call("TestRun", { action: "show", status: "all", test: "pierw" });
    expect(shown.text).toContain("PASS pierwszy");
    expect(shown.text).not.toContain("FAIL drugi");
    const none = await bench.call("TestRun", { action: "show", status: "skip", test: "nieistniejący" });
    expect(none.text).toContain("brak przypadków o statusie skip");
    const list = await bench.call("TestRun", { action: "list" });
    expect(list.text.split("\n")).toHaveLength(1);
    const rerun = await bench.call("TestRun", { action: "failed" });
    expect(rerun.text).toContain("uwaga: ten framework nie wybiera pojedynczych testów");
  });

  test("failed bez run_id pomija przebieg, którego ponowienie już przeszło", async () => {
    const { bench, project } = setup({ "wynik.tap": "ok 1 - pierwszy\nnot ok 2 - drugi\n" });
    const first = await bench.call("TestRun", { command: "cat wynik.tap; grep -q 'not ok' wynik.tap && exit 1; exit 0" });
    expect(first.text).toMatch(/^FAIL run-\d+ custom: 1 ok, 1 fail/);
    project.write("wynik.tap", "ok 1 - pierwszy\nok 2 - drugi\n");
    const fixed = await bench.call("TestRun", { action: "failed" });
    expect(fixed.text).toMatch(/^ponowiono 1 z run-\d+: nadal nieudane 0\nPASS run-/);
    const again = await bench.call("TestRun", { action: "failed" });
    expect(again.text).toStartWith("ERR not_found: Brak przebiegu z awariami");
  });

  test("zgłasza błąd przebiegu bez przypadków z końcem wyjścia", async () => {
    const { bench } = setup({ "README.md": "x\n" });
    const event = await bench.call("TestRun", { command: "echo awaria kompilacji >&2; exit 2" });
    expect(event.text).toMatch(/^ERROR run-\d+ custom: liczniki nieznane/);
    expect(event.text).toContain("awaria kompilacji");
    expect(event.text).toContain("wyjście: ");
    expect(event.isError).toBe(true);
  });

  test("przekroczenie limitu czasu kończy proces i daje błąd", async () => {
    const { bench } = setup({ "README.md": "x\n", "dlugie.sh": "head -c 40000000000 /dev/zero | sha256sum\n" });
    const event = await bench.call("TestRun", { command: "bash dlugie.sh", timeout_s: 1 });
    expect(event.text).toMatch(/^ERROR run-\d+ custom: liczniki nieznane w [0-9.]+s \| limit czasu/);
    expect(event.text).toContain("uwaga: przekroczono limit czasu 1 s");
  });

  test("odrzuca polecenia czekające, niszczące i brak frameworka", async () => {
    const { bench } = setup({ "README.md": "x\n" });
    expect((await bench.call("TestRun", { command: "sleep 5 && make test" })).text).toContain("ERR waiting_command");
    expect((await bench.call("TestRun", { command: "rm -rf build && make test" })).text).toContain("ERR destructive_command");
    expect((await bench.call("TestRun")).text).toContain("ERR framework_not_found");
    expect((await bench.call("TestRun", { framework: "custom" })).text).toContain("ERR invalid_argument");
    expect((await bench.call("TestRun", { action: "failed" })).text).toContain("ERR not_found");
    expect((await bench.call("TestRun", { action: "list" })).text).toBe("brak przebiegów testów w tej sesji");
    expect(bench.harness.executor.submit("TestRun", { wait_s: 3 }).accepted).toBe(false);
  });

  test("brak zgody zatrzymuje przebieg przed uruchomieniem procesu", async () => {
    project = makeProject({ "README.md": "x\n" });
    bench = makeBench(project.dir, { overrides: { permission: async () => ({ behavior: "deny", reason: "polityka" }) } });
    const event = await bench.call("TestRun", { command: "echo ok 1 - a" });
    expect(event.text).toContain("ERR permission_denied");
    expect(event.text).toContain("polityka");
  });

  test("wynik długi zachowuje wiersz zbiorczy w limicie i wskazuje plik", async () => {
    const { bench } = setup({ "README.md": "x\n" });
    const event = await bench.call("TestRun", { command: "for i in $(seq 1 60); do echo \"not ok $i - przypadek numer $i z długą nazwą\"; done; exit 1", failures: 60 });
    expect(event.text.split("\n")[0]).toMatch(/^FAIL run-\d+ custom: 0 ok, 60 fail, 0 skip/);
    expect(event.text).toMatch(/\[pominięto [0-9]+ zn\.; pełny wynik: \//);
    expect(event.text.length).toBeLessThan(1200);
  });
});
