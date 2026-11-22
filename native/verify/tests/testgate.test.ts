// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, describe, expect, test } from "bun:test";
import { rmSync } from "node:fs";
import { fakeProgram, makeBench, makeProject } from "./helpers.ts";
import type { Bench, Project } from "./helpers.ts";

const LIB = "export function used(a: number) {\n  return a + 1;\n}\nexport function unused(a: number) {\n  if (a > 2) {\n    return a * 2;\n  }\n  return a;\n}\n";
const TEST_ONE = 'import { expect, test } from "bun:test";\nimport { used } from "./lib.ts";\ntest("used", () => { expect(used(1)).toBe(2); });\n';
const TEST_BOTH = 'import { expect, test } from "bun:test";\nimport { unused, used } from "./lib.ts";\ntest("used", () => { expect(used(1)).toBe(2); });\ntest("unused", () => { expect(unused(3)).toBe(6); expect(unused(1)).toBe(1); });\n';

function lcov(entries: Record<string, [number, number]>): string {
  return Object.entries(entries).map(([file, [found, hit]]) => "SF:" + file + "\nLF:" + String(found) + "\nLH:" + String(hit) + "\nend_of_record\n").join("");
}

let bench: Bench | null = null;
const projects: Project[] = [];
const directories: string[] = [];

function project(files: Record<string, string>, git = false): Project {
  const created = makeProject(files, { git });
  projects.push(created);
  return created;
}

afterEach(async () => {
  await bench?.close();
  bench = null;
  for (const item of projects.splice(0)) item.remove();
  for (const directory of directories.splice(0)) rmSync(directory, { recursive: true, force: true });
});

describe("TestGate z przebiegiem testów", () => {
  test("uruchamia testy z pokryciem, wykazuje przekroczenie progu, a po uzupełnieniu testów i analizie daje PASS", async () => {
    const code = project({ "bunfig.toml": "", "lib.ts": LIB, "a.test.ts": TEST_ONE }, true);
    bench = makeBench(code.dir);
    const first = await bench.call("TestGate");
    expect(first.isError).toBe(true);
    expect(first.text).toMatch(/^FAIL gate-\d+: przekroczeń 1 \| testy 1 ok, 0 fail \| pokrycie [0-9.]+% \(próg 80\) \| odcisk [0-9a-f]{16}/);
    expect(first.text).toMatch(/PRZEKROCZENIE: pokrycie ogólne [0-9.]+% < 80%/);
    expect(first.text).toContain("niesprawdzone: analysis (brak pełnej analizy dla bieżącego kodu: CodeAnalyze)");
    expect(first.text).toMatch(/najsłabsze pliki: lib\.ts [0-9.]+% \(\d+\/\d+\)/);
    expect(first.text).toContain("uwaga: podatności: brak plików blokad zależności");
    expect(first.text).toContain("uwaga: krytyczne: brak wskazanych ścieżek");

    code.write("a.test.ts", TEST_BOTH);
    const partial = await bench.call("TestGate");
    expect(partial.text).toMatch(/^INCOMPLETE gate-\d+: przekroczeń 0/);
    expect(partial.isError).toBe(true);
    expect(partial.text).toContain("regresja 0.0 pkt (limit 2)");

    const analysis = await bench.call("CodeAnalyze");
    expect(analysis.text).toMatch(/^PASS an-/);
    const full = await bench.call("TestGate", { critical: ["lib.ts"] });
    expect(full.text).toMatch(/^PASS gate-\d+: przekroczeń 0 \| testy 2 ok, 0 fail \| pokrycie 100\.0% \(próg 80\) \| krytyczne 100\.0% \(próg 90\) \| regresja 0\.0 pkt \(limit 2\) \| analiza PASS \| odcisk/);
    expect(full.isError).toBe(false);
    expect((full.data as { verdict: string; run_id: string }).run_id).toMatch(/^run-/);
  });

  test("nieudane testy są przekroczeniem bramki", async () => {
    const code = project({ "bunfig.toml": "", "lib.ts": LIB, "a.test.ts": TEST_ONE.replace("toBe(2)", "toBe(3)") });
    bench = makeBench(code.dir);
    const event = await bench.call("TestGate", { checks: ["tests"] });
    expect(event.text).toMatch(/^FAIL gate-\d+: przekroczeń 1 \| testy 0 ok, 1 fail/);
    expect(event.text).toMatch(/PRZEKROCZENIE: testy: 1 nieudanych \(run-\d+\)/);
  });

  test("framework bez raportu pokrycia zostawia kontrole niesprawdzone", async () => {
    const code = project({ "package.json": JSON.stringify({ scripts: { test: "echo ok 1 - a" } }) });
    bench = makeBench(code.dir, { env: { DANACO_TOOLS_VERIFY_GATE_STRICT: "0" } });
    const event = await bench.call("TestGate", { checks: ["tests", "coverage"] });
    expect(event.text).toMatch(/^INCOMPLETE gate-/);
    expect(event.text).toContain("coverage (framework npm nie zapisał raportu pokrycia: podaj coverage_file)");
    expect(event.isError).toBe(false);
  });
});

