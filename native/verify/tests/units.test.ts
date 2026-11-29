// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, describe, expect, test } from "bun:test";
import { RUFF_UNFORMATTED, detectTools, parseColonLines, parseEslint, parseFileList, parseGithubLines, parseRuff, parseTsc } from "../analyzers.ts";
import { findProgram, globToRegExp, headLines, matchesAny, percent, readPolicy, seconds } from "../common.ts";
import { criticalFiles, fileDrops, parseCobertura, parseCoverage, parseGoProfile, parseLcov, totalsOf } from "../coverage.ts";
import { detectAudits, parseBunAudit, parseCargoAudit, parseGovulncheck, parseNpmAudit, parsePipAudit, reachesLevel, severityOf, splitJsonStream } from "../dependencies.ts";
import { blobHash, parseIndex, parseStatus } from "../fingerprint.ts";
import { complexityFindings, complexityOf, describeFinding, duplicationReport, isSource, orderFindings } from "../metrics.ts";
import type { Finding } from "../metrics.ts";
import { parseDoneWhen } from "../donewhen.ts";
import { makeProject } from "./helpers.ts";
import type { Project } from "./helpers.ts";

let project: Project | null = null;

afterEach(() => {
  project?.remove();
  project = null;
});

describe("ustawienia i pomoce", () => {
  test("polityka: wartości domyślne Operatora i zmienne środowiska", () => {
    const defaults = readPolicy({});
    expect([defaults.coverageMin, defaults.coverageCriticalMin, defaults.regressionMax, defaults.complexityMax, defaults.vulnerabilityLevel, defaults.gateStrict]).toEqual([80, 90, 2, 15, "high", true]);
    const custom = readPolicy({ DANACO_TOOLS_VERIFY_COVERAGE_MIN: "85", DANACO_TOOLS_VERIFY_CRITICAL_PATHS: "src/core/**: lib/pay.ts", DANACO_TOOLS_VERIFY_VULNERABILITY_LEVEL: "LOW", DANACO_TOOLS_VERIFY_GATE_STRICT: "0", DANACO_TOOLS_VERIFY_COMPLEXITY_MAX: "abc", DANACO_TOOLS_VERIFY_ANALYZE_FAIL_ON: "warning" });
    expect(custom.coverageMin).toBe(85);
    expect(custom.criticalPaths).toEqual(["src/core/**", "lib/pay.ts"]);
    expect([custom.vulnerabilityLevel, custom.gateStrict, custom.complexityMax, custom.analyzeFailOn]).toEqual(["low", false, 15, "warning"]);
  });

  test("wzorce glob, czasy i skracanie", () => {
    expect(matchesAny("src/core/a.ts", ["src/core/**"])).toBe(true);
    expect(matchesAny("src/core/deep/a.ts", ["src/*/a.ts"])).toBe(false);
    expect(matchesAny("pkg/src/pay.ts", ["pay.ts", "x?.ts"])).toBe(true);
    expect(globToRegExp("a.b").test("axb")).toBe(false);
    expect([seconds(250), seconds(3400), seconds(65_000), percent(79.44)]).toEqual(["0.25s", "3.4s", "65s", "79.4%"]);
    expect(headLines("a\n\nb\nc\n", 2)).toBe("  a\n  b\n  …(+1 w.)");
    project = makeProject({ "node_modules/.bin/tsc": "" });
    expect(findProgram({ PATH: "/nonexistent" }, "tsc", project.dir)).toBe(project.dir + "/node_modules/.bin/tsc");
    expect(findProgram({ PATH: "/nonexistent:" }, "tsc")).toBeNull();
    expect(findProgram({ PATH: "/usr/bin:/bin" }, "env")).toBe("env");
  });

  test("odcisk: skrót zgodny z git, indeks i wykaz zmian", () => {
    expect(blobHash(new TextEncoder().encode("hello\n"))).toBe("ce013625030ba8dba906f756967f9e9ca394464a");
    expect([...parseIndex("100644 aaa 0\ta.ts\x00100755 bbb 0\tdir/b c.ts\x00")]).toEqual([["a.ts", "aaa"], ["dir/b c.ts", "bbb"]]);
    expect(parseStatus(" M a.ts\x00?? nowy.ts\x00R  po.ts\x00przed.ts\x00 D usuniety.ts\x00")).toEqual(["a.ts", "nowy.ts", "po.ts", "przed.ts", "usuniety.ts"]);
  });

  test("done_when: obiekt, tablica, tekst JSON i opis", () => {
    expect(parseDoneWhen({ command: " bun test ", expect_exit: 0 })).toEqual([{ kind: "command", command: "bun test", expectExit: 0 }]);
    expect(parseDoneWhen('[{"evidence":"testy"},{"command":"make"},{"inne":1},"opis"]')).toEqual([{ kind: "evidence", name: "testy" }, { kind: "command", command: "make", expectExit: 0 }, { kind: "manual", text: '{"inne":1}' }, { kind: "manual", text: "opis" }]);
    expect(parseDoneWhen("testy przechodzą")).toEqual([{ kind: "manual", text: "testy przechodzą" }]);
    expect(parseDoneWhen("{zepsuty")).toEqual([{ kind: "manual", text: "{zepsuty" }]);
    expect(parseDoneWhen(null)).toEqual([]);
  });
});

