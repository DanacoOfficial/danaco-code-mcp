// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterAll, beforeAll, describe, expect, test } from "bun:test";
import { symlinkSync } from "node:fs";
import { join } from "node:path";
import { createBench } from "./helpers.ts";
import type { Bench } from "./helpers.ts";

let bench: Bench;

beforeAll(() => {
  bench = createBench();
});

afterAll(async () => {
  await bench.close();
});

describe("Stat", () => {
  test("jedna ścieżka to jeden wiersz bez podsumowania", async () => {
    const out = await bench.call("Stat", { paths: ["src/app.ts"] });
    expect(out.text).toMatch(new RegExp("^" + join(bench.root, "src/app.ts") + "\\tfile\\t445\\t\\d{4}-\\d\\d-\\d\\dT\\d\\d:\\d\\d:\\d\\dZ$"));
    expect(out.text.length).toBeLessThanOrEqual(130 + bench.root.length);
  });

  test("wiele ścieżek: podsumowanie, brakujące i chronione", async () => {
    const out = await bench.call("Stat", { paths: ["src/app.ts", "docs", "nope.txt", ".env"] });
    const lines = out.text.split("\n");
    expect(lines[0]).toBe(bench.root + "/ · 4 ścieżki, 445B, brak: 1, chronione: 1 · type size mtime");
    expect(lines[1]).toStartWith("src/app.ts\tfile\t445\t");
    expect(lines[2]).toStartWith("docs\tdir\t");
    expect(lines[3]).toBe("nope.txt\tmissing");
    expect(lines[4]).toBe(".env\tprotected");
  });

  test("wzorce glob w paths rozwijają się do plików", async () => {
    const out = await bench.call("Stat", { paths: ["src/*.ts", "config.*"], columns: ["size"] });
    expect(out.text.split("\n").slice(1).map((row) => row.split("\t")[0])).toEqual(["src/app.ts", "src/big.ts", "config.toml", "config.yaml"]);
    expect((await bench.call("Stat", { paths: ["*.xyz"] })).text).toBe("brak ścieżek pasujących do wzorców");
  });

  test("kolumny treści, hash i known", async () => {
    const out = await bench.call("Stat", { paths: ["src/app.ts", "notes.txt", "logo.png"], columns: ["exists", "lines", "encoding", "eol", "symbols", "mode", "account", "protected"], hash: true });
    const lines = out.text.split("\n");
    expect(lines[1]).toMatch(/^src\/app\.ts\tyes\t25\tutf-8\tLF\t4\t\d{3}\t[^\t:]+:[^\t:]+\tno\t[0-9a-f]{12}$/);
    expect(lines[2]).toContain("\t3\tutf-8\tCRLF\t0\t");
    expect(lines[3]).toContain("\t-\tbinary\t-\t-\t");
    const sha = lines[1]?.split("\t").pop() ?? "";
    const known = await bench.call("Stat", { paths: ["src/app.ts", "notes.txt"], known: { "src/app.ts": sha, "notes.txt": "ffffffff" } });
    expect(known.text.split("\n")[1]).toStartWith("src/app.ts\t=\tfile");
    expect(known.text.split("\n")[2]).toStartWith("notes.txt\tfile");
    const missing = await bench.call("Stat", { paths: ["nope"], columns: ["exists"] });
    expect(missing.text).toEndWith("nope\tno");
  });

  test("dowiązanie i plik ponad limit odczytu", async () => {
    symlinkSync(join(bench.root, "notes.txt"), join(bench.root, "alias.txt"));
    const link = await bench.call("Stat", { paths: ["alias.txt"], columns: ["type", "symlink"] });
    expect(link.text).toEndWith("alias.txt\tlink\t" + join(bench.root, "notes.txt"));
    const small = createBench({ DANACO_TOOLS_FILES_READ_MAX_BYTES: "100", DANACO_TOOLS_FILES_STAT_MAX_PATHS: "2" });
    const big = await small.call("Stat", { paths: ["src/big.ts"], columns: ["lines", "sha256"] });
    expect(big.text).toMatch(/big\.ts\t-\t[0-9a-f]{12}$/);
    const cut = await small.call("Stat", { paths: ["src/*"] });
    expect(cut.text.split("\n")[0]).toContain("ucięto do limitu 2");
    await small.close();
  });

  test("kolumna git podaje stan plików w repozytorium", async () => {
    const repo = createBench();
    repo.write(".gitignore", "*.log\n");
    repo.write("build.log", "x\n");
    Bun.spawnSync(["git", "init", "-q", repo.root]);
    Bun.spawnSync(["git", "-C", repo.root, "add", "config.toml", "config.yaml"]);
    Bun.spawnSync(["git", "-C", repo.root, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "-m", "init"]);
    repo.write("config.yaml", "name: zmiana\n");
    const out = await repo.call("Stat", { paths: ["config.toml", "config.yaml", "notes.txt", "build.log", "nope"], columns: ["git"] });
    expect(out.text.split("\n").slice(1)).toEqual(["config.toml\tclean", "config.yaml\tmodified", "notes.txt\tuntracked", "build.log\tignored", "nope\tmissing"]);
    const outside = await bench.call("Stat", { paths: ["notes.txt"], columns: ["git"] });
    expect(outside.text).toEndWith("notes.txt\t-");
    await repo.close();
  });

  test("nieznana kolumna jest odrzucana, format json zwraca pełny skrót", async () => {
    expect((await bench.call("Stat", { paths: ["a"], columns: ["inode"] })).text).toStartWith("ERR invalid_argument");
    const json = await bench.call("Stat", { paths: ["notes.txt"], hash: true, format: "json", fields: ["paths"] });
    const parsed = JSON.parse(json.text) as { paths: Array<{ sha256: string; state: string }> };
    expect(parsed.paths[0]?.sha256).toHaveLength(64);
    expect(parsed.paths[0]?.state).toBe("ok");
  });
});
