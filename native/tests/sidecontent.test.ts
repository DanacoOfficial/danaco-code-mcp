// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { createHash } from "node:crypto";
import { existsSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import type { ResultEvent } from "../core/index.ts";
import { MemoryChannel, temporarySession } from "../core/testing.ts";
import { createNative } from "../index.ts";
import type { Native } from "../index.ts";

interface Bench {
  native: Native;
  sessionDir: string;
  project: string;
  put(name: string, text: string): string;
  text(name: string): string;
  call(tool: string, input: Record<string, unknown>): Promise<ResultEvent>;
}

const ALARM = /^!!! ALARM/;
const SOURCE = [
  "export function alpha(): number {",
  "  return 1;",
  "}",
  "",
  "export function beta(): number {",
  "  return 2;",
  "}",
  "",
  "export function gamma(): number {",
  "  return alpha() + beta();",
  "}",
  "",
].join("\n");

let opened: Bench | null = null;

const digest = (text: string): string => createHash("sha256").update(text, "utf8").digest("hex");

/** Pełny rejestr natywny z katalogiem projektu poza katalogiem sesji. */
function open(): Bench {
  const sessionDir = temporarySession("danaco-native-side-");
  const project = temporarySession("danaco-native-side-project-");
  const channel = new MemoryChannel();
  const native = createNative({ env: { PATH: process.env["PATH"], HOME: process.env["HOME"], TMPDIR: sessionDir, DANACO_SESSION: sessionDir }, cwd: project, channel });
  const call = (tool: string, input: Record<string, unknown>): Promise<ResultEvent> => {
    const receipt = native.submit(tool, input);
    if (!receipt.accepted) throw new Error(tool + ": " + receipt.text);
    return channel.result(receipt.id);
  };
  const put = (name: string, text: string): string => {
    writeFileSync(join(project, name), text);
    return join(project, name);
  };
  opened = { native, sessionDir, project, put, call, text: (name) => readFileSync(join(project, name), "utf8") };
  return opened;
}

afterEach(async () => {
  if (opened === null) return;
  await opened.native.shutdown();
  rmSync(opened.sessionDir, { recursive: true, force: true });
  rmSync(opened.project, { recursive: true, force: true });
  opened = null;
});

test("Write: nadpisanie gubiące sąsiednie funkcje wstrzymuje zapis, a potwierdzenie daje operację cofalną", async () => {
  const bench = open();
  const path = bench.put("kod.ts", SOURCE);
  await bench.call("Read", { file_path: path });
  const shorter = SOURCE.split("\n").slice(0, 4).join("\n");
  const blocked = await bench.call("Write", { file_path: path, content: shorter });
  expect(blocked.text).toMatch(ALARM);
  expect(blocked.text).toContain("function beta");
  expect(blocked.text).toContain("function gamma");
  expect(blocked.isError).toBe(true);
  expect(digest(bench.text("kod.ts"))).toBe(digest(SOURCE));
  const partial = await bench.call("Write", { file_path: path, content: shorter, intended: ["beta"] });
  expect(partial.text).toMatch(ALARM);
  expect(digest(bench.text("kod.ts"))).toBe(digest(SOURCE));
  const done = await bench.call("Write", { file_path: path, content: shorter, intended: ["beta", "gamma"] });
  expect(done.text).toMatch(/^OK .* op=op-\d+/);
  const undone = await bench.call("Undo", { action: "last" });
  expect(undone.isError).toBe(false);
  expect(digest(bench.text("kod.ts"))).toBe(digest(SOURCE));
});

test("Edit: fragment obejmujący dwie funkcje jest wstrzymany, a zmiana w celu nie narusza reszty pliku", async () => {
  const bench = open();
  const path = bench.put("kod.ts", SOURCE);
  await bench.call("Read", { file_path: path });
  const spanning = await bench.call("Edit", { file_path: path, old_string: "  return 1;\n}\n\nexport function beta(): number {\n  return 2;", new_string: "  return 3;" });
  expect(spanning.text).toMatch(ALARM);
  expect(spanning.text).toContain("alpha");
  expect(digest(bench.text("kod.ts"))).toBe(digest(SOURCE));
  const precise = await bench.call("Edit", { file_path: path, target: { symbol: "beta" }, old_string: "return 2;", new_string: "return 20;" });
  expect(precise.text).toMatch(/^OK /);
  const after = bench.text("kod.ts");
  expect(after).toBe(SOURCE.replace("return 2;", "return 20;"));
  expect(digest(after.slice(0, after.indexOf("export function beta")))).toBe(digest(SOURCE.slice(0, SOURCE.indexOf("export function beta"))));
  expect(digest(after.slice(after.indexOf("export function gamma")))).toBe(digest(SOURCE.slice(SOURCE.indexOf("export function gamma"))));
});

test("Edit: zamiana psująca składnię jest wycofana samoczynnie z podaniem miejsca", async () => {
  const bench = open();
  const path = bench.put("kod.ts", SOURCE);
  await bench.call("Read", { file_path: path });
  const event = await bench.call("Edit", { file_path: path, old_string: "return", new_string: "yield", replace_all: true });
  expect(event.text).toMatch(/^WYCOFANO op-\d+/);
  expect(event.text).toContain(path + ":");
  expect(digest(bench.text("kod.ts"))).toBe(digest(SOURCE));
});

test("Edit: klucz konfiguracji zmienia się bez naruszenia sąsiednich kluczy i komentarzy", async () => {
  const bench = open();
  const yaml = "# usługa\nserver:\n  port: 8080   # port nasłuchu\n  host: localhost\nclient:\n  port: 8080\n";
  const path = bench.put("conf.yaml", yaml);
  await bench.call("Read", { file_path: path });
  const event = await bench.call("Edit", { file_path: path, target: { key: "server.port" }, old_string: "8080", new_string: "9090" });
  expect(event.text).toMatch(/^OK /);
  expect(bench.text("conf.yaml")).toBe(yaml.replace("port: 8080   #", "port: 9090   #"));
});

test("Edit plan i apply: zamiana masowa wymaga planu, plan traci ważność po zmianie pliku, wykonanie jest transakcją cofalną", async () => {
  const bench = open();
  const first = bench.put("a.ts", "export const limit = 1;\nexport const limitMax = 2; // limit górny\n");
  const second = bench.put("b.ts", 'import { limit } from "./a.ts";\nexport const text = "limit";\nexport const twice = limit * 2;\n');
  const before = [bench.text("a.ts"), bench.text("b.ts")];
  const refused = await bench.call("Edit", { action: "apply", plan_id: "plan-999" });
  expect(refused.isError).toBe(true);
  await bench.call("Read", { file_path: first });
  await bench.call("Read", { file_path: second });
  const plan = await bench.call("Edit", { action: "plan", files: [first, second], old_string: "limit", new_string: "quota", replace_all: true });
  const planId = /plan-\d+/.exec(plan.text)?.[0] ?? "";
  expect(planId).not.toBe("");
  expect([bench.text("a.ts"), bench.text("b.ts")]).toEqual(before);
  writeFileSync(second, before[1] + "// zmiana po podglądzie\n");
  const stale = await bench.call("Edit", { action: "apply", plan_id: planId });
  expect(stale.isError).toBe(true);
  expect(stale.text).toContain("b.ts");
  expect(bench.text("a.ts")).toBe(before[0] ?? "");
  writeFileSync(second, before[1] ?? "");
  const fresh = await bench.call("Edit", { action: "plan", files: [first, second], old_string: "limit", new_string: "quota", replace_all: true });
  const applied = await bench.call("Edit", { action: "apply", plan_id: /plan-\d+/.exec(fresh.text)?.[0] ?? "" });
  expect(applied.isError).toBe(false);
  expect(bench.text("a.ts")).toBe("export const quota = 1;\nexport const limitMax = 2; // limit górny\n");
  expect(bench.text("b.ts")).toBe('import { quota } from "./a.ts";\nexport const text = "limit";\nexport const twice = quota * 2;\n');
  const preview = await bench.call("Undo", { action: "last" });
  expect([bench.text("a.ts"), bench.text("b.ts")]).not.toEqual(before);
  const undone = await bench.call("Undo", { action: "last", plan_id: /plan-\d+/.exec(preview.text)?.[0] ?? "" });
  expect(undone.isError).toBe(false);
  expect([bench.text("a.ts"), bench.text("b.ts")]).toEqual(before);
});

test("Delete: usunięcie pliku z importem w innym pliku wymienia odwołanie w podglądzie i wstrzymuje wykonanie", async () => {
  const bench = open();
  const removed = bench.put("util.ts", "export const helper = 1;\n");
  bench.put("main.ts", 'import { helper } from "./util.ts";\nexport const value = helper;\n');
  const plan = await bench.call("Delete", { action: "plan", paths: [removed], root: bench.project });
  expect(plan.text).toContain("main.ts");
  expect(existsSync(removed)).toBe(true);
  const planId = /plan-\d+/.exec(plan.text)?.[0] ?? "";
  const blocked = await bench.call("Delete", { action: "apply", plan_id: planId });
  expect(blocked.text).toMatch(ALARM);
  expect(blocked.text).toContain("main.ts");
  expect(existsSync(removed)).toBe(true);
  expect(bench.text("main.ts")).toContain("./util.ts");
});

test("Bash i PowerShell: masowa edycja i usuwanie nie dochodzą do plików", async () => {
  const bench = open();
  const path = bench.put("kod.ts", SOURCE);
  await bench.call("Read", { file_path: path });
  for (const command of ["sed -i 's/return/yield/' kod.ts", "rm kod.ts", "/bin/rm -f kod.ts", "find . -name '*.ts' -delete", "perl -pi -e 's/1/2/' kod.ts", "python3 -c \"import os; os.remove('kod.ts')\""]) {
    const event = await bench.call("Bash", { command });
    expect(event.text).toMatch(/^ERR destructive_command: /);
  }
  expect((await bench.call("Bash", { command: "echo x > kod.ts" })).text).toMatch(ALARM);
  expect((await bench.call("PowerShell", { command: "Remove-Item kod.ts" })).text).toMatch(/^ERR destructive_command: /);
  expect(digest(readFileSync(path, "utf8"))).toBe(digest(SOURCE));
});
