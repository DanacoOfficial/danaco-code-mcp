// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, beforeEach, expect, test } from "bun:test";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { USAGE, inputOf, main, parse } from "../cli.ts";

let root: string;

beforeEach(() => {
  root = mkdtempSync(join(process.env["TMPDIR"] ?? tmpdir(), "danaco-attach-cli-"));
});

afterEach(() => {
  rmSync(root, { recursive: true, force: true });
});

async function cli(argv: string[], interactive = true): Promise<{ code: number; out: string; err: string }> {
  const out: string[] = [];
  const err: string[] = [];
  const env = { PATH: process.env["PATH"], DANACO_SESSION: "/nie/istnieje" };
  const code = await main(["--session", root, ...argv], { env, interactive, out: (text) => out.push(text), err: (text) => err.push(text) });
  return { code, out: out.join("\n"), err: err.join("\n") };
}

test("polecenie konsolowe: przyjęcie, wykaz, opis i usunięcie w dwóch krokach", async () => {
  const path = join(root, "raport.txt");
  writeFileSync(path, "wynik pomiaru");
  const added = await cli(["add", path, "--note", "z konsoli"]);
  expect(added.code).toBe(0);
  expect(added.out).toContain("Operator załączył plik att-1 „raport.txt”: tekst plain, 13 B");
  expect(added.out).toContain("Notatka Operatora: z konsoli");
  expect((await cli(["list"])).out).toContain("att-1 „raport.txt”");
  expect((await cli(["show", "att-1"], false)).out).toContain("ścieżka: ");
  const preview = await cli(["remove", "att-1"]);
  expect(preview.out).toContain("PODGLĄD plan-1");
  expect((await cli(["remove", "--plan", "plan-1"])).out).toContain("op-1 usunięto do kosza sesji: att-1");
  expect((await cli(["list", "--all"])).out).toContain("[w koszu sesji op-1]");
});

test("polecenie konsolowe bez terminala Operatora nie przyjmuje plików", async () => {
  const denied = await cli(["add", join(root, "a.txt")], false);
  expect(denied.code).toBe(1);
  expect(denied.err).toContain("ERR operator_required");
  const missing = await cli(["show", "att-9"]);
  expect([missing.code, missing.err.startsWith("ERR not_found")]).toEqual([1, true]);
});

test("błędne użycie daje kod 2 i opis użycia", async () => {
  for (const argv of [[], ["nieznane"], ["add"], ["remove"], ["show"], ["list", "--obce"], ["add", "a", "--note"]]) {
    const run = await cli(argv);
    expect(run.code).toBe(2);
    expect(run.err).toContain(USAGE);
  }
  const help = await cli(["--help"]);
  expect([help.code, help.out]).toEqual([0, USAGE]);
  expect(inputOf(parse(["add", "a", "b"]))).toEqual({ action: "add", paths: ["a", "b"] });
});
