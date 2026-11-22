// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { createBench } from "./helpers.ts";
import type { Bench } from "./helpers.ts";

let bench: Bench | null = null;

afterEach(async () => {
  await bench?.close();
  bench = null;
});

test("katalog sesji i katalog bieżący nie są zwolnione ze strażnicy, gdy leżą w katalogu roboczym Operatora", async () => {
  bench = createBench();
  const sessionDir = bench.harness.sessionDir;
  const inside = createBench({ env: { DANACO_TOOLS_TERMINAL_SCRATCH_PATHS: join(sessionDir, "..") + ":" + bench.workspace } });
  try {
    const store = join(inside.harness.sessionDir, "native", "safety");
    mkdirSync(store, { recursive: true });
    writeFileSync(join(store, "migawka.txt"), "migawka\n");
    writeFileSync(join(inside.workspace, "dane.txt"), "treść\n");
    for (const command of ["rm -rf " + store, "rm -rf " + inside.harness.sessionDir, "rm -rf " + inside.workspace, "rm -rf " + join(inside.workspace, "..")]) {
      const event = await inside.bash(command);
      expect(event.text).toMatch(/^ERR destructive_command: /);
    }
    const overwrite = await inside.bash("echo x > " + join(store, "migawka.txt"));
    expect(overwrite.text).toMatch(/^!!! ALARM/);
    expect(readFileSync(join(store, "migawka.txt"), "utf8")).toBe("migawka\n");
    expect(existsSync(join(inside.workspace, "dane.txt"))).toBe(true);
  } finally {
    await inside.close();
  }
});

test("plik w katalogu roboczym Operatora poza katalogiem sesji pozostaje zwolniony", async () => {
  bench = createBench();
  const target = join(bench.scratch, "tymczasowy.txt");
  writeFileSync(target, "x\n");
  const event = await bench.bash("rm " + target);
  expect(event.text).toMatch(/^OK /);
  expect(existsSync(target)).toBe(false);
});

test("parametr cwd wskazujący katalog chroniony jest odrzucany", async () => {
  bench = createBench();
  const secret = join(bench.workspace, ".ssh");
  mkdirSync(secret);
  const event = await bench.bash("pwd", { cwd: secret });
  expect(event.text).toMatch(/^ERR protected_path: /);
});

test("zapis poleceniem do wnętrza repozytorium git jest odrzucany", async () => {
  bench = createBench();
  mkdirSync(join(bench.workspace, ".git"));
  writeFileSync(join(bench.workspace, ".git", "config"), "[core]\n");
  const event = await bench.bash("echo x > .git/config", { intended: [".git/config"] });
  expect(event.text).toMatch(/^ERR protected_path: /);
  expect(readFileSync(join(bench.workspace, ".git", "config"), "utf8")).toBe("[core]\n");
});
