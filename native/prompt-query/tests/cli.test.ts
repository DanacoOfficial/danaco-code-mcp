// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { join } from "node:path";
import { USAGE } from "../cli.ts";
import { cli, order, session } from "./helpers.ts";
import type { Session } from "./helpers.ts";

let active: Session | null = null;

function open(): Session {
  active = session();
  return active;
}

afterEach(() => {
  active?.close();
  active = null;
});

test("wykaz numerowany i wszystkie polecenia na kolejce wskazanej sesji", async () => {
  const opened = open();
  const env = opened.env;
  expect((await cli(env, ["add", "pierwsza", "druga", "trzecia"])).out).toBe("dodano: prompt-1 nr 1, prompt-2 nr 2, prompt-3 nr 3\nKolejka: 3, wydawanie aktywne\n1. prompt-1  pierwsza\n2. prompt-2  druga\n3. prompt-3  trzecia");
  expect((await cli(env, ["add", "--position", "1", "-"], { input: "ze standardowego\nwejścia\n" })).out).toStartWith("dodano: prompt-4 nr 1");
  expect(opened.queue().show("1").item.content).toBe("ze standardowego\nwejścia");
  expect((await cli(env, ["move", "prompt-4", "3"])).out).toStartWith("przeniesiono: prompt-4 nr 3");
  expect((await cli(env, ["first", "4"])).out).toStartWith("przeniesiono: prompt-3 nr 1");
  expect((await cli(env, ["last", "prompt-3"])).out).toStartWith("przeniesiono: prompt-3 nr 4");
  expect((await cli(env, ["swap", "1", "2"])).out).toStartWith("zamieniono: prompt-1 nr 2, prompt-2 nr 1");
  expect((await cli(env, ["order", "prompt-3", "prompt-1", "prompt-2", "prompt-4"])).out).toStartWith("ustawiono kolejność\nKolejka: 4");
  expect(order(opened.queue())).toEqual(["prompt-3", "prompt-1", "prompt-2", "prompt-4"]);
  expect((await cli(env, ["edit", "2", "-"], { input: "pierwsza po zmianie" })).out).toStartWith("zmieniono: prompt-1 nr 2");
  expect((await cli(env, ["edit", "prompt-2", "druga po zmianie"])).code).toBe(0);
  expect((await cli(env, ["pause"])).out).toStartWith("wydawanie wstrzymane\nKolejka: 4, wydawanie wstrzymane");
  expect((await cli(env, ["count"])).out).toBe("oczekujące: 4, wydawanie wstrzymane");
  expect((await cli(env, ["resume"])).out).toStartWith("wydawanie wznowione");
  expect((await cli(env, ["skip"])).out).toStartWith("pominięto: prompt-3");
  expect((await cli(env, ["skip", "prompt-4"])).out).toStartWith("pominięto: prompt-4");
  expect((await cli(env, ["remove", "2"])).out).toBe("usunięto: prompt-2\nKolejka: 1, wydawanie aktywne\n1. prompt-1  pierwsza po zmianie");
  expect((await cli(env, ["requeue", "prompt-3", "--position", "1"])).out).toStartWith("wstawiono ponownie: prompt-5 nr 1");
  expect((await cli(env, ["show", "1"])).out).toMatch(/^prompt-5 nr 1: oczekuje; dodano \S+; wstawiono ponownie z prompt-3\ntrzecia$/);
  const listed = (await cli(env, ["list"])).out.split("\n");
  expect(listed.slice(0, 4)).toEqual(["Kolejka: 2, wydawanie aktywne", "1. prompt-5  trzecia", "2. prompt-1  pierwsza po zmianie", "Historia: 3"]);
  expect((await cli(env, ["list", "queue"])).out.split("\n")).toHaveLength(3);
  expect((await cli(env, ["list", "history"])).out).toStartWith("Historia: 3\nprompt-2  usunięta");
  expect((await cli(env, ["clear"])).out).toBe("wyczyszczono: kolejka 2, historia 0");
  expect((await cli(env, ["clear", "all"])).out).toBe("wyczyszczono: kolejka 0, historia 5");
  expect((await cli(env, ["list"])).out).toBe("Kolejka: pusta, wydawanie aktywne\nHistoria: pusta");
});

