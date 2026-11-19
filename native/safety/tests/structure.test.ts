// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { expect, test } from "bun:test";
import { ToolError } from "../../core/index.ts";
import { describeElement, elementsInRange, enclosingElement, findElement, outline, structureFormat } from "../index.ts";

function rows(path: string, text: string): string[] {
  return outline(path, text).map((element) => element.kind + " " + element.path + " " + String(element.line) + "-" + String(element.endLine));
}

const TYPESCRIPT = `// nagłówek
import { a } from "./a.ts";

/** Opis. */
export function alpha(x: number): number {
  return x + 1;
}

const LIMIT = 10;
export const beta = async (y: string) => {
  return \`\${y} {\`;
};

@Decor()
export class Gamma extends Base {
  readonly #name: string;
  static count = 0;

  constructor(name: string) {
    super();
    this.#name = name;
  }

  // metoda
  async run(input: I, context: C): Promise<void> {
    if (input) { context.emit("}"); }
  }
  get value() { return 1; }
  handler = (e: Event) => { return e; };
}

interface Delta {
  id: string;
  emit(note: string): void
  path(...s: string[]): string;
}
type Eps = { a: string };
export type { Delta };
describe("x", () => { it("y", () => {}); });
if (LIMIT > 1) { alpha(1); }
export default async function main() {}
namespace Outer { export function inner() {} }
enum Color { Red, Green }
`;

test("TypeScript: funkcje, klasy, metody, właściwości, typy", () => {
  expect(rows("a.ts", TYPESCRIPT)).toEqual([
    "function alpha 4-7",
    "variable LIMIT 9-9",
    "function beta 10-12",
    "class Gamma 14-30",
    "property Gamma.#name 16-16",
    "property Gamma.count 17-17",
    "method Gamma.constructor 19-22",
    "method Gamma.run 24-27",
    "method Gamma.value 28-28",
    "property Gamma.handler 29-29",
    "class Delta 32-36",
    "property Delta.id 33-33",
    "method Delta.emit 34-34",
    "method Delta.path 35-35",
    "type Eps 37-37",
    "function main 41-41",
    "class Outer 42-42",
    "function Outer.inner 42-42",
    "class Color 43-43",
  ]);
});

test("Python: definicje, klasy, zmienne, napisy wielowierszowe", () => {
  const text = `import os

LIMIT = 10
CONFIG = {
    "a": 1,
}

@decor
def alpha(x):
    """Opis: z dwukropkiem"""
    def inner():
        pass
    return x

class Beta(Base):
    kind = "b"

    def run(self):
        text = """
def fake():
"""
        return text

    async def stop(self):
        """Tylko opis."""
# koniec
if __name__ == "__main__":
    local = 1
    alpha(1)
`;
  expect(rows("a.py", text)).toEqual(["variable LIMIT 3-3", "variable CONFIG 4-6", "function alpha 8-13", "class Beta 15-25", "property Beta.kind 16-16", "method Beta.run 18-22", "method Beta.stop 24-25"]);
});

test("JSON: klucze i pozycje z dokładnymi granicami", () => {
  const text = '{"name": "x", "scripts": {"test": "bun test", "check": "x"}, "list": [1, {"k": [2]}, []], "n": null, "e": {}}';
  const elements = outline("a.json", text);
  expect(elements.map((element) => element.kind + " " + element.path)).toEqual(["key name", "key scripts", "key scripts.test", "key scripts.check", "key list", "item list[1]", "key list[1].k", "item list[2]", "key n", "key e"]);
  const test = findElement(elements, "scripts.test");
  expect(text.slice(test.start, test.end)).toBe('"test": "bun test"');
  expect(outline("a.json", '{"a": }')).toEqual([]);
  expect(outline("a.json", '{"a": 1} x')).toEqual([]);
  expect(outline("a.json", '{"a" 1}')).toEqual([]);
  expect(outline("a.json", '{a: 1}')).toEqual([]);
  expect(outline("a.json", '{"a": "x\n"}')).toEqual([]);
  expect(outline("a.json", '{"a": 1 "b": 2}')).toEqual([]);
  expect(outline("a.json", "")).toEqual([]);
  expect(outline("a.json", '[{"a": 1}]').map((element) => element.path)).toEqual(["[0]", "[0].a"]);
});

test("YAML: klucze, sekwencje, napisy blokowe, wiele dokumentów", () => {
  const text = `# c
name: x
jobs:
  build:
    steps:
      - name: a
        run: |
          echo: no
          x
      - name: b
list:
- one
- two: 2
other: 1
---
name: drugi
`;
  expect(rows("a.yaml", text)).toEqual([
    "key name 2-2",
    "key jobs 3-10",
    "key jobs.build 4-10",
    "key jobs.build.steps 5-10",
    "item jobs.build.steps[0] 6-9",
    "key jobs.build.steps[0].name 6-6",
    "key jobs.build.steps[0].run 7-9",
    "item jobs.build.steps[1] 10-10",
    "key jobs.build.steps[1].name 10-10",
    "key list 11-13",
    "item list[0] 12-12",
    "item list[1] 13-13",
    "key list[1].two 13-13",
    "key other 14-14",
    "key name#2 16-16",
  ]);
  expect(rows("b.yml", "- a\n- b\n")).toEqual(["item [0] 1-1", "item [1] 2-2"]);
});