describe("pokrycie", () => {
  test("LCOV: wiersze DA, sumy LF/LH i scalanie powtórzonych plików", () => {
    const text = "TN:\nSF:/p/src/a.ts\nDA:1,1\nDA:2,0\nDA:3,4\nLF:3\nLH:2\nend_of_record\nSF:src/b.ts\nLF:10\nLH:5\nend_of_record\nSF:./src/a.ts\nDA:9,1\nend_of_record\n";
    const files = parseLcov(text, "/p");
    expect(files).toEqual([{ file: "src/a.ts", found: 4, hit: 3 }, { file: "src/b.ts", found: 10, hit: 5 }]);
    expect(totalsOf(files)).toEqual({ files: 2, found: 14, hit: 8, percent: 57.14 });
    expect(totalsOf([]).percent).toBe(100);
  });

  test("profil Go i Cobertura rozpoznawane po treści", () => {
    const go = "mode: set\nexample.com/p/a.go:3.10,5.2 2 1\nexample.com/p/a.go:7.1,9.2 3 0\nexample.com/p/a.go:3.10,5.2 2 0\n";
    expect(parseCoverage(go, "/p")).toEqual([{ file: "example.com/p/a.go", found: 5, hit: 2 }]);
    expect(parseGoProfile("śmieci\n", "/p")).toEqual([]);
    const xml = '<?xml version="1.0"?><coverage><packages><package><classes><class name="a" filename="src/a.py"><lines><line number="1" hits="1"/><line number="2" hits="0"/></lines></class><class filename="src/a.py"><lines><line number="2" hits="3"/></lines></class></classes></package></packages></coverage>';
    expect(parseCoverage(xml, "/p")).toEqual([{ file: "src/a.py", found: 2, hit: 2 }]);
    expect(parseCobertura("<coverage/>", "/p")).toEqual([]);
  });

  test("ścieżki krytyczne i spadki plików", () => {
    const now = [{ file: "src/core/a.ts", found: 10, hit: 5 }, { file: "src/b.ts", found: 10, hit: 10 }];
    const before = [{ file: "src/core/a.ts", found: 10, hit: 9 }, { file: "src/b.ts", found: 10, hit: 10 }];
    expect(criticalFiles(now, ["src/core/**"]).map((file) => file.file)).toEqual(["src/core/a.ts"]);
    expect(criticalFiles(now, [])).toEqual([]);
    expect(fileDrops(now, before, 2)).toEqual([{ file: "src/core/a.ts", before: 90, after: 50 }]);
  });
});

