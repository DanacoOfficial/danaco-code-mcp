// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import type { ToolDefinition } from "../../core/index.ts";
import { createHarness } from "../../core/testing.ts";
import type { TestHarness } from "../../core/testing.ts";
import { tools } from "../index.ts";

/** Zdarzenie wyniku w zakresie używanym przez testy. */
interface Outcome {
  text: string;
  isError: boolean;
  omitted: number;
  resultPath: string;
  data: Record<string, unknown>;
}

interface Bench {
  root: string;
  harness: TestHarness;
  call(tool: string, input: Record<string, unknown>): Promise<Outcome>;
  write(relative: string, content: string | Uint8Array): string;
  close(): Promise<void>;
}

const APP_SOURCE = [
  "// Moduł przykładowy.",
  'import { helper } from "./util";',
  "",
  "",
  "",
  "const LIMIT = 10;",
  "",
  "/** Liczy sumę. */",
  "export function total(values: number[]): number {",
  "  // total w komentarzu",
  '  const label = "total w napisie";',
  "  return values.reduce((sum, value) => sum + value, 0) + label.length;",
  "}",
  "",
  "export class Basket {",
  "  items: number[] = [];",
  "",
  "  add(value: number): void {",
  "    this.items.push(value);",
  "  }",
  "",
  "  sum(): number {",
  "    return total(this.items);",
  "  }",
  "}",
  "",
].join("\n");

const PYTHON_SOURCE = ["import os", "", "", "def helper(name):", '    """Zwraca powitanie."""', '    return "hej " + name', "", "", "class Greeter:", "    def greet(self, name):", "        return helper(name)", ""].join("\n");

const GUIDE = ["# Przewodnik", "", "Wstęp do przewodnika.", "", "## Instalacja", "", "Krok pierwszy.", "Krok drugi.", "", "## Użycie", "", "Wywołaj total.", ""].join("\n");

const YAML = ["name: demo", "server:", "  host: localhost", "  port: 8080", "features:", "  - alpha", "  - beta", ""].join("\n");

const TOML = ['title = "demo"', "", "[server]", 'host = "localhost"', "port = 8080", "", "[client]", "retries = 3", ""].join("\n");

const NOTEBOOK = JSON.stringify({
  nbformat: 4,
  cells: [
    { cell_type: "markdown", id: "intro", source: ["# Analiza\n", "Opis."] },
    { cell_type: "code", id: "calc", source: "x = 1\nprint(x)", outputs: [{ output_type: "stream", text: ["1\n", "2\n", "3\n", "4\n", "5\n"] }] },
    { cell_type: "code", id: "fail", source: ["raise ValueError()"], outputs: [{ output_type: "error", ename: "ValueError", evalue: "zła wartość" }, { output_type: "display_data", data: { "image/png": "AAAA" } }, { output_type: "execute_result", data: { "text/plain": ["42"] } }] },
  ],
});

/** Plik TypeScript z wieloma funkcjami, dłuższy niż domyślny limit znaków wyniku. */
function bigSource(functions: number): string {
  const lines: string[] = ["// Duży plik."];
  for (let index = 0; index < functions; index += 1) lines.push("", "export function step" + String(index) + "(input: number): number {", "  const doubled = input * 2;", "  return doubled + " + String(index) + ";", "}");
  return lines.join("\n") + "\n";
}

/** Minimalny obraz PNG o podanych wymiarach (sam nagłówek IHDR). */
function pngBytes(width: number, height: number): Uint8Array {
  const data = new Uint8Array(33);
  data.set([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 0, 0, 0, 13, 0x49, 0x48, 0x44, 0x52]);
  const view = new DataView(data.buffer);
  view.setUint32(16, width);
  view.setUint32(20, height);
  return data;
}

/** Jednostronicowy PDF z podanym tekstem. */
function pdfBytes(text: string): string {
  const stream = "BT /F1 12 Tf 72 720 Td (" + text + ") Tj ET";
  const objects = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
    "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
    "<< /Length " + String(stream.length) + " >>\nstream\n" + stream + "\nendstream",
    "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
  ];
  let body = "%PDF-1.4\n";
  const offsets: number[] = [];
  objects.forEach((object, index) => {
    offsets.push(body.length);
    body += String(index + 1) + " 0 obj\n" + object + "\nendobj\n";
  });
  const start = body.length;
  body += "xref\n0 6\n0000000000 65535 f \n" + offsets.map((offset) => String(offset).padStart(10, "0") + " 00000 n \n").join("");
  return body + "trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n" + String(start) + "\n%%EOF\n";
}

const FIXTURE: Readonly<Record<string, string>> = {
  "src/app.ts": APP_SOURCE,
  "src/util.py": PYTHON_SOURCE,
  "src/big.ts": bigSource(80),
  "docs/guide.md": GUIDE,
  "config.yaml": YAML,
  "config.toml": TOML,
  "package.json": JSON.stringify({ name: "demo", scripts: { test: "bun test", build: "tsc" }, list: [1, { deep: true }] }, null, 2) + "\n",
  "analysis.ipynb": NOTEBOOK,
  "notes.txt": "pierwszy\r\ndrugi\r\ntrzeci\r\n",
  "tests/app.test.ts": 'import { total } from "../src/app";\ntest("total", () => total([1]));\n',
  "node_modules/dep/index.js": "module.exports = function total() {};\n",
  ".hidden/inner.txt": "ukryty total\n",
  ".env": "TOKEN=wartosc-tajna-1234567890\n",
};

/** Tworzy drzewo plików testowych w `$TMPDIR` i wykonawcę z narzędziami programu. */
function createBench(env: Record<string, string> = {}, toolset: readonly ToolDefinition[] = tools): Bench {
  const root = mkdtempSync(join(process.env["TMPDIR"] ?? tmpdir(), "danaco-native-tree-"));
  const write = (relative: string, content: string | Uint8Array): string => {
    const path = join(root, relative);
    mkdirSync(dirname(path), { recursive: true });
    writeFileSync(path, content);
    return path;
  };
  for (const [relative, content] of Object.entries(FIXTURE)) write(relative, content);
  write("logo.png", pngBytes(640, 480));
  const harness = createHarness(toolset, { program: "files", env, overrides: { cwd: root } });
  return {
    root,
    harness,
    write,
    async call(tool, input) {
      const receipt = harness.executor.submit(tool, input);
      if (!receipt.accepted || receipt.id === null) return { text: receipt.text, isError: true, omitted: 0, resultPath: "", data: {} };
      const event = (await harness.channel.result(receipt.id)) as unknown as Outcome;
      return { text: event.text, isError: event.isError, omitted: event.omitted, resultPath: event.resultPath, data: (event.data ?? {}) as Record<string, unknown> };
    },
    async close() {
      await harness.executor.shutdown();
      harness.cleanup();
      rmSync(root, { recursive: true, force: true });
    },
  };
}

export { createBench, bigSource, pngBytes, pdfBytes, APP_SOURCE };
export type { Bench, Outcome };
