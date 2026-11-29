// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, describe, expect, test } from "bun:test";
import { existsSync, readFileSync, rmSync } from "node:fs";
import { dirname, join } from "node:path";
import { checkHeaders, checkNames, discoverTools } from "../../core/index.ts";
import { tools } from "../index.ts";
import { fakeProgram, makeBench, makeProject } from "./helpers.ts";
import type { Bench, Project } from "./helpers.ts";

const COMPLEX = "export function trudna(a: number): number {\n" + "  if (a > 0) { a += 1; }\n".repeat(16) + "  return a;\n}\n";
const TSCONFIG = JSON.stringify({ compilerOptions: { strict: true, noEmit: true, target: "ESNext", module: "ESNext", moduleResolution: "bundler" }, include: ["src/*.ts"] });

let bench: Bench | null = null;
let project: Project | null = null;
const directories: string[] = [];

function setup(files: Record<string, string>, options: { git?: boolean; env?: Record<string, string> } = {}): { bench: Bench; project: Project } {
  project = makeProject(files, { git: options.git ?? false });
  bench = makeBench(project.dir, options.env === undefined ? {} : { env: options.env });
  return { bench, project };
}

afterEach(async () => {
  await bench?.close();
  project?.remove();
  bench = null;
  project = null;
  for (const directory of directories.splice(0)) rmSync(directory, { recursive: true, force: true });
});

