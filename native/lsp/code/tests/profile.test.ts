// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { readFileSync, utimesSync } from "node:fs";
import { join } from "node:path";
import { ManualClock, createHarness } from "../../../core/testing.ts";
import { tools } from "../index.ts";
import type { Profile } from "../index.ts";
import { collectManifestFacts } from "../profile-manifests.ts";
import type { ProjectReader } from "../profile-manifests.ts";
import { closeBenches, createBench } from "./support.ts";
import type { Bench } from "./support.ts";

function project(bench: Bench): void {
  bench.file("package.json", JSON.stringify({ main: "src/index.ts", bin: { tool: "./src/cli.ts" }, exports: { ".": "./dist/index.js" }, scripts: { test: "bun test", build: "tsc -b", lint: "eslint .", dev: "bun run src/index.ts", prepare: "true" } }));
  bench.file("bun.lock", "");
  bench.file("tsconfig.json", "{}");
  bench.file("src/index.ts", "export const a = 1;\n");
  bench.file("src/cli.ts", "export const b = 1;\n");
  bench.file("src/util.ts", "export const c = 1;\n");
  bench.file("tools/gen/pyproject.toml", '[project.scripts]\ngen = "gen.main:run"\n\n[tool.pytest.ini_options]\naddopts = "-q"\n');
  bench.file("tools/gen/main.py", "print(1)\n");
  bench.file("Makefile", "all: build\n\nbuild:\n\ttsc\n\ntest: build\n\tbun test\n\nclean:\n\trm -rf dist\n");
  bench.file("CLAUDE.md", "# Zasady pracy\n\nTreść.\n");
  bench.file("README.md", "# Projekt próbny\n");
  bench.file("docs/setup.md", "# Instalacja\n");
  bench.file("node_modules/dep/index.js", "module.exports = 1;\n");
  bench.file(".env", "KLUCZ=1\n");
}

function git(root: string, ...args: string[]): void {
  const outcome = Bun.spawnSync(["git", "-C", root, "-c", "user.name=Test", "-c", "user.email=test@example.com", "-c", "commit.gpgsign=false", ...args], { stdout: "pipe", stderr: "pipe" });
  if (outcome.exitCode !== 0) throw new Error(outcome.stderr.toString());
}

afterEach(closeBenches);

test("profil bez repozytorium: języki, moduły, punkty wejścia, polecenia z pochodzeniem, instrukcje", async () => {
  const bench = createBench();
  project(bench);
  const event = await bench.call("CodeProfile", { limit: 20 });
  const text = event.text;
  expect(text).toStartWith("Profil " + bench.root + " — bez repozytorium git, plików 13 [odczyt bieżący]");
  expect(text).toContain("Języki: TypeScript 75% (3), Python 25% (1); dane: ");
  expect(text).toContain("  tools/gen — Python, plików kodu 1 ← tools/gen/pyproject.toml");
  expect(text).toContain("  src/index.ts ← package.json:main");
  expect(text).toContain("  src/cli.ts ← package.json:bin.tool");
  expect(text).toContain("  dist/index.js [brak w drzewie] ← package.json:exports");
  expect(text).toContain("  gen → gen.main:run ← tools/gen/pyproject.toml:project.scripts.gen");
  expect(text).toContain("  tools/gen/main.py ← konwencja nazwy");
  expect(text).toContain("  build: bun run build ← package.json:scripts.build");
  expect(text).toContain("  build: make build ← Makefile:3");
  expect(text).toContain("  test: make test ← Makefile:6");
  expect(text).toContain("  test: pytest [w tools/gen] ← tools/gen/pyproject.toml:tool.pytest");
  expect(text).toContain("  typecheck: tsc --noEmit -p tsconfig.json ← tsconfig.json");
  expect(text).toContain("  run: bun run dev ← package.json:scripts.dev");
  expect(text).not.toContain("prepare");
  expect(text).not.toContain("clean");
  expect(text.indexOf("CLAUDE.md (23 B) Zasady pracy")).toBeLessThan(text.indexOf("README.md"));
  expect(text).toContain("  docs/setup.md (13 B) Instalacja");
  expect(text).toContain("Ogniska zmian (czas modyfikacji, 90 dni)");
  expect(text).not.toContain("node_modules");
  expect(text).not.toContain(".env");
  const cachePath = /Pełny profil: (.+)$/m.exec(text)?.[1] ?? "";
  expect(cachePath.startsWith(join(bench.harness.sessionDir, "native", "lsp", "profile"))).toBe(true);
  const stored = JSON.parse(readFileSync(cachePath, "utf8")) as Profile;
  expect(stored.commands.find((command) => command.command === "bun run test")?.source).toBe("package.json:scripts.test");
  expect(Object.keys(stored.watched).sort()).toEqual(["Makefile", "package.json", "tools/gen/pyproject.toml", "tsconfig.json"]);
});

