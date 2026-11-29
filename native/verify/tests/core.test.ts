// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, describe, expect, test } from "bun:test";
import { existsSync, rmSync } from "node:fs";
import { join } from "node:path";
import { buildPlan } from "../frameworks.ts";
import { tools } from "../index.ts";
import { fakeProgram, makeBench, makeProject } from "./helpers.ts";
import type { Bench, Project } from "./helpers.ts";

const BUN_TEST = `import { describe, expect, test } from "bun:test";
import { value } from "./lib.ts";
describe("grupa", () => {
  test("pierwszy", () => { expect(value()).toBe(1); });
  test("drugi", () => { expect(1).toBe(1); });
});
`;

let bench: Bench | null = null;
let project: Project | null = null;
const directories: string[] = [];

afterEach(async () => {
  await bench?.close();
  project?.remove();
  bench = null;
  project = null;
  for (const directory of directories.splice(0)) rmSync(directory, { recursive: true, force: true });
});

/** Zastępczy pytest: czeka na zapis odcisku kodu, zmienia plik projektu, potem zapisuje raporty. */
const CHANGING_PYTEST = [
  'for arg in "$@"; do case "$arg" in --junitxml=*) report="${arg#--junitxml=}";; --cov-report=lcov:*) lcov="${arg#--cov-report=lcov:}";; esac; done',
  'prints="$(dirname "$(dirname "$report")")/fingerprints"',
  'for attempt in $(seq 1 200); do ls "$prints"/*.json >/dev/null 2>&1 && break; sleep 0.05; done',
  "echo zmiana > wynik.lock",
  'printf \'<testsuite><testcase classname="t" name="a"/></testsuite>\' > "$report"',
  'printf "SF:a.py\\nDA:1,1\\nend_of_record\\n" > "$lcov"',
].join("\n");

describe("zastosowanie interfejsu rdzenia", () => {
  test("każde narzędzie należy do puli verify, a polecenia odczytu zapisanych rekordów są sterujące", () => {
    expect(tools.map((tool) => tool.pool)).toEqual(["verify", "verify", "verify", "verify", "verify"]);
    const control = tools.flatMap((tool) => Object.entries(tool.commands?.entries ?? {}).filter(([, entry]) => entry.control === true).map(([name]) => tool.name + "." + name));
    expect(control).toEqual(["TestRun.show", "TestRun.list", "TestGate.policy", "TestGate.show", "EvidenceRecord.list", "CodeAnalyze.show"]);
  });

  test("rekord zadania niesie kod wyjścia procesu testów i polecenia dowodowego, nie procesu pomocniczego", async () => {
    project = makeProject({ "a.txt": "a\n" }, { git: true });
    bench = makeBench(project.dir);
    const run = await bench.call("TestRun", { command: "echo 'not ok 1 - a'; exit 3" });
    expect(run.text).toMatch(/^FAIL run-\d+ custom: 0 ok, 1 fail, 0 skip w [0-9.]+s \| kod 3 /);
    expect(bench.harness.executor.work(run.id)).toMatchObject({ exitCode: 3, pool: "verify" });
    const evidence = await bench.call("EvidenceRecord", { claim: "plik istnieje", command: "test -f brak.txt", expect_exit: 1 });
    expect(evidence.isError).toBe(false);
    expect(bench.harness.executor.work(evidence.id)).toMatchObject({ exitCode: 1 });
    const analysis = await bench.call("CodeAnalyze", { checks: ["complexity"] });
    expect(bench.harness.executor.work(analysis.id)?.exitCode ?? null).toBeNull();
    const shown = await bench.call("TestRun", { action: "show" });
    expect(bench.harness.executor.work(shown.id)).toMatchObject({ control: true });
  });

  test("ponowienie nieudanych testów bun nie liczy przypadków spoza wyboru jako pominiętych", async () => {
    project = makeProject({ "bunfig.toml": "", "lib.ts": "export const value = () => 2;\n", "a.test.ts": BUN_TEST });
    bench = makeBench(project.dir);
    const first = await bench.call("TestRun");
    expect(first.text).toMatch(/^FAIL run-\d+ bun: 1 ok, 1 fail, 0 skip /);
    expect(first.text).toContain("FAIL a.test.ts > grupa > pierwszy\n");
    const again = await bench.call("TestRun", { action: "failed" });
    expect(again.text.split("\n")[1]).toMatch(/^FAIL run-\d+ bun: 0 ok, 1 fail, 0 skip /);
  });

  test("katalog z plikami testów bez konfiguracji jest uruchamiany przez bun", async () => {
    project = makeProject({ "suma.test.ts": 'import { expect, test } from "bun:test";\ntest("suma", () => { expect(1 + 1).toBe(2); });\n' });
    bench = makeBench(project.dir);
    const run = await bench.call("TestRun");
    expect(run.text).toMatch(/^PASS run-\d+ bun: 1 ok, 0 fail, 0 skip /);
  });
});

describe("cele i wzorzec testów", () => {
  test("cel zaczynający się od myślnika jest odrzucany, a wzorzec cargo nie staje się opcją programu", async () => {
    project = makeProject({ "bunfig.toml": "" });
    bench = makeBench(project.dir);
    const outside = join(project.dir, "poza.xml");
    const run = await bench.call("TestRun", { targets: ["--reporter-outfile=" + outside] });
    expect(run.text).toContain("ERR invalid_argument: targets: wartość „--reporter-outfile=");
    expect((await bench.call("TestGate", { targets: ["-x"], checks: ["tests"] })).text).toContain("ERR invalid_argument");
    expect(existsSync(outside)).toBe(false);
    const plan = buildPlan({ framework: "cargo", dir: project.dir, env: {}, targets: [], filter: "--nocapture", bail: false, only: [], report: "/s/r.xml", coverage: null, command: null });
    expect(plan.argv).toEqual(["cargo", "test", "--", "--nocapture"]);
  });
});

describe("TestGate z przebiegiem własnym", () => {
  test("przebieg wykonany przez bramkę jest przyjmowany, gdy testy zmieniają pliki projektu", async () => {
    const bin = fakeProgram("pytest", CHANGING_PYTEST);
    directories.push(bin);
    project = makeProject({ "conftest.py": "", "a.py": "x = 1\n" });
    bench = makeBench(project.dir, { env: { PATH: bin + ":" + String(process.env["PATH"]) } });
    const gate = await bench.call("TestGate", { checks: ["tests", "coverage"], framework: "pytest" });
    expect(gate.text).toMatch(/^INCOMPLETE gate-\d+: przekroczeń 0 \| testy 1 ok, 0 fail \| pokrycie 100\.0% \(próg 80\) /);
    expect(gate.text).toMatch(/uwaga: testy zmieniły pliki projektu w trakcie przebiegu \(odcisk [0-9a-f]{16} → [0-9a-f]{16}\)/);
    expect(gate.text).not.toContain("tests (brak przebiegu");
    expect(existsSync(join(project.dir, ".coverage"))).toBe(false);
  });

  test("framework custom bez command jest błędem jak w TestRun, a z command uruchamia podane polecenie", async () => {
    project = makeProject({ "a.txt": "x\n" });
    bench = makeBench(project.dir);
    const missing = await bench.call("TestGate", { framework: "custom", checks: ["tests"] });
    expect(missing.text).toBe("ERR invalid_argument: framework=custom wymaga parametru command.");
    const own = await bench.call("TestGate", { framework: "custom", command: "printf '(pass) jeden\\n(pass) dwa\\n'", checks: ["tests"] });
    expect(own.text).toContain("testy 2 ok, 0 fail");
  });
});
