// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { readFileSync, statSync } from "node:fs";
import type { ResultEvent } from "../../../core/index.ts";
import { MemoryLedger, createBench } from "./helpers.ts";
import type { Bench } from "./helpers.ts";

const CODE = "function alpha() {\n  return 1;\n}\n\nfunction beta() {\n  return 2;\n}\n";

let bench: Bench;

beforeEach(() => {
  bench = createBench();
});

afterEach(async () => {
  await bench.cleanup();
});

describe("Write: zapis pliku", () => {
  test("nowy plik: wynik jednowierszowy z liczbą wierszy, skrótem i identyfikatorem operacji", async () => {
    const path = bench.path("new.txt");
    const event = await bench.call("Write", { file_path: path, content: "a\nb\n" });
    expect(event.text).toMatch(new RegExp("^OK " + path + " \\+2 -0 sha=[0-9a-f]{12} op=op-1$"));
    expect(bench.read("new.txt")).toBe("a\nb\n");
    expect(readFileSync(event.resultPath, "utf8")).toBe(event.text);
  });

  test("mode=create odmawia nadpisania, a brak katalogu wymaga mkdir_parents", async () => {
    const path = bench.file("a.txt", "x\n");
    expect((await bench.call("Write", { file_path: path, content: "y\n", mode: "create" })).text).toStartWith("ERR exists");
    expect(bench.read("a.txt")).toBe("x\n");
    const deep = bench.path("deep/dir/b.txt");
    expect((await bench.call("Write", { file_path: deep, content: "y\n" })).text).toStartWith("ERR not_found");
    expect((await bench.call("Write", { file_path: deep, content: "y\n", mkdir_parents: true, mode_octal: "0600" })).isError).toBe(false);
    expect(statSync(deep).mode & 0o777).toBe(0o600);
  });

  test("append i prepend dopisują treść bez naruszenia istniejącej", async () => {
    const path = bench.file("log.txt", "środek\n");
    await bench.call("Write", { file_path: path, content: "koniec\n", mode: "append" });
    await bench.call("Write", { file_path: path, content: "początek\n", mode: "prepend" });
    expect(bench.read("log.txt")).toBe("początek\nśrodek\nkoniec\n");
  });

  test("styl pliku zostaje: CRLF, końcowy znak nowego wiersza, BOM i prawa", async () => {
    const path = bench.file("win.txt", "﻿a\r\nb\r\n");
    const event = await bench.call("Write", { file_path: path, content: "a\nc" });
    expect(event.isError).toBe(false);
    expect(bench.read("win.txt")).toBe("﻿a\r\nc\r\n");
    await bench.call("Write", { file_path: path, content: "a\r\nd\r\n", eol: "lf" });
    expect(bench.read("win.txt")).toBe("﻿a\nd\n");
    await bench.call("Write", { file_path: path, content: "a\nd\n", eol: "crlf" });
    expect(bench.read("win.txt")).toBe("﻿a\r\nd\r\n");
  });

  test("treść identyczna nie tworzy operacji", async () => {
    const path = bench.file("a.txt", "x\n");
    const event = await bench.call("Write", { file_path: path, content: "x\n" });
    expect(event.text).toBe("OK " + path + " bez zmian");
  });

  test("content_from kopiuje treść; content i content_from wykluczają się", async () => {
    const source = bench.file("source.txt", "źródło\n");
    const target = bench.path("copy.txt");
    expect((await bench.call("Write", { file_path: target, content_from: source })).isError).toBe(false);
    expect(bench.read("copy.txt")).toBe("źródło\n");
    expect((await bench.call("Write", { file_path: target, content: "a", content_from: source })).text).toStartWith("ERR invalid_argument");
    expect((await bench.call("Write", { file_path: target })).text).toStartWith("ERR invalid_argument");
    expect((await bench.call("Write", { file_path: target, content_from: bench.path("brak.txt") })).text).toStartWith("ERR not_found");
    const binary = bench.file("b.bin", "a\u0000");
    expect((await bench.call("Write", { file_path: target, content_from: binary })).text).toStartWith("ERR binary");
    expect((await bench.call("Write", { content: "a" })).text).toStartWith("ERR invalid_argument");
  });

  test("dry_run podaje różnicę, wynik kontroli składni i rozmiar bez zapisu", async () => {
    const path = bench.file("conf.json", '{"a": 1}\n');
    const event = await bench.call("Write", { file_path: path, content: '{"a": 2}\n', dry_run: true });
    expect(event.text).toStartWith("PODGLĄD " + path + " +1 -1 9 B, składnia OK (nic nie zapisano)");
    expect(event.text).toContain('+{"a": 2}');
    expect(bench.read("conf.json")).toBe('{"a": 1}\n');
    const broken = await bench.call("Write", { file_path: bench.path("new.json"), content: "{\n", dry_run: true, diff: "stat" });
    expect(broken.text).toContain("BŁĄD SKŁADNI");
    expect(broken.text.split("\n").length).toBe(1);
    expect(bench.exists("new.json")).toBe(false);
  });

  test("diff=unified dołącza różnicę po wierszu rozstrzygającym", async () => {
    const path = bench.file("a.txt", "x\n");
    const event = await bench.call("Write", { file_path: path, content: "y\n", diff: "unified" });
    expect(event.text.split("\n")[0]).toStartWith("OK " + path + " +1 -1");
    expect(event.text).toContain("-x\n+y");
  });
});

