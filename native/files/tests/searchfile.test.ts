// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterAll, beforeAll, describe, expect, test } from "bun:test";
import { readFileSync, symlinkSync, utimesSync } from "node:fs";
import { join } from "node:path";
import { createBench } from "./helpers.ts";
import type { Bench } from "./helpers.ts";

let bench: Bench;

beforeAll(() => {
  bench = createBench();
  const old = new Date("2020-01-01T00:00:00Z");
  utimesSync(join(bench.root, "docs/guide.md"), old, old);
  const newest = new Date(Date.now() + 5000);
  utimesSync(join(bench.root, "src/app.ts"), newest, newest);
});

afterAll(async () => {
  await bench.close();
});

function rows(text: string): string[] {
  return text.split("\n").slice(1);
}

describe("SearchFile: lista", () => {
  test("wspólny katalog raz, ścieżki względne od najnowszych", async () => {
    const out = await bench.call("SearchFile", { pattern: "**/*.ts" });
    const lines = out.text.split("\n");
    expect(lines[0]).toBe(bench.root + "/ · 3 wpisy");
    expect(lines[1]).toBe("src/app.ts");
    expect(lines.slice(1).sort()).toEqual(["src/app.ts", "src/big.ts", "tests/app.test.ts"]);
    expect(out.data["total"]).toBe(3);
  });

  test("wzorzec bez ** obejmuje katalog startowy i podpowiada podkatalogi", async () => {
    const out = await bench.call("SearchFile", { pattern: "*.ts" });
    expect(out.text).toContain("brak wpisów dla *.ts");
    expect(out.text).toContain("podkatalogi: **/*.ts");
    const top = await bench.call("SearchFile", { pattern: "*.toml" });
    expect(top.text).toBe(bench.root + "/ · 1 wpis\nconfig.toml");
  });

  test("wzorzec z katalogiem stałym, bezwzględny i dosłowny", async () => {
    const fixed = await bench.call("SearchFile", { pattern: "src/*.py" });
    expect(fixed.text).toBe(bench.root + "/src/ · 1 wpis\nutil.py");
    const absolute = await bench.call("SearchFile", { pattern: join(bench.root, "docs") + "/**/*.md", path_style: "absolute" });
    expect(absolute.text).toBe("1 wpis\n" + join(bench.root, "docs/guide.md"));
    const literal = await bench.call("SearchFile", { pattern: "src/app.ts", path_style: "relative" });
    expect(literal.text).toBe(bench.root + "/src/ · 1 wpis\napp.ts");
  });

  test("sortowanie name i size z kierunkiem", async () => {
    const byName = await bench.call("SearchFile", { pattern: "**/*.ts", sort: "name" });
    expect(rows(byName.text)).toEqual(["src/app.ts", "src/big.ts", "tests/app.test.ts"]);
    const bySize = await bench.call("SearchFile", { pattern: "**/*.ts", sort: "size", order: "asc" });
    expect(rows(bySize.text)[2]).toBe("src/big.ts");
  });

  test("stronicowanie limit, offset i cursor", async () => {
    const first = await bench.call("SearchFile", { pattern: "**/*", sort: "name", limit: 3 });
    expect(first.text.split("\n")[0]).toMatch(/· 12 wpisów · 1–3 · cursor=3$/);
    const second = await bench.call("SearchFile", { pattern: "**/*", sort: "name", limit: 3, cursor: "3" });
    expect(second.text.split("\n")[0]).toContain("4–6 · cursor=6");
    expect(rows(second.text)).not.toContain(rows(first.text)[0]);
    const last = await bench.call("SearchFile", { pattern: "**/*", sort: "name", limit: 5, offset: 10 });
    expect(last.text.split("\n")[0]).toMatch(/11–12$/);
  });

  test("typ katalogu i dowiązania oraz max_depth", async () => {
    symlinkSync(join(bench.root, "notes.txt"), join(bench.root, "link.txt"));
    const directories = await bench.call("SearchFile", { pattern: "**", type: "d", sort: "name" });
    expect(rows(directories.text)).toEqual(["docs", "node_modules", "node_modules/dep", "src", "tests"]);
    const links = await bench.call("SearchFile", { pattern: "*", type: "l" });
    expect(rows(links.text)).toEqual(["link.txt"]);
    const shallow = await bench.call("SearchFile", { pattern: "**/*.js", max_depth: 1 });
    expect(shallow.text).toStartWith("brak wpisów");
  });

  test("wpisy ukryte wymagają include_hidden albo kropki we wzorcu; chronione są liczone", async () => {
    const plain = await bench.call("SearchFile", { pattern: "**/*.txt" });
    expect(plain.text).not.toContain("inner.txt");
    const hidden = await bench.call("SearchFile", { pattern: "**/*", include_hidden: true, sort: "name" });
    expect(hidden.text).toContain(".hidden/inner.txt");
    expect(hidden.text.split("\n")[0]).toContain("pominięte chronione: 1");
    expect(hidden.text).not.toContain(".env");
    expect(hidden.data["hidden_by_policy"]).toBe(1);
    const dotted = await bench.call("SearchFile", { pattern: ".hidden/*" });
    expect(dotted.text).toContain("inner.txt");
  });

  test("exclude i exclude_preset", async () => {
    const excluded = await bench.call("SearchFile", { pattern: "**/*", exclude: ["*.ts", "docs/", "node_modules/dep"], sort: "name" });
    expect(excluded.text).not.toContain(".ts");
    expect(excluded.text).not.toContain("guide.md");
    expect(excluded.text).not.toContain("index.js");
    const preset = await bench.call("SearchFile", { pattern: "**/*.js", exclude_preset: ["vcs", "deps"] });
    expect(preset.text).toStartWith("brak wpisów");
    const none = await bench.call("SearchFile", { pattern: "**/*.js", exclude_preset: ["none"] });
    expect(none.text).toContain("index.js");
    expect((await bench.call("SearchFile", { pattern: "*", exclude_preset: ["vcs", "inne"] })).text).toStartWith("ERR invalid_argument");
  });

  test("newer_than i older_than: data, czas względny i plik wzorcowy", async () => {
    const old = await bench.call("SearchFile", { pattern: "**/*", older_than: "2021-01-01" });
    expect(rows(old.text)).toEqual(["guide.md"]);
    const recent = await bench.call("SearchFile", { pattern: "**/*.md", newer_than: "1h" });
    expect(recent.text).toStartWith("brak wpisów");
    const reference = await bench.call("SearchFile", { pattern: "**/*", newer_than: "src/big.ts" });
    expect(rows(reference.text)).toContain("src/app.ts");
    expect((await bench.call("SearchFile", { pattern: "*", newer_than: "nie-data" })).text).toStartWith("ERR invalid_argument: Pole newer_than");
  });

  test("kolumny po ścieżce rozdzielone tabulatorem", async () => {
    const out = await bench.call("SearchFile", { pattern: "src/*.ts", columns: ["size", "lines", "mode", "type", "mtime"], sort: "name" });
    expect(rows(out.text)[0]).toMatch(/^app\.ts\t445B\t25\t\d{3}\tf\t\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$/);
  });
});