describe("audyt zależności", () => {
  test("wykrywa programy audytu po plikach blokad", () => {
    project = makeProject({ "bun.lock": "", "package-lock.json": "", "requirements.txt": "", "go.mod": "", "Cargo.lock": "" });
    expect(detectAudits(project.dir).map((item) => item.tool)).toEqual(["bun", "pip-audit", "govulncheck", "cargo-audit"]);
    project.remove();
    project = makeProject({ "pnpm-lock.yaml": "", "pyproject.toml": "" });
    expect(detectAudits(project.dir).map((item) => item.argv.join(" "))).toEqual(["pnpm audit --json", "pip-audit -f json --progress-spinner off ."]);
    project.remove();
    project = makeProject({ "package-lock.json": "" });
    expect(detectAudits(project.dir).map((item) => item.tool)).toEqual(["npm"]);
  });

  test("czyta formaty bun, npm, pnpm, pip-audit, govulncheck i cargo audit", () => {
    expect(parseBunAudit('{"lodash":[{"id":1,"url":"https://github.com/advisories/GHSA-aaaa","title":"Injection","severity":"high"},{"id":77,"title":"x","severity":"medium"}]}')).toEqual([
      { package: "lodash", id: "GHSA-aaaa", severity: "high", title: "Injection" },
      { package: "lodash", id: "77", severity: "moderate", title: "x" },
    ]);
    expect(parseNpmAudit('{"vulnerabilities":{"minimist":{"severity":"critical","via":["mkdirp",{"title":"Pollution","url":"https://x/GHSA-bbbb"}]},"mkdirp":{"severity":"low","via":["minimist"]}},"advisories":{"12":{"module_name":"qs","severity":"high","title":"DoS","github_advisory_id":"GHSA-cccc"}}}')).toEqual([
      { package: "minimist", id: "GHSA-bbbb", severity: "critical", title: "Pollution" },
      { package: "mkdirp", id: "", severity: "low", title: "zależność pośrednia" },
      { package: "qs", id: "GHSA-cccc", severity: "high", title: "DoS" },
    ]);
    expect(parsePipAudit('{"dependencies":[{"name":"flask","version":"0.5","vulns":[{"id":"PYSEC-1","description":"Opis\\ndalej"}]},{"name":"ok","vulns":[]}]}')).toEqual([{ package: "flask", id: "PYSEC-1", severity: "unknown", title: "Opis" }]);
    const stream = '{"config":{"a":"} {"}}\n{"finding":{"osv":"GO-1","trace":[{"module":"m","function":"F"}]}}\n{"finding":{"osv":"GO-2","trace":[{"module":"m"}]}}{"finding":{"osv":"GO-1","trace":[{"module":"m","function":"G"}]}}';
    expect(splitJsonStream(stream)).toHaveLength(4);
    expect(parseGovulncheck(stream)).toEqual([{ package: "m", id: "GO-1", severity: "unknown", title: "wywołanie G" }]);
    expect(parseCargoAudit('{"vulnerabilities":{"list":[{"advisory":{"id":"RUSTSEC-1","package":"time","title":"Segfault"}}]}}')).toEqual([{ package: "time", id: "RUSTSEC-1", severity: "unknown", title: "Segfault" }]);
  });

  test("waga: próg i wartość nieznana", () => {
    expect([severityOf("HIGH"), severityOf("medium"), severityOf(undefined)]).toEqual(["high", "moderate", "unknown"]);
    expect([reachesLevel("moderate", "high"), reachesLevel("critical", "high"), reachesLevel("unknown", "critical")]).toEqual([false, true, true]);
  });
});

