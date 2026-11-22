// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterAll, afterEach, beforeEach, expect, test } from "bun:test";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { commitAll, dataOf, makeRepo, removeCreated, setup, sh, temporaryDirectory, write } from "./helpers.ts";
import type { Fixture } from "./helpers.ts";

const SOURCE = ["export function alpha(): number {", "  return 1;", "}", "", "export function beta(): number {", "  return 2;", "}", ""].join("\n");
let fixture: Fixture;

beforeEach(() => {
  fixture = setup({ "README.md": "# Projekt\n", "src/a.ts": SOURCE, "src/util/b.ts": "export const b = 1;\n" });
});
afterEach(async () => {
  await fixture.close();
});
afterAll(removeCreated);

test("GitStatus: czyste repozytorium mieści się w jednym wierszu", async () => {
  const event = await fixture.call("GitStatus");
  expect(event.text).toBe("work | indeks 0 | robocze 0 | nieśledzone 0 | konflikty 0");
  expect(event.isError).toBe(false);
});

test("GitStatus: grupy według katalogu, liczby wierszy i zmiana nazwy", async () => {
  write(fixture.repo, "src/a.ts", SOURCE.replace("return 1", "return 10"));
  write(fixture.repo, "src/c.ts", "export const c = 3;\n");
  write(fixture.repo, "notes/x.txt", "x\n");
  sh(fixture.repo, "mv", "src/util/b.ts", "src/util/d.ts");
  sh(fixture.repo, "add", "src/c.ts");
  const event = await fixture.call("GitStatus", { stat: true, untracked: "all" });
  expect(event.text.split("\n")[0]).toBe("work | indeks 2 | robocze 1 | nieśledzone 1 | konflikty 0");
  expect(event.text).toContain("indeks\n  src/: A c.ts +1 -0");
  expect(event.text).toContain("src/util/: R src/util/b.ts→d.ts");
  expect(event.text).toContain("robocze\n  src/: M a.ts +1 -1");
  expect(event.text).toContain("nieśledzone\n  notes/: x.txt");
  const data = dataOf(event);
  expect(data["branch"]).toBe("work");
  expect((data["untracked"] as string[])[0]).toBe("notes/x.txt");
});

test("GitStatus: untracked=no, limit, quiet oraz format json z polami", async () => {
  write(fixture.repo, "n1.txt", "1\n");
  write(fixture.repo, "n2.txt", "2\n");
  const hidden = await fixture.call("GitStatus", { untracked: "no" });
  expect(hidden.text).toContain("nieśledzone 0");
  const limited = await fixture.call("GitStatus", { limit: 1 });
  expect(limited.text).toContain("… +1");
  const quiet = await fixture.call("GitStatus", { verbosity: "quiet" });
  expect(quiet.text.split("\n").length).toBe(1);
  const json = await fixture.call("GitStatus", { format: "json", fields: ["branch", "untracked"] });
  expect(JSON.parse(json.text)).toEqual({ branch: "work", untracked: ["n1.txt", "n2.txt"] });
});

test("GitStatus: gałąź chroniona, operacja w toku, odłączony HEAD i kilka repozytoriów", async () => {
  const other = makeRepo({ "x.txt": "x\n" }, "main");
  writeFileSync(join(other, ".git", "MERGE_HEAD"), sh(other, "rev-parse", "HEAD"));
  const event = await fixture.call("GitStatus", { repos: [fixture.repo, other] });
  expect(event.text).toContain(fixture.repo + "\nwork | indeks 0");
  expect(event.text).toContain(other + "\nmain [chroniona] [merge w toku] | indeks 0");
  expect((dataOf(event)["repos"] as unknown[]).length).toBe(2);
  sh(fixture.repo, "checkout", "-q", "--detach");
  const detached = await fixture.call("GitStatus");
  expect(detached.text).toStartWith("(HEAD odłączony ");
});

test("GitStatus: śledzenie zdalne i konflikt scalania", async () => {
  const remote = temporaryDirectory("danaco-git-remote-");
  sh(remote, "init", "-q", "--bare");
  sh(fixture.repo, "remote", "add", "origin", remote);
  sh(fixture.repo, "push", "-q", "-u", "origin", "work");
  write(fixture.repo, "README.md", "# Projekt A\n");
  commitAll(fixture.repo, "docs(readme): zmień tytuł");
  const ahead = await fixture.call("GitStatus");
  expect(ahead.text).toStartWith("work ↑1 ↓0 | indeks 0");
  sh(fixture.repo, "checkout", "-q", "-b", "side", "HEAD~1");
  write(fixture.repo, "README.md", "# Projekt B\n");
  commitAll(fixture.repo, "docs(readme): inny tytuł");
  expect(() => sh(fixture.repo, "merge", "work")).toThrow();
  const conflict = await fixture.call("GitStatus");
  expect(conflict.text).toContain("[merge w toku]");
  expect(conflict.text).toContain("konflikty 1");
  expect(conflict.text).toContain("konflikty\n  ./: UU README.md");
});

