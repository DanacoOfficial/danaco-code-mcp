// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, describe, expect, test } from "bun:test";
import { buildPlan, detectFrameworks, parseCargo, parseCases, parseGoJson, parseJest, parseJunit, parsePlain } from "../frameworks.ts";
import type { FrameworkId, PlanRequest, TestCase } from "../frameworks.ts";
import { makeProject } from "./helpers.ts";
import type { Project } from "./helpers.ts";

let project: Project | null = null;

afterEach(() => {
  project?.remove();
  project = null;
});

function request(framework: FrameworkId, extra: Partial<PlanRequest> = {}): PlanRequest {
  return { framework, dir: "/p", env: { PATH: "/nonexistent" }, targets: [], filter: null, bail: false, only: [], report: "/s/run-1.xml", coverage: null, command: null, ...extra };
}

const FAILED: TestCase = { id: "a.test.ts::g::zły (1)", name: "zły (1)", group: "g", file: "a.test.ts", status: "fail", ms: 1, message: "" };

describe("wykrywanie frameworka", () => {
  test("rozpoznaje frameworki po plikach projektu w kolejności pierwszeństwa", () => {
    project = makeProject({
      "bun.lock": "",
      "package.json": JSON.stringify({ scripts: { test: "vitest" }, devDependencies: { vitest: "1", jest: "29" } }),
      "tests/test_a.py": "",
      "go.mod": "module x\n",
      "Cargo.toml": "[package]\n",
    });
    expect(detectFrameworks(project.dir)).toEqual(["bun", "vitest", "jest", "pytest", "go", "cargo"]);
  });

  test("skrypt npm jest ostatnią możliwością, a pyproject z sekcją pytest wystarcza", () => {
    project = makeProject({ "package.json": JSON.stringify({ scripts: { test: "node --test" } }), "pyproject.toml": "[tool.pytest.ini_options]\n" });
    expect(detectFrameworks(project.dir)).toEqual(["npm", "pytest"]);
    project.write("package.json", JSON.stringify({ scripts: { test: 'echo "Error: no test specified" && exit 1' } }));
    expect(detectFrameworks(project.dir)).toEqual(["pytest"]);
    project.write("package.json", "{ niepoprawny");
    expect(detectFrameworks(project.dir)).toEqual(["pytest"]);
  });
});

