// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { existsSync, readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import type { EnvSource } from "../core/index.ts";
import { commandLineArgv, findProgram, readJson } from "./common.ts";

const FRAMEWORKS = ["bun", "vitest", "jest", "npm", "pytest", "go", "cargo", "custom"] as const;

type FrameworkId = (typeof FRAMEWORKS)[number];
type CaseStatus = "pass" | "fail" | "skip";

interface TestCase {
  /** Klucz porównania między przebiegami: plik, grupa i nazwa. */
  id: string;
  name: string;
  group: string;
  file: string;
  status: CaseStatus;
  ms: number;
  message: string;
}

interface PlanRequest {
  framework: FrameworkId;
  dir: string;
  env: EnvSource;
  targets: string[];
  filter: string | null;
  bail: boolean;
  /** Przypadki do ponowienia; pusta tablica oznacza cały zakres. */
  only: TestCase[];
  /** Ścieżka pliku raportu w katalogu sesji. */
  report: string;
  /** Plik albo katalog raportu pokrycia w katalogu sesji; `null` wyłącza pomiar pokrycia. */
  coverage: string | null;
  command: string | null;
}

interface TestPlan {
  framework: FrameworkId;
  argv: string[];
  report: string | null;
  /** Plik raportu pokrycia, który powstanie po przebiegu. */
  coverageFile: string | null;
  notes: string[];
}

interface PackageManifest {
  scripts?: Record<string, string>;
  dependencies?: Record<string, string>;
  devDependencies?: Record<string, string>;
  jest?: unknown;
  prettier?: unknown;
}

