// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { expect, test } from "bun:test";
import { ToolError } from "../../core/index.ts";
import { adaptBlock, checkSyntax, describeProblem, locate, newProblems, replaceTolerant, contextRunner } from "../index.ts";
import type { CommandRunner } from "../index.ts";
import { processRunner } from "./helpers.ts";

test("dopasowanie dokładne ma pierwszeństwo", () => {
  const outcome = replaceTolerant("a = 1\nb = 2\n", "b = 2", "b = 3");
  expect(outcome).toMatchObject({ text: "a = 1\nb = 3\n", mode: "exact", replaced: 1 });
  expect(locate("abc", "")).toEqual([]);
});

test("różnica końców wierszy: plik CRLF zachowuje CRLF", () => {
  const outcome = replaceTolerant("a\r\nb\r\nc\r\n", "a\nb", "x\ny");
  expect(outcome.mode).toBe("eol");
  expect(outcome.text).toBe("x\r\ny\r\nc\r\n");
  expect(replaceTolerant("a\nb\n", "a\r\nb", "z").text).toBe("z\n");
});

test("spacje końcowe w pliku nie blokują dopasowania", () => {
  const outcome = replaceTolerant("if (a) {   \n  b();\n}\n", "if (a) {\n  b();\n}", "if (a) {\n  c();\n}");
  expect(outcome.mode).toBe("trailing");
  expect(outcome.text).toBe("if (a) {\n  c();\n}\n");
});

test("różnica wcięć: zamiennik przejmuje wcięcie i jednostkę pliku", () => {
  const file = "class A {\n\tfoo() {\n\t\treturn 1;\n\t}\n}\n";
  const outcome = replaceTolerant(file, "foo() {\n  return 1;\n}", "foo() {\n  if (x) {\n    return 2;\n  }\n}");
  expect(outcome.mode).toBe("indent");
  expect(outcome.text).toBe("class A {\n\tfoo() {\n\t\tif (x) {\n\t\t\treturn 2;\n\t\t}\n\t}\n}\n");
  const spaces = replaceTolerant("def f():\n        return 1\n", "    return 1\n", "    return 2\n\n    # koniec\n");
  expect(spaces.text).toBe("def f():\n        return 2\n\n        # koniec\n");
  expect(replaceTolerant("  a\n  b\n", "    a\n    b", "q").text).toBe("  q\n");
  expect(() => replaceTolerant("  a\n  b\n", "    a\nb", "q")).toThrow("Nie znaleziono fragmentu");
});

test("różnica białych znaków wewnątrz wiersza i fragment niepełnego wiersza", () => {
  expect(replaceTolerant("x  =  compute( a,b )\n", "x = compute( a,b )", "x = 1")).toMatchObject({ mode: "whitespace", text: "x = 1\n" });
  expect(replaceTolerant("call(alpha,   beta);\n", "alpha, beta", "gamma")).toMatchObject({ mode: "whitespace", text: "call(gamma);\n" });
});

test("brak dopasowania, niejednoznaczność, numer dopasowania, zamiana wszystkich", () => {
  expect(() => replaceTolerant("a\n", "brak", "x")).toThrow(ToolError);
  expect(() => replaceTolerant("a\n", "   \n", "x")).toThrow("Nie znaleziono");
  try {
    replaceTolerant("x\ny\nx\n", "x", "z");
  } catch (failure) {
    expect((failure as ToolError).code).toBe("ambiguous_match");
    expect((failure as ToolError).message).toContain("wiersze: 1, 3");
  }
  expect(replaceTolerant("x\ny\nx\n", "x", "z", { occurrence: 2 }).text).toBe("x\ny\nz\n");
  expect(() => replaceTolerant("x\ny\nx\n", "x", "z", { occurrence: 3 })).toThrow("brak dopasowania numer 3");
  expect(replaceTolerant("x\ny\nx\n", "x", "z", { all: true })).toMatchObject({ text: "z\ny\nz\n", replaced: 2 });
  expect(replaceTolerant("  a\n  b\n  a\n  b\n", "a\nb\n", "c\n", { all: true }).text).toBe("  c\n  c\n");
});