test("TOML: tabele, tablice tabel, wartości wielowierszowe", () => {
  const text = `title = "x"
[test]
coverage = true # kom
list = [
  1,
  2,
]
doc = """
[nie.tabela]
"""
[[bin]]
name = "a"
[[bin]]
name = "b"
[a.b]
"q k" = 1
`;
  expect(rows("a.toml", text)).toEqual(["key title 1-1", "table test 2-10", "key test.coverage 3-3", "key test.list 4-7", "key test.doc 8-10", "table bin[0] 11-12", "key bin[0].name 12-12", "table bin[1] 13-14", "key bin[1].name 14-14", "table a.b 15-16", "key a.b.q k 16-16"]);
});

test("Markdown: sekcje według poziomów, bloki kodu pomijane", () => {
  const text = "# A\ntxt\n## B\n```\n# nie\n```\n### C\n## D\n# E\n";
  expect(rows("a.md", text)).toEqual(["section A 1-8", "section A > B 3-7", "section A > B > C 7-7", "section A > D 8-8", "section E 9-9"]);
});

test("Go, Rust, Java, C, powłoka", () => {
  expect(rows("a.go", 'package main\nimport "fmt"\ntype Server struct {\n\tName string\n}\nfunc (s *Server) Handle(w int) {\n\tfmt.Println("{")\n}\nfunc main() {\n}\nvar x = 1\n')).toEqual(["type Server 3-5", "function Server.Handle 6-8", "function main 9-10", "variable x 11-11"]);
  const rust = "use std::fmt;\n#[derive(Debug)]\npub struct Point { pub x: i32, pub y: i32 }\nimpl fmt::Display for Point {\n    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result { write!(f, \"{}\", self.x) }\n}\npub(crate) async fn run<'a>(x: &'a str) -> char { 'x' }\n";
  expect(rows("a.rs", rust)).toEqual(["class Point 2-3", "class impl Point 4-6", "method Point.fmt 5-5", "function run 7-7"]);
  const java = 'package a;\npublic class A {\n    private final int x = 5;\n    @Override\n    public String toString() { return "a"; }\n    public static void main(String[] args) {\n        if (args.length > 0) { System.out.println("x"); }\n    }\n    public int Size { get; set; }\n}\n';
  expect(rows("A.java", java)).toEqual(["class A 2-10", "property A.x 3-3", "method A.toString 4-5", "method A.main 6-8", "property A.Size 9-9"]);
  const c = "#include <stdio.h>\n#define MAX(a,b) ((a)>(b)?(a):(b))\nstruct point { int x; int y; };\nstatic int\nadd(int a, int b)\n{\n    return a + b;\n}\nint main(void) { return add(1, 2); }\n";
  expect(rows("a.c", c)).toEqual(["class point 3-3", "property point.x 3-3", "property point.y 3-3", "function add 5-8", "function main 9-9"]);
  expect(rows("a.sh", '#!/bin/bash\nset -e\nfoo() {\n  echo "${x}"\n}\nfunction bar {\n  echo b\n}\nfoo\n')).toEqual(["function foo 3-5", "function bar 6-8"]);
});

test("format nieobsługiwany i nazwy powtórzone", () => {
  expect(structureFormat("a.txt")).toBeNull();
  expect(structureFormat("a.css")).toBeNull();
  expect(structureFormat("a.ipynb")).toBe("json");
  expect(outline("a.txt", "function x() {}")).toEqual([]);
  expect(rows("a.ts", "function f(a: string): void;\nfunction f(a: number): void {}\nfunction g() {\n")).toEqual(["function f 1-1", "function f#2 2-2", "function g 3-3"]);
});

test("odnajdywanie elementu: ścieżka, nazwa, brak, niejednoznaczność", () => {
  const elements = outline("a.ts", "class A {\n  run() {}\n}\nclass B {\n  run() {}\n}\nfunction solo() {}\n");
  expect(findElement(elements, "A.run").line).toBe(2);
  expect(findElement(elements, "solo").kind).toBe("function");
  expect(findElement(elements, "A", "class").path).toBe("A");
  expect(() => findElement(elements, "run")).toThrow(ToolError);
  expect(() => findElement(elements, "brak")).toThrow("Brak elementu brak.");
  expect(() => findElement([], "brak")).toThrow(ToolError);
  try {
    findElement(elements, "run");
  } catch (failure) {
    expect((failure as ToolError).code).toBe("element_ambiguous");
    expect((failure as ToolError).hint).toContain("method A.run (w. 2)");
  }
  expect(describeElement(findElement(elements, "A"))).toBe("class A (w. 1–3)");
  expect(enclosingElement(elements, 14)?.path).toBe("A.run");
  expect(enclosingElement(elements, 99999)).toBeUndefined();
  expect(elementsInRange(elements, 0, 30).map((element) => element.path)).toEqual(["A", "A.run", "B"]);
  expect(elementsInRange(elements, 14, 14).map((element) => element.path)).toEqual(["A", "A.run"]);
});