function escapePattern(text: string): string {
  return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function namesPattern(cases: readonly TestCase[]): string {
  return "(?:" + [...new Set(cases.map((item) => escapePattern(item.name)))].join("|") + ")$";
}

function filesOf(cases: readonly TestCase[]): string[] {
  return [...new Set(cases.map((item) => item.file).filter((file) => file !== ""))];
}

function readPackage(dir: string): PackageManifest | null {
  return readJson<PackageManifest>(join(dir, "package.json"));
}

function hasAny(dir: string, names: readonly string[]): boolean {
  return names.some((name) => existsSync(join(dir, name)));
}

function nodeFrameworks(dir: string): FrameworkId[] {
  const manifest = readPackage(dir);
  const found: FrameworkId[] = [];
  const script = manifest?.scripts?.["test"] ?? "";
  const packages = { ...manifest?.dependencies, ...manifest?.devDependencies };
  if (hasAny(dir, ["bunfig.toml", "bun.lock", "bun.lockb"]) || /\bbun test\b/.test(script)) found.push("bun");
  if ("vitest" in packages || hasAny(dir, ["vitest.config.ts", "vitest.config.js", "vitest.config.mts"])) found.push("vitest");
  if ("jest" in packages || manifest?.jest !== undefined || hasAny(dir, ["jest.config.js", "jest.config.ts", "jest.config.mjs", "jest.config.cjs"])) found.push("jest");
  if (found.length === 0 && script !== "" && !/no test specified/.test(script)) found.push("npm");
  return found;
}

function hasPythonTests(dir: string): boolean {
  if (hasAny(dir, ["pytest.ini", "conftest.py", "tox.ini"])) return true;
  for (const name of ["pyproject.toml", "setup.cfg"]) {
    const path = join(dir, name);
    if (existsSync(path) && /\[tool[.:]pytest|\[pytest\]/.test(readFileSync(path, "utf8"))) return true;
  }
  for (const folder of [".", "tests", "test"]) {
    const path = join(dir, folder);
    if (existsSync(path) && readdirSync(path).some((name) => /^test_.*\.py$|_test\.py$/.test(name))) return true;
  }
  return false;
}

/** Frameworki testowe wykryte w katalogu projektu, w kolejności pierwszeństwa. */
function detectFrameworks(dir: string): FrameworkId[] {
  const found = nodeFrameworks(dir);
  if (hasPythonTests(dir)) found.push("pytest");
  if (existsSync(join(dir, "go.mod"))) found.push("go");
  if (existsSync(join(dir, "Cargo.toml"))) found.push("cargo");
  return found;
}

function bunPlan(request: PlanRequest): TestPlan {
  const argv = ["bun", "test", ...(request.only.length > 0 ? filesOf(request.only) : request.targets), "--reporter=junit", "--reporter-outfile=" + request.report];
  if (request.only.length > 0) argv.push("-t", namesPattern(request.only));
  else if (request.filter !== null) argv.push("-t", request.filter);
  if (request.bail) argv.push("--bail");
  if (request.coverage !== null) argv.push("--coverage", "--coverage-reporter=lcov", "--coverage-dir=" + request.coverage);
  return { framework: "bun", argv, report: request.report, coverageFile: request.coverage === null ? null : join(request.coverage, "lcov.info"), notes: [] };
}

function vitestPlan(request: PlanRequest): TestPlan {
  const program = findProgram(request.env, "vitest", request.dir) ?? "vitest";
  const argv = [program, "run", ...(request.only.length > 0 ? filesOf(request.only) : request.targets), "--reporter=junit", "--outputFile=" + request.report];
  if (request.only.length > 0) argv.push("-t", namesPattern(request.only));
  else if (request.filter !== null) argv.push("-t", request.filter);
  if (request.bail) argv.push("--bail=1");
  if (request.coverage !== null) argv.push("--coverage", "--coverage.reporter=lcov", "--coverage.reportsDirectory=" + request.coverage);
  return { framework: "vitest", argv, report: request.report, coverageFile: request.coverage === null ? null : join(request.coverage, "lcov.info"), notes: [] };
}

function jestPlan(request: PlanRequest): TestPlan {
  const program = findProgram(request.env, "jest", request.dir) ?? "jest";
  const argv = [program, ...(request.only.length > 0 ? filesOf(request.only) : request.targets), "--json", "--outputFile=" + request.report];
  if (request.only.length > 0) argv.push("-t", namesPattern(request.only));
  else if (request.filter !== null) argv.push("-t", request.filter);
  if (request.bail) argv.push("--bail");
  if (request.coverage !== null) argv.push("--coverage", "--coverageReporters=lcov", "--coverageDirectory=" + request.coverage);
  return { framework: "jest", argv, report: request.report, coverageFile: request.coverage === null ? null : join(request.coverage, "lcov.info"), notes: [] };
}

function pytestPlan(request: PlanRequest): TestPlan {
  const base = findProgram(request.env, "pytest") === null ? ["python3", "-m", "pytest"] : ["pytest"];
  const targets = request.only.length > 0 ? request.only.map(pytestNode) : request.targets;
  const argv = [...base, "-q", "--junitxml=" + request.report, "-o", "junit_family=xunit2", ...targets];
  if (request.only.length === 0 && request.filter !== null) argv.push("-k", request.filter);
  if (request.bail) argv.push("-x");
  if (request.coverage !== null) argv.push("--cov=.", "--cov-report=lcov:" + request.coverage);
  return { framework: "pytest", argv, report: request.report, coverageFile: request.coverage, notes: [] };
}

/** Identyfikator węzła pytest odtworzony z pliku, klas i nazwy przypadku. */
function pytestNode(item: TestCase): string {
  const classes = item.group === "" ? [] : item.group.split(".");
  return [item.file, ...classes, item.name].join("::");
}

function goPlan(request: PlanRequest): TestPlan {
  const only = request.only;
  const packages = only.length > 0 ? [...new Set(only.map((item) => item.file))] : request.targets.length > 0 ? request.targets : ["./..."];
  const argv = ["go", "test", "-json"];
  if (only.length > 0) argv.push("-run", "^(" + [...new Set(only.map((item) => escapePattern(item.name.split("/")[0] ?? item.name)))].join("|") + ")$");
  else if (request.filter !== null) argv.push("-run", request.filter);
  if (request.bail) argv.push("-failfast");
  if (request.coverage !== null) argv.push("-coverprofile=" + request.coverage);
  return { framework: "go", argv: [...argv, ...packages], report: null, coverageFile: request.coverage, notes: [] };
}

function cargoPlan(request: PlanRequest): TestPlan {
  if (request.coverage !== null)
    return { framework: "cargo", argv: ["cargo", "llvm-cov", "--lcov", "--output-path", request.coverage], report: null, coverageFile: request.coverage, notes: [] };
  const argv = ["cargo", "test", ...request.targets];
  if (request.only.length > 0) argv.push("--", ...request.only.map((item) => item.name), "--exact");
  else if (request.filter !== null) argv.push(request.filter);
  return { framework: "cargo", argv, report: null, coverageFile: null, notes: request.bail ? ["cargo przerywa po pierwszym nieudanym celu samoczynnie"] : [] };
}

function plainPlan(request: PlanRequest): TestPlan {
  const notes: string[] = [];
  if (request.only.length > 0) notes.push("ten framework nie wybiera pojedynczych testów: ponowiono cały zakres");
  if (request.coverage !== null) notes.push("pomiar pokrycia niedostępny dla tego frameworka: podaj coverage_file");
  if (request.framework === "custom") return { framework: "custom", argv: commandLineArgv(request.command ?? "true"), report: null, coverageFile: null, notes };
  const argv = ["npm", "test", "--silent"];
  if (request.targets.length > 0) argv.push("--", ...request.targets);
  return { framework: "npm", argv, report: null, coverageFile: null, notes };
}

const PLANNERS: Record<FrameworkId, (request: PlanRequest) => TestPlan> = {
  bun: bunPlan,
  vitest: vitestPlan,
  jest: jestPlan,
  npm: plainPlan,
  pytest: pytestPlan,
  go: goPlan,
  cargo: cargoPlan,
  custom: plainPlan,
};

/** Buduje wiersz poleceń frameworka z raportem maszynowym zapisywanym w katalogu sesji. */
function buildPlan(request: PlanRequest): TestPlan {
  return PLANNERS[request.framework](request);
}

function decodeXml(text: string): string {
  return text
    .replace(/<!\[CDATA\[([\s\S]*?)\]\]>/g, "$1")
    .replace(/&#x([0-9a-fA-F]+);/g, (_match, code: string) => String.fromCodePoint(Number.parseInt(code, 16)))
    .replace(/&#([0-9]+);/g, (_match, code: string) => String.fromCodePoint(Number(code)))
    .replace(/&lt;/g, "<")
    .replace(/&gt;/g, ">")
    .replace(/&quot;/g, '"')
    .replace(/&apos;/g, "'")
    .replace(/&amp;/g, "&");
}

function attributes(text: string): Record<string, string> {
  const found: Record<string, string> = {};
  for (const match of text.matchAll(/([\w:.-]+)\s*=\s*(?:"([^"]*)"|'([^']*)')/g)) found[match[1] as string] = decodeXml(match[2] ?? match[3] ?? "");
  return found;
}

function uniqueId(base: string, used: Map<string, number>): string {
  const count = (used.get(base) ?? 0) + 1;
  used.set(base, count);
  return count === 1 ? base : base + "#" + String(count);
}

/** Plik testu pytest z nazwy klasy JUnit: najdłuższy przedrostek będący modułem na dysku. */
function pytestLocation(dir: string, classname: string): { file: string; group: string } {
  const parts = classname.split(".");
  for (let length = parts.length; length > 0; length -= 1) {
    const file = parts.slice(0, length).join("/") + ".py";
    if (existsSync(join(dir, file))) return { file, group: parts.slice(length).join(".") };
  }
  return { file: "", group: classname };
}

const JUNIT_TAG = /<(\/?)(testsuite|testcase|failure|error|skipped)\b((?:\s+[\w:.-]+\s*=\s*(?:"[^"]*"|'[^']*'))*)\s*(\/?)>/g;

/** Czyta raport JUnit XML (bun, pytest, vitest); `dir` służy do odtworzenia plików pytest. */
function parseJunit(xml: string, dir: string | null = null): TestCase[] {
  const cases: TestCase[] = [];
  const used = new Map<string, number>();
  const suiteFiles: string[] = [];
  let current: TestCase | null = null;
  const finish = (): void => {
    if (current === null) return;
    current.id = uniqueId([current.file, current.group, current.name].join("::"), used);
    cases.push(current);
    current = null;
  };
  for (const match of xml.matchAll(JUNIT_TAG)) {
    const closing = match[1] === "/";
    const tag = match[2] as string;
    const fields = attributes(match[3] ?? "");
    const selfClosing = match[4] === "/";
    if (tag === "testsuite") {
      if (closing) suiteFiles.pop();
      else if (!selfClosing) suiteFiles.push(fields["file"] ?? suiteFiles[suiteFiles.length - 1] ?? "");
    } else if (tag === "testcase") {
      if (closing) finish();
      else {
        finish();
        current = junitCase(fields, suiteFiles[suiteFiles.length - 1] ?? "", dir);
        if (selfClosing) finish();
      }
    } else if (current !== null && !closing) markCase(current, tag, fields, selfClosing ? "" : bodyAfter(xml, match, tag));
  }
  finish();
  return cases;
}

function junitCase(fields: Record<string, string>, suiteFile: string, dir: string | null): TestCase {
  const classname = fields["classname"] ?? "";
  let file = fields["file"] ?? suiteFile;
  let group = classname;
  if (file === "" && dir !== null && classname !== "") ({ file, group } = pytestLocation(dir, classname));
  return { id: "", name: fields["name"] ?? "", group, file, status: "pass", ms: Math.round(Number(fields["time"] ?? "0") * 1000 * 100) / 100, message: "" };
}

function bodyAfter(xml: string, match: RegExpMatchArray, tag: string): string {
  const from = (match.index ?? 0) + match[0].length;
  const to = xml.indexOf("</" + tag + ">", from);
  return to < 0 ? "" : decodeXml(xml.slice(from, to));
}

function markCase(current: TestCase, tag: string, fields: Record<string, string>, body: string): void {
  if (tag === "skipped") {
    if (current.status === "pass") current.status = "skip";
    return;
  }
  current.status = "fail";
  const text = body.trim() !== "" ? body.trim() : (fields["message"] ?? fields["type"] ?? "").trim();
  if (current.message === "") current.message = text;
}

interface GoEvent {
  Action?: string;
  Package?: string;
  Test?: string;
  Elapsed?: number;
  Output?: string;
}

/** Czyta strumień `go test -json`; przypadki nadrzędne podtestów są pomijane. */
function parseGoJson(text: string): TestCase[] {
  const outputs = new Map<string, string[]>();
  const cases = new Map<string, TestCase>();
  for (const line of text.split("\n")) {
    if (!line.startsWith("{")) continue;
    let event: GoEvent;
    try {
      event = JSON.parse(line) as GoEvent;
    } catch {
      continue;
    }
    const key = (event.Package ?? "") + "::" + (event.Test ?? "");
    if (event.Action === "output" && event.Output !== undefined) outputs.set(key, [...(outputs.get(key) ?? []), event.Output]);
    const status = event.Action === "pass" ? "pass" : event.Action === "fail" ? "fail" : event.Action === "skip" ? "skip" : null;
    if (status === null || (event.Test === undefined && status !== "fail")) continue;
    const message = status === "fail" ? (outputs.get(key) ?? []).join("").trim() : "";
    cases.set(key, { id: key, name: event.Test ?? "(pakiet)", group: "", file: event.Package ?? "", status, ms: Math.round((event.Elapsed ?? 0) * 1000), message });
  }
  const all = [...cases.values()];
  const failedTests = new Set(all.filter((item) => item.status === "fail" && item.name !== "(pakiet)").map((item) => item.file));
  return all.filter((item) => {
    if (item.name === "(pakiet)") return !failedTests.has(item.file);
    return !all.some((other) => other.file === item.file && other.name.startsWith(item.name + "/"));
  });
}

/** Czyta tekstowe wyjście `cargo test`. */
function parseCargo(text: string): TestCase[] {
  const cases: TestCase[] = [];
  const used = new Map<string, number>();
  const blocks = new Map<string, string>();
  for (const match of text.matchAll(/^---- (\S+) stdout ----\n([\s\S]*?)(?=^---- |^failures:|^test result:)/gm)) blocks.set(match[1] as string, (match[2] ?? "").trim());
  for (const match of text.matchAll(/^test (\S+)(?: - [^\n]*?)? \.\.\. (ok|FAILED|ignored)/gm)) {
    const name = match[1] as string;
    const status: CaseStatus = match[2] === "ok" ? "pass" : match[2] === "FAILED" ? "fail" : "skip";
    cases.push({ id: uniqueId("::" + name, used), name, group: "", file: "", status, ms: 0, message: status === "fail" ? (blocks.get(name) ?? "") : "" });
  }
  return cases;
}

interface JestReport {
  testResults?: Array<{ name?: string; message?: string; assertionResults?: Array<{ fullName?: string; title?: string; ancestorTitles?: string[]; status?: string; duration?: number | null; failureMessages?: string[] }> }>;
}

/** Czyta raport `jest --json`. */
function parseJest(text: string, dir: string): TestCase[] {
  let report: JestReport;
  try {
    report = JSON.parse(text) as JestReport;
  } catch {
    return [];
  }
  const cases: TestCase[] = [];
  const used = new Map<string, number>();
  for (const suite of report.testResults ?? []) {
    const file = (suite.name ?? "").startsWith(dir + "/") ? (suite.name ?? "").slice(dir.length + 1) : (suite.name ?? "");
    const assertions = suite.assertionResults ?? [];
    if (assertions.length === 0 && (suite.message ?? "") !== "") cases.push({ id: uniqueId(file + "::::(plik)", used), name: "(plik)", group: "", file, status: "fail", ms: 0, message: suite.message ?? "" });
    for (const item of assertions) {
      const status: CaseStatus = item.status === "passed" ? "pass" : item.status === "failed" ? "fail" : "skip";
      const group = (item.ancestorTitles ?? []).join(" > ");
      const name = item.title ?? item.fullName ?? "";
      cases.push({ id: uniqueId([file, group, name].join("::"), used), name, group, file, status, ms: item.duration ?? 0, message: (item.failureMessages ?? []).join("\n").trim() });
    }
  }
  return cases;
}

/** Czyta wyjście tekstowe: TAP (`ok`, `not ok`) oraz wiersze `(pass)`, `(fail)`, `(skip)`. */
function parsePlain(text: string): TestCase[] {
  const cases: TestCase[] = [];
  const used = new Map<string, number>();
  const add = (name: string, status: CaseStatus, ms: number): void => {
    cases.push({ id: uniqueId("::" + name, used), name, group: "", file: "", status, ms, message: "" });
  };
  for (const line of text.split("\n")) {
    const tap = /^\s*(not ok|ok)\s+\d+\s*-?\s*(.*?)\s*(#\s*(skip|todo)\b.*)?$/i.exec(line);
    if (tap !== null) {
      add(tap[2] ?? "", tap[4] !== undefined ? "skip" : tap[1] === "ok" ? "pass" : "fail", 0);
      continue;
    }
    const marked = /^\((pass|fail|skip|todo)\)\s+(.*?)(?:\s+\[([0-9.]+)ms\])?$/.exec(line);
    if (marked !== null) add(marked[2] ?? "", marked[1] === "pass" ? "pass" : marked[1] === "fail" ? "fail" : "skip", Number(marked[3] ?? "0"));
  }
  return cases;
}

/** Zamienia wynik przebiegu na przypadki; pusta tablica oznacza, że liczniki nie są znane. */
function parseCases(framework: FrameworkId, dir: string, output: string, report: string | null): TestCase[] {
  if (framework === "go") return parseGoJson(output);
  if (framework === "cargo") return parseCargo(output);
  if (framework === "jest") return report === null ? [] : parseJest(report, dir);
  if (framework === "npm" || framework === "custom") return parsePlain(output);
  if (report === null) return parsePlain(output);
  return parseJunit(report, framework === "pytest" ? dir : null);
}

export { FRAMEWORKS, detectFrameworks, buildPlan, parseCases, parseJunit, parseGoJson, parseCargo, parseJest, parsePlain, pytestNode, readPackage, hasAny };
export type { FrameworkId, CaseStatus, TestCase, PlanRequest, TestPlan, PackageManifest };