test("kontrola składni: JSON, JSONL, TOML, YAML, TypeScript, XML", async () => {
  expect(await checkSyntax("a.json", '{"a": 1}')).toEqual([]);
  expect(await checkSyntax("a.json", '{\n  "a": 1,\n  "b": }')).toEqual([{ line: 3, column: 8, message: 'nieoczekiwany znak "}"', checker: "json" }]);
  expect((await checkSyntax("a.json", '{"a": '))[0]?.message).toBe("nieoczekiwany koniec treści");
  expect(await checkSyntax("a.jsonl", '{"a":1}\n\n{"b":}\n')).toMatchObject([{ line: 3, checker: "json" }]);
  expect(await checkSyntax("a.toml", "a = 1\n[b]\nc = [1, 2]\n")).toEqual([]);
  expect(await checkSyntax("a.toml", "a = 1\nb = [1,\n")).toMatchObject([{ line: 2, checker: "toml" }]);
  expect(await checkSyntax("a.yaml", "a:\n  - b\n")).toEqual([]);
  expect(await checkSyntax("a.yml", "a:\n\t- b\n")).toMatchObject([{ checker: "yaml" }]);
  expect(await checkSyntax("a.ts", "const a: number = 1;\n")).toEqual([]);
  expect(await checkSyntax("a.ts", "function f() {\n  return 1;\n\nconst b = 2;\n")).toMatchObject([{ line: 4, checker: "bun" }]);
  expect(await checkSyntax("a.tsx", "const a = <div>x</div>;\n")).toEqual([]);
  expect(await checkSyntax("a.xml", '<?xml version="1.0"?>\n<a><!-- <x> --><b c="d>"/><e>t</e></a>\n')).toEqual([]);
  expect(await checkSyntax("a.xml", "<a>\n<b>\n</a>\n")).toMatchObject([{ line: 3, message: "znacznik zamykający a bez pary (otwarty: b)" }]);
  expect(await checkSyntax("a.svg", "<a>\n<b>\n")).toMatchObject([{ line: 2, message: "niezamknięty znacznik b" }]);
  expect(await checkSyntax("a.xml", "</a>")).toMatchObject([{ message: "znacznik zamykający a bez pary" }]);
  expect(await checkSyntax("a.txt", "cokolwiek {")).toEqual([]);
});

test("kontrola składni: programy zewnętrzne i kontrola nawiasów", async () => {
  expect(await checkSyntax("a.py", "def f():\n    return 1\n", processRunner)).toEqual([]);
  expect(await checkSyntax("a.py", "def f(:\n    return 1\n", processRunner)).toMatchObject([{ line: 1, checker: "python3" }]);
  expect(await checkSyntax("a.py", "def f(:\n")).toEqual([]);
  const seen: string[][] = [];
  await checkSyntax("a.py", "x = 1\n", (argv, stdin) => (seen.push(argv), processRunner(argv, stdin)));
  expect(seen[0]?.slice(0, 4)).toEqual(["python3", "-I", "-S", "-c"]);
});