test("wykaz wyrównuje numery i skraca długą treść do jednego wiersza", async () => {
  const opened = open();
  const texts = Array.from({ length: 10 }, (_, index) => "pozycja " + (index + 1));
  texts[0] = "wiele\nwierszy   i " + "bardzo długa treść ".repeat(10);
  await cli(opened.env, ["add", ...texts]);
  const lines = (await cli(opened.env, ["list", "queue"])).out.split("\n");
  expect(lines[0]).toBe("Kolejka: 10, wydawanie aktywne");
  expect(lines[1]).toStartWith(" 1. prompt-1  wiele wierszy i bardzo długa treść");
  expect(lines[1]).toEndWith("…");
  expect(lines[1]?.length).toBe(" 1. prompt-1  ".length + 80);
  expect(lines[10]).toBe("10. prompt-10  pozycja 10");
});

test("sesja z opcji --session, wynik --json i pomoc", async () => {
  const opened = open();
  expect((await cli({}, ["--session", opened.dir, "add", "a"])).code).toBe(0);
  const json = JSON.parse((await cli({}, ["--json", "--session", opened.dir, "list"])).out) as { pending: Array<{ id: string }> };
  expect(json.pending.map((item) => item.id)).toEqual(["prompt-1"]);
  expect((await cli({}, ["--help"])).out).toBe(USAGE);
  expect((await cli(opened.env, ["add", "--", "--treść od myślników"])).code).toBe(0);
  expect(opened.queue().show("2").item.content).toBe("--treść od myślników");
});

test("bez terminala Operatora działa wyłącznie count", async () => {
  const opened = open();
  await cli(opened.env, ["add", "a"]);
  for (const argv of [["add", "b"], ["remove", "1"], ["clear"], ["pause"], ["list"], ["show", "1"], ["order", "1"]]) {
    const run = await cli(opened.env, argv, { interactive: false });
    expect(run.code).toBe(1);
    expect(run.err).toBe("ERR operator_required: Polecenie " + argv[0] + " wymaga terminala Operatora. Bez terminala dostępne jest wyłącznie polecenie count.");
  }
  expect((await cli(opened.env, ["count"], { interactive: false })).out).toBe("oczekujące: 1, wydawanie aktywne");
  expect(order(opened.queue())).toEqual(["prompt-1"]);
});

test("proces bez terminala: plik cli.ts odmawia zmiany i podaje liczbę oczekujących", async () => {
  const opened = open();
  await cli(opened.env, ["add", "a"]);
  const script = join(import.meta.dir, "..", "cli.ts");
  const run = async (argv: string[]): Promise<{ code: number; out: string; err: string }> => {
    const child = Bun.spawn([process.execPath, script, ...argv], { env: { ...process.env, DANACO_SESSION: opened.dir }, stdin: "ignore", stdout: "pipe", stderr: "pipe" });
    const [out, err] = await Promise.all([new Response(child.stdout).text(), new Response(child.stderr).text()]);
    return { code: await child.exited, out: out.trim(), err: err.trim() };
  };
  expect(await run(["count"])).toEqual({ code: 0, out: "oczekujące: 1, wydawanie aktywne", err: "" });
  const denied = await run(["add", "od procesu bez terminala"]);
  expect(denied.code).toBe(1);
  expect(denied.err).toStartWith("ERR operator_required: Polecenie add wymaga terminala Operatora.");
  expect(order(opened.queue())).toEqual(["prompt-1"]);
});

test("błędne użycie daje kod 2, błąd polecenia kod 1", async () => {
  const opened = open();
  const env = opened.env;
  const usage: Array<[string[], string]> = [
    [[], "Brak polecenia."],
    [["nieznane"], "Nieznane polecenie nieznane."],
    [["--zła"], "Nieznana opcja --zła."],
    [["add", "--position"], "Opcja --position wymaga wartości."],
    [["add", "--position", "0", "a"], "Miejsce musi być liczbą całkowitą od 1: 0."],
    [["move", "1"], "Polecenie move: niepoprawna liczba argumentów."],
    [["move", "1", "x"], "Miejsce musi być liczbą całkowitą od 1: x."],
    [["add"], "Polecenie add: niepoprawna liczba argumentów."],
    [["pause", "x"], "Polecenie pause: niepoprawna liczba argumentów."],
    [["list", "wszystko"], "Zakres musi być jednym z: queue, history, all."],
  ];
  await cli(env, ["add", "a"]);
  for (const [argv, message] of usage) {
    const run = await cli(env, argv);
    expect(run.code).toBe(2);
    expect(run.err).toBe(message + "\n" + USAGE);
  }
  const missing = await cli(env, ["show", "prompt-9"]);
  expect(missing.code).toBe(1);
  expect(missing.err).toBe("ERR not_found: Brak pozycji prompt-9 w historii. Sprawdź wykaz poleceniem list.");
  const session = await cli({}, ["count"]);
  expect(session.code).toBe(1);
  expect(session.err).toStartWith("ERR session_missing:");
});