test("pamięć podręczna sesji: ponowne użycie, unieważnienie zmianą manifestu, refresh i czas ważności", async () => {
  const clock = new ManualClock();
  const harness = createHarness(tools, { program: "lsp", clock, env: { DANACO_TOOLS_CORE_RESULT_LIMIT: "20000" } });
  const bench = createBench();
  project(bench);
  const call = async (input: Record<string, unknown>): Promise<string> => (await harness.channel.result(harness.executor.submit("CodeProfile", { root: bench.root, ...input }).id)).text;
  try {
    expect(await call({})).toContain("[odczyt bieżący]");
    clock.advance(42_000);
    const second = await call({ sections: ["commands"] });
    expect(second).toContain("[z pamięci podręcznej sesji, wiek 42 s]");
    expect(second).toContain("Polecenia (");
    expect(second).not.toContain("Języki:");
    expect(await call({ action: "refresh" })).toContain("[odczyt bieżący]");
    expect(await call({ days: 7 })).toContain("[odczyt bieżący]");
    expect(await call({ days: 7 })).toContain("z pamięci podręcznej");
    const later = new Date(Date.now() + 5000);
    utimesSync(bench.path("package.json"), later, later);
    expect(await call({ days: 7 })).toContain("[odczyt bieżący]");
    clock.advance(601_000);
    expect(await call({ days: 7 })).toContain("[odczyt bieżący]");
  } finally {
    await harness.executor.shutdown();
    harness.cleanup();
  }
});

test("repozytorium git: rewizja, ogniska zmian bez plików blokad, bieżące zmiany niezatwierdzone, pliki ignorowane pominięte", async () => {
  const bench = createBench();
  project(bench);
  bench.file(".gitignore", "node_modules/\n.env\nignored/\n");
  bench.file("ignored/big.ts", "export {};\n");
  git(bench.root, "init", "-q");
  git(bench.root, "add", "-A");
  git(bench.root, "commit", "-q", "-m", "pierwsza");
  for (const round of [1, 2]) {
    bench.file("src/util.ts", "export const c = " + String(round + 1) + ";\n");
    bench.file("bun.lock", "runda " + String(round) + "\n");
    git(bench.root, "commit", "-q", "-am", "zmiana " + String(round));
  }
  bench.file("src/cli.ts", "export const b = 2;\n");
  bench.file("src/new.ts", "export const n = 1;\n");
  const event = await bench.call("CodeProfile", { sections: ["languages", "hotspots"], limit: 3 });
  expect(event.text).toMatch(/— git [0-9a-f]{7,}, plików 14 \[odczyt bieżący\]/);
  expect(event.text).toContain("Języki: TypeScript 80% (4), Python 20% (1)");
  expect(event.text).toContain("Ogniska zmian (git, 90 dni) (");
  expect(event.text).toContain("  src/util.ts 3");
  expect(event.text).toContain("niezatwierdzone: 2 (src/cli.ts, src/new.ts)");
  expect(event.text).not.toContain("ignored");
  expect(event.text).not.toContain("Polecenia");
  const nested = await bench.call("CodeProfile", { root: "src", sections: ["hotspots"] });
  expect(nested.text).toContain("  util.ts 3");
  expect(event.text).not.toContain("bun.lock");
  bench.file("src/later.ts", "export const l = 1;\n");
  const cached = await bench.call("CodeProfile", { sections: ["hotspots"] });
  expect(cached.text).toContain("[z pamięci podręcznej sesji, wiek ");
  expect(cached.text).toContain("niezatwierdzone: 3 (src/cli.ts, src/later.ts, src/new.ts)");
});

test("interfejs programu files zastępuje własny wykaz plików, limit Operatora ucina wykaz", async () => {
  const requests: { root: string; limit: number }[] = [];
  const bench = createBench({ services: { files: { list: async (request: { root: string; limit: number }) => (requests.push(request), ["src/index.ts", "src/main.go", "go.mod"]) } }, env: { DANACO_TOOLS_LSP_PROFILE_MAX_FILES: "2" } });
  bench.file("src/index.ts", "");
  const event = await bench.call("CodeProfile", {});
  expect(requests).toEqual([{ root: bench.root, limit: 2 }]);
  expect(event.text).toContain("plików 2+ (wykaz ucięty limitem Operatora)");
  expect(event.text).toContain("Polecenia: brak");
  const walked = createBench({ env: { DANACO_TOOLS_LSP_PROFILE_MAX_FILES: "1", DANACO_TOOLS_LSP_PROFILE_HOTSPOT_DAYS: "3" } });
  walked.file("a.ts", "");
  walked.file("b.ts", "");
  const text = (await walked.call("CodeProfile", {})).text;
  expect(text).toContain("plików 1+");
  expect(text).toContain("3 dni");
});