describe("złożoność i duplikacja", () => {
  test("liczy punkty decyzji poza komentarzami i napisami", () => {
    expect(complexityOf("if (a && b || c) { for (;;) {} } const x = a ? 1 : y?.z ?? 2;", false)).toBe(7);
    expect(complexityOf("function f(a?: number, b?) { return a; }", false)).toBe(1);
    expect(complexityOf("if a and b or c:\n  pass\nelif d:\n  pass\nfor x in y: pass", true)).toBe(6);
    const source = { file: "a.ts", text: "// if (x) while (y)\nexport function prosta(a: number) {\n  const t = \"if && ||\";\n  return a > 1 ? t : \"\";\n}\nexport function trudna(a: number) {\n" + "  if (a) { a += 1; }\n".repeat(16) + "  return a;\n}\nclass K {\n  pole = (x: number) => (x ? 1 : 2);\n  liczba = 5;\n}\n" };
    const result = complexityFindings(source, 15);
    expect(result.functions).toBe(3);
    expect(result.highest).toBe(17);
    expect(result.findings).toHaveLength(1);
    expect(result.findings[0]).toMatchObject({ severity: "error", check: "complexity", line: 6, message: "trudna: złożoność cyklomatyczna 17 > 15" });
    expect(complexityFindings({ file: "a.py", text: "def f(a):\n    if a and a > 1:\n        return 1\n    return 0\n" }, 15).highest).toBe(3);
  });

  test("wykrywa powtórzony blok między plikami i w jednym pliku, pomija importy", () => {
    const block = Array.from({ length: 10 }, (_item, index) => "  const wynik" + String(index) + " = oblicz(" + String(index) + ", wejście);").join("\n");
    const a = { file: "a.ts", text: 'import { oblicz } from "./x";\nexport function pierwsza(wejście: number) {\n' + block + "\n  return wynik0;\n}\n" };
    const b = { file: "b.ts", text: 'import { oblicz } from "./x";\n// komentarz\nexport function druga(wejście: number) {\n' + block + "\n  return wynik1;\n}\n" };
    const report = duplicationReport([a, b], 8);
    expect(report.findings).toHaveLength(1);
    expect(report.findings[0]).toMatchObject({ file: "b.ts", line: 4, severity: "warning", message: "powtórzony blok 10 wierszy kodu; pierwowzór a.ts:3-12" });
    expect(report.duplicated).toBe(20);
    expect(report.percent).toBeGreaterThan(50);
    const twice = duplicationReport([{ file: "c.ts", text: block + "\nconst środek = 1;\n" + block + "\n" }], 8);
    expect(twice.findings[0]).toMatchObject({ file: "c.ts", line: 12 });
    expect(duplicationReport([a], 8)).toMatchObject({ findings: [], duplicated: 0, percent: 0 });
    expect(duplicationReport([], 8).percent).toBe(0);
    expect([isSource("a.tsx"), isSource("a.py"), isSource("a.md")]).toEqual([true, true, false]);
  });

  test("porządkuje ustalenia według wagi i usuwa powtórzenia", () => {
    const base: Finding = { severity: "warning", check: "lint", tool: "eslint", file: "b.ts", line: 3, column: 2, rule: "no-x", message: "m" };
    const ordered = orderFindings([base, { ...base }, { ...base, severity: "error", tool: "biome" }, { ...base, file: "a.ts", check: "format", rule: "format", line: 0 }, { ...base, file: "", line: 0, check: "duplication", severity: "error", rule: "duplication-total", tool: "builtin" }, { ...base, file: "a.ts", severity: "info" }]);
    expect(ordered.map(describeFinding)).toEqual(["E b.ts:3:2 [biome no-x] m", "E (projekt) [builtin duplication-total] m", "W a.ts [eslint] m", "I a.ts:3:2 [eslint no-x] m"]);
  });
});