test("GitStatus: katalog bez repozytorium i katalog nieistniejący są błędami", async () => {
  const empty = temporaryDirectory("danaco-git-empty-");
  const event = await fixture.call("GitStatus", { repo: empty });
  expect(event.isError).toBe(true);
  expect(event.text).toContain("ERR not_found");
  const missing = await fixture.call("GitStatus", { repo: join(empty, "brak", "x") });
  expect(missing.text).toContain("ERR not_found");
});

test("GitDiff: zwięzła różnica zmian roboczych z plikiem pełnej różnicy w sesji", async () => {
  write(fixture.repo, "src/a.ts", SOURCE.replace("return 1", "return 10"));
  const event = await fixture.call("GitDiff", { verbosity: "verbose" });
  const lines = event.text.split("\n");
  expect(lines[0]).toBe("pliki 1 | +1 -1");
  expect(lines[1]).toBe("M src/a.ts +1 -1");
  expect(event.text).toContain("-  return 1;\n+  return 10;");
  expect(event.text).not.toContain("diff --git");
  const path = String(dataOf(event)["diff_path"]);
  expect(path.startsWith(fixture.harness.sessionDir)).toBe(true);
  expect(readFileSync(path, "utf8")).toContain("diff --git a/src/a.ts b/src/a.ts");
  expect(event.text).toContain("pełna różnica: " + path);
});

test("GitDiff: indeks, rewizje, zestawienie i brak zmian", async () => {
  const first = sh(fixture.repo, "rev-parse", "HEAD").trim();
  expect((await fixture.call("GitDiff")).text).toBe("brak zmian");
  write(fixture.repo, "src/a.ts", SOURCE.replace("return 2", "return 20"));
  write(fixture.repo, "README.md", "# Projekt\n\nOpis.\n");
  sh(fixture.repo, "add", "src/a.ts");
  const staged = await fixture.call("GitDiff", { staged: true });
  expect(staged.text).toStartWith("pliki 1 | +1 -1\nM src/a.ts +1 -1");
  const second = commitAll(fixture.repo, "feat(a): zmień wynik beta");
  const range = await fixture.call("GitDiff", { base: first, target: second, stat: true });
  expect(range.text).toBe("pliki 2 | +3 -1\nM README.md +2 -0\nM src/a.ts +1 -1");
  const narrowed = await fixture.call("GitDiff", { base: "HEAD~1", paths: ["src"], verbosity: "quiet" });
  expect(narrowed.text).toBe("pliki 1 | +1 -1");
  const multi = await fixture.call("GitDiff", { base: first, target: second });
  expect(multi.text).toContain("--- README.md\n@@");
});

test("GitDiff: pliki ukryte polityką, blokady zależności i binarne są zwijane", async () => {
  write(fixture.repo, "config/secrets.json", "{}\n");
  write(fixture.repo, "bun.lock", "a\n");
  writeFileSync(join(fixture.repo, "logo.bin"), Buffer.from([0, 1, 2, 3]));
  commitAll(fixture.repo, "chore(repo): dodaj pliki pomocnicze");
  write(fixture.repo, "config/secrets.json", '{"a":1}\n');
  write(fixture.repo, "bun.lock", "a\nb\nc\n");
  writeFileSync(join(fixture.repo, "logo.bin"), Buffer.from([0, 9, 9, 9, 9]));
  write(fixture.repo, "src/a.ts", SOURCE.replace("return 1", "return 11"));
  const event = await fixture.call("GitDiff");
  expect(event.text.split("\n")[0]).toBe("pliki 3 | +3 -1 | ukryte polityką 1");
  expect(event.text).toContain("M bun.lock +2 -0 (zwinięty: blokada zależności)");
  expect(event.text).toContain("M logo.bin (zwinięty: binarny)");
  expect(event.text).not.toContain("secrets.json");
  expect(event.text).not.toContain("+b\n");
  expect(dataOf(event)["hidden_by_policy"]).toBe(1);
  const stat = await fixture.call("GitDiff", { stat: true });
  expect(stat.text).toContain("ukryte polityką 1");
});

