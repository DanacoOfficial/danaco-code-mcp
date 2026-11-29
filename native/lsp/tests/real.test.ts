// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0
import { afterEach, expect, test } from "bun:test";
import { mkdirSync, readFileSync, readdirSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import type { ResultEvent } from "../../core/index.ts";
import { createHarness, temporarySession } from "../../core/testing.ts";
import type { TestHarness } from "../../core/testing.ts";
import { tools as codeTools } from "../code/index.ts";
import { createLsp, languageService } from "../index.ts";
import type { LspProgram } from "../index.ts";

/** Zmienne środowiska potrzebne rzeczywistym serwerom języka (pamięci podręczne kompilatorów). */
const PASSED_VARIABLES: readonly string[] = ["GOCACHE", "GOMODCACHE", "GOPATH", "GOFLAGS", "CARGO_HOME", "RUSTUP_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME"];
const TEST_TIMEOUT_MS = 180_000;
const CALL_TIMEOUT_S = 90;

interface Workspace {
  root: string;
  /** Pusty `TMPDIR` przekazany serwerom; po ich zamknięciu ma pozostać pusty. */
  temp: string;
  harness: TestHarness;
  program: LspProgram;
  read(relative: string): string;
  call(tool: string, input: Record<string, unknown>): Promise<ResultEvent>;
}

const opened: Workspace[] = [];

function workspace(files: Readonly<Record<string, string>>): Workspace {
  const root = realpathSync(temporarySession("danaco-native-lsp-real-"));
  const temp = temporarySession("danaco-native-lsp-real-tmp-");
  for (const [name, content] of Object.entries(files)) {
    mkdirSync(dirname(join(root, name)), { recursive: true });
    writeFileSync(join(root, name), content);
  }
  const program = createLsp();
  const env = Object.fromEntries(PASSED_VARIABLES.flatMap((name) => (process.env[name] === undefined ? [] : [[name, process.env[name] ?? ""]])));
  const harness = createHarness([...program.tools, ...codeTools], { program: "lsp", env: { ...env, TMPDIR: temp, DANACO_TOOLS_CORE_RESULT_LIMIT: "20000" }, overrides: { cwd: root }, services: { lsp: languageService(program.api) } });
  const item: Workspace = {
    root,
    temp,
    harness,
    program,
    read: (relative) => readFileSync(join(root, relative), "utf8"),
    async call(tool, input) {
      const untimed = (tool === "CodeRename" && input["action"] === "apply") || (tool === "Lsp" && input["operation"] === "servers");
      const receipt = harness.executor.submit(tool, { ...input, ...(untimed ? {} : { timeout_s: CALL_TIMEOUT_S }) });
      if (!receipt.accepted) throw new Error(receipt.text);
      return harness.channel.result(receipt.id);
    },
  };
  opened.push(item);
  return item;
}

afterEach(async () => {
  const leftovers: string[] = [];
  for (const item of opened.splice(0)) {
    item.program.runtime.shutdown();
    await item.harness.executor.shutdown();
    item.harness.cleanup();
    leftovers.push(...readdirSync(item.temp));
    rmSync(item.temp, { recursive: true, force: true });
    rmSync(item.root, { recursive: true, force: true });
  }
  expect(leftovers).toEqual([]);
});

/** Rejestruje test wymagający serwera języka; bez serwera w PATH test jest pomijany z przyczyną w nazwie. */
function serverTest(server: string, title: string, body: () => Promise<void>): void {
  if (Bun.which(server) === null) {
    test.skip(title + " — pominięty: brak programu " + server + " w PATH", () => undefined);
    return;
  }
  test(title, body, TEST_TIMEOUT_MS);
}

function planId(event: ResultEvent): string {
  return /plan-\d+/.exec(event.text)?.[0] ?? "";
}

const SHAPES = 'def area(width: int, height: int) -> int:\n    """Liczy pole prostokąta."""\n    return width * height\n';
const USE = "from shapes import area\n\n\ndef main() -> int:\n    return area(2, 3)\n";
const PYTHON = { "pyproject.toml": '[project]\nname = "sample"\n', "pkg/shapes.py": SHAPES, "pkg/use.py": USE, "pkg/bad.py": 'value: int = "tekst"\n', "README.md": "Funkcja area liczy pole.\n" };

serverTest("pyright-langserver", "Lsp z rzeczywistym serwerem pyright: definicja, odwołania, hover, symbole, diagnostyka, plan zmiany nazwy", async () => {
  const space = workspace(PYTHON);
  const definition = await space.call("Lsp", { operation: "definition", file: "pkg/use.py", line: 5, column: 12 });
  expect(definition.text).toBe("definicje: 1 (pyright-langserver)\npkg/shapes.py:1:5 def area(width: int, height: int) -> int:");
  const references = await space.call("Lsp", { operation: "references", file: "pkg/shapes.py", symbol: "area" });
  expect(references.text.split("\n")[0]).toBe("odwołania do area: 3 w 2 plikach; definicja 1, import 1, użycie 1 (pyright-langserver)");
  expect(references.text).toContain("pkg/use.py [2]");
  const hover = await space.call("Lsp", { operation: "hover", file: "pkg/use.py", line: 5, column: 12 });
  expect(hover.text.split("\n")[0]).toContain("area(width: int, height: int) -> int (pyright-langserver)");
  expect(hover.text).toContain("Liczy pole prostokąta.");
  const symbols = await space.call("Lsp", { operation: "document_symbols", file: "pkg/shapes.py" });
  expect(symbols.text.split("\n")[0]).toMatch(/^symbole: \d+ \(pyright-langserver\) w pkg\/shapes\.py$/);
  expect(symbols.text).toContain("function area");
  const diagnostics = await space.call("Lsp", { operation: "diagnostics", file: "pkg/bad.py", severity: "error" });
  expect(diagnostics.text.split("\n")[0]).toBe("diagnostyka: błędy 1 w 1 plikach (pyright-langserver)");
  expect(diagnostics.text).toMatch(/E pkg\/bad\.py:1:14 .*is not assignable to declared type "int".*\[reportAssignmentType\]/);
  const rename = await space.call("Lsp", { operation: "rename", file: "pkg/shapes.py", symbol: "area", new_name: "surface" });
  expect(rename.text.split("\n")[0]).toBe("zmiana nazwy area → surface: 3 zmian w 2 plikach (pyright-langserver); podgląd, niczego nie zapisano");
  expect(space.read("pkg/shapes.py")).toBe(SHAPES);
  const servers = await space.call("Lsp", { operation: "servers" });
  expect(servers.text).toMatch(/serwery języka: aktywne 1 .*\npyright-langserver \S+ pid \d+ gotowy, wywołań 6/);
  const services = space.harness.executor.services();
  expect(services).toHaveLength(1);
  expect(services[0]).toMatchObject({ state: "running", tool: "Lsp", host: process.pid });
  expect(services[0]?.name).toMatch(/^lsp-pyright-langserver-[0-9a-f]{8}$/);
});

serverTest("pyright-langserver", "CodeRename z rzeczywistym serwerem pyright zmienia definicję, import i użycie jedną operacją", async () => {
  const space = workspace(PYTHON);
  const preview = await space.call("CodeRename", { file: "pkg/shapes.py", symbol: "area", new_name: "surface", analysis: "semantic" });
  expect(preview.isError).toBe(false);
  expect(preview.text).toStartWith("PODGLĄD plan-1: area → surface, plików 2, zmian 3 (serwer języka: pyright-langserver)");
  expect(preview.text).toContain("pozostałe odwołania do „area”: 1");
  expect(space.read("pkg/use.py")).toBe(USE);
  const applied = await space.call("CodeRename", { action: "apply", plan_id: planId(preview) });
  expect(applied.isError).toBe(false);
  expect(applied.text).toStartWith("op-1 area → surface: plików 2, zmian 3");
  expect(space.read("pkg/shapes.py")).toBe(SHAPES.replace("def area", "def surface"));
  expect(space.read("pkg/use.py")).toBe(USE.replaceAll("area", "surface"));
  expect(space.read("README.md")).toBe("Funkcja area liczy pole.\n");
});

const MATH = "export function total(values: number[]): number {\n  return values.reduce((sum, value) => sum + value, 0);\n}\n";
const APP = 'import { total } from "./math";\n\n// total liczy sumę\nexport const label = "total";\nexport const result: number = total([1, 2]);\n';
const TYPESCRIPT = { "package.json": '{ "name": "sample", "private": true }\n', "tsconfig.json": '{ "compilerOptions": { "strict": true, "module": "esnext", "moduleResolution": "bundler", "noEmit": true }, "include": ["src"] }\n', "src/math.ts": MATH, "src/app.ts": APP };

serverTest("typescript-language-server", "Lsp i CodeRename z rzeczywistym serwerem TypeScript w projekcie bez zależności typescript", async () => {
  const space = workspace(TYPESCRIPT);
  const definition = await space.call("Lsp", { operation: "definition", file: "src/app.ts", line: 5, column: 32 });
  expect(definition.text).toBe("definicje: 1 (typescript-language-server)\nsrc/math.ts:1:17 export function total(values: number[]): number {");
  const references = await space.call("Lsp", { operation: "references", file: "src/math.ts", symbol: "total" });
  expect(references.text.split("\n")[0]).toBe("odwołania do total: 3 w 2 plikach; definicja 1, import 1, użycie 1 (typescript-language-server)");
  const preview = await space.call("CodeRename", { file: "src/math.ts", symbol: "total", new_name: "sumAll", analysis: "semantic" });
  expect(preview.text).toStartWith("PODGLĄD plan-1: total → sumAll, plików 2, zmian 3 (serwer języka: typescript-language-server)");
  const applied = await space.call("CodeRename", { action: "apply", plan_id: planId(preview) });
  expect(applied.isError).toBe(false);
  expect(space.read("src/math.ts")).toBe(MATH.replace("function total", "function sumAll"));
  expect(space.read("src/app.ts")).toBe('import { sumAll } from "./math";\n\n// total liczy sumę\nexport const label = "total";\nexport const result: number = sumAll([1, 2]);\n');
});

const GO_MAIN = 'package main\n\nimport "fmt"\n\nfunc main() {\n\tfmt.Println(Double(2))\n}\n';
const GO_UTIL = "package main\n\n// Double podwaja wartość.\nfunc Double(value int) int {\n\treturn value * 2\n}\n";

serverTest("gopls", "Lsp z rzeczywistym serwerem gopls: definicja i odwołania", async () => {
  const space = workspace({ "go.mod": "module sample\n\ngo 1.21\n", "main.go": GO_MAIN, "util.go": GO_UTIL });
  const definition = await space.call("Lsp", { operation: "definition", file: "main.go", line: 6, column: 14 });
  expect(definition.text).toBe("definicje: 1 (gopls)\nutil.go:4:6 func Double(value int) int {");
  const references = await space.call("Lsp", { operation: "references", file: "util.go", symbol: "Double" });
  expect(references.text.split("\n")[0]).toBe("odwołania do Double: 2 w 2 plikach; definicja 1, użycie 1 (gopls)");
});

const C_SOURCE = "int twice(int value) {\n  return value * 2;\n}\n\nint main(void) {\n  return twice(2);\n}\n";

serverTest("clangd", "Lsp z rzeczywistym serwerem clangd: definicja i symbole pliku", async () => {
  const space = workspace({ "compile_commands.json": "[]\n", "main.c": C_SOURCE });
  const definition = await space.call("Lsp", { operation: "definition", file: "main.c", line: 6, column: 10 });
  expect(definition.text).toBe("definicje: 1 (clangd)\nmain.c:1:5 int twice(int value) {");
  const symbols = await space.call("Lsp", { operation: "document_symbols", file: "main.c" });
  expect(symbols.text.split("\n")[0]).toBe("symbole: 2 (clangd) w main.c");
});

const RUST_SOURCE = "fn twice(value: i32) -> i32 {\n    value * 2\n}\n\nfn main() {\n    println!(\"{}\", twice(2));\n}\n";

serverTest("rust-analyzer", "Lsp z rzeczywistym serwerem rust-analyzer: definicja", async () => {
  const space = workspace({ "Cargo.toml": '[package]\nname = "sample"\nversion = "0.1.0"\nedition = "2021"\n', "src/main.rs": RUST_SOURCE });
  const definition = await space.call("Lsp", { operation: "definition", file: "src/main.rs", line: 6, column: 20 });
  expect(definition.text).toBe("definicje: 1 (rust-analyzer)\nsrc/main.rs:1:4 fn twice(value: i32) -> i32 {");
});
