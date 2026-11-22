// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, describe, expect, test } from "bun:test";
import { imageSize } from "../media.ts";
import { excludeTest } from "../walk.ts";
import { createBench } from "./helpers.ts";
import type { Bench } from "./helpers.ts";

let bench: Bench;

afterEach(async () => {
  await bench.close();
});

function riff(kind: string, payload: number[]): Uint8Array {
  const data = new Uint8Array(12 + 8 + payload.length);
  data.set([0x52, 0x49, 0x46, 0x46, 0, 0, 0, 0, 0x57, 0x45, 0x42, 0x50], 0);
  data.set([...kind].map((char) => char.charCodeAt(0)), 12);
  data.set(payload, 20);
  return data;
}

describe("SearchFile: wykluczenia w składni gitignore", () => {
  test("wzorzec z ! przywraca wpis wykluczony wcześniejszym wzorcem; rozstrzyga ostatni pasujący", async () => {
    bench = createBench();
    bench.write("logs/a.log", "a\n");
    bench.write("logs/keep.log", "k\n");
    bench.write("logs/b.txt", "b\n");
    const event = await bench.call("SearchFile", { pattern: "logs/*", exclude: ["*.log", "!keep.log"], sort: "name" });
    expect(event.text).toContain("keep.log");
    expect(event.text).toContain("b.txt");
    expect(event.text).not.toContain("a.log");
    const reversed = await bench.call("SearchFile", { pattern: "logs/*", exclude: ["!keep.log", "*.log"], sort: "name" });
    expect(reversed.text).not.toContain("keep.log");
  });

  test("reguły ścieżek i nazw oraz sam wzorzec przywracający", () => {
    const excluded = excludeTest(["build/", "!build/keep/**", "*.tmp", "!"]);
    expect(excluded("build/out.js")).toBe(true);
    expect(excluded("build/keep/a.js")).toBe(false);
    expect(excluded("src/x.tmp")).toBe(true);
    expect(excluded("src/x.ts")).toBe(false);
    expect(excludeTest(["!a"])("a")).toBe(false);
  });
});

describe("SearchContent: przerwanie po limicie wierszy treści", () => {
  test("limit Operatora przerywa proces wyszukiwania, a pierwszy wiersz podaje, że liczniki są częściowe", async () => {
    bench = createBench({ DANACO_TOOLS_FILES_SEARCH_MAX_ROWS: "40" });
    for (let index = 0; index < 30; index += 1) bench.write("many/f" + String(index) + ".txt", "trafienie\n".repeat(400));
    const event = await bench.call("SearchContent", { pattern: "trafienie", path: bench.root + "/many", output_mode: "content" });
    const head = event.text.split("\n")[0] ?? "";
    expect(head).toContain("przerwano po limicie wierszy treści (liczniki częściowe)");
    expect(event.data?.["cut_short"]).toBe(true);
    expect(Number(event.data?.["total_matches"])).toBeLessThan(12000);
    expect(Number(event.data?.["total_matches"])).toBeGreaterThanOrEqual(40);
  });

  test("liczniki na wzorzec: flaga (?i) jest liczona, składnia bez odpowiednika dostaje znak zapytania", async () => {
    bench = createBench();
    bench.write("p/a.txt", "Alfa alfa\nbeta\n");
    const event = await bench.call("SearchContent", { patterns: ["(?i)alfa", "beta", "(?x) b e t a"], path: bench.root + "/p", output_mode: "content" });
    const head = event.text.split("\n")[0] ?? "";
    expect(head).toContain("(?i)alfa: 2");
    expect(head).toContain("beta: 1");
    expect(head).toContain("(?x) b e t a: ?");
  });

  test("wynik poniżej limitu nie jest przerywany i nie ma noty", async () => {
    bench = createBench();
    const event = await bench.call("SearchContent", { pattern: "LIMIT", output_mode: "content" });
    expect(event.text).not.toContain("przerwano po limicie wierszy");
    expect(event.data?.["cut_short"]).toBe(false);
  });
});

describe("Read: obraz WebP i limit pliku z selektorem", () => {
  test("wymiary WebP w wariantach VP8, VP8L i VP8X", () => {
    expect(imageSize(riff("VP8 ", [0, 0, 0, 0x9d, 0x01, 0x2a, 0x40, 0x01, 0xf0, 0x00, 0]))).toEqual([320, 240]);
    expect(imageSize(riff("VP8L", [0x2f, 0x3f, 0xc1, 0x3b, 0x00, 0, 0, 0, 0, 0, 0]))).toEqual([320, 240]);
    expect(imageSize(riff("VP8X", [0, 0, 0, 0, 0x3f, 0x01, 0x00, 0xef, 0x00, 0x00, 0]))).toEqual([320, 240]);
    expect(imageSize(riff("ABCD", [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]))).toEqual([0, 0]);
  });

  test("odczyt obrazu WebP podaje wymiary w wierszu opisu", async () => {
    bench = createBench();
    const path = bench.write("obraz.webp", riff("VP8X", [0, 0, 0, 0, 0x3f, 0x01, 0x00, 0xef, 0x00, 0x00, 0]));
    const event = await bench.call("Read", { file_path: path });
    expect(event.text).toContain("image 320x240 image/webp");
  });

  test("plik ponad limit odczytu z selektorem jest odrzucany przed wczytaniem", async () => {
    bench = createBench({ DANACO_TOOLS_FILES_READ_MAX_BYTES: "200", DANACO_TOOLS_FILES_READ_SELECT_MAX_BYTES: "1000" });
    const medium = bench.write("sredni.txt", "wiersz\n".repeat(100));
    const large = bench.write("duzy.txt", "wiersz\n".repeat(400));
    expect((await bench.call("Read", { file_path: medium })).text).toStartWith("ERR too_large");
    expect((await bench.call("Read", { file_path: medium, offset: 2, limit: 2 })).isError).toBe(false);
    const refused = await bench.call("Read", { file_path: large, offset: 2, limit: 2 });
    expect(refused.text).toStartWith("ERR too_large");
    expect(refused.text).toContain("limit odczytu z selektorem");
  });
});
