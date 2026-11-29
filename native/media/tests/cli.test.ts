// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterAll, expect, test } from "bun:test";
import { existsSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { temporarySession } from "../../core/testing.ts";
import { USAGE, main, parse } from "../cli.ts";
import type { CliIo } from "../cli.ts";
import { SERVICES } from "../settings.ts";
import { FIXTURES, stubBackends, wavBytes } from "./helpers.ts";

const session = temporarySession("danaco-media-cli-");
const PNG = join(FIXTURES, "tekst.png");
const WAV = join(session, "wypowiedz.wav");
writeFileSync(WAV, wavBytes());

afterAll(() => rmSync(session, { recursive: true, force: true }));

interface Run {
  code: number;
  out: string[];
  err: string[];
}

async function run(argv: string[], options: Partial<CliIo> & { stdin?: string } = {}): Promise<Run> {
  const out: string[] = [];
  const err: string[] = [];
  const io: CliIo = {
    env: { PATH: process.env["PATH"], DANACO_SESSION: session },
    interactive: true,
    out: (text) => out.push(text),
    err: (text) => err.push(text),
    input: async () => options.stdin ?? "",
    services: { [SERVICES.backends]: stubBackends() },
    ...options,
  };
  return { code: await main(argv, io), out, err };
}

test("rozbiór wiersza poleceń rozpoznaje polecenie, opcje i błędy użycia", () => {
  expect(parse(["ocr", "plik.png", "--pages", "1-2", "--no-cache"])).toEqual({ command: "ocr", args: ["plik.png"], options: { pages: "1-2" }, cache: false, help: false });
  expect(() => parse([])).toThrow("Brak polecenia.");
  expect(() => parse(["usun"])).toThrow("Nieznane polecenie usun.");
  expect(() => parse(["ocr", "--pages"])).toThrow("Opcja --pages wymaga wartości.");
  expect(() => parse(["ocr", "--szybko"])).toThrow("Nieznana opcja --szybko.");
  expect(parse(["-h"]).help).toBe(true);
});

test("pomoc i błędne użycie mają kody 0 i 2", async () => {
  expect(await run(["--help"])).toEqual({ code: 0, out: [USAGE], err: [] });
  const missing = await run(["ocr"]);
  expect(missing.code).toBe(2);
  expect(missing.err[0]).toStartWith("Polecenie ocr wymaga ścieżki pliku.\nUżycie: bun native/media/cli.ts");
  expect((await run(["talk", WAV])).err[0]).toStartWith("Polecenie talk w konsoli wymaga opcji --reply");
  expect((await run(["listen", WAV], { interactive: false })).err[0]).toStartWith("Polecenie listen wymaga terminala Operatora.");
});

test("polecenia odczytu działają bez roli Operatora i przekazują opcje do narzędzia", async () => {
  const info = await run(["info", PNG], { interactive: false });
  expect(info).toMatchObject({ code: 0, err: [] });
  expect(info.out[0]).toStartWith("obraz png (image/png), 12,9 kB");
  const ocr = await run(["ocr", PNG, "--languages", "pol,eng", "--layout", "line", "--dpi", "100", "--no-cache", "--session", session, "--max-chars", "500"]);
  expect(ocr.out[0]).toContain("języki: pol+eng");
  expect(ocr.out[0]).toEndWith("Tekst pewny\nszum");
  const failed = await run(["info", join(session, "brak.png")]);
  expect(failed.code).toBe(1);
  expect(failed.err[0]).toStartWith("ERR not_found");
  const rejected = await run(["ocr", PNG, "--layout", "ukos"]);
  expect(rejected.code).toBe(1);
  expect(rejected.err[0]).toStartWith("ERR invalid_argument");
});

test("polecenia głosowe konsoli: odczyt tekstu, dyktowanie i tura rozmowy z odpowiedzią z opcji", async () => {
  const speak = await run(["speak", "-", "--voice", "darkman", "--rate", "1.5"], { stdin: "Dzień dobry.\n" });
  expect(speak.code).toBe(0);
  expect(speak.out[0]).toStartWith("Odczyt: 0,3 s, zdania: 1, głos: darkman, tempo: 1,50\n" + join(session, "native", "media", "voice"));
  expect(existsSync(speak.out[0]?.split("\n")[1] ?? "")).toBe(true);
  const listen = await run(["listen", WAV, "--target", "send"]);
  expect(listen.out).toEqual(["[wiadomość Operatora] Dzień dobry, tu test.", "Dyktowanie: 5,0 s, słowa: 4, wysłano do agenta\nDzień dobry, tu test."]);
  const talk = await run(["talk", WAV, "--reply", "Zrozumiałem polecenie."]);
  expect(talk.out[0]).toBe("[wiadomość Operatora] Dzień dobry, tu test.");
  expect(talk.out[1]).toEndWith("Operator: Dzień dobry, tu test.\nAgent: Zrozumiałem polecenie.");
  expect((await run(["voices"])).out[0]).toStartWith("gosia: Gosia");
  expect((await run(["status"])).out[0]).toStartWith("Sesje czynne: 0, zakończone: 3");
  expect((await run(["stop"])).out[0]).toBe("Brak czynnej sesji głosowej.");
  expect((await run(["speak", "--reply", "Ostatnia odpowiedź."])).code).toBe(1);
});
