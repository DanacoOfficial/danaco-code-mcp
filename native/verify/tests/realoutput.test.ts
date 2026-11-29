// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, describe, expect, test } from "bun:test";
import { readFileSync, rmSync } from "node:fs";
import { join } from "node:path";
import { parseCoverage, totalsOf } from "../coverage.ts";
import { parseCargoAudit, parseGovulncheck } from "../dependencies.ts";
import { buildPlan, detectFrameworks, parseCases } from "../frameworks.ts";
import type { PlanRequest, TestCase } from "../frameworks.ts";
import { detectTools } from "../analyzers.ts";
import { selectedCases } from "../runner.ts";
import { fakeProgram, makeProject } from "./helpers.ts";
import type { Project } from "./helpers.ts";

const FIXTURES = join(import.meta.dir, "fixtures");

function fixture(name: string): string {
  return readFileSync(join(FIXTURES, name), "utf8");
}

function listed(cases: readonly TestCase[]): string[] {
  return cases.map((item) => item.status + " " + item.id);
}

function failure(cases: readonly TestCase[], name: string): string {
  return cases.find((item) => item.name === name)?.message ?? "";
}

function request(overrides: Partial<PlanRequest>): PlanRequest {
  return { framework: "bun", dir: "/p", env: { PATH: "" }, targets: [], filter: null, bail: false, only: [], report: "/s/r.xml", coverage: null, command: null, ...overrides };
}

let project: Project | null = null;

afterEach(() => {
  project?.remove();
  project = null;
});

