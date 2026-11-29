// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, describe, expect, test } from "bun:test";
import { readFileSync, realpathSync } from "node:fs";
import { tmpdir } from "node:os";
import { sha256 } from "../../../safety/index.ts";
import { MemoryLedger, createBench } from "./helpers.ts";
import type { Bench } from "./helpers.ts";

const A = "export const limit = 1;\nexport const other = 2;\n";
const B = 'import { limit } from "./a.ts";\nexport const twice = limit * 2;\n';

let bench: Bench;

function planId(text: string): string {
  return /^(plan-\d+):/.exec(text)?.[1] ?? "";
}

function open(ledger: MemoryLedger, env: Record<string, string> = {}): { a: string; b: string } {
  bench = createBench({ services: { reads: ledger }, env });
  return { a: bench.file("src/a.ts", A), b: bench.file("src/b.ts", B) };
}

afterEach(async () => {
  await bench.cleanup();
});

describe("Edit plan i apply: wymóg odczytu przed zmianą", () => {
  test("plan bez odczytu plików jest odrzucony jednym błędem z wykazem plików i nie powstaje", async () => {
    const ledger = new MemoryLedger();
    const { a, b } = open(ledger);
    const event = await bench.call("Edit", { action: "plan", files: [a, b], old_string: "limit", new_string: "quota" });
    expect(event.text).toStartWith("ERR not_read: Plików bez aktualnego odczytu w tej sesji: 2 w " + bench.path("src") + "/: a.ts, b.ts.");
    expect(event.text).toContain("known");
    expect((await bench.call("Edit", { action: "apply", plan_id: "plan-1" })).text).toStartWith("ERR plan_not_found");
    expect(bench.read("src/a.ts")).toBe(A);
    expect(bench.read("src/b.ts")).toBe(B);
  });

  test("odczyt części plików nie wystarcza; błąd wymienia wyłącznie plik nieodczytany", async () => {
    const ledger = new MemoryLedger();
    const { a, b } = open(ledger);
    ledger.markRead(a);
    const event = await bench.call("Edit", { action: "plan", files: [a, b], old_string: "limit", new_string: "quota" });
    expect(event.text).toStartWith("ERR not_read: Plik nie został odczytany w tej sesji: " + b);
  });

  test("plik zakresu bez dopasowania nie wymaga odczytu", async () => {
    const ledger = new MemoryLedger();
    const { a, b } = open(ledger);
    const idle = bench.file("src/c.ts", "export const none = 0;\n");
    ledger.markRead(a);
    ledger.markRead(b);
    const plan = await bench.call("Edit", { action: "plan", files: [a, b, idle], old_string: "limit", new_string: "quota" });
    expect(plan.text).toStartWith("plan-1: plików 2, zmian 3");
  });

  test("po odczycie plan powstaje, a wykonanie zapisuje i odnotowuje nową treść w rejestrze odczytów", async () => {
    const ledger = new MemoryLedger();
    const { a, b } = open(ledger);
    ledger.markRead(a);
    ledger.markRead(b);
    const plan = await bench.call("Edit", { action: "plan", files: [a, b], old_string: "limit", new_string: "quota" });
    expect(plan.isError).toBe(false);
    const done = await bench.call("Edit", { action: "apply", plan_id: planId(plan.text) });
    expect(done.text).toStartWith("OK plan-1 plików 2 zmian 3");
    expect(bench.read("src/a.ts")).toBe(A.replace("limit", "quota"));
    expect(ledger.seen(a)).toBe(sha256(readFileSync(a)));
    expect(ledger.seen(b)).toBe(sha256(readFileSync(b)));
  });

  test("plik zmieniony po odczycie daje stale w planie", async () => {
    const ledger = new MemoryLedger();
    const { a, b } = open(ledger);
    ledger.markRead(a);
    ledger.markRead(b);
    bench.file("src/b.ts", B + "// dopisek\n");
    const event = await bench.call("Edit", { action: "plan", files: [a, b], old_string: "limit", new_string: "quota" });
    expect(event.text).toStartWith("ERR stale: Plik zmienił się po odczycie: " + b);
  });

  test("known i expect_sha256 zastępują odczyt; niezgodna suma odrzuca plan", async () => {
    const ledger = new MemoryLedger();
    const { a, b } = open(ledger);
    const sums = { [a]: sha256(readFileSync(a)).slice(0, 12), [b]: sha256(readFileSync(b)) };
    expect((await bench.call("Edit", { action: "plan", files: [a, b], old_string: "limit", new_string: "quota", known: { ...sums, [b]: "0000000000" } })).text).toStartWith("ERR stale");
    expect((await bench.call("Edit", { action: "plan", files: [a, b], old_string: "limit", new_string: "quota", known: { [a]: "xyz" } })).text).toStartWith("ERR invalid_argument");
    expect((await bench.call("Edit", { action: "plan", files: [a, b], old_string: "limit", new_string: "quota", expect_sha256: "00000000" })).text).toStartWith("ERR invalid_argument");
    const relative = await bench.call("Edit", { action: "plan", files: [a, b], old_string: "limit", new_string: "quota", known: { "src/a.ts": sums[a] ?? "", "src/b.ts": sums[b] ?? "" } });
    expect(relative.text).toStartWith("plan-1: plików 2");
    const single = await bench.call("Edit", { action: "plan", file_path: a, old_string: "other", new_string: "second", expect_sha256: sums[a] });
    expect(single.text).toStartWith("plan-2: plików 1");
    expect((await bench.call("Edit", { action: "plan", file_path: a, old_string: "other", new_string: "second", expect_sha256: "00000000" })).text).toStartWith("ERR stale");
    const done = await bench.call("Edit", { action: "apply", plan_id: "plan-1" });
    expect(done.text).toStartWith("OK plan-1");
  });

  test("wykonanie sprawdza sumy z podglądu: zmiana pliku po podglądzie odrzuca apply, pliki bez zmian", async () => {
    const ledger = new MemoryLedger();
    const { a, b } = open(ledger);
    ledger.markRead(a);
    ledger.markRead(b);
    const plan = await bench.call("Edit", { action: "plan", files: [a, b], old_string: "limit", new_string: "quota" });
    bench.file("src/b.ts", B + "// zmiana po podglądzie\n");
    const done = await bench.call("Edit", { action: "apply", plan_id: planId(plan.text) });
    expect(done.isError).toBe(true);
    expect(done.text).toMatch(/^ERR (plan_stale|stale)/);
    expect(done.text).toContain("b.ts");
    expect(bench.read("src/a.ts")).toBe(A);
  });

  test("Operator wyłącza wymóg odczytu ustawieniem, agent nie ma takiego parametru", async () => {
    const { a, b } = open(new MemoryLedger(), { DANACO_TOOLS_FILES_WRITE_REQUIRE_READ: "0" });
    const plan = await bench.call("Edit", { action: "plan", files: [a, b], old_string: "limit", new_string: "quota" });
    expect(plan.text).toStartWith("plan-1: plików 2");
    const receipt = bench.harness.executor.submit("Edit", { action: "plan", files: [a, b], old_string: "limit", new_string: "quota", require_read: false });
    expect(receipt.accepted).toBe(false);
  });
});

