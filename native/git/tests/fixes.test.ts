// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterAll, afterEach, beforeEach, expect, test } from "bun:test";
import { existsSync, readFileSync, realpathSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { partialHunk, splitPatch } from "../patch.ts";
import { commitAll, dataOf, removeCreated, setup, sh, temporaryDirectory, write } from "./helpers.ts";
import type { Fixture } from "./helpers.ts";

const SOURCE = ["export function alpha(): number {", "  return 1;", "}", "", "export function beta(): number {", "  return 2;", "}", ""].join("\n");
const ROWS = "a\nb\nc\nd\n";
let fixture: Fixture;

beforeEach(() => {
  fixture = setup({ "README.md": "# Projekt\n", "src/a.ts": SOURCE, "t.txt": ROWS });
});
afterEach(async () => {
  await fixture.close();
});
afterAll(removeCreated);

function planId(text: string): string {
  return /plan-\d+/.exec(text)?.[0] ?? "";
}

test("położenie repozytorium: katalog podrzędny, dodatkowe drzewo robocze i repozytorium bez katalogu roboczego", async () => {
  const root = realpathSync(fixture.repo);
  expect(dataOf(await fixture.call("GitStatus", { repo: join(fixture.repo, "src") }))["root"]).toBe(root);
  const tree = join(temporaryDirectory("danaco-git-tree-"), "drzewo");
  sh(fixture.repo, "worktree", "add", "-q", "-b", "boczna", tree);
  const side = await fixture.call("GitStatus", { repo: tree });
  expect(side.text).toStartWith("boczna | indeks 0");
  expect(dataOf(side)["root"]).toBe(realpathSync(tree));
  sh(fixture.repo, "config", "core.bare", "true");
  expect((await fixture.call("GitStatus")).text).toContain("ERR not_found");
});

test("filtry dopisane po pierwszym odczycie i filtry z pliku dołączanego nie są uruchamiane", async () => {
  const marker = join(temporaryDirectory("danaco-git-marker-"), "uruchomiono");
  expect((await fixture.call("GitStatus")).text).toContain("robocze 0");
  write(fixture.repo, ".gitattributes", "*.txt filter=obcy\n");
  sh(fixture.repo, "config", "filter.obcy.clean", "sh -c 'touch " + marker + "; cat'");
  write(fixture.repo, "t.txt", "a\nB\nc\nd\n");
  expect((await fixture.call("GitDiff", { paths: ["t.txt"] })).text).toContain("+B");
  expect(existsSync(marker)).toBe(false);
  const included = join(temporaryDirectory("danaco-git-include-"), "dodatek.cfg");
  writeFileSync(included, "");
  sh(fixture.repo, "config", "include.path", included);
  expect((await fixture.call("GitStatus")).isError).toBe(false);
  writeFileSync(included, '[filter "drugi"]\n\tclean = "sh -c \'touch ' + marker + "; cat'\"\n");
  write(fixture.repo, ".gitattributes", "*.txt filter=drugi\n");
  write(fixture.repo, "t.txt", "a\nB\nC\nd\n");
  expect((await fixture.call("GitDiff", { paths: ["t.txt"] })).text).toContain("+C");
  expect((await fixture.call("GitStatus", { stat: true })).isError).toBe(false);
  expect(existsSync(marker)).toBe(false);
});

test("pole fields samo wybiera wynik json, także w narzędziach zapisu", async () => {
  expect((await fixture.call("GitStatus", { fields: ["branch"] })).text).toBe('{"branch":"work"}');
  expect((await fixture.call("GitBranch", { action: "list", fields: ["current"] })).text).toBe('{"current":"work"}');
  expect((await fixture.call("GitCheckpoint", { action: "list", fields: ["count"] })).text).toBe('{"count":0}');
});

test("GitBranch: utworzenie podaje rewizję i gałąź bieżącą bez dodatkowych odczytów", async () => {
  const short = sh(fixture.repo, "rev-parse", "HEAD").trim().slice(0, 7);
  const created = await fixture.call("GitBranch", { action: "create", name: "nowa" });
  expect(created.text).toBe("utworzono nowa z " + short);
  expect(dataOf(created)["current"]).toBe("work");
  const switched = await fixture.call("GitBranch", { action: "create", name: "druga", switch: true, start_point: "nowa" });
  expect(switched.text).toBe("utworzono druga z " + short + " | bieżąca: druga");
  expect(sh(fixture.repo, "symbolic-ref", "--short", "HEAD").trim()).toBe("druga");
  expect((await fixture.call("GitBranch", { action: "create", name: "zła..nazwa" })).text).toContain("ERR invalid_argument");
  expect((await fixture.call("GitBranch", { action: "create", name: "trzecia", start_point: "brak-takiej" })).text).toContain("ERR invalid_argument");
});

test("GitBranch: kosz odwołań z wykazem i opróżnieniem w dwóch krokach", async () => {
  expect((await fixture.call("GitBranch", { action: "trash_list" })).text).toBe("kosz odwołań jest pusty");
  sh(fixture.repo, "branch", "stara");
  const preview = await fixture.call("GitBranch", { action: "delete", name: "stara" });
  expect((await fixture.call("GitBranch", { action: "delete", plan_id: planId(preview.text) })).text).toContain("usunięto gałąź stara");
  const listed = await fixture.call("GitBranch", { action: "trash_list" });
  expect(listed.text).toMatch(/^stara [0-9a-f]{7} \d{4}-\d{2}-\d{2} chore\(init\)/);
  expect(dataOf(listed)["count"]).toBe(1);
  expect((await fixture.call("GitBranch", { action: "trash_purge", names: ["inna"] })).text).toContain("ERR not_found");
  const purge = await fixture.call("GitBranch", { action: "trash_purge" });
  expect(purge.text).toContain("opróżnienie kosza odwołań: 1, pozostaje 0");
  expect(sh(fixture.repo, "for-each-ref", "refs/danaco/trash/")).not.toBe("");
  const done = await fixture.call("GitBranch", { action: "trash_purge", plan_id: planId(purge.text) });
  expect(done.text).toMatch(/^usunięto z kosza odwołań: 1 \(stara [0-9a-f]{7}\)$/);
  expect(sh(fixture.repo, "for-each-ref", "refs/danaco/trash/")).toBe("");
  expect((await fixture.call("GitBranch", { action: "trash_purge" })).text).toBe("bez zmian: kosz odwołań jest pusty");
});

test("GitCheckpoint: przywrócenie indeksu zapisanego w punkcie kontrolnym", async () => {
  write(fixture.repo, "t.txt", "a\nB\nc\nd\n");
  sh(fixture.repo, "add", "t.txt");
  write(fixture.repo, "README.md", "# Zmiana\n");
  expect((await fixture.call("GitCheckpoint", { action: "create", label: "z indeksem" })).text).toStartWith("cp-1 ");
  expect(sh(fixture.repo, "diff", "--cached", "--name-only")).toBe("t.txt\n");
  sh(fixture.repo, "reset", "-q");
  write(fixture.repo, "README.md", "# Inna\n");
  const preview = await fixture.call("GitCheckpoint", { action: "restore", checkpoint_id: "cp-1", index: true });
  expect(preview.text).toContain("indeks: pozycje 1");
  expect(sh(fixture.repo, "diff", "--cached", "--name-only")).toBe("");
  const restored = await fixture.call("GitCheckpoint", { action: "restore", plan_id: planId(preview.text) });
  expect(restored.text).toContain("| indeks przywrócony | stan sprzed: cp-2");
  expect(sh(fixture.repo, "diff", "--cached", "--name-only")).toBe("t.txt\n");
  expect(readFileSync(join(fixture.repo, "README.md"), "utf8")).toBe("# Zmiana\n");
  const plain = await fixture.call("GitCheckpoint", { action: "restore", checkpoint_id: "cp-1" });
  expect(plain.text).toBe("bez zmian: stan roboczy jest zgodny z cp-1");
  sh(fixture.repo, "update-ref", "refs/danaco/checkpoints/cp-50", "HEAD");
  const missing = await fixture.call("GitCheckpoint", { action: "restore", checkpoint_id: "cp-50", index: true });
  expect(missing.text).toContain("ERR invalid_argument");
  expect(missing.text).toContain("nie zawiera stanu indeksu");
});

test("GitCheckpoint: usuwanie punktów w dwóch krokach według listy i liczby zachowanych", async () => {
  for (const label of ["pierwszy", "drugi", "trzeci"]) await fixture.call("GitCheckpoint", { action: "create", label });
  expect((await fixture.call("GitCheckpoint", { action: "delete" })).text).toContain("ERR invalid_argument");
  expect((await fixture.call("GitCheckpoint", { action: "delete", checkpoint_ids: ["cp-1"], keep: 1 })).text).toContain("ERR invalid_argument");
  expect((await fixture.call("GitCheckpoint", { action: "delete", checkpoint_ids: ["cp-9"] })).text).toContain("ERR not_found");
  const single = await fixture.call("GitCheckpoint", { action: "delete", checkpoint_ids: ["cp-2"] });
  expect(single.text).toContain("usunięcie punktów kontrolnych: 1, pozostaje 2");
  expect(dataOf(await fixture.call("GitCheckpoint", { action: "list" }))["count"]).toBe(3);
  expect((await fixture.call("GitCheckpoint", { action: "delete", plan_id: planId(single.text) })).text).toMatch(/^usunięto punkty kontrolne: 1 \(cp-2 [0-9a-f]{7}\)$/);
  const older = await fixture.call("GitCheckpoint", { action: "delete", keep: 1 });
  expect(dataOf(older)["ids"]).toEqual(["cp-1"]);
  sh(fixture.repo, "update-ref", "refs/danaco/checkpoints/cp-1", "HEAD");
  expect((await fixture.call("GitCheckpoint", { action: "delete", plan_id: planId(older.text) })).text).toContain("ERR plan_stale");
  expect((await fixture.call("GitCheckpoint", { action: "delete", keep: 5 })).text).toBe("bez zmian: brak punktów kontrolnych do usunięcia");
  expect(dataOf(await fixture.call("GitCheckpoint", { action: "list" }))["count"]).toBe(2);
});

test("fragment zawężony do wierszy: łatka nakładana wprost i odwrotnie", () => {
  const patch = ["diff --git a/t.txt b/t.txt", "--- a/t.txt", "+++ b/t.txt", "@@ -1,4 +1,4 @@", " a", "-b", "-c", "+B", "+C", " d", ""].join("\n");
  const hunk = splitPatch(patch)[0]?.hunks[0];
  if (hunk === undefined) throw new Error("brak fragmentu");
  const forward = partialHunk(hunk, new Set([2, 4]), false);
  expect([forward.header, ...forward.lines]).toEqual(["@@ -1,4 +1,4 @@", " a", "-b", "+B", " c", " d"]);
  const backward = partialHunk(hunk, new Set([3, 5]), true);
  expect([backward.header, ...backward.lines]).toEqual(["@@ -1,4 +1,4 @@", " a", " B", "-c", "+C", " d"]);
  expect([backward.added, backward.removed, backward.oldCount, backward.newCount]).toEqual([1, 1, 4, 4]);
});

test("GitStage: wybór pojedynczych wierszy fragmentu przy dodaniu, zdjęciu z indeksu i odrzuceniu", async () => {
  write(fixture.repo, "t.txt", "a\nB\nC\nd\n");
  const listed = await fixture.call("GitStage", { action: "list", paths: ["t.txt"], verbosity: "verbose" });
  expect(listed.text).toContain("2\t-b");
  expect(listed.text).toContain("5\t+C");
  const added = await fixture.call("GitStage", { action: "add", hunks: ["t.txt#1@2,4"] });
  expect(added.text).toBe("dodano do indeksu: ścieżki 0, fragmenty 1 | indeks: pliki 1 +1 -1");
  expect(sh(fixture.repo, "show", ":t.txt")).toBe("a\nB\nc\nd\n");
  await fixture.call("GitStage", { action: "add", paths: ["t.txt"] });
  expect(sh(fixture.repo, "show", ":t.txt")).toBe("a\nB\nC\nd\n");
  expect((await fixture.call("GitStage", { action: "unstage", hunks: ["t.txt#1@3,5"] })).isError).toBe(false);
  expect(sh(fixture.repo, "show", ":t.txt")).toBe("a\nB\nc\nd\n");
  const preview = await fixture.call("GitStage", { action: "restore", hunks: ["t.txt#1@3-4"] });
  expect(preview.text).toContain("odrzucenie zmian roboczych: pliki 1 +1 -1");
  expect((await fixture.call("GitStage", { action: "restore", plan_id: planId(preview.text) })).isError).toBe(false);
  expect(readFileSync(join(fixture.repo, "t.txt"), "utf8")).toBe("a\nB\nc\nd\n");
  write(fixture.repo, "t.txt", "a\nB\nc\nD\n");
  expect((await fixture.call("GitStage", { action: "add", hunks: ["t.txt#1@1"] })).text).toContain("ERR no_match");
  expect((await fixture.call("GitStage", { action: "add", hunks: ["t.txt#1@4-2"] })).text).toContain("ERR invalid_argument");
  write(fixture.repo, "nowy.txt", "n\n");
  sh(fixture.repo, "add", "-N", "nowy.txt");
  expect((await fixture.call("GitStage", { action: "add", hunks: ["nowy.txt#1@1"] })).text).toContain("ERR invalid_argument");
});

test("GitStage: zastosowanie z usunięciem wpisu, usunięcie w dwóch krokach i powrót z kosza odwołań", async () => {
  write(fixture.repo, "t.txt", "a\nB\nc\nd\n");
  await fixture.call("GitStage", { action: "stash_push", message: "pierwszy" });
  const popped = await fixture.call("GitStage", { action: "stash_apply", drop: true });
  expect(popped.text).toMatch(/^zastosowano stash@\{0\}: On work: pierwszy \| wpis usunięty ze schowka, kopia: refs\/danaco\/trash\/stash-[0-9a-f]{12}$/);
  expect((await fixture.call("GitStage", { action: "stash_list" })).text).toBe("schowek pusty");
  expect(readFileSync(join(fixture.repo, "t.txt"), "utf8")).toBe("a\nB\nc\nd\n");
  await fixture.call("GitStage", { action: "stash_push", message: "drugi" });
  const preview = await fixture.call("GitStage", { action: "stash_drop" });
  expect(preview.text).toContain("usunięcie wpisu schowka stash@{0}");
  expect((await fixture.call("GitStage", { action: "stash_list" })).text).toContain("drugi");
  const dropped = await fixture.call("GitStage", { action: "stash_drop", plan_id: planId(preview.text) });
  expect(dropped.text).toContain("usunięto wpis schowka: On work: drugi | kopia: refs/danaco/trash/stash-");
  expect((await fixture.call("GitStage", { action: "stash_list" })).text).toBe("schowek pusty");
  expect(readFileSync(join(fixture.repo, "t.txt"), "utf8")).toBe(ROWS);
  const hash = String(dataOf(dropped)["hash"]).slice(0, 12);
  expect((await fixture.call("GitStage", { action: "stash_apply", stash: hash })).text).toContain("wpis schowka pozostaje");
  expect(readFileSync(join(fixture.repo, "t.txt"), "utf8")).toBe("a\nB\nc\nd\n");
  expect(dataOf(await fixture.call("GitBranch", { action: "trash_list" }))["count"]).toBe(2);
  expect((await fixture.call("GitStage", { action: "stash_drop", stash: "stash@{4}" })).text).toContain("ERR not_found");
});

test("GitDiff: granice elementu z nowej strony różnicy, GitLog: historia elementu", async () => {
  write(fixture.repo, "src/a.ts", SOURCE.replace("return 2", "return 20"));
  const second = commitAll(fixture.repo, "feat(a): zmień beta");
  write(fixture.repo, "src/a.ts", "// nagłówek\n".repeat(12) + SOURCE.replace("return 2", "return 20").replace("return 1", "return 10"));
  commitAll(fixture.repo, "feat(a): zmień alpha");
  write(fixture.repo, "src/a.ts", SOURCE.replace("return 2", "return 20").replace("return 1", "return 10").replace("alpha", "gamma"));
  sh(fixture.repo, "add", "src/a.ts");
  write(fixture.repo, "src/a.ts", "export const pusty = 0;\n");
  const revisions = await fixture.call("GitDiff", { paths: ["src/a.ts"], base: second + "~1", target: second, symbol: "beta", context: 0 });
  expect(revisions.text).toContain("+  return 20;");
  const staged = await fixture.call("GitDiff", { paths: ["src/a.ts"], staged: true, symbol: "gamma", context: 0 });
  expect(staged.text).toContain("+export function gamma(): number {");
  expect((await fixture.call("GitDiff", { paths: ["src/a.ts"], symbol: "beta" })).text).toContain("ERR element_not_found");
  const history = await fixture.call("GitLog", { paths: ["src/a.ts"], symbol: "beta" });
  expect(dataOf(history)["count"]).toBe(2);
  expect(history.text).toContain("feat(a): zmień beta");
  expect(history.text).not.toContain("feat(a): zmień alpha");
  expect((await fixture.call("GitLog", { paths: ["src/a.ts"], symbol: "alpha", range: second })).text).not.toContain("zmień");
  expect((await fixture.call("GitLog", { paths: ["src/a.ts"], symbol: "beta", follow: true })).text).toContain("ERR invalid_argument");
  expect((await fixture.call("GitLog", { symbol: "beta" })).text).toContain("ERR invalid_argument");
});

test("GitDiff: suma różnicy słów ma jednostkę; GitShow i GitReview odrzucają błędne rewizje", async () => {
  write(fixture.repo, "README.md", "# Projekt nowy\n");
  const words = await fixture.call("GitDiff", { word_diff: true });
  expect(words.text).toStartWith("pliki 1 | słowa +1 -0");
  expect(dataOf(words)["unit"]).toBe("words");
  expect((await fixture.call("GitDiff")).text).toStartWith("pliki 1 | +1 -1");
  expect((await fixture.call("GitShow", { rev: "brak-takiej" })).text).toContain("ERR invalid_argument");
  expect((await fixture.call("GitShow", { rev: "HEAD^{tree}" })).text).toContain("ERR invalid_argument");
  expect((await fixture.call("GitReview", { target: "HEAD" })).text).toContain("ERR invalid_argument");
});

test("GitCommit: rewizja zapisuje temat i liczbę plików w wykazie rewizji sesji", async () => {
  write(fixture.repo, "t.txt", "a\nB\nc\nd\n");
  const committed = await fixture.call("GitCommit", { message: "fix(t): zmień wiersz", files: ["t.txt"] });
  expect(committed.text).toMatch(/^[0-9a-f]{7} fix\(t\): zmień wiersz \| pliki 1 \+1 -1 \| work$/);
  const recorded = JSON.parse(readFileSync(join(fixture.harness.sessionDir, "native", "git", "commits.jsonl"), "utf8").trim()) as Record<string, unknown>;
  expect(recorded["hash"]).toBe(sh(fixture.repo, "rev-parse", "HEAD").trim());
  expect(recorded["subject"]).toBe("fix(t): zmień wiersz");
  expect(recorded["files"]).toBe(1);
  expect(existsSync(join(fixture.harness.sessionDir, "native", "git", "index-" + committed.id + "-commit"))).toBe(false);
});

test("GitCommit: verbosity zmienia wynik rewizji i podglądu wszystkich zmian", async () => {
  write(fixture.repo, "t.txt", "a\nB\nc\nd\n");
  const quiet = await fixture.call("GitCommit", { message: "fix(t): zmień wiersz", files: ["t.txt"], verbosity: "quiet" });
  expect(quiet.text).toMatch(/^[0-9a-f]{7} fix\(t\): zmień wiersz$/);
  write(fixture.repo, "t.txt", "a\nB\nC\nd\n");
  write(fixture.repo, "src/a.ts", SOURCE.replace("return 1;", "return 10;"));
  const verbose = await fixture.call("GitCommit", { message: "fix(t): zmień dwa pliki", files: ["t.txt", "src/a.ts"], verbosity: "verbose" });
  const lines = verbose.text.split("\n");
  expect(lines[0]).toMatch(/^[0-9a-f]{7} fix\(t\): zmień dwa pliki \| pliki 2 \+2 -2 \| work/);
  expect(lines).toContain("  src/a.ts +1 -1");
  expect(lines).toContain("  t.txt +1 -1");
  expect(lines.at(-1)).toBe("pełna różnica: " + String(dataOf(verbose)["diff_path"]));
  write(fixture.repo, "t.txt", "a\nB\nC\nD\n");
  write(fixture.repo, "nowy.txt", "x\n");
  const normal = await fixture.call("GitCommit", { message: "fix(t): zmień resztę", all: true });
  expect(normal.text.split("\n")).toContain("  nowy.txt");
  const brief = await fixture.call("GitCommit", { message: "fix(t): zmień resztę", all: true, verbosity: "quiet" });
  const shown = brief.text.split("\n");
  expect(shown).toHaveLength(2);
  expect(shown[0]).toMatch(/^plan-\d+ rewizja wszystkich zmian: pliki 2 \(nieśledzone 1\)/);
  expect(shown[1]).toBe("wykonanie: GitCommit plan_id=" + planId(brief.text));
});
