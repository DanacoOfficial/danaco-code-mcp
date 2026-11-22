// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterAll, afterEach, beforeEach, expect, test } from "bun:test";
import { existsSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { FAKE_TOKEN, commitAll, dataOf, makeRepo, removeCreated, setup, sh, write } from "./helpers.ts";
import type { Fixture } from "./helpers.ts";

const LINES = Array.from({ length: 30 }, (_value, index) => "wiersz " + String(index + 1)).join("\n") + "\n";
let fixture: Fixture;

beforeEach(() => {
  fixture = setup({ "README.md": "# Projekt\n", "src/a.ts": "export const a = 1;\n", "long.txt": LINES });
});
afterEach(async () => {
  await fixture.close();
});
afterAll(removeCreated);

function planId(text: string): string {
  return /plan-\d+/.exec(text)?.[0] ?? "";
}

function twoHunks(): void {
  write(fixture.repo, "long.txt", LINES.replace("wiersz 2\n", "wiersz dwa\n").replace("wiersz 29\n", "wiersz dwadzieścia dziewięć\n"));
}

test("GitCheckpoint: utworzenie nie zmienia indeksu, gałęzi ani plików", async () => {
  expect((await fixture.call("GitCheckpoint")).text).toBe("brak punktów kontrolnych");
  write(fixture.repo, "src/a.ts", "export const a = 2;\n");
  write(fixture.repo, "nowy.txt", "nowy\n");
  write(fixture.repo, ".env", "TAJNE=1\n");
  const head = sh(fixture.repo, "rev-parse", "HEAD");
  const status = sh(fixture.repo, "status", "--porcelain");
  const created = await fixture.call("GitCheckpoint", { action: "create", label: "przed refaktoryzacją" });
  expect(created.text).toMatch(/^cp-1 [0-9a-f]{7} przed refaktoryzacją \| względem HEAD: pliki 2 \+2 -1 \| pominięte polityką 1$/);
  expect(sh(fixture.repo, "rev-parse", "HEAD")).toBe(head);
  expect(sh(fixture.repo, "status", "--porcelain")).toBe(status);
  expect(sh(fixture.repo, "ls-tree", "-r", "--name-only", "refs/danaco/checkpoints/cp-1")).not.toContain(".env");
  expect(sh(fixture.repo, "branch", "--list").trim()).toBe("* work");
  await fixture.call("GitCheckpoint", { action: "create" });
  const listed = await fixture.call("GitCheckpoint", { action: "list" });
  expect(listed.text).toMatch(/^cp-2 \d{4}-\d{2}-\d{2}T\d{2}:\d{2} [0-9a-f]{7} punkt kontrolny\ncp-1 .* przed refaktoryzacją$/);
  expect((await fixture.call("GitCheckpoint", { action: "list", limit: 1 })).text).toEndWith("… +1");
});

test("GitCheckpoint: porównanie ze stanem roboczym i z innym punktem", async () => {
  write(fixture.repo, "src/a.ts", "export const a = 2;\n");
  await fixture.call("GitCheckpoint", { action: "create", label: "pierwszy" });
  write(fixture.repo, "src/a.ts", "export const a = 3;\n");
  write(fixture.repo, "README.md", "# Inny\n");
  const working = await fixture.call("GitCheckpoint", { action: "compare", checkpoint_id: "cp-1" });
  expect(working.text).toStartWith("cp-1 → stan roboczy\npliki 2 | +2 -2");
  expect(working.text).toContain("-export const a = 2;\n+export const a = 3;");
  await fixture.call("GitCheckpoint", { action: "create", label: "drugi" });
  const between = await fixture.call("GitCheckpoint", { action: "compare", checkpoint_id: "cp-1", against: "cp-2", stat: true, paths: ["src"] });
  expect(between.text).toBe("cp-1 → cp-2\npliki 1 | +1 -1\nM src/a.ts +1 -1");
  expect((await fixture.call("GitCheckpoint", { action: "compare", checkpoint_id: "cp-9" })).text).toContain("ERR not_found");
});

test("GitCheckpoint: przywrócenie (rollback) w dwóch krokach z koszem sesji i punktem kontrolnym stanu sprzed przywrócenia", async () => {
  write(fixture.repo, "src/a.ts", "export const a = 2;\n");
  write(fixture.repo, "zostaje.txt", "zostaje\n");
  await fixture.call("GitCheckpoint", { action: "create", label: "stan dobry" });
  write(fixture.repo, "src/a.ts", "export const a = 99;\n");
  write(fixture.repo, "zbędny.txt", "zbędny\n");
  write(fixture.repo, ".env", "TAJNE=1\n");
  rmSync(join(fixture.repo, "zostaje.txt"));
  const preview = await fixture.call("GitCheckpoint", { action: "restore", checkpoint_id: "cp-1" });
  expect(preview.text).toMatch(/^plan-\d+ przywrócenie cp-1: nadpisanie 1, utworzenie 1, usunięcie do kosza 1\nwykonanie: GitCheckpoint action=restore plan_id=plan-\d+\n/);
  expect(readFileSync(join(fixture.repo, "src/a.ts"), "utf8")).toContain("99");
  const done = await fixture.call("GitCheckpoint", { action: "restore", plan_id: planId(preview.text) });
  expect(done.text).toMatch(/^przywrócono cp-1: nadpisano 1, utworzono 1, do kosza 1 \| stan sprzed: cp-2 \| cofnięcie plików: Undo \(op-\d+\) \| kosz: /);
  expect(readFileSync(join(fixture.repo, "src/a.ts"), "utf8")).toBe("export const a = 2;\n");
  expect(readFileSync(join(fixture.repo, "zostaje.txt"), "utf8")).toBe("zostaje\n");
  expect(existsSync(join(fixture.repo, "zbędny.txt"))).toBe(false);
  expect(existsSync(join(fixture.repo, ".env"))).toBe(true);
  const trash = String(dataOf(done)["trash"]);
  expect(trash.startsWith(fixture.harness.sessionDir)).toBe(true);
  expect(readFileSync(join(trash, "zbędny.txt"), "utf8")).toBe("zbędny\n");
  expect(sh(fixture.repo, "show", "refs/danaco/checkpoints/cp-2:src/a.ts")).toContain("99");
  expect((await fixture.call("GitCheckpoint", { action: "restore", checkpoint_id: "cp-1" })).text).toBe("bez zmian: stan roboczy jest zgodny z cp-1");
});

test("GitCheckpoint: plan traci ważność po zmianie plików, błędy wejścia", async () => {
  await fixture.call("GitCheckpoint", { action: "create" });
  write(fixture.repo, "src/a.ts", "export const a = 5;\n");
  const preview = await fixture.call("GitCheckpoint", { action: "restore", checkpoint_id: "cp-1", paths: ["src"] });
  write(fixture.repo, "inny.txt", "zmiana po podglądzie\n");
  const stale = await fixture.call("GitCheckpoint", { action: "restore", plan_id: planId(preview.text) });
  expect(stale.text).toContain("ERR plan_stale");
  expect(readFileSync(join(fixture.repo, "src/a.ts"), "utf8")).toContain("5");
  expect((await fixture.call("GitCheckpoint", { action: "restore" })).text).toContain("ERR invalid_argument");
  expect((await fixture.call("GitCheckpoint", { action: "restore", checkpoint_id: "cp-7" })).text).toContain("ERR not_found");
  const empty = makeRepo({});
  write(empty, "pierwszy.txt", "1\n");
  const initial = await fixture.call("GitCheckpoint", { action: "create", repo: empty });
  expect(initial.text).toMatch(/^cp-1 [0-9a-f]{7} punkt kontrolny \| względem HEAD: pliki 0 \+0 -0$/);
});

test("GitStage: wykaz fragmentów i selektywne dodanie do indeksu", async () => {
  twoHunks();
  write(fixture.repo, "nowy.txt", "n\n");
  const listed = await fixture.call("GitStage");
  const lines = listed.text.split("\n");
  expect(lines[0]).toBe("robocze: pliki 1 +2 -2");
  expect(lines[1]).toBe("M long.txt +2 -2");
  expect(lines[2]).toMatch(/^ {2}long\.txt#1:[0-9a-f]{6} @@ -1,5 \+1,5 @@ \+1 -1$/);
  expect(lines[4]).toBe("nieśledzone (dodanie przez paths): nowy.txt");
  const second = (lines[3] ?? "").trim().split(" ")[0] ?? "";
  const added = await fixture.call("GitStage", { action: "add", hunks: [second] });
  expect(added.text).toBe("dodano do indeksu: ścieżki 0, fragmenty 1 | indeks: pliki 1 +1 -1");
  expect(sh(fixture.repo, "diff", "--cached")).toContain("+wiersz dwadzieścia dziewięć");
  expect(sh(fixture.repo, "diff", "--cached")).not.toContain("+wiersz dwa\n");
  expect(sh(fixture.repo, "diff")).toContain("+wiersz dwa\n");
  const staged = await fixture.call("GitStage", { action: "list", staged: true, verbosity: "verbose" });
  expect(staged.text).toStartWith("indeks: pliki 1 +1 -1");
  expect(staged.text).toContain("+wiersz dwadzieścia dziewięć");
  const paths = await fixture.call("GitStage", { action: "add", paths: ["nowy.txt"] });
  expect(paths.text).toBe("dodano do indeksu: ścieżki 1, fragmenty 0 | indeks: pliki 2 +2 -1");
});

test("GitStage: nieaktualny odcisk, zdjęcie z indeksu ścieżek i fragmentów", async () => {
  twoHunks();
  const stale = await fixture.call("GitStage", { action: "add", hunks: ["long.txt#1:000000"] });
  expect(stale.text).toContain("ERR stale_hunk");
  expect((await fixture.call("GitStage", { action: "add", hunks: ["long.txt#9"] })).text).toContain("ERR not_found");
  expect((await fixture.call("GitStage", { action: "add", hunks: ["bez-numeru"] })).text).toContain("Niepoprawny identyfikator fragmentu");
  expect((await fixture.call("GitStage", { action: "add" })).text).toContain("Wymagane jest pole paths albo hunks");
  expect((await fixture.call("GitStage", { action: "add", paths: ["README.md"] })).text).toContain("ERR no_match");
  await fixture.call("GitStage", { action: "add", paths: ["long.txt"] });
  const partial = await fixture.call("GitStage", { action: "unstage", hunks: ["long.txt#1"] });
  expect(partial.text).toBe("zdjęto z indeksu: ścieżki 0, fragmenty 1 | indeks: pliki 1 +1 -1");
  expect(sh(fixture.repo, "diff", "--cached")).not.toContain("wiersz dwa\n+");
  const whole = await fixture.call("GitStage", { action: "unstage", paths: ["long.txt"] });
  expect(whole.text).toEndWith("indeks: pliki 0 +0 -0");
  expect(readFileSync(join(fixture.repo, "long.txt"), "utf8")).toContain("wiersz dwa\n");
  const empty = makeRepo({});
  write(empty, "p.txt", "p\n");
  await fixture.call("GitStage", { action: "add", repo: empty, paths: ["p.txt"] });
  const removed = await fixture.call("GitStage", { action: "unstage", repo: empty, paths: ["p.txt"] });
  expect(removed.text).toContain("ścieżki 1");
  expect(sh(empty, "status", "--porcelain")).toBe("?? p.txt\n");
});

test("GitStage: ochrona gałęzi chronionych i plików z poświadczeniami", async () => {
  write(fixture.repo, "klucz.pem", "x\n");
  write(fixture.repo, "src/a.ts", "export const a = 2;\n");
  expect((await fixture.call("GitStage", { action: "add", paths: ["klucz.pem"] })).text).toContain("ERR permission");
  expect((await fixture.call("GitStage", { action: "add", paths: ["."] })).text).toContain("ERR permission");
  sh(fixture.repo, "checkout", "-q", "-b", "main");
  for (const action of ["add", "unstage", "stash_push", "restore"])
    expect((await fixture.call("GitStage", { action, paths: ["src/a.ts"] })).text).toContain("Gałąź main jest chroniona");
  expect((await fixture.call("GitStage", { action: "stash_apply" })).text).toContain("Gałąź main jest chroniona");
  expect((await fixture.call("GitStage", { action: "list" })).isError).toBe(false);
});

test("GitStage: schowek odkłada zmiany bez plików z poświadczeniami i stosuje je ponownie", async () => {
  expect((await fixture.call("GitStage", { action: "stash_list" })).text).toBe("schowek pusty");
  expect((await fixture.call("GitStage", { action: "stash_push" })).text).toContain("ERR no_match");
  expect((await fixture.call("GitStage", { action: "stash_apply" })).text).toContain("ERR not_found");
  write(fixture.repo, "src/a.ts", "export const a = 2;\n");
  write(fixture.repo, "nowy.txt", "n\n");
  write(fixture.repo, ".env", "TAJNE=1\n");
  const pushed = await fixture.call("GitStage", { action: "stash_push", message: "praca w toku" });
  expect(pushed.text).toMatch(/^stash@\{0\} [0-9a-f]{7} praca w toku \| pliki 2 \| pominięte polityką 1 \| powrót: GitStage action=stash_apply$/);
  expect(sh(fixture.repo, "status", "--porcelain")).toBe("?? .env\n");
  const listed = await fixture.call("GitStage", { action: "stash_list" });
  expect(listed.text).toMatch(/^stash@\{0\} [0-9a-f]{7} \d{4}-\d{2}-\d{2}T\d{2}:\d{2} On work: praca w toku$/);
  const applied = await fixture.call("GitStage", { action: "stash_apply", stash: "stash@{0}" });
  expect(applied.text).toBe("zastosowano stash@{0}: On work: praca w toku | wpis schowka pozostaje");
  expect(readFileSync(join(fixture.repo, "nowy.txt"), "utf8")).toBe("n\n");
  sh(fixture.repo, "checkout", "-q", "--", "src/a.ts");
  rmSync(join(fixture.repo, "nowy.txt"));
  write(fixture.repo, "src/a.ts", "export const a = 3;\n");
  write(fixture.repo, "luzem.txt", "l\n");
  const tracked = await fixture.call("GitStage", { action: "stash_push", include_untracked: false, paths: ["src"] });
  expect(tracked.text).toContain("schowek sesji | pliki 1 |");
  expect(existsSync(join(fixture.repo, "luzem.txt"))).toBe(true);
});

test("GitStage: odrzucenie zmian roboczych w dwóch krokach z punktem kontrolnym", async () => {
  twoHunks();
  write(fixture.repo, "src/a.ts", "export const a = 2;\n");
  const preview = await fixture.call("GitStage", { action: "restore", paths: ["src/a.ts"], hunks: ["long.txt#2"] });
  expect(preview.text).toMatch(/^plan-\d+ odrzucenie zmian roboczych: pliki 2 \+2 -2 /);
  expect(preview.text).toContain("+export const a = 2;");
  expect(readFileSync(join(fixture.repo, "src/a.ts"), "utf8")).toContain("2");
  const done = await fixture.call("GitStage", { action: "restore", plan_id: planId(preview.text) });
  expect(done.text).toMatch(/^odrzucono zmiany robocze: pliki 2 \| punkt kontrolny cp-1 \| cofnięcie: Undo \(op-\d+\) albo GitCheckpoint action=restore checkpoint_id=cp-1$/);
  expect(readFileSync(join(fixture.repo, "src/a.ts"), "utf8")).toBe("export const a = 1;\n");
  const long = readFileSync(join(fixture.repo, "long.txt"), "utf8");
  expect(long).toContain("wiersz dwa\n");
  expect(long).toContain("wiersz 29\n");
  expect(sh(fixture.repo, "show", "refs/danaco/checkpoints/cp-1:src/a.ts")).toBe("export const a = 2;\n");
  expect((await fixture.call("GitStage", { action: "restore", paths: ["README.md"] })).text).toContain("ERR no_match");
  const second = await fixture.call("GitStage", { action: "restore", paths: ["long.txt"] });
  write(fixture.repo, "long.txt", "zupełnie inna treść\n");
  expect((await fixture.call("GitStage", { action: "restore", plan_id: planId(second.text) })).text).toContain("ERR plan_stale");
});

test("GitReview: sekrety z plikiem, wierszem i rodzajem oraz werdykt blokady", async () => {
  write(fixture.repo, "src/a.ts", "export const a = 1;\nconst token = \"" + FAKE_TOKEN + "\";\n");
  write(fixture.repo, "deploy/klucz.txt", ["-----BEGIN ", "RSA PRIVATE KEY-----"].join("") + "\nabc\n");
  write(fixture.repo, ".env", "TAJNE=1\n");
  const event = await fixture.call("GitReview");
  const lines = event.text.split("\n");
  expect(lines[0]).toBe("BLOKADA: blokujące 3, uwagi 1 | pliki 3 +3 -0");
  expect(event.text).toContain("B .env poświadczenia: plik z poświadczeniami albo ścieżka chroniona");
  expect(event.text).toMatch(/B src\/a\.ts:2 sekret: .*token dostawcy/);
  expect(event.text).toContain("B deploy/klucz.txt:1 sekret: klucz prywatny");
  expect(event.text).toContain("U src/a.ts testy: brak testów do zmienionego kodu");
  expect(event.text).not.toContain(FAKE_TOKEN);
  expect(lines.length).toBe(5);
  expect(dataOf(event)["blocked"]).toBe(true);
  expect(event.isError).toBe(false);
  const quiet = await fixture.call("GitReview", { verbosity: "quiet", checks: ["style"] });
  expect(quiet.text).toBe("CZYSTO: blokujące 0, uwagi 0 | pliki 3 +3 -0");
});

test("GitReview: zakres zapisu, testy, styl i format komunikatu", async () => {
  write(fixture.repo, "src/tests/modul.test.ts", "export {};\n");
  write(fixture.repo, "src/modul.ts", "export const m = 1;\n");
  commitAll(fixture.repo, "test(modul): dodaj moduł z testem");
  write(fixture.repo, "src/modul.ts", ["export const a = 2; ", "console.log(a);", "<<<<<<< HEAD", "export const b = 1"].join("\n"));
  write(fixture.repo, "docs/opis.md", "Opis.  \n");
  const event = await fixture.call("GitReview", { write_scope: ["src", join(fixture.repo, "lib")], message: "Fix: Poprawka." });
  expect(event.text).toStartWith("BLOKADA: blokujące 3, uwagi 4");
  expect(event.text).toContain("B docs/opis.md zakres: poza zakresem zapisu: src, lib");
  expect(event.text).toContain("B src/modul.ts:3 konflikt: znacznik konfliktu scalania");
  expect(event.text).toContain("B (komunikat):1 komunikat: nagłówek niezgodny z Conventional Commits");
  expect(event.text).toContain("U src/modul.ts:1 białe-znaki: końcowe białe znaki w wierszach: 1");
  expect(event.text).toContain("U src/modul.ts:2 diagnostyka: pozostawione polecenia diagnostyczne: 1");
  expect(event.text).toContain("U src/modul.ts koniec-pliku: brak znaku nowego wiersza na końcu pliku");
  expect(event.text).toContain("U src/modul.ts testy: testy niezmienione: src/tests/modul.test.ts");
  const message = await fixture.call("GitReview", { checks: ["message"], message: "feat: Dodaj bardzo długi temat komunikatu, który przekracza dopuszczalną długość nagłówka.\nbez odstępu" });
  expect(message.text.split("\n").length).toBe(6);
  expect(message.text).toStartWith("UWAGI: blokujące 0, uwagi 5");
  write(fixture.repo, "src/tests/modul.test.ts", "export const t = 1;\n");
  const covered = await fixture.call("GitReview", { checks: ["tests"], message: "feat(a): dodaj test" });
  expect(covered.text).toStartWith("CZYSTO");
});

test("GitReview: zakresy staged, working i różnica rewizji", async () => {
  const first = sh(fixture.repo, "rev-parse", "HEAD").trim();
  write(fixture.repo, "src/a.ts", "export const a = 2;\n");
  sh(fixture.repo, "add", "src/a.ts");
  write(fixture.repo, "README.md", "# Inny \n");
  const staged = await fixture.call("GitReview", { scope: "staged", checks: ["style"] });
  expect(staged.text).toBe("CZYSTO: blokujące 0, uwagi 0 | pliki 1 +1 -1");
  const working = await fixture.call("GitReview", { scope: "working", checks: ["style"], format: "json", fields: ["verdict", "files"] });
  expect(JSON.parse(working.text)).toEqual({ verdict: "CZYSTO", files: 1 });
  const all = await fixture.call("GitReview", { paths: ["src"], checks: ["style", "secrets"] });
  expect(all.text).toContain("pliki 1 +1 -1");
  commitAll(fixture.repo, "feat(a): zmień wszystko");
  const range = await fixture.call("GitReview", { base: first, target: "HEAD", checks: ["style"] });
  expect(range.text).toBe("CZYSTO: blokujące 0, uwagi 0 | pliki 2 +2 -2");
  const empty = makeRepo({});
  write(empty, "duży.bin", "x\n");
  writeFileSync(join(empty, "zero.bin"), Buffer.from([0, 1, 0]));
  const initial = await fixture.call("GitReview", { repo: empty });
  expect(initial.text).toBe("CZYSTO: blokujące 0, uwagi 0 | pliki 2 +1 -0");
});
