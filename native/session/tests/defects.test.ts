// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { execFileSync } from "node:child_process";
import { mkdirSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import type { Receipt, ResultEvent } from "../../core/index.ts";
import { MemoryChannel, temporarySession } from "../../core/testing.ts";
import { createNative } from "../../index.ts";

interface Bench {
  sessionDir: string;
  agent(tool: string, input: Record<string, unknown>): Promise<ResultEvent>;
  operator(tool: string, input: Record<string, unknown>): Promise<ResultEvent>;
}

const cleanups: Array<() => void | Promise<void>> = [];

afterEach(async () => {
  for (const cleanup of cleanups.splice(0).reverse()) await cleanup();
});

function open(): Bench {
  const sessionDir = temporarySession("danaco-native-defects-");
  const channel = new MemoryChannel();
  const native = createNative({ env: { PATH: process.env["PATH"], HOME: process.env["HOME"], TMPDIR: sessionDir, DANACO_SESSION: sessionDir }, cwd: sessionDir, channel });
  const settle = (receipt: Receipt): Promise<ResultEvent> => {
    if (!receipt.accepted) throw new Error(receipt.text);
    return channel.result(receipt.id);
  };
  cleanups.push(async () => {
    await native.shutdown();
    rmSync(sessionDir, { recursive: true, force: true });
  });
  return { sessionDir, agent: (tool, input) => settle(native.submit(tool, input)), operator: (tool, input) => settle(native.operator(tool, input)) };
}

/** Katalog poza katalogiem sesji; z `repository` staje się repozytorium git z jedną rewizją. */
function directory(files: Record<string, string>, repository = false): string {
  const root = temporarySession("korzen-usterek-");
  cleanups.push(() => rmSync(root, { recursive: true, force: true }));
  for (const [name, content] of Object.entries(files)) {
    mkdirSync(join(root, name, ".."), { recursive: true });
    writeFileSync(join(root, name), content);
  }
  if (!repository) return root;
  const git = (...args: string[]): string => execFileSync("git", ["-C", root, "-c", "user.name=t", "-c", "user.email=t@e.invalid", ...args], { encoding: "utf8", stdio: ["ignore", "pipe", "pipe"] });
  git("init", "-q", "-b", "main");
  git("add", "-A");
  git("commit", "-q", "-m", "base");
  return root;
}

async function attach(bench: Bench, input: Record<string, unknown>): Promise<void> {
  const { write_scope: scope, ...root } = input;
  const added = await bench.operator("SessionWorkspace", { action: "add", ...root });
  expect([added.text, added.isError]).toEqual([added.text, false]);
  if (scope === undefined) return;
  const narrowed = await bench.operator("SessionWorkspace", { action: "set", alias: root["alias"], write_scope: scope });
  expect([narrowed.text, narrowed.isError]).toEqual([narrowed.text, false]);
}

test("SessionPolicy przewiduje odmowę zapisu w korzeniu tylko do odczytu, poza zakresem zapisu korzenia i poza korzeniami", async () => {
  const bench = open();
  const main = directory({ "src/a.ts": "export const a = 1;\n", "README.md": "# main\n" });
  const lib = directory({ "b.txt": "beta\n" });
  const outside = directory({});
  await attach(bench, { path: main, alias: "main", mode: "write", write_scope: ["src"] });
  await attach(bench, { path: lib, alias: "lib", mode: "read" });

  const readOnly = await bench.agent("SessionPolicy", { tool: "Write", input: { file_path: "lib:nowy.txt", content: "x\n" } });
  expect(readOnly.text).toStartWith("deny Write [write]");
  expect(readOnly.text).toContain("deny przestrzeń robocza: workspace_read_only: file_path=lib:nowy.txt");
  expect((await bench.agent("Write", { file_path: "lib:nowy.txt", content: "x\n" })).text).toStartWith("ERR workspace_read_only");

  const absolute = await bench.agent("SessionPolicy", { tool: "Write", input: { file_path: join(lib, "nowy.txt"), content: "x\n" } });
  expect(absolute.text).toContain("deny przestrzeń robocza: workspace_read_only");

  const scoped = await bench.agent("SessionPolicy", { tool: "Write", input: { file_path: "main:README.md", content: "x\n" } });
  expect(scoped.text).toContain("deny przestrzeń robocza: workspace_scope: file_path=main:README.md");
  expect((await bench.agent("Write", { file_path: "main:README.md", content: "x\n" })).text).toStartWith("ERR workspace_scope");

  const beyond = await bench.agent("SessionPolicy", { tool: "Write", input: { file_path: join(outside, "nowy.txt"), content: "x\n" } });
  expect(beyond.text).toContain("deny przestrzeń robocza: workspace_outside");

  const escaping = await bench.agent("SessionPolicy", { tool: "Read", input: { file_path: "lib:../poza.txt" } });
  expect(escaping.text).toContain("deny przestrzeń robocza: workspace_outside: file_path=lib:../poza.txt");

  const allowed = await bench.agent("SessionPolicy", { tool: "Write", input: { file_path: "main:src/nowy.ts", content: "x\n" }, verbose: true });
  expect(allowed.text).toStartWith("allow Write [write]");
  expect(allowed.text).toContain("allow przestrzeń robocza: zapis w korzeniach do zapisu: 1");
  const reading = await bench.agent("SessionPolicy", { tool: "Read", input: { file_path: "lib:b.txt" }, verbose: true });
  expect(reading.text).toContain("allow przestrzeń robocza: wywołanie niczego nie zapisuje");
});

test("SessionPolicy odmawia dla obszaru stanu Operatora, a polecenia paths i rules uwzględniają korzenie", async () => {
  const bench = open();
  const main = directory({ "src/a.ts": "export const a = 1;\n" });
  const lib = directory({ "b.txt": "beta\n" });
  await attach(bench, { path: main, alias: "main", mode: "write", write_scope: ["src"] });
  await attach(bench, { path: lib, alias: "lib", mode: "read" });
  const state = join(bench.sessionDir, "native", "session", "workspace", "state.json");

  const sealed = await bench.agent("SessionPolicy", { tool: "Write", input: { file_path: state, content: "{}" } });
  expect(sealed.text).toStartWith("deny Write [write]");
  expect(sealed.text).toContain("deny strażnica ścieżek: ścieżka chroniona: file_path=" + state);

  const rows = await bench.agent("SessionPolicy", { action: "paths", paths: ["lib:b.txt", "main:src/a.ts", "main:a.txt", state, join(bench.sessionDir, "notatka.txt")] });
  expect(rows.text.split("\n")).toEqual([
    "deny lib:b.txt: przestrzeń robocza: workspace_read_only",
    "allow main:src/a.ts",
    "deny main:a.txt: przestrzeń robocza: workspace_scope",
    "deny " + state + ": ścieżka chroniona",
    "allow " + join(bench.sessionDir, "notatka.txt"),
  ]);
  const read = await bench.agent("SessionPolicy", { action: "paths", op: "read", paths: ["lib:b.txt", "main:a.txt"] });
  expect(read.text.split("\n")).toEqual(["allow lib:b.txt", "allow main:a.txt"]);

  const rules = await bench.agent("SessionPolicy", { action: "rules" });
  expect(rules.text).toContain("przestrzeń robocza: main=zapis (zakres: src), lib=odczyt");

  const command = await bench.agent("SessionPolicy", { tool: "Bash", input: { command: "echo x > " + join(lib, "b.txt") } });
  expect(command.text).toContain("deny przestrzeń robocza: workspace_read_only: command=" + join(lib, "b.txt"));
});

test("SessionPolicy bez korzeni przestrzeni roboczej nie dodaje warstwy", async () => {
  const bench = open();
  const plain = await bench.agent("SessionPolicy", { tool: "Write", input: { file_path: join(bench.sessionDir, "a.txt"), content: "x" }, verbose: true });
  expect(plain.text).not.toContain("przestrzeń robocza");
  const rules = await bench.agent("SessionPolicy", { action: "rules" });
  expect(rules.text).toContain("przestrzeń robocza: bez korzeni");
});

test("SessionPolicy rules podaje ścieżki strażnicy w katalogu sesji zapisem zwięzłym, także przy długim katalogu sesji", async () => {
  const parent = temporarySession("danaco-native-defects-long-");
  const long = join(parent, "k".repeat(200));
  mkdirSync(long);
  cleanups.push(() => rmSync(parent, { recursive: true, force: true }));
  const saved = process.env["TMPDIR"];
  process.env["TMPDIR"] = long;
  let bench: Bench;
  try {
    bench = open();
  } finally {
    if (saved === undefined) delete process.env["TMPDIR"];
    else process.env["TMPDIR"] = saved;
  }
  const rules = await bench.agent("SessionPolicy", { action: "rules" });
  expect(rules.text).toContain("strażnica ścieżek: katalogi Operatora $DANACO_SESSION/native/");
  expect(rules.text).not.toContain(bench.sessionDir);
  expect(rules.text).toContain("przestrzeń robocza: bez korzeni");
});

test("SessionWorkspace checkpoint tworzy punkt repozytorium z zakresem zapisu, a korzeń tylko do odczytu zostaje odrzucony", async () => {
  const bench = open();
  const main = directory({ "src/a.ts": "export const a = 1;\n", "README.md": "# main\n" }, true);
  const lib = directory({ "b.txt": "beta\n" }, true);
  await attach(bench, { path: main, alias: "main", mode: "write", write_scope: ["src"] });
  writeFileSync(join(main, "src", "a.ts"), "export const a = 2;\n");
  const point = await bench.agent("SessionWorkspace", { action: "checkpoint", label: "przed zmianą" });
  expect([point.text, point.isError]).toEqual([point.text, false]);
  expect(point.text).toMatch(/main: cp-[0-9]+/);
  const refs = execFileSync("git", ["-C", main, "for-each-ref", "--format=%(refname)", "refs/danaco/checkpoints"], { encoding: "utf8" });
  expect(refs.trim().split("\n")).toHaveLength(1);
  expect(execFileSync("git", ["-C", main, "status", "--porcelain"], { encoding: "utf8" })).toBe(" M src/a.ts\n");

  await attach(bench, { path: lib, alias: "lib", mode: "read" });
  const mixed = await bench.agent("SessionWorkspace", { action: "checkpoint", aliases: ["lib"] });
  expect(mixed.isError).toBe(true);
  expect(mixed.text).toContain("lib: BŁĄD");
  expect(execFileSync("git", ["-C", lib, "for-each-ref", "refs/danaco/checkpoints"], { encoding: "utf8" })).toBe("");
});