describe("budowa polecenia", () => {
  test("bun: raport JUnit, filtr, przerwanie, pokrycie i ponowienie nieudanych", () => {
    expect(buildPlan(request("bun", { targets: ["a.test.ts"], filter: "nazwa", bail: true, coverage: "/s/cov" })).argv).toEqual([
      "bun", "test", "a.test.ts", "--reporter=junit", "--reporter-outfile=/s/run-1.xml", "-t", "nazwa", "--bail", "--coverage", "--coverage-reporter=lcov", "--coverage-dir=/s/cov",
    ]);
    const rerun = buildPlan(request("bun", { only: [FAILED] }));
    expect(rerun.argv).toEqual(["bun", "test", "a.test.ts", "--reporter=junit", "--reporter-outfile=/s/run-1.xml", "-t", "(?:zły \\(1\\))$"]);
    expect(buildPlan(request("bun", { coverage: "/s/cov" })).coverageFile).toBe("/s/cov/lcov.info");
  });

  test("vitest i jest", () => {
    expect(buildPlan(request("vitest", { filter: "x", bail: true, coverage: "/s/c" })).argv).toEqual(["vitest", "run", "--reporter=junit", "--outputFile=/s/run-1.xml", "-t", "x", "--bail=1", "--coverage", "--coverage.reporter=lcov", "--coverage.reportsDirectory=/s/c"]);
    expect(buildPlan(request("vitest", { only: [FAILED] })).argv).toContain("a.test.ts");
    expect(buildPlan(request("jest", { filter: "x", bail: true, coverage: "/s/c", report: "/s/run-1.json" })).argv).toEqual(["jest", "--json", "--outputFile=/s/run-1.json", "-t", "x", "--bail", "--coverage", "--coverageReporters=lcov", "--coverageDirectory=/s/c"]);
    expect(buildPlan(request("jest", { only: [FAILED] })).argv.slice(-2)).toEqual(["-t", "(?:zły \\(1\\))$"]);
  });

  test("pytest: węzły ponowienia i pokrycie", () => {
    const plan = buildPlan(request("pytest", { filter: "abc", bail: true, coverage: "/s/run-1.coverage" }));
    expect(plan.argv).toEqual(["python3", "-m", "pytest", "-q", "--junitxml=/s/run-1.xml", "-o", "junit_family=xunit2", "-k", "abc", "-x", "--cov=.", "--cov-report=lcov:/s/run-1.coverage"]);
    const only: TestCase[] = [{ ...FAILED, name: "test_bad", group: "TestK", file: "tests/test_a.py" }, { ...FAILED, name: "test_x", group: "", file: "test_b.py" }];
    expect(buildPlan(request("pytest", { only })).argv.slice(-2)).toEqual(["tests/test_a.py::TestK::test_bad", "test_b.py::test_x"]);
  });

  test("go, cargo, npm i polecenie własne", () => {
    expect(buildPlan(request("go", { filter: "TestA", bail: true, coverage: "/s/c.out" })).argv).toEqual(["go", "test", "-json", "-run", "TestA", "-failfast", "-coverprofile=/s/c.out", "./..."]);
    const goOnly: TestCase[] = [{ ...FAILED, name: "TestA/sub", file: "example.com/p" }];
    expect(buildPlan(request("go", { only: goOnly })).argv).toEqual(["go", "test", "-json", "-run", "^(TestA)$", "example.com/p"]);
    expect(buildPlan(request("cargo", { filter: "nazwa", bail: true })).argv).toEqual(["cargo", "test", "nazwa"]);
    expect(buildPlan(request("cargo", { only: [FAILED] })).argv).toEqual(["cargo", "test", "--", "zły (1)", "--exact"]);
    expect(buildPlan(request("cargo", { coverage: "/s/c" })).argv).toEqual(["cargo", "llvm-cov", "--lcov", "--output-path", "/s/c"]);
    expect(buildPlan(request("npm", { targets: ["a"], coverage: "/s/c" })).argv).toEqual(["npm", "test", "--silent", "--", "a"]);
    expect(buildPlan(request("npm", { coverage: "/s/c" })).notes[0]).toContain("coverage_file");
    expect(buildPlan(request("custom", { command: "make test" })).argv).toEqual(["bash", "-c", "make test"]);
  });
});

