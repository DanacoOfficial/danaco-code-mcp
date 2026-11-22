// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { existsSync, mkdirSync, readFileSync, readdirSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import type { ResultEvent } from "../../../core/index.ts";
import { createHarness, temporarySession } from "../../../core/testing.ts";
import type { TestHarness } from "../../../core/testing.ts";
import { ALARM_MARK } from "../../../safety/index.ts";
import { tools } from "../index.ts";

interface Bench {
  harness: TestHarness;
  root: string;
  file(relative: string, content?: string): string;
  call(input: Record<string, unknown>): Promise<ResultEvent>;
}

const opened: Bench[] = [];

function createBench(env: Record<string, string> = {}): Bench {
  const root = realpathSync(temporarySession("danaco-delete-side-"));
  const harness = createHarness(tools, { program: "files", env: { DANACO_TOOLS_CORE_RESULT_LIMIT: "20000", ...env }, overrides: { cwd: root } });
  const bench: Bench = {
    harness,
    root,
    file(relative, content = "treść\n") {
      const path = join(root, relative);
      mkdirSync(dirname(path), { recursive: true });
      writeFileSync(path, content);
      return path;
    },
    async call(input) {
      const receipt = harness.executor.submit("Delete", input);
      if (!receipt.accepted) throw new Error(receipt.text);
      return harness.channel.result(receipt.id);
    },
  };
  opened.push(bench);
  return bench;
}

/** Treść wszystkich plików drzewa poza wskazanymi ścieżkami: dowód, że usunięcie nie naruszyło sąsiadów. */
function snapshot(root: string, except: readonly string[], base = root): Record<string, string> {
  const found: Record<string, string> = {};
  for (const entry of readdirSync(root, { withFileTypes: true })) {
    const path = join(root, entry.name);
    if (except.some((skipped) => path === skipped || path.startsWith(skipped + "/"))) continue;
    if (entry.isDirectory()) Object.assign(found, snapshot(path, except, base));
    else found[path.slice(base.length + 1)] = readFileSync(path, "utf8");
  }
  return found;
}

afterEach(async () => {
  for (const item of opened.splice(0)) {
    await item.harness.executor.shutdown();
    item.harness.cleanup();
    rmSync(item.root, { recursive: true, force: true });
  }
});

test("katalog: odwołanie do pliku z wnętrza usuwanego katalogu jest w podglądzie, wstrzymuje wykonanie i wraca w wyniku", async () => {
  const bench = createBench();
  const removed = join(bench.root, "lib");
  bench.file("lib/parser.ts", "export const parse = 1;\n");
  bench.file("lib/inner/format.ts", 'import { parse } from "../parser";\nexport const format = parse;\n');
  bench.file("lib2/other.ts", "export const other = 2;\n");
  bench.file("lib.ts", "export const lib = 3;\n");
  bench.file("src/app.ts", 'import { format } from "../lib/inner/format";\nexport const out = format;\n');
  const before = snapshot(bench.root, [removed]);
  const preview = await bench.call({ paths: ["lib"], recursive: true });
  expect(preview.text).toStartWith(ALARM_MARK);
  expect(preview.text).toContain("odwołanie w src/app.ts (w. 1)");
  expect(preview.text).toContain("pozostałe odwołania do „format.ts”");
  expect(preview.text).not.toContain("lib/inner/format.ts (w. 1)");
  expect(preview.text).not.toContain("odwołanie w lib.ts");
  expect(existsSync(removed)).toBe(true);
  const blocked = await bench.call({ action: "apply", plan_id: "plan-1" });
  expect(blocked.text).toStartWith(ALARM_MARK);
  expect(blocked.isError).toBe(true);
  expect(existsSync(join(removed, "inner", "format.ts"))).toBe(true);
  const applied = await bench.call({ action: "apply", plan_id: "plan-1", intended: ["src/app.ts"] });
  expect(applied.isError).toBe(false);
  expect(applied.text).toMatch(/^op-1 usunięto do kosza sesji: pozycji 1/);
  expect(applied.text).toContain("pozostałe odwołania do „format.ts”");
  expect(existsSync(removed)).toBe(false);
  expect(snapshot(bench.root, [removed])).toEqual(before);
});

test("limit pozycji kontroli obejmuje także pliki z wnętrza katalogu i jest podany w podglądzie", async () => {
  const bench = createBench({ DANACO_TOOLS_FILES_DELETE_REFERENCE_TARGETS: "1" });
  bench.file("lib/parser.ts", "export const parse = 1;\n");
  bench.file("lib/render.ts", "export const render = 1;\n");
  const preview = await bench.call({ paths: ["lib"], recursive: true });
  expect(preview.text).toContain("Kontrola kompletności nie objęła 2 pozycji (limit Operatora).");
});

test("wzorzec nazw usuwa wyłącznie pasujące pliki; sąsiedzi o podobnych nazwach znak w znak", async () => {
  const bench = createBench();
  const first = bench.file("out/a.tmp", "a\n");
  const second = bench.file("out/b.tmp", "b\n");
  bench.file("out/a.tmp.keep", "zostaje\n");
  bench.file("out/atmp", "zostaje\n");
  bench.file("inne/c.tmp", "poza wzorcem\n");
  const before = snapshot(bench.root, [first, second]);
  const preview = await bench.call({ paths: ["out/*.tmp"] });
  expect(preview.text).toContain("pozycji 2");
  expect(snapshot(bench.root, [])).toEqual({ ...before, "out/a.tmp": "a\n", "out/b.tmp": "b\n" });
  const applied = await bench.call({ action: "apply", plan_id: "plan-1" });
  expect(applied.isError).toBe(false);
  expect(snapshot(bench.root, [])).toEqual(before);
});

test("plik dopisany do katalogu po podglądzie unieważnia plan; nic nie jest usuwane", async () => {
  const bench = createBench();
  bench.file("dane/a.txt", "a\n");
  await bench.call({ paths: ["dane"], recursive: true });
  const late = bench.file("dane/nowy.txt", "powstał po podglądzie\n");
  const applied = await bench.call({ action: "apply", plan_id: "plan-1" });
  expect(applied.isError).toBe(true);
  expect(applied.text).toStartWith("ERR plan_stale");
  expect(readFileSync(late, "utf8")).toBe("powstał po podglądzie\n");
  expect(existsSync(join(bench.root, "dane", "a.txt"))).toBe(true);
});

test("restore wybranej pozycji nie zmienia plików zmienionych po usunięciu", async () => {
  const bench = createBench();
  const first = bench.file("a.txt", "a\n");
  const second = bench.file("b.txt", "b\n");
  const kept = bench.file("c.txt", "c\n");
  await bench.call({ paths: ["a.txt", "b.txt"] });
  await bench.call({ action: "apply", plan_id: "plan-1" });
  writeFileSync(kept, "c po zmianie\n");
  writeFileSync(second, "b utworzony na nowo\n");
  const restored = await bench.call({ action: "restore", operation_id: "op-1", paths: ["a.txt"] });
  expect(restored.isError).toBe(false);
  expect(readFileSync(first, "utf8")).toBe("a\n");
  expect(readFileSync(second, "utf8")).toBe("b utworzony na nowo\n");
  expect(readFileSync(kept, "utf8")).toBe("c po zmianie\n");
  const conflict = await bench.call({ action: "restore", operation_id: "op-1", paths: ["b.txt"] });
  expect(conflict.isError).toBe(true);
  expect(readFileSync(second, "utf8")).toBe("b utworzony na nowo\n");
});