describe("parsery na utrwalonym wyjściu rzeczywistych frameworków", () => {
  test("bun test 1.4 (JUnit): grupa z zagnieżdżenia zestawów, znaki specjalne, nazwy powtórzone", () => {
    const cases = parseCases("bun", "/projekt", "", fixture("bun-junit.xml"));
    expect(listed(cases)).toEqual([
      "pass sum.test.ts::suma::dodaje liczby",
      'fail sum.test.ts::suma::znaki <a> & "b"',
      "skip sum.test.ts::suma > zagnieżdżona::pominięty",
      "skip sum.test.ts::suma > zagnieżdżona::do zrobienia",
      "pass sum.test.ts::suma > zagnieżdżona::przypadek 1",
      "fail sum.test.ts::suma > zagnieżdżona::przypadek 2",
      "fail sum.test.ts::::rzuca wyjątek",
      "pass sum.test.ts::::powtórzona nazwa",
      "pass sum.test.ts::::powtórzona nazwa#2",
    ]);
    expect(failure(cases, 'znaki <a> & "b"')).toBe("AssertionError: expect(received).toBe(expected)\n\nExpected: 3\nReceived: 2\n\n      at sum.test.ts:8:19");
    expect(cases[1]?.ms).toBe(0.24);
  });

  test("bun test 1.4 (wyjście tekstowe bez raportu): te same liczniki co w raporcie", () => {
    const cases = parseCases("bun", "/projekt", fixture("bun-output.txt"), null);
    expect(cases.map((item) => item.status)).toEqual(["pass", "fail", "skip", "skip", "pass", "fail", "fail", "pass", "pass"]);
    expect(cases[5]?.name).toBe("suma > zagnieżdżona > przypadek 2");
  });

  test("vitest 5.0 (JUnit): plik z nazwy klasy, grupa z nazwy przypadku", () => {
    const cases = parseCases("vitest", "/projekt", "", fixture("vitest-junit.xml"));
    expect(listed(cases)).toEqual([
      "pass sum.test.js::suma::dodaje liczby",
      'fail sum.test.js::suma::znaki <a> & "b"',
      "skip sum.test.js::suma > zagnieżdżona::pominięty",
      "skip sum.test.js::suma > zagnieżdżona::do zrobienia",
      "pass sum.test.js::suma > zagnieżdżona::przypadek 1",
      "fail sum.test.js::suma > zagnieżdżona::przypadek 2",
      "fail sum.test.js::::rzuca wyjątek",
    ]);
    expect(failure(cases, "przypadek 2")).toBe("AssertionError: expected 2 to be less than 2\n ❯ sum.test.js:12:21");
    const plan = buildPlan(request({ framework: "vitest", only: cases.filter((item) => item.status === "fail") }));
    expect(plan.argv.slice(1, 3)).toEqual(["run", "sum.test.js"]);
    expect(plan.argv.slice(-2)).toEqual(["-t", '(?:znaki <a> & "b"|przypadek 2|rzuca wyjątek)$']);
  });

  test("jest 30.5 (JSON): plik, którego nie da się wczytać, jest awarią; ramki zależności znikają z treści", () => {
    const cases = parseCases("jest", "/projekt", "", fixture("jest-report.json"));
    expect(listed(cases)).toEqual([
      "fail broken.test.js::::(plik)",
      "pass sum.test.js::suma::dodaje liczby",
      'fail sum.test.js::suma::znaki <a> & "b"',
      "skip sum.test.js::suma > zagnieżdżona::pominięty",
      "skip sum.test.js::suma > zagnieżdżona::do zrobienia",
      "pass sum.test.js::suma > zagnieżdżona::przypadek 1",
      "fail sum.test.js::suma > zagnieżdżona::przypadek 2",
      "fail sum.test.js::::rzuca wyjątek",
    ]);
    expect(failure(cases, "(plik)")).toContain("Cannot find module './nie-istnieje' from 'broken.test.js'");
    expect(failure(cases, "rzuca wyjątek")).toBe("Error: awaria wejścia\n    at Object.<anonymous> (sum.test.js:17:9)");
    expect(cases.every((item) => !item.message.includes("node_modules"))).toBe(true);
    const plan = buildPlan(request({ framework: "jest", report: "/s/r.json", only: cases.filter((item) => item.status === "fail") }));
    expect(plan.argv.slice(1, 3)).toEqual(["broken.test.js", "sum.test.js"]);
    expect(plan.argv.slice(-2)).toEqual(["-t", '(?:znaki <a> & "b"|przypadek 2|rzuca wyjątek)$']);
    expect(buildPlan(request({ framework: "jest", only: cases.slice(0, 1) })).argv).not.toContain("-t");
  });

  test("pytest 9.1 (JUnit xunit2): klasa, parametry, xfail jako pominięcie, błąd fixture jako awaria", () => {
    project = makeProject({ "test_sample.py": "", "tests/test_sub.py": "" });
    const cases = parseCases("pytest", project.dir, "", fixture("pytest-junit.xml"));
    expect(listed(cases)).toEqual([
      "pass test_sample.py::::test_dodaje",
      "fail test_sample.py::::test_awaria",
      "skip test_sample.py::::test_pominiety",
      "skip test_sample.py::::test_xfail",
      "pass test_sample.py::::test_parametr[1]",
      "fail test_sample.py::::test_parametr[2]",
      "pass test_sample.py::TestGrupa::test_metoda",
      "fail test_sample.py::TestGrupa::test_metoda_awaria",
      "fail test_sample.py::::test_blad_fixture",
      "pass tests/test_sub.py::::test_w_katalogu",
    ]);
    expect(failure(cases, "test_awaria")).toContain('E       AssertionError: zły <wynik> & "cudzysłów"');
    expect(failure(cases, "test_blad_fixture")).toContain("RuntimeError: awaria przygotowania");
    const plan = buildPlan(request({ framework: "pytest", dir: project.dir, only: cases.filter((item) => item.status === "fail") }));
    expect(plan.argv.slice(-4)).toEqual(["test_sample.py::test_awaria", "test_sample.py::test_parametr[2]", "test_sample.py::TestGrupa::test_metoda_awaria", "test_sample.py::test_blad_fixture"]);
  });

  test("go test 1.26 (-json): błąd budowania pakietu z treścią kompilatora, podtesty bez przypadku nadrzędnego", () => {
    const cases = parseCases("go", "/projekt", fixture("go-test.jsonl"), null);
    expect(listed(cases)).toEqual([
      "fail przyklad.pl/goproj/broken::",
      "pass przyklad.pl/goproj/calc::TestSum",
      "pass przyklad.pl/goproj/calc::TestTabela/dodatnie",
      "fail przyklad.pl/goproj/calc::TestTabela/ujemne_liczby",
      "skip przyklad.pl/goproj/calc::TestPominiety",
      "fail przyklad.pl/goproj/calc::TestAwaria",
    ]);
    expect(failure(cases, "(pakiet)")).toContain('broken/broken_test.go:6:14: cannot use "tekst" (untyped string constant) as int value in variable declaration');
    expect(failure(cases, "TestTabela/ujemne_liczby")).toBe("calc_test.go:15: Sum(-1, 1) = 1, oczekiwano 0");
    expect(failure(cases, "TestAwaria")).toBe('calc_test.go:25: awaria <wejścia> & "cudzysłów"');
    const plan = buildPlan(request({ framework: "go", only: cases.filter((item) => item.status === "fail") }));
    expect(plan.argv).toEqual(["go", "test", "-json", "-run", "^(TestTabela|TestAwaria)$", "przyklad.pl/goproj/broken", "przyklad.pl/goproj/calc"]);
    expect(buildPlan(request({ framework: "go", only: cases.slice(0, 1) })).argv).toEqual(["go", "test", "-json", "przyklad.pl/goproj/broken"]);
  });

  test("cargo test 1.98 (tekst): moduły zagnieżdżone, ignored, should panic i treść paniki", () => {
    const cases = parseCases("cargo", "/projekt", fixture("cargo-test.txt"), null);
    expect(listed(cases)).toEqual(["skip ::tests::pominiety", "pass ::tests::dodaje", "fail ::tests::awaria", "fail ::tests::grupa::zagniezdzony", "pass ::tests::panika"]);
    expect(failure(cases, "tests::awaria")).toContain("assertion `left == right` failed: zła suma\n  left: 2\n right: 3");
    expect(failure(cases, "tests::grupa::zagniezdzony")).toContain("awaria w grupie");
  });
});