describe("Write: ochrona treści", () => {
  test("nadpisanie, po którym znika funkcja, wstrzymuje zapis alarmem; zmiana treści funkcji nie wymaga potwierdzenia", async () => {
    const path = bench.file("a.ts", CODE);
    const changed = await bench.call("Write", { file_path: path, content: CODE.replace("return 1;", "return 10;").replace("return 2;", "return 20;") });
    expect(changed.isError).toBe(false);
    const dropped = "function alpha() {\n  return 10;\n}\n";
    const alarm = await bench.call("Write", { file_path: path, content: dropped });
    expect(alarm.isError).toBe(true);
    expect(alarm.text).toStartWith("!!! ALARM");
    expect(alarm.text).toContain("function beta (w. 5–7): usunięty");
    expect(bench.read("a.ts")).toContain("function beta()");
    const confirmed = await bench.call("Write", { file_path: path, content: dropped, intended: ["beta"] });
    expect(confirmed.isError).toBe(false);
    expect(bench.read("a.ts")).toBe(dropped);
  });

  test("nadpisanie pliku JSON bez klucza wymienia klucz w alarmie", async () => {
    const path = bench.file("conf.json", '{\n  "name": "demo",\n  "port": 8080\n}\n');
    const alarm = await bench.call("Write", { file_path: path, content: '{\n  "name": "demo2"\n}\n' });
    expect(alarm.text).toStartWith("!!! ALARM");
    expect(alarm.text).toContain("key port");
  });

  test("błąd składni nowego pliku wycofuje zapis: plik nie powstaje, wynik podaje miejsce", async () => {
    const path = bench.path("conf.json");
    const event = await bench.call("Write", { file_path: path, content: '{\n  "a": 1,\n}\n' });
    expect(event.isError).toBe(true);
    expect(event.text).toStartWith("WYCOFANO op-1");
    expect(event.text).toContain(path + ":3");
    expect(bench.exists("conf.json")).toBe(false);
    const warned = await bench.call("Write", { file_path: path, content: '{\n  "a": 1,\n}\n', validate: "warn" });
    expect(warned.text).toContain("UWAGA składnia");
    expect(bench.exists("conf.json")).toBe(true);
  });

  test("błąd składni YAML i TOML także wycofuje zapis", async () => {
    const yaml = bench.file("c.yaml", "a: 1\n");
    expect((await bench.call("Write", { file_path: yaml, content: "a: [1, 2\nb: 3\n", intended: ["(struktura pliku)", "a"] })).text).toStartWith("WYCOFANO");
    expect(bench.read("c.yaml")).toBe("a: 1\n");
    const toml = bench.path("c.toml");
    expect((await bench.call("Write", { file_path: toml, content: "a = \n" })).text).toStartWith("WYCOFANO");
    expect(bench.exists("c.toml")).toBe(false);
  });

  test("wsad files samych nowych plików jest jedną transakcją: błąd jednego pliku zostawia wszystkie bez zmian", async () => {
    const first = bench.path("one.txt");
    const files = [
      { file_path: first, content: "jeden\n" },
      { file_path: bench.path("two.txt"), content: "dwa\n" },
      { file_path: bench.path("three.json"), content: "{" },
    ];
    const failed = await bench.call("Write", { files });
    expect(failed.text).toStartWith("WYCOFANO");
    expect(bench.exists("one.txt")).toBe(false);
    expect(bench.exists("two.txt")).toBe(false);
    expect(bench.exists("three.json")).toBe(false);
    const done = await bench.call("Write", { files: [...files.slice(0, 2), { file_path: bench.path("three.json"), content: "{}\n" }] });
    expect(done.isError).toBe(false);
    expect(done.text.split("\n").length).toBe(3);
    expect(done.text.split("\n").every((line) => line.startsWith("OK ") && line.endsWith("op=op-2"))).toBe(true);
    expect(bench.read("two.txt")).toBe("dwa\n");
    expect((await bench.call("Write", { files: [files[0], files[0]] })).text).toStartWith("ERR invalid_argument");
    expect((await bench.call("Write", { files, file_path: first })).text).toStartWith("ERR invalid_argument");
    expect((await bench.call("Write", { files: [{ file_path: first, mode: "create", content: "x" }] })).text).toStartWith("ERR exists: files[0]");
  });

  test("zapis strukturalny target zmienia wyłącznie wartość klucza albo sekcję", async () => {
    const yaml = bench.file("conf.yaml", "name: demo\nserver:\n  port: 8080\n  host: a\n");
    const event = await bench.call("Write", { file_path: yaml, target: { key: "server.host" }, content: "b" });
    expect(event.isError).toBe(false);
    expect(bench.read("conf.yaml")).toBe("name: demo\nserver:\n  port: 8080\n  host: b\n");
    const md = bench.file("doc.md", "# A\n\ntekst\n\n## B\n\nstare\n\n## C\n\nzostaje\n");
    await bench.call("Write", { file_path: md, target: { section: "B" }, content: "## B\n\nnowe\n\n" });
    expect(bench.read("doc.md")).toBe("# A\n\ntekst\n\n## B\n\nnowe\n\n## C\n\nzostaje\n");
    expect((await bench.call("Write", { file_path: bench.path("brak.yaml"), target: { key: "a" }, content: "1" })).text).toStartWith("ERR not_found");
  });

  test("nadpisanie wymaga odczytu pliku w sesji, gdy rejestr odczytów jest podłączony", async () => {
    await bench.cleanup();
    const ledger = new MemoryLedger();
    bench = createBench({ services: { reads: ledger } });
    const path = bench.file("a.txt", "x\n");
    expect((await bench.call("Write", { file_path: path, content: "y\n" })).text).toStartWith("ERR not_read");
    expect((await bench.call("Write", { file_path: path, content: "z\n", mode: "append" })).isError).toBe(false);
    expect((await bench.call("Write", { file_path: path, content: "y\n" })).isError).toBe(false);
    expect(bench.read("a.txt")).toBe("y\n");
  });

  test("odmowa zgody zostawia plik bez zmian", async () => {
    await bench.cleanup();
    bench = createBench({ permission: async () => ({ behavior: "ask" }) });
    const event = await bench.call("Write", { file_path: bench.path("a.txt"), content: "x\n" });
    expect(event.text).toStartWith("ERR permission_denied: Brak zgody na zapis");
    expect(bench.exists("a.txt")).toBe(false);
  });
});