describe("SearchFile: widoki i ranking", () => {
  test("count_only, group_by, tree i sizes", async () => {
    expect((await bench.call("SearchFile", { pattern: "**/*.ts", count_only: true })).text).toBe("3");
    const byExt = await bench.call("SearchFile", { pattern: "**/*", group_by: "ext" });
    expect(rows(byExt.text)[0]).toBe("3\t.ts");
    const byDir = await bench.call("SearchFile", { pattern: "**/*", group_by: "dir", group_depth: 2 });
    expect(rows(byDir.text)).toContain("1\tnode_modules/dep/");
    expect(rows(byDir.text)).toContain("3\tsrc/");
    const tree = await bench.call("SearchFile", { pattern: "**/*.{ts,py}", view: "tree" });
    expect(rows(tree.text)).toEqual(["src/ (3)", " app.ts", " big.ts", " util.py", "tests/ (1)", " app.test.ts"]);
    const sizes = await bench.call("SearchFile", { pattern: "**/*", view: "sizes" });
    expect(sizes.text.split("\n")[0]).toMatch(/· \S+ w 12 plikach$/);
    expect(rows(sizes.text)[1]).toMatch(/^\S+\t3\tsrc\/$/);
    expect((await bench.call("SearchFile", { pattern: "**", view: "sizes", type: "d" })).text).toStartWith("ERR invalid_argument: Widok sizes");
  });

  test("patterns grupuje wynik według wzorca", async () => {
    const out = await bench.call("SearchFile", { patterns: ["**/*.ts", "**/*.md", "**/*.xyz"], sort: "name", limit: 2 });
    expect(out.text.split("\n")).toEqual([bench.root + "/ · 4 wpisy", "# **/*.ts (3)", "src/app.ts", "src/big.ts", "…+1", "# **/*.md (1)", "docs/guide.md", "# **/*.xyz (0)"]);
  });

  test("query porządkuje według trafności nazwy", async () => {
    const out = await bench.call("SearchFile", { query: "app" });
    expect(rows(out.text)[0]).toBe("src/app.ts");
    expect(rows(out.text)[1]).toBe("tests/app.test.ts");
    expect(rows(out.text)).toHaveLength(2);
    const fuzzy = await bench.call("SearchFile", { query: "cfgtml", pattern: "*" });
    expect(fuzzy.text).toContain("config.toml");
    expect((await bench.call("SearchFile", { pattern: "*", sort: "rank" })).text).toStartWith("ERR invalid_argument: Sortowanie rank");
    expect((await bench.call("SearchFile", {})).text).toStartWith("ERR invalid_argument: Wymagane jest pattern");
  });

  test("lista ponad limit znaków zaczyna się licznikami katalogów, pełna lista w pliku wyniku", async () => {
    for (let index = 0; index < 120; index += 1) bench.write("many/group" + String(index % 4) + "/file-number-" + String(index) + ".dat", "x");
    const out = await bench.call("SearchFile", { pattern: "many/**/*.dat", sort: "name" });
    const lines = out.text.split("\n");
    expect(lines[0]).toBe(bench.root + "/many/ · 120 wpisów");
    expect(lines[1]).toBe("# katalogi (liczba wpisów)");
    expect(lines.slice(2, 6).sort()).toEqual(["30\tgroup0/", "30\tgroup1/", "30\tgroup2/", "30\tgroup3/"]);
    expect(lines[6]).toBe("# lista");
    expect(out.omitted).toBeGreaterThan(0);
    expect(readFileSync(out.resultPath, "utf8")).toContain("group3/file-number-99.dat");
  });

  test("etag, unchanged_since i format json", async () => {
    const verbose = await bench.call("SearchFile", { pattern: "**/*.py", verbosity: "verbose" });
    const etag = /^@ etag=([0-9a-f]{12})\n/.exec(verbose.text)?.[1] ?? "";
    expect(etag).toHaveLength(12);
    const same = await bench.call("SearchFile", { pattern: "**/*.py", unchanged_since: etag });
    expect(same.text).toBe("= bez zmian etag=" + etag);
    const changed = await bench.call("SearchFile", { pattern: "**/*.py", unchanged_since: "000000000000" });
    expect(changed.text).toStartWith("@ etag=" + etag);
    const json = await bench.call("SearchFile", { pattern: "**/*.py", format: "json", fields: ["total", "next_cursor"] });
    expect(JSON.parse(json.text)).toEqual({ total: 1, next_cursor: null });
  });

  test("katalog startowy musi istnieć i być katalogiem", async () => {
    expect((await bench.call("SearchFile", { pattern: "*", path: "brak" })).text).toStartWith("ERR not_found");
    expect((await bench.call("SearchFile", { pattern: "*", path: "notes.txt" })).text).toStartWith("ERR not_directory");
  });
});

