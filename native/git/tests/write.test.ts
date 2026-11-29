// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterAll, afterEach, beforeEach, expect, test } from "bun:test";
import { chmodSync, existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { SessionStore, systemClock } from "../../core/index.ts";
import { createHarness } from "../../core/testing.ts";
import { openSafety } from "../../safety/index.ts";
import { tools } from "../index.ts";
import { FOOTER } from "../policy.ts";
import { FAKE_TOKEN, commitAll, dataOf, removeCreated, setup, sh, temporaryDirectory, write } from "./helpers.ts";
import type { Fixture } from "./helpers.ts";

let fixture: Fixture;

beforeEach(() => {
  fixture = setup({ "README.md": "# Projekt\n", "src/a.ts": "export const a = 1;\n" });
});
afterEach(async () => {
  await fixture.close();
});
afterAll(removeCreated);

function planId(text: string): string {
  return /plan-\d+/.exec(text)?.[0] ?? "";
}

test("GitBranch: wykaz zwija gałęzie scalone i oznacza chronione", async () => {
  sh(fixture.repo, "branch", "main");
  sh(fixture.repo, "branch", "stara");
  sh(fixture.repo, "checkout", "-q", "-b", "nowa");
  write(fixture.repo, "x.txt", "x\n");
  commitAll(fixture.repo, "feat(x): dodaj plik");
  sh(fixture.repo, "checkout", "-q", "work");
  const event = await fixture.call("GitBranch");
  const lines = event.text.split("\n");
  expect(lines[0]).toMatch(/^\* work [0-9a-f]{7} \d{4}-\d{2}-\d{2} chore\(init\)/);
  expect(event.text).toMatch(/ {2}main [0-9a-f]{7} .* \[chroniona\]/);
  expect(event.text).toContain("  nowa ");
  expect(event.text).toContain("scalone z HEAD: 1 (verbosity=verbose rozwija)");
  const verbose = await fixture.call("GitBranch", { action: "list", verbosity: "verbose" });
  expect(verbose.text).toContain("  stara ");
  expect(verbose.text).toContain("chronione: main, master, release/*");
  const quiet = await fixture.call("GitBranch", { verbosity: "quiet" });
  expect(quiet.text).toStartWith("* work\n");
  expect(dataOf(event)["current"]).toBe("work");
});

test("GitBranch: tworzenie, przełączanie i alarm przy niezapisanych zmianach", async () => {
  const created = await fixture.call("GitBranch", { action: "create", name: "feat/x", start_point: "HEAD" });
  expect(created.text).toMatch(/^utworzono feat\/x z [0-9a-f]{7}$/);
  const switched = await fixture.call("GitBranch", { action: "create", name: "feat/y", switch: true });
  expect(switched.text).toContain("| bieżąca: feat/y");
  write(fixture.repo, "src/a.ts", "export const a = 2;\n");
  const blocked = await fixture.call("GitBranch", { action: "switch", name: "feat/x" });
  expect(blocked.isError).toBe(true);
  expect(blocked.text).toStartWith("!!! ALARM: PRZEŁĄCZENIE GAŁĘZI PRZY NIEZAPISANYCH ZMIANACH");
  expect(blocked.text).toContain('intended=["src/a.ts"]');
  expect(sh(fixture.repo, "branch", "--show-current").trim()).toBe("feat/y");
  const confirmed = await fixture.call("GitBranch", { action: "switch", name: "feat/x", intended: ["src/a.ts"] });
  expect(confirmed.text).toBe("przełączono na feat/x (z feat/y)");
  const guarded = await fixture.call("GitBranch", { action: "switch", name: "work", checkpoint: true });
  expect(guarded.text).toMatch(/^przełączono na work \(z feat\/x\) \| punkt kontrolny cp-1$/);
  expect((await fixture.call("GitBranch", { action: "create", name: "-zła" })).text).toContain("ERR invalid_argument");
  expect((await fixture.call("GitBranch", { action: "create", name: "a..b" })).text).toContain("niedozwoloną nazwę gałęzi");
  expect((await fixture.call("GitBranch", { action: "switch", name: "brak" })).isError).toBe(true);
});

test("GitBranch: usunięcie w dwóch krokach z kopią odwołania i wykazem pozostawionych odwołań", async () => {
  sh(fixture.repo, "branch", "stara");
  write(fixture.repo, "ci.yml", "branch: stara\n");
  commitAll(fixture.repo, "ci(repo): dodaj konfigurację");
  const preview = await fixture.call("GitBranch", { action: "delete", name: "stara" });
  expect(preview.text).toMatch(/^plan-\d+ usunięcie gałęzi stara \([0-9a-f]{7}\): scalona z HEAD\n/);
  expect(preview.text).toContain("pozostałe odwołania do „stara”: 1 (ci.yml:1)");
  expect(sh(fixture.repo, "branch", "--list", "stara")).toContain("stara");
  const done = await fixture.call("GitBranch", { action: "delete", plan_id: planId(preview.text) });
  expect(done.text).toContain("usunięto gałąź stara");
  expect(done.text).toContain("kopia: refs/danaco/trash/stara");
  expect(sh(fixture.repo, "branch", "--list", "stara")).toBe("");
  expect(sh(fixture.repo, "rev-parse", "refs/danaco/trash/stara").trim().length).toBe(40);
  const reused = await fixture.call("GitBranch", { action: "delete", plan_id: planId(preview.text) });
  expect(reused.text).toContain("ERR plan_");
});

test("GitBranch: gałąź niescalona wymaga potwierdzenia, chroniona i bieżąca są odrzucane", async () => {
  sh(fixture.repo, "checkout", "-q", "-b", "boczna");
  write(fixture.repo, "y.txt", "y\n");
  commitAll(fixture.repo, "feat(y): dodaj plik");
  sh(fixture.repo, "checkout", "-q", "work");
  sh(fixture.repo, "branch", "main");
  const preview = await fixture.call("GitBranch", { action: "delete", name: "boczna" });
  expect(preview.text).toContain('NIESCALONA: rewizje spoza HEAD 1; wykonanie wymaga intended=["boczna"]');
  const blocked = await fixture.call("GitBranch", { action: "delete", plan_id: planId(preview.text) });
  expect(blocked.text).toStartWith("!!! ALARM: USUNIĘCIE GAŁĘZI NIESCALONEJ");
  expect(sh(fixture.repo, "branch", "--list", "boczna")).toContain("boczna");
  write(fixture.repo, "z.txt", "z\n");
  sh(fixture.repo, "checkout", "-q", "boczna");
  commitAll(fixture.repo, "feat(z): dodaj plik");
  sh(fixture.repo, "checkout", "-q", "work");
  const stale = await fixture.call("GitBranch", { action: "delete", plan_id: planId(preview.text), intended: ["boczna"] });
  expect(stale.text).toContain("ERR plan_stale");
  const again = await fixture.call("GitBranch", { action: "delete", name: "boczna" });
  const done = await fixture.call("GitBranch", { action: "delete", plan_id: planId(again.text), intended: ["boczna"] });
  expect(done.text).toContain("usunięto gałąź boczna");
  expect((await fixture.call("GitBranch", { action: "delete", name: "main" })).text).toContain("ERR permission");
  expect((await fixture.call("GitBranch", { action: "delete", name: "work" })).text).toContain("Nie można usunąć gałęzi bieżącej");
  expect((await fixture.call("GitBranch", { action: "delete", name: "brak" })).text).toContain("ERR not_found");
});

test("GitBranch: zmiana nazwy i drzewa robocze", async () => {
  sh(fixture.repo, "branch", "temat");
  sh(fixture.repo, "branch", "main");
  write(fixture.repo, "docs.md", "gałąź temat\n");
  commitAll(fixture.repo, "docs(repo): opisz gałąź");
  const renamed = await fixture.call("GitBranch", { action: "rename", name: "temat", new_name: "temat-2" });
  expect(renamed.text).toBe("zmieniono nazwę gałęzi temat → temat-2\npozostałe odwołania do „temat”: 1 (docs.md:1)");
  expect((await fixture.call("GitBranch", { action: "rename", name: "main", new_name: "x" })).text).toContain("ERR permission");
  expect((await fixture.call("GitBranch", { action: "rename", name: "temat-2", new_name: "release/1" })).text).toContain("ERR permission");
  const base = temporaryDirectory("danaco-git-wt-");
  const added = await fixture.call("GitBranch", { action: "worktree_add", name: "drzewo", path: join(base, "wt1") });
  expect(added.text).toBe("drzewo robocze " + join(base, "wt1") + " | gałąź drzewo (nowa)");
  const existing = await fixture.call("GitBranch", { action: "worktree_add", name: "temat-2", path: join(base, "wt2"), start_point: "HEAD" });
  expect(existing.text).toEndWith("| gałąź temat-2");
  expect((await fixture.call("GitBranch", { action: "worktree_add", name: "inna", path: join(base, "wt1") })).text).toContain("już istnieje");
  const listed = await fixture.call("GitBranch", { action: "worktree_list" });
  expect(listed.text.split("\n").length).toBe(3);
  expect(listed.text).toMatch(/wt1 drzewo [0-9a-f]{7}/);
});

test("GitCommit: rewizja z listy plików ze stopką, podpisem i zapisem różnicy", async () => {
  write(fixture.repo, "src/a.ts", "export const a = 2;\n");
  write(fixture.repo, "inne.txt", "poza rewizją\n");
  const event = await fixture.call("GitCommit", { message: "feat(a): zmień stałą", files: ["src/a.ts"] });
  expect(event.text).toMatch(/^[0-9a-f]{7} feat\(a\): zmień stałą \| pliki 1 \+1 -1 \| work \| uwagi 1 \(GitReview\)$/);
  const body = sh(fixture.repo, "log", "-1", "--format=%B");
  expect(body).toContain(FOOTER);
  expect(body).toContain("Signed-off-by: Tester <tester@example.com>");
  expect(sh(fixture.repo, "status", "--porcelain")).toBe("?? inne.txt\n");
  expect(readFileSync(String(dataOf(event)["diff_path"]), "utf8")).toContain("+export const a = 2;");
  const unsigned = await fixture.call("GitCommit", { message: "docs(repo): dodaj notatkę\n\nRefs: 1", files: ["inne.txt"], signoff: false });
  expect(unsigned.isError).toBe(false);
  expect(sh(fixture.repo, "log", "-1", "--format=%B")).toBe("docs(repo): dodaj notatkę\n\nRefs: 1\n" + FOOTER + "\n\n");
});

test("GitCommit: odmowy polityki i błędy wejścia", async () => {
  write(fixture.repo, "src/a.ts", "export const a = 2;\n");
  expect((await fixture.call("GitCommit", { message: "zmiana", files: ["src/a.ts"] })).text).toContain("nie spełnia Conventional Commits");
  expect((await fixture.call("GitCommit", { message: " ", files: ["src/a.ts"] })).text).toContain("Komunikat rewizji jest wymagany");
  expect((await fixture.call("GitCommit", { message: "feat(a): x" })).text).toContain("dokładnie jedno z pól");
  expect((await fixture.call("GitCommit", { message: "feat(a): x", files: ["src/a.ts"], all: true })).text).toContain("dokładnie jedno z pól");
  expect((await fixture.call("GitCommit", { message: "feat(a): x", files: ["README.md"] })).text).toContain("ERR no_match");
  write(fixture.repo, ".env.production", "X=1\n");
  write(fixture.repo, "klucz.pem", "x\n");
  expect((await fixture.call("GitCommit", { message: "feat(a): x", files: ["klucz.pem"] })).text).toContain("ERR permission");
  expect((await fixture.call("GitCommit", { message: "feat(a): x", all: true })).text).toContain("ERR permission");
  sh(fixture.repo, "checkout", "-q", "-b", "main");
  expect((await fixture.call("GitCommit", { message: "feat(a): x", files: ["src/a.ts"] })).text).toContain("Gałąź main jest chroniona");
  sh(fixture.repo, "checkout", "-q", "--detach");
  expect((await fixture.call("GitCommit", { message: "feat(a): x", files: ["src/a.ts"] })).text).toContain("HEAD jest odłączony");
  sh(fixture.repo, "checkout", "-q", "work");
  writeFileSync(join(fixture.repo, ".git", "REVERT_HEAD"), sh(fixture.repo, "rev-parse", "HEAD"));
  expect((await fixture.call("GitCommit", { message: "feat(a): x", files: ["src/a.ts"] })).text).toContain("Operacja revert jest w toku");
  expect(sh(fixture.repo, "log", "--oneline").trim().split("\n").length).toBe(1);
});

test("GitCommit: rewizja wszystkich zmian w dwóch krokach i utrata ważności planu", async () => {
  write(fixture.repo, "src/a.ts", "export const a = 2;\n");
  write(fixture.repo, "nowy.txt", "nowy\n");
  const preview = await fixture.call("GitCommit", { message: "feat(a): zmień wszystko", all: true });
  expect(preview.text).toMatch(/^plan-\d+ rewizja wszystkich zmian: pliki 2 \(nieśledzone 1\)/);
  expect(preview.text).toContain("  nowy.txt\n  src/a.ts");
  expect(sh(fixture.repo, "log", "--oneline").trim().split("\n").length).toBe(1);
  write(fixture.repo, "trzeci.txt", "3\n");
  const stale = await fixture.call("GitCommit", { plan_id: planId(preview.text) });
  expect(stale.text).toContain("ERR plan_stale");
  const again = await fixture.call("GitCommit", { message: "feat(a): zmień wszystko", all: true });
  const done = await fixture.call("GitCommit", { plan_id: planId(again.text) });
  expect(done.text).toMatch(/^[0-9a-f]{7} feat\(a\): zmień wszystko \| pliki 3 \+3 -1 \| work/);
  expect(sh(fixture.repo, "status", "--porcelain")).toBe("");
  expect((await fixture.call("GitCommit", { message: "feat(a): nic", all: true })).text).toContain("ERR no_match");
});

test("GitCommit: samokontrola wstrzymuje sekret alarmem z plikiem i wierszem", async () => {
  write(fixture.repo, "src/a.ts", "export const a = 2;\nconst token = \"" + FAKE_TOKEN + "\";\n");
  const blocked = await fixture.call("GitCommit", { message: "feat(a): dodaj token", files: ["src/a.ts"] });
  expect(blocked.isError).toBe(true);
  expect(blocked.text).toStartWith("!!! ALARM: SAMOKONTROLA BLOKUJE REWIZJĘ — NIC NIE ZAPISANO !!!");
  expect(blocked.text).toContain("B src/a.ts:2 sekret: ");
  expect(blocked.text).toContain('intended=["src/a.ts:2"]');
  expect(blocked.text).not.toContain(FAKE_TOKEN);
  expect(sh(fixture.repo, "diff", "--cached", "--name-only")).toBe("");
  const previewAll = await fixture.call("GitCommit", { message: "feat(a): dodaj token", all: true });
  expect(previewAll.text).toStartWith("!!! ALARM");
  const confirmed = await fixture.call("GitCommit", { message: "feat(a): dodaj token", files: ["src/a.ts"], intended: ["src/a.ts:2"] });
  expect(confirmed.isError).toBe(false);
  expect(sh(fixture.repo, "log", "--oneline").trim().split("\n").length).toBe(2);
});

test("GitCommit: tryb ścisły i zakres zapisu Operatora", async () => {
  await fixture.close();
  fixture = setup({ "README.md": "# Projekt\n", "src/a.ts": "export const a = 1;\n" }, { DANACO_TOOLS_GIT_REVIEW_STRICT: "1", DANACO_TOOLS_GIT_WRITE_SCOPE: "src" });
  write(fixture.repo, "src/a.ts", "const token = \"" + FAKE_TOKEN + "\";\n");
  const strict = await fixture.call("GitCommit", { message: "feat(a): dodaj token", files: ["src/a.ts"], intended: ["src/a.ts:1"] });
  expect(strict.text).toContain("Tryb ścisły: znalezisk sekretów nie można potwierdzić");
  write(fixture.repo, "src/a.ts", "export const a = 3;\n");
  write(fixture.repo, "README.md", "# Inny\n");
  const scoped = await fixture.call("GitCommit", { message: "docs(readme): zmień tytuł", files: ["README.md"] });
  expect(scoped.text).toContain("B README.md zakres: poza zakresem zapisu: src");
  const allowed = await fixture.call("GitCommit", { message: "docs(readme): zmień tytuł", files: ["README.md"], intended: ["README.md"] });
  expect(allowed.isError).toBe(false);
});

test("GitCommit: poprawienie rewizji wyłącznie z bieżącej sesji", async () => {
  write(fixture.repo, "src/a.ts", "export const a = 2;\n");
  const refused = await fixture.call("GitCommit", { message: "feat(a): popraw", files: ["src/a.ts"], amend: true });
  expect(refused.text).toContain("wyłącznie rewizji utworzonej w tej sesji");
  await fixture.call("GitCommit", { message: "feat(a): zmień stałą", files: ["src/a.ts"] });
  write(fixture.repo, "src/a.ts", "export const a = 3;\n");
  const amended = await fixture.call("GitCommit", { message: "feat(a): zmień stałą na trzy", files: ["src/a.ts"], amend: true });
  expect(amended.isError).toBe(false);
  expect(sh(fixture.repo, "log", "--format=%s").trim().split("\n")).toEqual(["feat(a): zmień stałą na trzy", "chore(init): dodaj pliki początkowe"]);
  write(fixture.repo, "poza.txt", "x\n");
  sh(fixture.repo, "add", "poza.txt");
  const reworded = await fixture.call("GitCommit", { message: "feat(a): ustaw stałą", amend: true });
  expect(reworded.text).toContain("feat(a): ustaw stałą | pliki 1 ");
  expect(sh(fixture.repo, "diff", "--cached", "--name-only").trim()).toBe("poza.txt");
  const remote = temporaryDirectory("danaco-git-remote-");
  sh(remote, "init", "-q", "--bare");
  sh(fixture.repo, "remote", "add", "origin", remote);
  sh(fixture.repo, "push", "-q", "-u", "origin", "work");
  const pushed = await fixture.call("GitCommit", { message: "feat(a): jeszcze raz", amend: true });
  expect(pushed.text).toContain("jest już w repozytorium zdalnym");
});

test("GitCommit: błąd haka przywraca indeks, konflikt blokuje rewizję", async () => {
  mkdirSync(join(fixture.repo, ".git", "hooks"), { recursive: true });
  writeFileSync(join(fixture.repo, ".git", "hooks", "pre-commit"), "#!/bin/sh\nexit 1\n");
  chmodSync(join(fixture.repo, ".git", "hooks", "pre-commit"), 0o755);
  write(fixture.repo, "src/a.ts", "export const a = 2;\n");
  const failed = await fixture.call("GitCommit", { message: "feat(a): zmień stałą", files: ["src/a.ts"] });
  expect(failed.text).toContain("ERR git_failed");
  expect(sh(fixture.repo, "diff", "--cached", "--name-only")).toBe("");
  expect(existsSync(join(fixture.repo, ".git", "hooks", "pre-commit"))).toBe(true);
  writeFileSync(join(fixture.repo, ".git", "hooks", "pre-commit"), "#!/bin/sh\nexit 0\n");
  sh(fixture.repo, "checkout", "-q", "-b", "druga", "HEAD");
  write(fixture.repo, "README.md", "# A\n");
  commitAll(fixture.repo, "docs(readme): wariant a");
  sh(fixture.repo, "checkout", "-q", "work");
  sh(fixture.repo, "checkout", "-q", "--", "src/a.ts");
  write(fixture.repo, "README.md", "# B\n");
  commitAll(fixture.repo, "docs(readme): wariant b");
  expect(() => sh(fixture.repo, "cherry-pick", "druga")).toThrow();
  const inProgress = await fixture.call("GitCommit", { message: "docs(readme): scal", files: ["README.md"] });
  expect(inProgress.text).toContain("Operacja cherry-pick jest w toku");
  sh(fixture.repo, "cherry-pick", "--abort");
});

const LONG = Array.from({ length: 30 }, (_, index) => "wiersz " + String(index + 1)).join("\n") + "\n";

/** Scalenie bez konfliktów zatrzymane przed rewizją: `work` i `boczna` zmieniają różne pliki; zwraca rewizję gałęzi `boczna`. */
function pendingMerge(repo: string): string {
  sh(repo, "checkout", "-q", "-b", "boczna");
  write(repo, "src/a.ts", "export const a = 5;\n");
  const side = commitAll(repo, "feat(a): zmień stałą na pięć");
  sh(repo, "checkout", "-q", "work");
  write(repo, "README.md", "# Projekt główny\n");
  commitAll(repo, "docs(readme): zmień tytuł");
  sh(repo, "merge", "-q", "--no-commit", "--no-ff", "boczna");
  return side;
}

test("GitCommit staged=true: rewizja dokładnie z indeksu przygotowanego fragmentami przez GitStage, z samokontrolą różnicy indeksu", async () => {
  write(fixture.repo, "long.txt", LONG);
  commitAll(fixture.repo, "docs(repo): dodaj długi plik");
  write(fixture.repo, "long.txt", LONG.replace("wiersz 2\n", "wiersz dwa\n").replace("wiersz 29\n", "wiersz dwadzieścia dziewięć\n"));
  write(fixture.repo, "nowy.txt", "nowy\n");
  expect((await fixture.call("GitStage", { action: "add", hunks: ["long.txt#1"] })).isError).toBe(false);
  const event = await fixture.call("GitCommit", { message: "docs(repo): popraw drugi wiersz", staged: true });
  expect(event.text).toMatch(/^[0-9a-f]{7} docs\(repo\): popraw drugi wiersz \| pliki 1 \+1 -1 \| work/);
  const committed = sh(fixture.repo, "show", "HEAD:long.txt");
  expect(committed).toContain("wiersz dwa\n");
  expect(committed).toContain("wiersz 29\n");
  const status = sh(fixture.repo, "status", "--porcelain");
  expect(status).toContain(" M long.txt");
  expect(status).toContain("?? nowy.txt");
  expect((await fixture.call("GitCommit", { message: "docs(repo): nic", staged: true })).text).toContain("ERR no_match: Indeks nie zawiera zmian do rewizji.");
  expect((await fixture.call("GitCommit", { message: "docs(repo): x", staged: true, files: ["long.txt"] })).text).toContain("dokładnie jedno z pól");
  write(fixture.repo, "src/a.ts", "export const a = 2;\n");
  sh(fixture.repo, "add", "src/a.ts");
  write(fixture.repo, "src/a.ts", "export const a = 2;\nconst token = \"" + FAKE_TOKEN + "\";\n");
  const clean = await fixture.call("GitCommit", { message: "feat(a): zmień stałą", staged: true });
  expect(clean.isError).toBe(false);
  expect(sh(fixture.repo, "show", "HEAD:src/a.ts")).toBe("export const a = 2;\n");
  sh(fixture.repo, "add", "src/a.ts");
  const blocked = await fixture.call("GitCommit", { message: "feat(a): dodaj token", staged: true });
  expect(blocked.text).toStartWith("!!! ALARM: SAMOKONTROLA BLOKUJE REWIZJĘ — NIC NIE ZAPISANO !!!");
  expect(blocked.text).toContain("B src/a.ts:2 sekret: ");
  expect(sh(fixture.repo, "log", "--oneline").trim().split("\n").length).toBe(4);
});

test("GitCommit staged=true dokańcza scalenie w toku w dwóch krokach: plan wiązany z HEAD, MERGE_HEAD i indeksem", async () => {
  const side = pendingMerge(fixture.repo);
  const head = sh(fixture.repo, "rev-parse", "HEAD").trim();
  const refused = await fixture.call("GitCommit", { message: "chore(repo): scal", files: ["src/a.ts"] });
  expect(refused.text).toContain("Operacja merge jest w toku");
  expect(refused.text).toContain("GitCommit staged=true");
  expect((await fixture.call("GitCommit", { message: "chore(repo): scal", staged: true, amend: true })).text).toContain("Pole amend jest niedostępne w trakcie scalenia");
  const preview = await fixture.call("GitCommit", { message: "chore(repo): scal gałąź boczna", staged: true });
  const lines = preview.text.split("\n");
  expect(lines[0]).toStartWith(planId(preview.text) + " dokończenie scalenia " + side.slice(0, 7) + " do work: pliki 1");
  expect(lines[1]).toBe("wykonanie: GitCommit plan_id=" + planId(preview.text));
  expect(lines[2]).toBe("  src/a.ts");
  expect(sh(fixture.repo, "rev-parse", "HEAD").trim()).toBe(head);
  write(fixture.repo, "inne.txt", "x\n");
  sh(fixture.repo, "add", "inne.txt");
  expect((await fixture.call("GitCommit", { plan_id: planId(preview.text) })).text).toContain("ERR plan_stale");
  sh(fixture.repo, "rm", "-q", "--cached", "inne.txt");
  const again = await fixture.call("GitCommit", { message: "chore(repo): scal gałąź boczna", staged: true });
  const done = await fixture.call("GitCommit", { plan_id: planId(again.text) });
  expect(done.text).toMatch(new RegExp("^[0-9a-f]{7} chore\\(repo\\): scal gałąź boczna \\| pliki 1 \\+1 -1 \\| work \\| scalono " + side.slice(0, 7)));
  expect(sh(fixture.repo, "rev-list", "--parents", "-n", "1", "HEAD").trim().split(" ").slice(1)).toEqual([head, side]);
  expect(existsSync(join(fixture.repo, ".git", "MERGE_HEAD"))).toBe(false);
  expect(sh(fixture.repo, "log", "-1", "--format=%B")).toContain(FOOTER);
  sh(fixture.repo, "checkout", "-q", "-b", "sporna", "HEAD~1");
  write(fixture.repo, "README.md", "# Wariant sporny\n");
  commitAll(fixture.repo, "docs(readme): wariant sporny");
  sh(fixture.repo, "checkout", "-q", "work");
  write(fixture.repo, "README.md", "# Wariant roboczy\n");
  commitAll(fixture.repo, "docs(readme): wariant roboczy");
  expect(() => sh(fixture.repo, "merge", "-q", "sporna")).toThrow();
  expect((await fixture.call("GitCommit", { message: "chore(repo): scal spór", staged: true })).text).toContain("Repozytorium zawiera niescalone konflikty");
  sh(fixture.repo, "merge", "--abort");
});

test("GitBranch worktree_remove: dwa kroki, alarm przy niezatwierdzonych zmianach i punkt kontrolny zmian przed usunięciem", async () => {
  const base = temporaryDirectory("danaco-git-wt-");
  const clean = join(base, "czyste");
  const dirty = join(base, "zmienione");
  sh(fixture.repo, "worktree", "add", "-q", "-b", "czysta", clean);
  sh(fixture.repo, "worktree", "add", "-q", "-b", "robocza", dirty);
  write(dirty, "src/a.ts", "export const a = 9;\n");
  write(dirty, "notatka.txt", "praca\n");
  const preview = await fixture.call("GitBranch", { action: "worktree_remove", path: clean });
  expect(preview.text).toStartWith(planId(preview.text) + " usunięcie drzewa roboczego " + clean + " (gałąź czysta): bez niezatwierdzonych zmian\n");
  expect(existsSync(clean)).toBe(true);
  const removed = await fixture.call("GitBranch", { action: "worktree_remove", plan_id: planId(preview.text) });
  expect(removed.text).toBe("usunięto drzewo robocze " + clean + " | gałąź czysta zostaje");
  expect(existsSync(clean)).toBe(false);
  expect(sh(fixture.repo, "branch", "--list", "czysta")).toContain("czysta");
  const risky = await fixture.call("GitBranch", { action: "worktree_remove", path: dirty });
  expect(risky.text).toContain("NIEZATWIERDZONE ZMIANY: pliki 2; wykonanie wymaga intended=" + JSON.stringify([dirty]));
  const blocked = await fixture.call("GitBranch", { action: "worktree_remove", plan_id: planId(risky.text) });
  expect(blocked.isError).toBe(true);
  expect(blocked.text).toStartWith("!!! ALARM: USUNIĘCIE DRZEWA ROBOCZEGO Z NIEZATWIERDZONYMI ZMIANAMI — NIC NIE USUNIĘTO !!!");
  expect(existsSync(join(dirty, "notatka.txt"))).toBe(true);
  write(dirty, "drugi.txt", "x\n");
  const stale = await fixture.call("GitBranch", { action: "worktree_remove", plan_id: planId(risky.text), intended: [dirty] });
  expect(stale.text).toContain("ERR plan_stale");
  expect(existsSync(join(dirty, "drugi.txt"))).toBe(true);
  const again = await fixture.call("GitBranch", { action: "worktree_remove", path: dirty });
  const done = await fixture.call("GitBranch", { action: "worktree_remove", plan_id: planId(again.text), intended: [dirty] });
  expect(done.text).toStartWith("usunięto drzewo robocze " + dirty + " | gałąź robocza zostaje\npunkt kontrolny cp-1 (pliki 3)");
  expect(existsSync(dirty)).toBe(false);
  expect(sh(fixture.repo, "show", "refs/danaco/checkpoints/cp-1:notatka.txt")).toBe("praca\n");
  expect(sh(fixture.repo, "show", "refs/danaco/checkpoints/cp-1:src/a.ts")).toBe("export const a = 9;\n");
  expect((await fixture.call("GitBranch", { action: "worktree_remove", path: fixture.repo })).text).toContain("Główne drzewo robocze");
  expect((await fixture.call("GitBranch", { action: "worktree_remove", path: join(base, "brak") })).text).toContain("ERR not_found");
  expect((await fixture.call("GitBranch", { action: "worktree_remove" })).text).toContain("wymaga pola path");
});

test("GitBranch worktree_remove: pliki ignorowane i z poświadczeniami trafiają do kosza sesji, a Undo je przywraca", async () => {
  const tree = join(temporaryDirectory("danaco-git-wt-"), "drzewo");
  write(fixture.repo, ".gitignore", "build/\n.env\n");
  commitAll(fixture.repo, "chore(repo): dodaj .gitignore");
  sh(fixture.repo, "worktree", "add", "-q", "-b", "lokalna", tree);
  write(tree, ".env", "KLUCZ=lokalny\n");
  write(tree, "build/out.js", "wynik\n");
  write(tree, "credentials.json", "{}\n");
  write(tree, "notatka.txt", "praca\n");
  const preview = await fixture.call("GitBranch", { action: "worktree_remove", path: tree });
  expect(preview.text).toContain("NIEZATWIERDZONE ZMIANY: pliki 2; BEZ KOPII W PUNKCIE KONTROLNYM (ignorowane i z poświadczeniami): pliki 3; wykonanie wymaga intended=" + JSON.stringify([tree]));
  expect(preview.text).toContain("  - notatka.txt\n  - .env (kosz sesji)\n  - build (kosz sesji)\n  - credentials.json (kosz sesji)");
  const blocked = await fixture.call("GitBranch", { action: "worktree_remove", plan_id: planId(preview.text) });
  expect(blocked.text).toStartWith("!!! ALARM: USUNIĘCIE DRZEWA ROBOCZEGO Z NIEZATWIERDZONYMI ZMIANAMI — NIC NIE USUNIĘTO !!!");
  expect(blocked.text).toContain("Pliki bez kopii w punkcie kontrolnym (ignorowane i z poświadczeniami, do kosza sesji): 3");
  expect(existsSync(join(tree, ".env"))).toBe(true);
  const done = await fixture.call("GitBranch", { action: "worktree_remove", plan_id: planId(preview.text), intended: [tree] });
  expect(done.text).toBe(["usunięto drzewo robocze " + tree + " | gałąź lokalna zostaje", "punkt kontrolny cp-1 (pliki 1)", "kosz sesji: pliki 3 bez kopii w punkcie kontrolnym (op-1)",
    "przywrócenie: GitBranch action=worktree_add, potem GitCheckpoint action=restore checkpoint_id=cp-1 w nowym drzewie, potem Undo action=operation operation_id=op-1"].join("\n"));
  expect(existsSync(tree)).toBe(false);
  expect(sh(fixture.repo, "show", "refs/danaco/checkpoints/cp-1:notatka.txt")).toBe("praca\n");
  const safety = openSafety({ session: new SessionStore({ DANACO_SESSION: fixture.harness.sessionDir }), clock: systemClock });
  sh(fixture.repo, "worktree", "add", "-q", tree, "lokalna");
  safety.changes.undo({ kind: "operation", id: "op-1" });
  expect(readFileSync(join(tree, ".env"), "utf8")).toBe("KLUCZ=lokalny\n");
  expect(readFileSync(join(tree, "build/out.js"), "utf8")).toBe("wynik\n");
  expect(readFileSync(join(tree, "credentials.json"), "utf8")).toBe("{}\n");
});

test("GitBranch worktree_remove: katalog o nazwie od „..” w drzewie nadal chroni katalog roboczy narzędzi", async () => {
  const tree = join(temporaryDirectory("danaco-git-wt-"), "drzewo");
  sh(fixture.repo, "worktree", "add", "-q", "-b", "kropki", tree);
  const cwd = join(tree, "..cache", "x");
  mkdirSync(cwd, { recursive: true });
  const harness = createHarness(tools, { program: "git", overrides: { cwd } });
  try {
    const receipt = harness.executor.submit("GitBranch", { repo: fixture.repo, action: "worktree_remove", path: tree });
    const event = await harness.channel.result(receipt.id);
    expect(event.text).toContain("Katalog roboczy narzędzi leży w drzewie " + tree);
    expect(existsSync(tree)).toBe(true);
  } finally {
    await harness.executor.shutdown();
    harness.cleanup();
  }
});