describe("TestGate z gotowym raportem pokrycia", () => {
  function reports(): Project {
    return project({
      "base.info": lcov({ "src/core/pay.ts": [100, 96], "src/ui.ts": [100, 88] }),
      "drop.info": lcov({ "src/core/pay.ts": [100, 85], "src/ui.ts": [100, 88] }),
      "empty.info": "",
    });
  }

  test("regresja ponad 2 punkty i próg ścieżek krytycznych", async () => {
    const code = project({ "README.md": "x\n" });
    const data = reports();
    bench = makeBench(code.dir);
    const checks = ["coverage", "critical", "regression"];
    const base = await bench.call("TestGate", { coverage_file: data.dir + "/base.info", critical: ["src/core/**"], checks });
    expect(base.text).toMatch(/^INCOMPLETE gate-\d+: przekroczeń 0 \| pokrycie 92\.0% \(próg 80\) \| krytyczne 96\.0% \(próg 90\)/);
    expect(base.text).toContain("uwaga: regresja: brak punktu odniesienia");
    const drop = await bench.call("TestGate", { coverage_file: data.dir + "/drop.info", critical: ["src/core/**"], checks });
    expect(drop.text).toMatch(/^FAIL gate-\d+: przekroczeń 2 /);
    expect(drop.text).toContain("PRZEKROCZENIE: pokrycie krytyczne 85.0% < 90%: src/core/pay.ts 85.0%");
    expect(drop.text).toMatch(/PRZEKROCZENIE: regresja pokrycia 5\.5 pkt > 2 pkt \(92\.0% → 86\.5%, gate-\d+\)/);
    expect(drop.text).toContain("uwaga: spadki plików: src/core/pay.ts 96.0% → 85.0%");
    const explicit = await bench.call("TestGate", { coverage_file: data.dir + "/base.info", baseline_file: data.dir + "/drop.info", checks: ["coverage", "regression"], weakest: 0 });
    expect(explicit.text).toContain("regresja 0.0 pkt");
    const shown = await bench.call("TestGate", { action: "show" });
    expect(shown.text).toContain("pokrycie 92.0%");
    const strict = await bench.call("TestGate", { coverage_file: data.dir + "/base.info", min_coverage: 95, min_critical: 99, critical: ["src/core/**"], checks: ["coverage", "critical"] });
    expect(strict.text).toContain("pokrycie ogólne 92.0% < 95%");
    expect(strict.text).toContain("pokrycie krytyczne 96.0% < 99%");
  });

  test("agent nie obniża progów polityki; brak raportu i pusty raport są zgłaszane", async () => {
    const code = project({ "README.md": "x\n" });
    const data = reports();
    bench = makeBench(code.dir, { env: { DANACO_TOOLS_VERIFY_CRITICAL_PATHS: "src/nic/**" } });
    expect((await bench.call("TestGate", { coverage_file: data.dir + "/base.info", min_coverage: 50 })).text).toContain("ERR policy_violation");
    expect((await bench.call("TestGate", { coverage_file: data.dir + "/brak.info" })).text).toContain("ERR not_found");
    const empty = await bench.call("TestGate", { coverage_file: data.dir + "/empty.info", checks: ["coverage"] });
    expect(empty.text).toContain("coverage (raport pokrycia jest pusty)");
    const unmatched = await bench.call("TestGate", { coverage_file: data.dir + "/base.info", checks: ["critical"] });
    expect(unmatched.text).toContain("krytyczne: żaden plik raportu nie pasuje do wzorców");
    const tests = await bench.call("TestGate", { coverage_file: data.dir + "/base.info", checks: ["tests"] });
    expect(tests.text).toContain("tests (brak przebiegu testów dla bieżącego kodu: TestRun)");
    expect((await bench.call("TestGate", { action: "show", gate_id: "gate-999" })).text).toContain("ERR not_found");
    const policy = await bench.call("TestGate", { action: "policy" });
    expect(policy.text).toContain("pokrycie ogólne ≥ 80% | krytyczne ≥ 90% | regresja ≤ 2 pkt | podatności < high");
    expect(policy.text).toContain("ścieżki krytyczne: src/nic/**");
  });

  test("podatności zależności: przekroczenie od progu wagi, niższe tylko w wykazie", async () => {
    const code = project({ "requirements.txt": "flask==0.5\n", "package-lock.json": "{}" });
    const audit = JSON.stringify({ dependencies: [{ name: "flask", version: "0.5", vulns: [{ id: "PYSEC-2019-179", description: "DoS" }] }] });
    const npm = JSON.stringify({ vulnerabilities: { qs: { severity: "low", via: [{ title: "Słabość", url: "https://x/GHSA-low" }] } } });
    const bin = fakeProgram("pip-audit", "printf '%s' '" + audit + "'");
    const bin2 = fakeProgram("npm", "printf '%s' '" + npm + "'; exit 1");
    directories.push(bin, bin2);
    bench = makeBench(code.dir, { env: { PATH: bin + ":" + bin2 + ":/usr/bin:/bin" } });
    const event = await bench.call("TestGate", { checks: ["vulnerabilities"] });
    expect(event.text).toMatch(/^FAIL gate-\d+: przekroczeń 1 \| podatności 1 \(≥high\), wszystkich 2/);
    expect(event.text).toContain("PRZEKROCZENIE: podatność unknown flask PYSEC-2019-179 DoS");
    const shown = await bench.call("TestGate", { action: "show" });
    expect(shown.text).toContain("podatność low qs GHSA-low Słabość");
  });

  test("brak programu audytu i nieczytelny wynik zostawiają kontrolę niesprawdzoną", async () => {
    const code = project({ "requirements.txt": "flask\n", "go.mod": "module x\n" });
    const bin = fakeProgram("govulncheck", "echo '{zepsuty'");
    directories.push(bin);
    bench = makeBench(code.dir, { env: { PATH: bin + ":/usr/bin:/bin" } });
    const event = await bench.call("TestGate", { checks: ["vulnerabilities"] });
    expect(event.text).toMatch(/^INCOMPLETE gate-/);
    expect(event.text).toContain("vulnerabilities (pip-audit: brak programu pip-audit)");
    expect(event.text).toContain("vulnerabilities (govulncheck: wynik nieczytelny");
  });
});