test("kontrola składni: ta sama treść i to samo uruchomienie startują program raz, kontekst ma jedno uruchomienie", async () => {
  let started = 0;
  const counting: CommandRunner = (argv, stdin) => ((started += 1), processRunner(argv, stdin));
  const [first, second] = await Promise.all([checkSyntax("a.py", "def f(:\n", counting), checkSyntax("b.py", "def f(:\n", counting)]);
  expect(first).toEqual(second);
  expect(first).not.toBe(second);
  expect(started).toBe(1);
  expect(await checkSyntax("a.py", "def f():\n    pass\n", counting)).toEqual([]);
  expect(started).toBe(2);
  await checkSyntax("a.py", "def f(:\n", (argv, stdin) => ((started += 1), processRunner(argv, stdin)));
  expect(started).toBe(3);
  const host = { spawn: () => Promise.resolve({ exitCode: 0, stdout: "", stderr: "" }) };
  expect(contextRunner(host)).toBe(contextRunner(host));
  expect(contextRunner({ ...host })).not.toBe(contextRunner(host));
  expect(await checkSyntax("a.sh", "if true; then\n  echo a\n", processRunner)).toMatchObject([{ checker: "bash" }]);
  expect(await checkSyntax("a.sh", "echo a\n", processRunner)).toEqual([]);
  expect(await checkSyntax("a.c", 'int main() { char *s = "}"; return 0; }\n')).toEqual([]);
  expect(await checkSyntax("a.c", "int main() {\n  return 0;\n")).toEqual([{ line: 1, column: 12, message: "niezamknięty nawias {", checker: "nawiasy" }]);
  expect(await checkSyntax("a.java", "class A { void f() { } } }\n")).toMatchObject([{ message: "nawias } bez pary" }]);
  expect(await checkSyntax("a.rs", "fn f() { (] }\n")).toMatchObject([{ message: "nawias ] bez pary" }]);
  const missing = async () => ({ exitCode: 127, stdout: "", stderr: "" });
  expect(await checkSyntax("a.go", "package main\nfunc main() {\n", missing)).toMatchObject([{ checker: "nawiasy" }]);
  const failing = async (): Promise<never> => Promise.reject(new Error("brak"));
  expect(await checkSyntax("a.go", "package main\n", failing)).toEqual([]);
  const silent = async () => ({ exitCode: 2, stdout: "", stderr: "awaria bez pozycji\n" });
  expect(await checkSyntax("a.rb", "x", silent)).toEqual([{ line: 1, column: 1, message: "awaria bez pozycji", checker: "ruby" }]);
  const positioned = async () => ({ exitCode: 1, stdout: "", stderr: "<standard input>:2:5: expected '}'\n" });
  expect(await checkSyntax("a.go", "x", positioned)).toEqual([{ line: 2, column: 5, message: "expected '}'", checker: "gofmt" }]);
});

test("porównanie diagnostyki przed i po oraz opis problemu", async () => {
  const known = { line: 1, column: 1, message: "stary", checker: "x" };
  const fresh = { line: 9, column: 2, message: "nowy", checker: "x" };
  expect(newProblems([known], [{ ...known, line: 5 }, fresh])).toEqual([fresh]);
  expect(newProblems([known], [known, { ...known, line: 7 }])).toEqual([{ ...known, line: 7 }]);
  expect(describeProblem("/a.ts", fresh)).toBe("/a.ts:9:2 nowy [x]");
  const calls: unknown[] = [];
  const runner = contextRunner({ spawn: async (request) => (calls.push(request), { exitCode: 0, stdout: "", stderr: "" }) });
  expect(await runner(["x"], "wejście")).toMatchObject({ exitCode: 0 });
  expect(calls).toEqual([{ argv: ["x"], stdin: "wejście", timeoutMs: 20000 }]);
});

test("zamiennik całego bloku przyjmuje wcięcie bazowe i jednostkę wcięcia pliku", () => {
  const spaces = "class A {\n  b() {\n    return 1;\n  }\n}\n";
  expect(adaptBlock("b() {\n  return 2;\n}", "  ", spaces)).toBe("  b() {\n    return 2;\n  }");
  expect(adaptBlock("b() {\n    return 2;\n  }", "  ", spaces)).toBe("  b() {\n    return 2;\n  }");
  expect(adaptBlock("  b() {\n    return 2;\n  }", "  ", spaces)).toBe("  b() {\n    return 2;\n  }");
  expect(adaptBlock("b() {\r\n\treturn 2;\r\n}", "  ", spaces)).toBe("  b() {\n    return 2;\n  }");
  const tabs = "type A struct{}\n\nfunc b() {\n\tif x {\n\t\ty()\n\t}\n}\n";
  expect(adaptBlock("func b() {\n    if x {\n        z()\n    }\n\n}", "", tabs)).toBe("func b() {\n\tif x {\n\t\tz()\n\t}\n\n}");
  const python = "class A:\n    def b(self):\n        return 1\n";
  expect(adaptBlock("def b(self):\n    return 2", "    ", python)).toBe("    def b(self):\n        return 2");
  expect(adaptBlock("def b(self):\n        return 2", "    ", python)).toBe("    def b(self):\n        return 2");
});