describe("CodeAnalyze check", () => {
  test("łączy kontrolę typów, formatowanie, złożoność i duplikację w jeden werdykt", async () => {
    const block = Array.from({ length: 10 }, (_item, index) => "  suma += wartość * " + String(index + 2) + ";").join("\n");
    const { bench } = setup({
      "tsconfig.json": TSCONFIG,
      ".prettierrc": "{}",
      "src/typy.ts": 'export const liczba: number = "tekst";\n',
      "src/trudna.ts": COMPLEX,
      "src/brzydki.ts": "export const  a = {x:1,\n y:2}\n",
      "src/kopia1.ts": "export function pierwsza(wartość: number): number {\n  let suma = 0;\n" + block + "\n  return suma;\n}\n",
      "src/kopia2.ts": "export function druga(wartość: number): number {\n  let suma = 0;\n" + block + "\n  return suma + 1;\n}\n",
    });
    const event = await bench.call("CodeAnalyze", { max_findings: 30 });
    expect(event.isError).toBe(true);
    const lines = event.text.split("\n");
    expect(lines[0]).toMatch(/^FAIL an-\d+: błędy 3, ostrzeżenia \d+, informacje 0 \| pliki 7 \| typy tsc 1, format prettier \d+, złożoność max 17 \(próg 15, funkcji 3\), duplikacja [0-9.]+% \(próg 5\) \| [0-9.]+s \| odcisk [0-9a-f]{16}$/);
    expect(lines[1]).toBe("E src/typy.ts:1:14 [tsc TS2322] Type 'string' is not assignable to type 'number'.");
    expect(event.text).toContain("E src/trudna.ts:1 [builtin complexity] trudna: złożoność cyklomatyczna 17 > 15");
    expect(event.text).toMatch(/E \(projekt\) \[builtin duplication-total\] duplikacja [0-9.]+% > 5%/);
    expect(event.text).toContain("W src/brzydki.ts [prettier] plik wymaga formatowania");
    expect(event.text).toMatch(/W src\/kopia2\.ts:2 \[builtin duplication\] powtórzony blok 1[0-9] wierszy kodu; pierwowzór src\/kopia1\.ts:2-1[0-9]/);
    expect(event.text).toContain("uwaga: lint: projekt nie ma skonfigurowanego narzędzia");
    const errorsFirst = lines.slice(1).map((line) => line.charAt(0)).filter((mark) => mark === "E" || mark === "W").join("");
    expect(errorsFirst).toMatch(/^E+W+$/);

    const shown = await bench.call("CodeAnalyze", { action: "show", check: "types", min_severity: "error" });
    expect(shown.text.split("\n")).toHaveLength(3);
    const paged = await bench.call("CodeAnalyze", { action: "show", max_findings: 1, offset: 1, min_severity: "error" });
    expect(paged.text).toMatch(/\+1 dalszych: CodeAnalyze action=show analysis_id=an-\d+ offset=2/);
    const byFile = await bench.call("CodeAnalyze", { action: "show", file: "brzydki" });
    expect(byFile.text).toContain("src/brzydki.ts");
    expect(byFile.text).not.toContain("src/typy.ts");
    expect((await bench.call("CodeAnalyze", { action: "show", analysis_id: "an-999" })).text).toContain("ERR not_found");
  });

  test("zakres paths i wybrane kontrole; próg polityki nie daje się poluzować", async () => {
    const { bench } = setup({ "tsconfig.json": TSCONFIG, "src/typy.ts": 'export const liczba: number = "tekst";\n', "src/trudna.ts": COMPLEX, "src/dobry.ts": "export const a = 1;\n" });
    const scoped = await bench.call("CodeAnalyze", { paths: ["src/dobry.ts"] });
    expect(scoped.text).toMatch(/^PASS an-\d+: błędy 0, ostrzeżenia 0, informacje 0 \| pliki 1 \(zakres częściowy\)/);
    const only = await bench.call("CodeAnalyze", { checks: ["complexity"], complexity_max: 10 });
    expect(only.text).toMatch(/^FAIL an-\d+: błędy 1,.*złożoność max 17 \(próg 10, funkcji 1\)/);
    expect(only.text).not.toContain("tsc");
    expect((await bench.call("CodeAnalyze", { complexity_max: 40 })).text).toContain("ERR policy_violation");
    const listed = await bench.call("CodeAnalyze", { action: "tools" });
    expect(listed.text).toMatch(/^pliki 4\ntypes: tsc \| .*tsc --noEmit -p tsconfig\.json --pretty false\ncomplexity, duplication: kontrole wbudowane$/);
  });

  test("changed_only analizuje pliki zmienione względem rewizji; fail_on zaostrza werdykt", async () => {
    const { bench, project } = setup({ "a.py": "import os\n\nprint(os.name)\n", "b.py": "x = 1\n" }, { git: true });
    project.write("c.py", "import sys\nx = [1,\n     2]\n");
    const event = await bench.call("CodeAnalyze", { changed_only: true, checks: ["lint", "format"] });
    expect(event.text).toMatch(/^FAIL an-\d+: błędy 1, ostrzeżenia \d+, informacje 0 \| pliki 1 \(zakres częściowy\) \| lint ruff \d+, format ruff 1/);
    expect(event.text).toContain("E c.py:1:8 [ruff F401]");
    expect(event.text).toContain("W c.py [ruff] plik wymaga formatowania");
    expect(event.text).not.toContain("a.py");
    const strict = await bench.call("CodeAnalyze", { paths: ["c.py"], checks: ["format"], fail_on: "warning" });
    expect(strict.text).toMatch(/^FAIL an-\d+: błędy 0, ostrzeżenia 1/);
    const lenient = await bench.call("CodeAnalyze", { paths: ["c.py"], checks: ["format"] });
    expect(lenient.text).toMatch(/^PASS an-\d+: błędy 0, ostrzeżenia 1/);
    const clean = await bench.call("CodeAnalyze", { paths: ["b.py"], changed_only: true });
    expect(clean.text).toMatch(/^PASS an-\d+: błędy 0, ostrzeżenia 0, informacje 0 \| pliki 0/);
  });

  test("zgłasza brak programu i awarię narzędzia bez ustaleń", async () => {
    const bin = fakeProgram("ruff", "echo awaria >&2; exit 2");
    directories.push(bin);
    const { bench } = setup({ "a.py": "x = 1\n", "mypy.ini": "[mypy]\n" }, { env: { PATH: bin + ":/usr/bin:/bin", DANACO_TOOLS_VERIFY_ANALYZE_FAIL_ON: "warning" } });
    const event = await bench.call("CodeAnalyze", { checks: ["lint", "types", "format"], changed_only: true });
    expect(event.text).toMatch(/^PASS an-/);
    expect(event.text).toContain("uwaga: types: brak programu mypy");
    expect(event.text).toMatch(/uwaga: ruff: kod 2 bez ustaleń \| .*\.stderr/);
    expect(event.text).toContain("uwaga: changed_only: katalog nie jest repozytorium git");
    expect(event.text).toContain("uwaga: types: projekt nie ma skonfigurowanego narzędzia");
  });

  test("programy projektu piszą do własnego TMPDIR ławki usuwanego przy jej zamknięciu", async () => {
    const bin = fakeProgram("ruff", 'mkdir -p "$TMPDIR/node-compile-cache"; exit 0');
    directories.push(bin);
    const opened = setup({ "a.py": "x = 1\n" }, { env: { PATH: bin + ":/usr/bin:/bin" } });
    const scratch = opened.bench.harness.env["TMPDIR"] ?? "";
    expect(scratch).not.toBe(process.env["TMPDIR"] ?? "");
    expect((await opened.bench.call("CodeAnalyze", { checks: ["lint"] })).text).toMatch(/^PASS an-/);
    expect(existsSync(join(scratch, "node-compile-cache"))).toBe(true);
    await opened.bench.close();
    bench = null;
    expect(existsSync(scratch)).toBe(false);
  });
});

