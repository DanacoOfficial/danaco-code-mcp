// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, beforeEach, expect, test } from "bun:test";
import { mkdirSync, mkdtempSync, realpathSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { USAGE, inputOf, main, parse } from "../cli.ts";

let root: string;

beforeEach(() => {
  root = realpathSync(mkdtempSync(join(process.env["TMPDIR"] ?? tmpdir(), "danaco-workspace-cli-")));
  for (const name of ["session", "api", "web"]) mkdirSync(join(root, name));
});

afterEach(() => {
  rmSync(root, { recursive: true, force: true });
});

async function cli(argv: string[], interactive = true): Promise<{ code: number; out: string; err: string }> {
  const out: string[] = [];
  const err: string[] = [];
  const env = { PATH: process.env["PATH"], HOME: process.env["HOME"] };
  const code = await main(["--session", join(root, "session"), ...argv], { env, interactive, cwd: root, out: (text) => out.push(text), err: (text) => err.push(text) });
  return { code, out: out.join("\n"), err: err.join("\n") };
}

test("polecenie konsolowe: dodanie korzeni, zmiana trybu, wykaz, stan i adres", async () => {
  expect((await cli(["add", join(root, "api"), "--mode", "write"])).out).toStartWith("Dodano korzeń api* [zapis] katalog " + join(root, "api"));
  expect((await cli(["add", join(root, "web"), "--alias", "front", "--primary"])).out).toStartWith("Dodano korzeń front* [tylko odczyt] katalog");
  expect((await cli(["set", "front", "--mode", "write", "--scope", "src,public"])).out).toContain("Zmieniono front: tryb zapis; zakres zapisu src, public");
  expect((await cli(["set", "api", "--primary"])).out).toContain("repozytorium główne");
  expect((await cli(["list"], false)).out.split("\n")[0]).toBe("Przestrzeń robocza: korzeni 2, główny api (*)");
  expect((await cli(["status"], false)).out).toBe("api [zapis] katalog bez repozytorium\nfront [zapis] katalog bez repozytorium");
  expect((await cli(["diff"], false)).out).toContain("api: katalog bez repozytorium");
  expect((await cli(["resolve", "front:src/a.ts"], false)).out).toBe(join(root, "web", "src/a.ts") + "\nkorzeń front [zapis]; zapis dozwolony");
  expect((await cli(["remove", "front"])).out).toContain("Odłączono korzeń front");
});

test("polecenie konsolowe bez terminala Operatora nie zmienia przestrzeni", async () => {
  const denied = await cli(["add", join(root, "api")], false);
  expect([denied.code, denied.err.startsWith("ERR operator_required")]).toEqual([1, true]);
  const failed = await cli(["remove", "brak"]);
  expect([failed.code, failed.err.startsWith("ERR not_found")]).toEqual([1, true]);
});

test("błędne użycie daje kod 2 i opis użycia", async () => {
  for (const argv of [[], ["nieznane", "x"], ["add"], ["list", "x"], ["set"], ["add", "a", "--mode"], ["list", "--obce"]]) {
    const run = await cli(argv);
    expect(run.code).toBe(2);
    expect(run.err).toContain(USAGE);
  }
  const help = await cli(["--help"]);
  expect([help.code, help.out]).toEqual([0, USAGE]);
  expect(inputOf(parse(["set", "a", "--scope", "x,,y"]))).toEqual({ action: "set", alias: "a", write_scope: ["x", "y"] });
});