describe("czytanie wyników", () => {
  test("JUnit: grupy zagnieżdżone, awarie, pominięcia, powtórzone nazwy i encje", () => {
    const xml = `<?xml version="1.0"?>
<testsuites><testsuite name="a.test.ts" file="a.test.ts">
  <testsuite name="g &gt; h" file="a.test.ts">
    <testcase name="ok" classname="g &gt; h" time="0.0015" />
    <testcase name="zły" classname="g &gt; h" time="0.25"><failure type="AssertionError" message="krótko">Expected: 2&#10;Received: &lt;1&gt; &amp; &quot;x&quot;</failure></testcase>
    <testcase name="zły" classname="g &gt; h" time="0"><error message="wyjątek" /></testcase>
    <testcase name="pomiń" classname="g &gt; h"><skipped /></testcase>
  </testsuite>
</testsuite><testsuite name="pusty" /></testsuites>`;
    const cases = parseJunit(xml);
    expect(cases.map((item) => [item.id, item.status, item.ms])).toEqual([
      ["a.test.ts::g > h::ok", "pass", 1.5],
      ["a.test.ts::g > h::zły", "fail", 250],
      ["a.test.ts::g > h::zły#2", "fail", 0],
      ["a.test.ts::g > h::pomiń", "skip", 0],
    ]);
    expect(cases[1]?.message).toBe('Expected: 2\nReceived: <1> & "x"');
    expect(cases[2]?.message).toBe("wyjątek");
  });

  test("JUnit pytest: plik odtworzony z nazwy klasy", () => {
    project = makeProject({ "tests/test_a.py": "" });
    const xml = '<testsuites><testsuite name="pytest"><testcase classname="tests.test_a.TestK" name="test_bad" time="0.001"><failure message="assert"><![CDATA[a < b]]></failure></testcase><testcase classname="brak.modulu" name="t" /></testsuite></testsuites>';
    const cases = parseCases("pytest", project.dir, "", xml);
    expect(cases[0]).toMatchObject({ file: "tests/test_a.py", group: "TestK", name: "test_bad", status: "fail", message: "a < b" });
    expect(cases[1]).toMatchObject({ file: "", group: "brak.modulu" });
  });

  test("go test -json: podtesty, awaria pakietu i wyjście awarii", () => {
    const lines = [
      { Action: "run", Package: "p", Test: "TestA" },
      { Action: "output", Package: "p", Test: "TestA/sub", Output: "    a_test.go:5: źle\n" },
      { Action: "fail", Package: "p", Test: "TestA/sub", Elapsed: 0.01 },
      { Action: "fail", Package: "p", Test: "TestA", Elapsed: 0.02 },
      { Action: "pass", Package: "p", Test: "TestB", Elapsed: 0.5 },
      { Action: "skip", Package: "p", Test: "TestC", Elapsed: 0 },
      { Action: "fail", Package: "p", Elapsed: 0.6 },
      { Action: "output", Package: "q", Output: "q/x.go:1: błąd kompilacji\n" },
      { Action: "fail", Package: "q", Elapsed: 0 },
      { Action: "pass", Package: "r", Elapsed: 0 },
    ];
    const cases = parseGoJson(lines.map((line) => JSON.stringify(line)).join("\n") + "\nnie-json\n{zepsuty");
    expect(cases.map((item) => [item.file, item.name, item.status])).toEqual([["p", "TestA/sub", "fail"], ["p", "TestB", "pass"], ["p", "TestC", "skip"], ["q", "(pakiet)", "fail"]]);
    expect(cases[0]?.message).toBe("a_test.go:5: źle");
    expect(cases[3]?.message).toContain("błąd kompilacji");
    expect(cases[1]?.ms).toBe(500);
  });

  test("cargo test: statusy i bloki awarii", () => {
    const text = "running 3 tests\ntest a::ok ... ok\ntest a::bad ... FAILED\ntest a::skip ... ignored\n\nfailures:\n\n---- a::bad stdout ----\nthread panicked at src/lib.rs:5\nassertion failed\n\nfailures:\n    a::bad\n\ntest result: FAILED. 1 passed; 1 failed; 1 ignored\n";
    const cases = parseCargo(text);
    expect(cases.map((item) => [item.name, item.status])).toEqual([["a::ok", "pass"], ["a::bad", "fail"], ["a::skip", "skip"]]);
    expect(cases[1]?.message).toContain("assertion failed");
    expect(parseCases("cargo", "/p", text, null)).toHaveLength(3);
  });

  test("jest --json: statusy, grupy i błąd pliku", () => {
    const report = {
      testResults: [
        { name: "/p/src/a.test.js", assertionResults: [{ title: "ok", ancestorTitles: ["g"], status: "passed", duration: 3 }, { title: "zły", ancestorTitles: ["g", "h"], status: "failed", duration: null, failureMessages: ["Error: x"] }, { title: "todo", status: "pending" }] },
        { name: "/p/src/b.test.js", message: "SyntaxError", assertionResults: [] },
      ],
    };
    const cases = parseJest(JSON.stringify(report), "/p");
    expect(cases.map((item) => [item.id, item.status])).toEqual([["src/a.test.js::g::ok", "pass"], ["src/a.test.js::g > h::zły", "fail"], ["src/a.test.js::::todo", "skip"], ["src/b.test.js::::(plik)", "fail"]]);
    expect(parseJest("zepsuty", "/p")).toEqual([]);
    expect(parseCases("jest", "/p", "", null)).toEqual([]);
  });

  test("wyjście tekstowe: TAP i wiersze bun", () => {
    const cases = parsePlain("TAP version 13\nok 1 - a\nnot ok 2 - b\nok 3 c # TODO później\n(pass) g > d [1.50ms]\n(fail) g > e\n(todo) f\n");
    expect(cases.map((item) => [item.name, item.status, item.ms])).toEqual([["a", "pass", 0], ["b", "fail", 0], ["c", "skip", 0], ["g > d", "pass", 1.5], ["g > e", "fail", 0], ["f", "skip", 0]]);
    expect(parseCases("bun", "/p", "(pass) x\n", null)).toHaveLength(1);
    expect(parseCases("npm", "/p", "ok 1 - a\n", null)).toHaveLength(1);
  });
});
