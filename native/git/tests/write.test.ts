// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterAll, afterEach, beforeEach, expect, test } from "bun:test";
import { chmodSync, existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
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
