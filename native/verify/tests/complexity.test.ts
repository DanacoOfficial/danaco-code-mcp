// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { describe, expect, test } from "bun:test";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { functionComplexities } from "../complexity.ts";
import { complexityFindings } from "../metrics.ts";

const SAMPLES = join(import.meta.dir, "fixtures", "complexity");

/** Złożoność funkcji próbki wzorcowej w postaci `nazwa=wartość`, w kolejności wierszy. */
function measured(file: string): string[] {
  return functionComplexities(file, readFileSync(join(SAMPLES, file + ".txt"), "utf8")).map((item) => item.name + "=" + String(item.complexity));
}

describe("złożoność cyklomatyczna na próbkach wzorcowych", () => {
  test("JavaScript: wartości zgodne z regułą complexity ESLint 10.12.0, każda funkcja osobno", () => {
    expect(measured("sample.js")).toEqual([
      "prosta=1",
      "warunki=6",
      "petle=6",
      "wybor=4",
      "wyjatki=3",
      "lancuchy=5",
      "domyslne=1",
      "zagniezdzone=2",
      "zagniezdzone > (anonimowa)=2",
      "zagniezdzone > pomocnicza=2",
      "zagniezdzone > strzalka=3",
      "Klasa.constructor=2",
      "Klasa.podwojna=2",
      "Klasa.tworz=2",
      "Klasa.metoda=5",
      "Klasa.pole=2",
      "metoda=2",
      "strzalka=2",
      "funkcja=2",
      "eksport=3",
      "(anonimowa)=2",
    ]);
  });

  test("TypeScript: typy zwracane, parametry typu, sygnatury bez treści i typy funkcyjne nie zaburzają granic", () => {
    expect(measured("sample.ts")).toEqual([
      "obiekt=2",
      "generyczna=2",
      "straznik=2",
      "przeciazona=2",
      "typowana=4",
      "Baza.pole=1",
      "Baza.generator=2",
      "Baza.wartosc=2",
      "Baza.zwrotna=1",
      "Baza.zwrotna > (anonimowa)=2",
      "Baza.zwrotna > (anonimowa)=1",
    ]);
  });

  test("Python: wartości zgodne z radon 6.0.1, funkcja zagnieżdżona osobno", () => {
    expect(measured("sample.py")).toEqual([
      "prosta=1",
      "warunki=5",
      "petle=3",
      "wyjatki=3",
      "skladane=7",
      "wybor=3",
      "zagniezdzona=3",
      "zagniezdzona.pomocnicza=2",
      "wielowierszowa=2",
      "Klasa.metoda=3",
      "Klasa.asynchroniczna=3",
      "Klasa.statyczna=2",
      "odstepstwa=4",
    ]);
  });

  test("Go, Rust, Java i C: wartości zgodne z lizard 1.24.0", () => {
    expect(measured("sample.go")).toEqual(["Prosta=1", "Warunki=5", "Petle=3", "Wybor=4", "Typ.Metoda=3", "ZLiteralem=2"]);
    expect(measured("sample.rs")).toEqual(["prosta=1", "warunki=5", "petle=4", "wybor=3", "Typ.metoda=4", "domkniecia=3"]);
    expect(measured("Sample.java")).toEqual(["Sample.prosta=1", "Sample.warunki=6", "Sample.petle=4", "Sample.wybor=5"]);
    expect(measured("sample.c")).toEqual(["prosta=1", "warunki=6", "petle=6"]);
  });
});

describe("granice funkcji w kodzie JavaScript i TypeScript", () => {
  const values = (text: string): string[] => functionComplexities("a.ts", text).map((item) => item.name + "=" + String(item.complexity));

  test("funkcja zagnieżdżona nie podnosi złożoności funkcji nadrzędnej", () => {
    const text = "export function f(items: number[]): number[] {\n  return items.filter((item) => item > 0 && item < 9 || item === 100);\n}\n";
    expect(values(text)).toEqual(["f=1", "f > (anonimowa)=3"]);
  });

  test("klamra w literale wyrażenia regularnego, napisie i komentarzu nie przesuwa końca funkcji", () => {
    const text = "function a() {\n  return /export \\{/.test('}') ? 1 : 2; // if (x) {\n}\nfunction b() {\n  if (a()) return 1;\n  return 0;\n}\n";
    expect(values(text)).toEqual(["a=2", "b=2"]);
  });

  test("metoda promise o nazwie catch, pola opcjonalne i łańcuch opcjonalny nie są punktami decyzji", () => {
    const text = "async function f(p: Promise<number>, o?: { a?: number }) {\n  const v = o?.a;\n  return p.catch(() => v).finally(() => 0);\n}\n";
    expect(values(text)).toEqual(["f=1", "f > (anonimowa)=1", "f > (anonimowa)=1"]);
  });

  test("przypisanie logiczne jest punktem decyzji, gałąź default nie jest", () => {
    const text = "function f(a: { n?: number }, k: string) {\n  a.n ??= 1;\n  a.n ||= 2;\n  switch (k) {\n    case 'x':\n      return 1;\n    default:\n      return 0;\n  }\n}\n";
    expect(values(text)).toEqual(["f=4"]);
  });

  test("funkcja strzałkowa bez średników kończy się na końcu wyrażenia", () => {
    const text = "const a = (x) => x ? 1 : 2\nconst b = (x) =>\n  x && x.y\nfunction c(x) {\n  if (x) return 1\n  return 0\n}\n";
    expect(functionComplexities("a.js", text).map((item) => item.name + "=" + String(item.complexity))).toEqual(["a=2", "b=2", "c=2"]);
  });

  test("wiersz ustalenia wskazuje początek funkcji, a nazwa niesie klasę i funkcję nadrzędną", () => {
    const body = "    if (a > 0) a += 1;\n".repeat(16);
    const text = "class K {\n  m(a: number): number {\n    const g = (b: number): number => {\n" + body.replace(/a/g, "b") + "      return b;\n    };\n    return g(a);\n  }\n}\n";
    const result = complexityFindings({ file: "k.ts", text }, 15);
    expect(result.functions).toBe(2);
    expect(result.highest).toBe(17);
    expect(result.findings.map((item) => String(item.line) + " " + item.message)).toEqual(["3 K.m > g: złożoność cyklomatyczna 17 > 15"]);
  });
});

describe("granice funkcji w kodzie Python", () => {
  test("nagłówek wielowierszowy, funkcja w jednym wierszu i gałąź wieloznaczna match", () => {
    const text = "def a(\n    x,\n    y=None,\n):\n    if x:\n        return y\n    return None\n\n\ndef b(x): return 1 if x else 2\n\n\ndef c(x):\n    match x:\n        case 1:\n            return 1\n        case _:\n            return 0\n";
    expect(functionComplexities("a.py", text).map((item) => item.name + "=" + String(item.complexity))).toEqual(["a=2", "b=2", "c=2"]);
  });

  test("słowa kluczowe w napisach i komentarzach nie są liczone", () => {
    const text = 'def a(x):\n    """Opis: if x and y or z."""\n    return "for if while"  # if x\n';
    expect(functionComplexities("a.py", text)).toEqual([{ name: "a", line: 1, complexity: 1 }]);
  });
});