test("GitDiff: symbol, kontekst funkcji, różnica słów, białe znaki i bloki przeniesione", async () => {
  write(fixture.repo, "src/a.ts", SOURCE.replace("return 1", "return 10").replace("return 2", "return 20"));
  const symbol = await fixture.call("GitDiff", { paths: ["src/a.ts"], symbol: "beta", context: 0 });
  expect(symbol.text).toContain("+  return 20;");
  expect(symbol.text).not.toContain("+  return 10;");
  expect((await fixture.call("GitDiff", { symbol: "beta" })).text).toContain("ERR invalid_argument");
  const whole = await fixture.call("GitDiff", { function_context: true });
  expect(whole.text).toContain("export function alpha");
  const words = await fixture.call("GitDiff", { word_diff: true });
  expect(words.text).toContain("[-1;-]{+10;+}");
  write(fixture.repo, "src/a.ts", SOURCE.replace("  return 1;", "    return 1;"));
  expect((await fixture.call("GitDiff", { ignore_whitespace: true })).text).toBe("brak zmian");
  const block = ["const one = 1;", "const two = 2;", "const three = 3;", "const four = 4;"].join("\n") + "\n";
  write(fixture.repo, "src/a.ts", block + SOURCE);
  commitAll(fixture.repo, "feat(a): dodaj stałe");
  write(fixture.repo, "src/a.ts", SOURCE + block);
  const moved = await fixture.call("GitDiff", { ignore_moved: true });
  expect(moved.text).toContain("przeniesione bloki 1");
  expect(moved.text).toContain("~ przeniesiono 4 w. → src/a.ts:");
  expect(moved.text).toContain("~ przeniesiono 4 w. ← src/a.ts:1");
});

test("GitDiff: błędy pól rewizji", async () => {
  expect((await fixture.call("GitDiff", { target: "HEAD" })).text).toContain("ERR invalid_argument: Pole target wymaga pola base.");
  expect((await fixture.call("GitDiff", { base: "HEAD", target: "HEAD", staged: true })).text).toContain("staged wyklucza");
  expect((await fixture.call("GitDiff", { base: "--output=x" })).text).toContain("niedozwoloną rewizję");
  expect((await fixture.call("GitDiff", { base: "nie-ma" })).text).toContain("nie wskazuje rewizji");
  expect((await fixture.call("GitDiff", { paths: ["/etc/hosts"] })).text).toContain("poza repozytorium");
});

test("GitLog: wiersze zwięzłe, filtry, stronicowanie i zestawienia", async () => {
  write(fixture.repo, "src/a.ts", SOURCE.replace("return 1", "return 10"));
  commitAll(fixture.repo, "feat(a): zmień wynik alpha");
  write(fixture.repo, "README.md", "# Inny\n");
  commitAll(fixture.repo, "docs(readme): zmień tytuł");
  const all = await fixture.call("GitLog");
  const lines = all.text.split("\n");
  expect(lines.length).toBe(3);
  expect(lines[0]).toMatch(/^[0-9a-f]{7} \d{4}-\d{2}-\d{2} docs\(readme\): zmień tytuł \(Tester\) \[HEAD -> work\]$/);
  const page = await fixture.call("GitLog", { max_count: 2, stat: true });
  expect(page.text).toContain("| pliki 1 +1 -1");
  expect(page.text).toEndWith("dalej: skip=2");
  expect(dataOf(page)["next_skip"]).toBe(2);
  const next = await fixture.call("GitLog", { max_count: 2, skip: 2, verbosity: "quiet" });
  expect(next.text).toMatch(/^[0-9a-f]{7} chore\(init\): dodaj pliki początkowe$/);
  expect((await fixture.call("GitLog", { grep: "^feat" })).text.split("\n").length).toBe(1);
  expect((await fixture.call("GitLog", { author: "Nikt" })).text).toBe("brak rewizji");
  expect((await fixture.call("GitLog", { pickaxe: "return 10" })).text).toContain("feat(a)");
  expect((await fixture.call("GitLog", { regex: "Inny" })).text).toContain("docs(readme)");
  expect((await fixture.call("GitLog", { range: "HEAD~1..HEAD", paths: ["README.md"] })).text).toContain("docs(readme)");
  expect((await fixture.call("GitLog", { since: "2000-01-01", until: "2037-01-01", verbosity: "verbose" })).text).toContain("<tester@example.com>");
  expect((await fixture.call("GitLog", { group_by: "type" })).text).toBe("rewizje 3\nchore 1\ndocs 1\nfeat 1");
  expect((await fixture.call("GitLog", { group_by: "author" })).text).toBe("rewizje 3\nTester 3");
  expect((await fixture.call("GitLog", { group_by: "day" })).text).toMatch(/^rewizje 3\n\d{4}-\d{2}-\d{2} 3$/);
});