describe("SearchFile: repozytorium git i limity Operatora", () => {
  test("pliki ignorowane przez git są pomijane, respect_gitignore=false je przywraca", async () => {
    const repo = createBench();
    repo.write(".gitignore", "node_modules/\n*.log\n");
    repo.write("build.log", "log\n");
    Bun.spawnSync(["git", "init", "-q", repo.root]);
    const respected = await repo.call("SearchFile", { pattern: "**/*", sort: "name" });
    expect(respected.data["source"]).toBe("git");
    expect(respected.text).not.toContain("index.js");
    expect(respected.text).not.toContain("build.log");
    expect(respected.text).toContain("src/app.ts");
    const all = await repo.call("SearchFile", { pattern: "**/*", sort: "name", respect_gitignore: false });
    expect(all.data["source"]).toBe("walk");
    expect(all.text).toContain("node_modules/dep/index.js");
    expect(all.text).toContain("build.log");
    const deep = await repo.call("SearchFile", { pattern: "**/*", max_depth: 0, exclude: ["src"], include_hidden: true });
    expect(deep.text).not.toContain("src/app.ts");
    expect(deep.text).toContain(".gitignore");
    await repo.close();
  });

  test("limit przeglądanych wpisów przerywa przejście z komunikatem", async () => {
    const small = createBench({ DANACO_TOOLS_FILES_SEARCH_MAX_ENTRIES: "4" });
    const out = await small.call("SearchFile", { pattern: "**/*" });
    expect(out.text.split("\n")[0]).toContain("przerwano po limicie 4 wpisów");
    expect(out.data["truncated"]).toBe(true);
    await small.close();
  });
});