describe("raporty pokrycia rzeczywistych narzędzi", () => {
  test("profil go test: ścieżka importu sprowadzona do ścieżki w projekcie", () => {
    project = makeProject({ "go.mod": "module przyklad.pl/covgo\n\ngo 1.25.0\n" });
    expect(parseCoverage(fixture("coverage-go.txt"), project.dir)).toEqual([{ file: "sum.go", found: 4, hit: 1 }]);
    expect(parseCoverage(fixture("coverage-go.txt"), "/bez-modulu")).toEqual([{ file: "przyklad.pl/covgo/sum.go", found: 4, hit: 1 }]);
  });

  test("LCOV z bun test i pytest-cov oraz Cobertura XML z coverage.py", () => {
    expect(parseCoverage(fixture("coverage-bun.lcov"), "/projekt")).toEqual([{ file: "sum.ts", found: 4, hit: 2 }]);
    const lcov = parseCoverage(fixture("coverage-pytest.lcov"), "/projekt");
    const cobertura = parseCoverage(fixture("coverage-cobertura.xml"), "/projekt");
    expect(lcov.find((item) => item.file === "modul.py")).toEqual({ file: "modul.py", found: 6, hit: 3 });
    expect(cobertura).toEqual(lcov);
    expect(totalsOf(cobertura).percent).toBe(66.67);
  });
});

describe("audyty zależności na rzeczywistym wyjściu", () => {
  test("cargo audit --json i govulncheck -json: tylko podatność osiągalna z kodu, tytuł z bazy", () => {
    expect(parseCargoAudit(fixture("audit-cargo.json"))).toEqual([{ package: "time", id: "RUSTSEC-2020-0071", severity: "unknown", title: "Potential segfault in the time crate" }]);
    expect(parseGovulncheck(fixture("audit-govulncheck.json"))).toEqual([{ package: "golang.org/x/text", id: "GO-2021-0113", severity: "unknown", title: "Out-of-bounds read in golang.org/x/text/language: wywołanie Parse" }]);
  });
});

describe("ustalenia z przebiegów na żywo", () => {
  test("katalog z samymi plikami testów JavaScript albo TypeScript jest projektem bun", () => {
    project = makeProject({ "package.json": '{ "name": "p" }', "src/a.spec.mts": "" });
    expect(detectFrameworks(project.dir)).toEqual(["bun"]);
    project.write("package.json", '{ "name": "p", "scripts": { "test": "make test" } }');
    expect(detectFrameworks(project.dir)).toEqual(["npm"]);
  });

  test("pomiar pokrycia pytest kieruje plik danych do katalogu sesji", () => {
    const plan = buildPlan(request({ framework: "pytest", coverage: "/s/run-1.coverage" }));
    expect(plan.env).toEqual({ COVERAGE_FILE: "/s/run-1.coverage.data" });
    expect(buildPlan(request({ framework: "pytest" })).env).toBeUndefined();
  });

  test("ponowienie odrzuca przypadki spoza wyboru zgłoszone przez framework jako pominięte", () => {
    const cases = parseCases("bun", "/projekt", "", fixture("bun-junit.xml"));
    const only = cases.filter((item) => item.status === "fail");
    const rerun = cases.map((item) => (only.includes(item) ? item : { ...item, status: "skip" as const }));
    expect(selectedCases(rerun, only)).toHaveLength(3);
    expect(selectedCases(cases, [])).toHaveLength(9);
  });

  test("go vet: przedrostek vet: przed błędem kompilacji nie trafia do nazwy pliku", () => {
    const text = "# przyklad.pl/goproj/calc\nvet: broken/broken_test.go:6:14: cannot use \"tekst\" as int value\ncalc/vet.go:6:22: fmt.Sprintf format %s has arg a of wrong type int\n";
    project = makeProject({ "go.mod": "module przyklad.pl/goproj\n" });
    const bin = fakeProgram("go", "exit 0");
    const vet = detectTools(project.dir, { PATH: bin }, ["calc/vet.go"]).tools.find((tool) => tool.tool === "go vet");
    rmSync(bin, { recursive: true, force: true });
    const found = vet?.parse({ stdout: "", stderr: text, exitCode: 1 }, project.dir) ?? [];
    expect(found.map((item) => item.file + ":" + String(item.line))).toEqual(["broken/broken_test.go:6", "calc/vet.go:6"]);
  });
});