describe("CodeAnalyze format", () => {
  test("podgląd z planem, wykonanie z migawką, plan nieważny po zmianie pliku", async () => {
    const { bench, project } = setup({ ".prettierrc": "{}", "src/a.ts": "export const  a = {x:1,\n y:2}\n", "src/b.ts": "export const b = 1;\n", "c.py": "x = [1,\n     2]\n" });
    const preview = await bench.call("CodeAnalyze", { action: "format", paths: ["src", "c.py"] });
    expect(preview.isError).toBe(false);
    expect(preview.text).toMatch(/^PODGLĄD plan-\d+: do sformatowania plików 2 \(prettier 1, ruff 1\), \+2 −4\nsrc\/a\.ts \+1 −2\nc\.py \+1 −2\npróbka różnic:\n/);
    expect(preview.text).toContain("+export const a = { x: 1, y: 2 };");
    const planId = (preview.data as { plan_id: string }).plan_id;
    expect(preview.text.endsWith("wykonanie: CodeAnalyze action=format plan_id=" + planId)).toBe(true);
    expect(readFileSync(project.dir + "/src/a.ts", "utf8")).toContain("const  a");

    const applied = await bench.call("CodeAnalyze", { action: "format", plan_id: planId });
    expect(applied.text).toMatch(/^op-\d+ sformatowano plików 2 \(prettier 1, ruff 1\), \+2 −4 \| cofnięcie: Undo action=operation operation_id=op-\d+$/);
    expect(readFileSync(project.dir + "/src/a.ts", "utf8")).toBe("export const a = { x: 1, y: 2 };\n");
    expect(readFileSync(project.dir + "/c.py", "utf8")).toBe("x = [1, 2]\n");
    expect((await bench.call("CodeAnalyze", { action: "format", plan_id: planId })).text).toContain("ERR plan_used");
    const again = await bench.call("CodeAnalyze", { action: "format", paths: ["src", "c.py"] });
    expect(again.text).toBe("bez zmian: formatowanie zgodne w 3 plikach");

    project.write("src/b.ts", "export const  b = 1\n");
    const second = await bench.call("CodeAnalyze", { action: "format", paths: ["src"], sample_lines: 3 });
    const secondPlan = (second.data as { plan_id: string }).plan_id;
    project.write("src/b.ts", "export const  b = 2\n");
    expect((await bench.call("CodeAnalyze", { action: "format", plan_id: secondPlan })).text).toContain("ERR plan_stale");
    expect(readFileSync(project.dir + "/src/b.ts", "utf8")).toBe("export const  b = 2\n");
  });

  test("brak narzędzia formatującego, awaria formatowania i brak zgody na zapis", async () => {
    const empty = setup({ "a.txt": "x\n" });
    expect((await empty.bench.call("CodeAnalyze", { action: "format" })).text).toContain("brak narzędzia formatującego w projekcie");
    await empty.bench.close();
    empty.project.remove();

    const bin = fakeProgram("ruff", 'if [ "$2" = "--check" ]; then echo "Would reformat: a.py"; exit 1; fi; echo "nie umiem" >&2; exit 2');
    directories.push(bin);
    const broken = setup({ "a.py": "x = 1\n" }, { env: { PATH: bin + ":/usr/bin:/bin" } });
    expect((await broken.bench.call("CodeAnalyze", { action: "format" })).text).toContain("ERR format_failed: ruff nie sformatował a.py: nie umiem");
    await broken.bench.close();
    broken.project.remove();

    project = makeProject({ "c.py": "x = [1,\n     2]\n" });
    bench = makeBench(project.dir, { overrides: { permission: async (request) => ({ behavior: request.sideEffects === "write" ? "deny" : "allow" }) } });
    const preview = await bench.call("CodeAnalyze", { action: "format" });
    const denied = await bench.call("CodeAnalyze", { action: "format", plan_id: (preview.data as { plan_id: string }).plan_id });
    expect(denied.text).toContain("ERR permission_denied");
    expect(readFileSync(project.dir + "/c.py", "utf8")).toBe("x = [1,\n     2]\n");
  });

  test("formatowanie psujące składnię jest odrzucane przed zapisem", async () => {
    const bin = fakeProgram("ruff", 'if [ "$2" = "--check" ]; then echo "Would reformat: a.py"; exit 1; fi; cat >/dev/null; printf "def f(:\\n"');
    directories.push(bin);
    const { bench, project } = setup({ "a.py": "def f():\n    return 1\n" }, { env: { PATH: bin + ":" + String(process.env["PATH"]) } });
    const preview = await bench.call("CodeAnalyze", { action: "format" });
    expect(preview.text).toMatch(/^PODGLĄD plan-/);
    const applied = await bench.call("CodeAnalyze", { action: "format", plan_id: (preview.data as { plan_id: string }).plan_id });
    expect(applied.text).toContain("ERR format_rejected");
    expect(applied.text).toContain("żaden plik nie został zmieniony");
    expect(readFileSync(project.dir + "/a.py", "utf8")).toBe("def f():\n    return 1\n");
  });
});