function planOf(event: ResultEvent): string {
  return String((event.data as Record<string, unknown> | undefined)?.["plan_id"] ?? "");
}

describe("Write: wsad zmieniający istniejące pliki w dwóch krokach", () => {
  test("wsad z istniejącym plikiem zwraca podgląd z planem, a apply zapisuje dokładnie podgląd jedną operacją", async () => {
    const old = bench.file("one.txt", "1\n");
    const planned = await bench.call("Write", { files: [{ file_path: old, content: "jeden\n" }, { file_path: bench.path("nowy.txt"), content: "nowy\n" }] });
    expect(planned.isError).toBe(false);
    expect(planned.text).toStartWith("plan-1: plików 2, w tym zmienianych istniejących 1 (+2 -1); nic nie zapisano — wykonanie: action=apply plan_id=plan-1\n");
    expect(planned.text).toContain("  one.txt +1 -1 zmiana");
    expect(planned.text).toContain("  nowy.txt +1 -0 nowy");
    expect(planned.text).toContain("@ one.txt\n-1 1\n+1 jeden");
    expect(bench.read("one.txt")).toBe("1\n");
    expect(bench.exists("nowy.txt")).toBe(false);
    expect((await bench.call("Write", { action: "apply", plan_id: "plan-9" })).text).toStartWith("ERR plan_not_found");
    const applied = await bench.call("Write", { action: "apply", plan_id: planOf(planned) });
    expect(applied.text.split("\n").length).toBe(2);
    expect(applied.text.split("\n").every((line) => line.startsWith("OK ") && line.endsWith("op=op-1"))).toBe(true);
    expect(bench.read("one.txt")).toBe("jeden\n");
    expect(bench.read("nowy.txt")).toBe("nowy\n");
    expect((await bench.call("Write", { action: "apply", plan_id: planOf(planned) })).text).toStartWith("ERR plan_used");
  });

  test("plan traci ważność po zmianie pliku albo pojawieniu się pliku planowanego jako nowy", async () => {
    const old = bench.file("one.txt", "1\n");
    const files = [{ file_path: old, content: "jeden\n" }, { file_path: bench.path("nowy.txt"), content: "nowy\n" }];
    const first = planOf(await bench.call("Write", { files }));
    bench.file("one.txt", "inna treść\n");
    const changed = await bench.call("Write", { action: "apply", plan_id: first });
    expect(changed.text).toStartWith("ERR plan_stale");
    expect(changed.text).toContain(old);
    expect(bench.exists("nowy.txt")).toBe(false);
    const second = planOf(await bench.call("Write", { files }));
    bench.file("nowy.txt", "ktoś inny\n");
    const appeared = await bench.call("Write", { action: "apply", plan_id: second });
    expect(appeared.text).toStartWith("ERR plan_stale");
    expect(appeared.text).toContain(bench.path("nowy.txt"));
    expect(bench.read("one.txt")).toBe("inna treść\n");
    expect(bench.read("nowy.txt")).toBe("ktoś inny\n");
  });

  test("alarm i nowy błąd składni są zgłaszane w podglądzie wsadu, a plan wtedy nie powstaje", async () => {
    const code = bench.file("a.ts", CODE);
    const json = bench.file("conf.json", '{"a": 1}\n');
    const dropped = "function alpha() {\n  return 1;\n}\n";
    const files = [{ file_path: code, content: dropped }, { file_path: json, content: '{"a": 2}\n' }];
    const alarm = await bench.call("Write", { files });
    expect(alarm.isError).toBe(true);
    expect(alarm.text).toStartWith("!!! ALARM");
    expect(planOf(alarm)).toBe("");
    const broken = await bench.call("Write", { files: [{ file_path: json, content: '{"a": 3}\n' }, { file_path: bench.path("b.json"), content: "{\n" }] });
    expect(broken.text).toStartWith("PLAN ODRZUCONY: wsad wprowadza nowy błąd składni, plan nie powstał.");
    expect(broken.text).toContain(bench.path("b.json") + ":");
    expect(bench.exists("b.json")).toBe(false);
    const confirmed = await bench.call("Write", { files, intended: ["beta"] });
    expect(confirmed.text).toStartWith("plan-1: plików 2, w tym zmienianych istniejących 2");
    expect(bench.read("a.ts")).toBe(CODE);
    expect((await bench.call("Write", { action: "apply", plan_id: planOf(confirmed) })).isError).toBe(false);
    expect(bench.read("a.ts")).toBe(dropped);
    expect(bench.read("conf.json")).toBe('{"a": 2}\n');
  });

  test("action=plan daje plan także dla samych nowych plików, a treść z content_from pochodzi z chwili podglądu", async () => {
    const source = bench.file("source.txt", "pierwsza\n");
    const planned = await bench.call("Write", { action: "plan", files: [{ file_path: bench.path("kopia.txt"), content_from: source }] });
    expect(planned.text).toStartWith("plan-1: plików 1, w tym zmienianych istniejących 0 (+1 -0)");
    expect(bench.exists("kopia.txt")).toBe(false);
    bench.file("source.txt", "druga\n");
    const applied = await bench.call("Write", { action: "apply", plan_id: planOf(planned) });
    expect(applied.text).toMatch(/^OK .*kopia\.txt \+1 -0 sha=[0-9a-f]{12} op=op-1$/);
    expect(bench.read("kopia.txt")).toBe("pierwsza\n");
  });

  test("apply wsadu z istniejącymi plikami jest jedną transakcją: nowy błąd po zapisie przywraca wszystkie pliki", async () => {
    await bench.cleanup();
    const written = new Set<string>();
    const lsp = {
      diagnostics: async (path: string) => {
        const broken = path.endsWith("c.ts") && written.has(path);
        written.add(path);
        return broken ? [{ line: 1, column: 14, message: "Cannot redeclare block-scoped variable", checker: "lsp" }] : [];
      },
    };
    bench = createBench({ services: { lsp } });
    const first = bench.file("a.ts", "export const a = 1;\n");
    const third = bench.file("c.ts", "export const c = 1;\n");
    const files = [{ file_path: first, content: "export const a = 2;\n" }, { file_path: bench.path("b.ts"), content: "export const b = 1;\n" }, { file_path: third, content: "export const c = 2;\n" }];
    const planned = await bench.call("Write", { files });
    expect(planned.text).toStartWith("plan-1: plików 3, w tym zmienianych istniejących 2");
    written.clear();
    const done = await bench.call("Write", { action: "apply", plan_id: planOf(planned) });
    expect(done.isError).toBe(true);
    expect(done.text).toStartWith("WYCOFANO");
    expect(done.text).toContain("c.ts:1:14");
    expect(bench.read("a.ts")).toBe("export const a = 1;\n");
    expect(bench.exists("b.ts")).toBe(false);
    expect(bench.read("c.ts")).toBe("export const c = 1;\n");
  });

  test("wymóg odczytu przed nadpisaniem działa w podglądzie wsadu, a wykonanie planu go zachowuje", async () => {
    await bench.cleanup();
    const ledger = new MemoryLedger();
    bench = createBench({ services: { reads: ledger } });
    const path = bench.file("a.txt", "x\n");
    const files = [{ file_path: path, content: "y\n" }, { file_path: bench.path("b.txt"), content: "b\n" }];
    expect((await bench.call("Write", { files })).text).toStartWith("ERR not_read");
    ledger.markRead(path);
    const planned = await bench.call("Write", { files });
    expect(bench.read("a.txt")).toBe("x\n");
    expect((await bench.call("Write", { action: "apply", plan_id: planOf(planned) })).isError).toBe(false);
    expect(bench.read("a.txt")).toBe("y\n");
    expect(bench.read("b.txt")).toBe("b\n");
  });
});