test("GitLog: śledzenie zmiany nazwy, puste repozytorium i błędy", async () => {
  sh(fixture.repo, "mv", "src/util/b.ts", "src/util/renamed.ts");
  commitAll(fixture.repo, "refactor(util): zmień nazwę pliku");
  const followed = await fixture.call("GitLog", { follow: true, paths: ["src/util/renamed.ts"] });
  expect(followed.text.split("\n").length).toBe(2);
  expect((await fixture.call("GitLog", { follow: true })).text).toContain("ERR invalid_argument");
  expect((await fixture.call("GitLog", { range: "brak-gałęzi" })).isError).toBe(true);
  const empty = makeRepo({});
  expect((await fixture.call("GitLog", { repo: empty })).text).toBe("brak rewizji");
});

test("GitDiff i GitShow ze stat: plik dodany, usunięty i przeniesiony ma własny stan", async () => {
  write(fixture.repo, "b.txt", "nowy\n");
  commitAll(fixture.repo, "feat: dodaj b");
  sh(fixture.repo, "rm", "-q", "README.md");
  sh(fixture.repo, "mv", "src/util/b.ts", "src/util/c.ts");
  commitAll(fixture.repo, "refactor: usuń opis i przenieś b");
  const added = await fixture.call("GitDiff", { base: "HEAD~2", target: "HEAD~1", stat: true });
  expect(added.text).toBe("pliki 1 | +1 -0\nA b.txt +1 -0");
  const range = await fixture.call("GitDiff", { base: "HEAD~2", target: "HEAD", stat: true });
  expect(range.text).toBe("pliki 3 | +1 -1\nD README.md +0 -1\nA b.txt +1 -0\nR src/util/b.ts→src/util/c.ts +0 -0");
  const shownAdded = await fixture.call("GitShow", { rev: "HEAD~1", stat: true });
  expect(shownAdded.text).toContain("A b.txt +1 -0");
  const shown = await fixture.call("GitShow", { stat: true });
  expect(shown.text).toContain("D README.md +0 -1");
  expect(shown.text).toContain("R src/util/b.ts→src/util/c.ts +0 -0");
});

test("GitShow: metadane w dwóch wierszach, zestawienie, kilka rewizji i treść pliku", async () => {
  write(fixture.repo, "src/a.ts", SOURCE.replace("return 1", "return 10"));
  write(fixture.repo, "config/secrets.json", "{}\n");
  sh(fixture.repo, "add", "-A");
  sh(fixture.repo, "commit", "-q", "-s", "-m", "feat(a): zmień wynik alpha\n\nOpis zmiany.");
  const shown = await fixture.call("GitShow");
  const lines = shown.text.split("\n");
  expect(lines[0]).toMatch(/^[0-9a-f]{7} \d{4}-\d{2}-\d{2} Tester \[HEAD -> work\]$/);
  expect(lines[1]).toBe("feat(a): zmień wynik alpha");
  expect(lines[2]).toBe("Opis zmiany.");
  expect(shown.text).not.toContain("Signed-off-by");
  expect(shown.text).toContain("pliki 1 | +1 -1 | ukryte polityką 1");
  expect(existsSync(String(dataOf(shown)["diff_path"]))).toBe(true);
  const verbose = await fixture.call("GitShow", { verbosity: "verbose", stat: true });
  expect(verbose.text).toContain("Signed-off-by: Tester");
  expect(verbose.text).toContain("M src/a.ts +1 -1");
  const quiet = await fixture.call("GitShow", { verbosity: "quiet", paths: ["src"] });
  expect(quiet.text.split("\n").length).toBe(3);
  const both = await fixture.call("GitShow", { revs: ["HEAD", "HEAD~1"], stat: true });
  expect(both.text).toContain("chore(init): dodaj pliki początkowe");
  expect((dataOf(both)["revisions"] as unknown[]).length).toBe(2);
  const file = await fixture.call("GitShow", { rev: "HEAD~1", file: "src/a.ts", offset: 2, limit: 2 });
  expect(file.text).toMatch(/^src\/a\.ts@[0-9a-f]{7} wiersze 2–3 z 7\n2\t {2}return 1;\n3\t\}$/);
  expect(dataOf(file)["next_offset"]).toBe(4);
  expect((await fixture.call("GitShow", { file: "config/secrets.json" })).text).toContain("ERR permission");
  expect((await fixture.call("GitShow", { rev: "HEAD:src/a.ts" })).text).toContain("ERR invalid_argument");
});