test("korzeń projektu: wykrywanie znacznikiem, błędny katalog, ścieżka chroniona", async () => {
  const bench = createBench();
  bench.file("package.json", "{ błąd");
  bench.file("src/a.ts", "");
  const event = await bench.call("CodeProfile", { sections: ["modules", "commands"] });
  expect(event.text).toContain("  . — TypeScript, plików kodu 1 ← package.json");
  expect(event.text).toContain("Polecenia: brak");
  expect((await bench.call("CodeProfile", { root: "src/a.ts" })).text).toStartWith("ERR not_found");
  expect((await bench.call("CodeProfile", { root: "/etc/danaco/secrets" })).text).toStartWith("ERR protected_path");
});

test("manifesty: Cargo, go.mod, justfile, pliki CI i menedżery pakietów", () => {
  const contents: Record<string, string> = {
    "Cargo.toml": '[package]\nname = "x"\n\n[[bin]]\nname = "x"\npath = "src/bin/x.rs"\n',
    "svc/go.mod": "module x\n",
    "justfile": "lint:\n    ruff check\n\nfmt arg:\n    ruff format\n\nx := 1\n",
    ".github/workflows/ci.yml": "jobs:\n  a:\n    steps:\n      - name: Testy\n        run: bun test --coverage\n      - run: bun run build\n      - run: bun test again\n      - uses: actions/checkout@v4\n",
    ".gitlab-ci.yml": "test:\n  script:\n    - pytest -q\n",
    "web/package.json": JSON.stringify({ scripts: { "test:unit": "vitest", typecheck: "tsc" }, bin: "cli.js" }),
    "pnpm-lock.yaml": "",
    "api/pyproject.toml": "[build-system]\nrequires = []\n\n[tool.ruff]\nline-length = 100\n\n[tool.mypy]\nstrict = true\n",
    "api/tox.ini": "",
    "deep/a/b/c/d/package.json": JSON.stringify({ scripts: { test: "x" } }),
    "broken/package.json": "{",
    "src/main.rs": "",
    "a/b/c/d/main.py": "",
  };
  const reader: ProjectReader = { has: (path) => path in contents, read: (path) => contents[path] ?? null };
  const facts = collectManifestFacts(reader, Object.keys(contents), 4);
  const commands = facts.commands.map((command) => command.kind + "|" + command.command + "|" + command.cwd + "|" + command.source);
  expect(commands).toContain("build|cargo build|.|Cargo.toml");
  expect(commands).toContain("test|go test ./...|svc|svc/go.mod");
  expect(commands).toContain("lint|just lint|.|justfile:1");
  expect(commands).toContain("format|just fmt|.|justfile:4");
  expect(commands).toContain("test|bun test --coverage|.|.github/workflows/ci.yml:5");
  expect(commands).toContain("build|bun run build|.|.github/workflows/ci.yml:6");
  expect(commands).not.toContain("test|bun test again|.|.github/workflows/ci.yml:7");
  expect(commands).toContain("test|pytest -q|.|.gitlab-ci.yml:3");
  expect(commands).toContain("test|pnpm run test:unit|web|web/package.json:scripts.test:unit");
  expect(commands).toContain("typecheck|pnpm run typecheck|web|web/package.json:scripts.typecheck");
  expect(commands).toContain("lint|ruff check .|api|api/pyproject.toml:tool.ruff");
  expect(commands).toContain("typecheck|mypy .|api|api/pyproject.toml:tool.mypy");
  expect(commands).toContain("build|python -m build|api|api/pyproject.toml:build-system");
  expect(commands).toContain("test|tox|api|api/tox.ini");
  expect(commands.some((command) => command.includes("deep/"))).toBe(false);
  expect(facts.commands[0]?.kind).toBe("build");
  const entries = facts.entryPoints.map((entry) => entry.path + "|" + entry.source);
  expect(entries).toContain("src/bin/x.rs|Cargo.toml:bin");
  expect(entries).toContain("web/cli.js|web/package.json:bin");
  expect(entries).toContain("src/main.rs|konwencja nazwy");
  expect(entries.some((entry) => entry.startsWith("a/b/c/d/main.py"))).toBe(false);
  expect(facts.manifests).not.toContain("deep/a/b/c/d/package.json");
});