describe("kontrakt programu verify", () => {
  const native = join(dirname(import.meta.dir), "..");

  test("nazwy, parametry i opisy narzędzi przechodzą kontrolę rdzenia", () => {
    expect(tools.map((tool) => tool.name)).toEqual(["TestRun", "TestGate", "EvidenceRecord", "EvidenceVerify", "CodeAnalyze"]);
    expect(checkNames({ verify: tools })).toEqual([]);
    for (const tool of tools) {
      const text = JSON.stringify(tool.inputSchema);
      expect(text).not.toMatch(/wait_s|wait_for|run_in_background|foreground/);
      expect(tool.description).not.toMatch(/sprawdzaj|odpytuj|poczekaj/i);
    }
  });

  test("pliki kodu mają nagłówek, a katalog ma licencję i manifest wymieniające każde narzędzie", async () => {
    expect(checkHeaders(join(native, "verify"))).toEqual([]);
    const located = (await discoverTools(native)).located.filter((item) => item.program === "verify");
    expect(located.map((item) => item.tool.name).sort()).toEqual(["CodeAnalyze", "EvidenceRecord", "EvidenceVerify", "TestGate", "TestRun"]);
    const license = readFileSync(join(native, "verify", "LICENSE"), "utf8");
    expect(license.split("\n")[0]).toBe("Narzędzia objęte tym plikiem licencji: CodeAnalyze, EvidenceRecord, EvidenceVerify, TestGate, TestRun");
    expect(license.slice(license.indexOf("\n") + 1)).toBe(readFileSync(join(native, "LICENSE"), "utf8"));
    const manifest = readFileSync(join(native, "verify", "PROGRAM.md"), "utf8");
    for (const tool of tools) expect(manifest).toContain("`" + tool.name + "`");
    expect(manifest).toContain("native/verify/LICENSE");
  });
});