describe("Edit plan: zatrzymanie w trakcie wyliczania", () => {
  test("zatrzymanie zadania przerywa wyliczanie przed zapisem i nie tworzy planu", async () => {
    bench = createBench();
    for (let index = 0; index < 80; index += 1) bench.file("many/f" + String(index) + ".ts", "export const limit = " + String(index) + ";\n");
    const receipt = bench.harness.executor.submit("Edit", { action: "plan", glob: "many/*.ts", old_string: "limit", new_string: "quota" });
    expect(receipt.accepted).toBe(true);
    const id = receipt.id ?? "";
    await new Promise((done) => setImmediate(done));
    bench.harness.executor.stop(id);
    const event = await bench.harness.channel.result(id);
    expect(event.text).toBe("ERR stopped: Zatrzymano przed zapisem; pliki bez zmian.");
    expect(event.state).toBe("stopped");
    expect((await bench.call("Edit", { action: "apply", plan_id: "plan-1" })).text).toStartWith("ERR plan_not_found");
    expect(bench.read("many/f0.ts")).toBe("export const limit = 0;\n");
  });
});

describe("Zapis poza korzeniami zapisu w trybie ścisłym", () => {
  test("SCOPE_MODE=deny odrzuca zapis poza korzeniami bez pytania o zgodę; zapis w korzeniu przechodzi", async () => {
    let asked = 0;
    bench = createBench({
      env: { DANACO_TOOLS_FILES_WRITE_SCOPE: "/nie/ten/katalog", DANACO_TOOLS_FILES_WRITE_SCOPE_MODE: "deny" },
      permission: async () => {
        asked += 1;
        return { behavior: "allow" };
      },
    });
    const path = bench.file("a.ts", A);
    const edit = await bench.call("Edit", { file_path: path, old_string: "limit = 1", new_string: "limit = 5" });
    expect(edit.text).toStartWith("ERR outside_scope: Zapis poza korzeniami zapisu Operatora: " + path);
    const write = await bench.call("Write", { file_path: bench.path("nowy.txt"), content: "x\n" });
    expect(write.text).toStartWith("ERR outside_scope");
    expect(asked).toBe(0);
    expect(bench.read("a.ts")).toBe(A);
    expect(bench.exists("nowy.txt")).toBe(false);
    await bench.cleanup();
    bench = createBench({ env: { DANACO_TOOLS_FILES_WRITE_SCOPE: "/nie/ten/katalog:" + realpathSync(tmpdir()), DANACO_TOOLS_FILES_WRITE_SCOPE_MODE: "deny" } });
    const inside = bench.file("b.ts", A);
    const allowed = await bench.call("Edit", { file_path: inside, old_string: "limit = 1", new_string: "limit = 5" });
    expect(allowed.text).toStartWith("OK " + inside);
  });
});