describe("narzędzia analizy projektu", () => {
  test("czyta wyjście tsc, eslint, ruff, biome, mypy i wykazy plików", () => {
    expect(parseTsc({ stdout: "/p/src/a.ts(3,5): error TS2322: Type 'string' is not assignable.\ninny wiersz\n", stderr: "", exitCode: 2 }, "/p")).toEqual([{ severity: "error", check: "types", tool: "tsc", file: "src/a.ts", line: 3, column: 5, rule: "TS2322", message: "Type 'string' is not assignable." }]);
    const eslint = JSON.stringify([{ filePath: "/p/a.js", messages: [{ ruleId: "no-undef", severity: 2, message: "x", line: 1, column: 2 }, { ruleId: null, severity: 1, message: "y" }] }]);
    expect(parseEslint({ stdout: eslint, stderr: "", exitCode: 1 }, "/p").map((item) => [item.severity, item.file, item.rule, item.line])).toEqual([["error", "a.js", "no-undef", 1], ["warning", "a.js", "", 0]]);
    expect(parseEslint({ stdout: "Oops", stderr: "", exitCode: 2 }, "/p")).toEqual([]);
    const ruff = JSON.stringify([{ code: "F401", message: "unused", filename: "/p/a.py", location: { row: 1, column: 8 } }, { code: "E501", message: "long", filename: "/p/a.py", location: { row: 2, column: 1 } }, { code: null, message: "składnia", filename: "/p/b.py" }]);
    expect(parseRuff({ stdout: ruff, stderr: "", exitCode: 1 }, "/p").map((item) => [item.severity, item.rule, item.file])).toEqual([["error", "F401", "a.py"], ["warning", "E501", "a.py"], ["error", "syntax", "b.py"]]);
    expect(parseRuff({ stdout: "", stderr: "", exitCode: 2 }, "/p")).toEqual([]);
    const github = "::error title=lint/suspicious/noDoubleEquals,file=a.ts,line=4,endLine=4,col=7,endColumn=9::Use === instead of ==\n::warning title=lint/x,file=b.ts,line=1,col=1::w\n::notice title=n,file=c.ts::n\nzwykły wiersz";
    expect(parseGithubLines(github, "/p", "lint", "biome").map((item) => [item.severity, item.file, item.line, item.column, item.rule])).toEqual([["error", "a.ts", 4, 7, "lint/suspicious/noDoubleEquals"], ["warning", "b.ts", 1, 1, "lint/x"], ["info", "c.ts", 0, 1, "n"]]);
    expect(parseGithubLines("::error title=format,file=a.ts,line=1::File content differs", "/p", "format", "biome")[0]).toMatchObject({ severity: "warning", rule: "format", message: "plik wymaga formatowania" });
    const colon = "# pakiet\n./a.go:3:5: unreachable code\nb.py:7:1: error: Incompatible types  [assignment]\nb.py:8:1: note: uwaga\nsrc/c.rs:2:9: warning: unused variable\nd.py:4: error: bez kolumny";
    expect(parseColonLines(colon, "/p", "lint", "x").map((item) => [item.severity, item.file, item.line, item.column, item.rule, item.message])).toEqual([
      ["error", "a.go", 3, 5, "", "unreachable code"],
      ["error", "b.py", 7, 1, "assignment", "Incompatible types"],
      ["warning", "src/c.rs", 2, 9, "", "unused variable"],
      ["error", "d.py", 4, 1, "", "bez kolumny"],
    ]);
  });

  test("wykaz plików do formatowania pomija wiersze spoza wzorca i pliki nieistniejące", () => {
    project = makeProject({ "a.py": "", "b.ts": "" });
    expect(parseFileList("ruff", RUFF_UNFORMATTED)({ stdout: "Would reformat: a.py\n1 file would be reformatted\nWould reformat: brak.py\nunformatted: File would be reformatted\n --> a.py:2:1\n", stderr: "", exitCode: 1 }, project.dir).map((item) => item.file)).toEqual(["a.py"]);
    expect(parseFileList("prettier", null)({ stdout: project.dir + "/b.ts\n[warn] komunikat\n", stderr: "", exitCode: 1 }, project.dir).map((item) => item.file)).toEqual(["b.ts"]);
  });

  test("dobiera narzędzia po konfiguracji projektu i zgłasza brakujące programy", () => {
    project = makeProject({ "biome.json": "{}", "eslint.config.js": "", "tsconfig.json": "{}", "package.json": "{}", "mypy.ini": "", "go.mod": "", "Cargo.toml": "" });
    const env = { PATH: process.env["PATH"] };
    const all = detectTools(project.dir, env, ["a.ts", "b.py"]);
    expect(all.tools.map((tool) => tool.check + ":" + tool.tool)).toEqual(["lint:biome", "lint:eslint", "types:tsc", "format:biome", "lint:ruff", "format:ruff", "types:mypy", "lint:go vet", "format:gofmt", "lint:clippy", "format:rustfmt"]);
    for (const tool of all.tools) {
      expect(tool.argv(["x"]).length).toBeGreaterThan(1);
      if (tool.stdinArgv !== undefined) expect(tool.stdinArgv("x").length).toBeGreaterThan(0);
      expect(tool.parse({ stdout: "", stderr: "", exitCode: 0 }, project.dir)).toEqual([]);
    }
    project.write("package.json", JSON.stringify({ prettier: {} }));
    expect(detectTools(project.dir, env, ["a.ts"]).tools.filter((tool) => tool.check === "format").map((tool) => tool.tool)).toEqual(["prettier", "gofmt", "rustfmt"]);
    const none = detectTools(project.dir, { PATH: "/nonexistent" }, ["b.py"]);
    expect(none.tools).toEqual([]);
    expect(none.missing).toContain("lint: brak programu ruff");
  });
});
