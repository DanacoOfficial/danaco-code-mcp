// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { existsSync, mkdirSync, readFileSync, symlinkSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { SessionStore, ToolError } from "../../../core/index.ts";
import { createWorkspaceAccess, loadState, parseNumstat, parseStatus } from "../index.ts";
import type { WorkspaceAccess } from "../index.ts";
import { openBench } from "./helpers.ts";
import type { Bench } from "./helpers.ts";

let bench: Bench;

afterEach(async () => {
  await bench.close();
});

function access(extra: Record<string, string> = {}): WorkspaceAccess {
  const env = { ...bench.harness.env, ...extra };
  return createWorkspaceAccess({ session: new SessionStore(env), env, cwd: bench.base });
}

function codeOf(action: () => unknown): string {
  try {
    action();
    return "";
  } catch (failure) {
    return failure instanceof ToolError ? failure.code : "other";
  }
}

/** Przestrzeń z repozytorium `backend` (zapis, główne) i katalogiem `docs` (tylko odczyt). */
async function twoRoots(): Promise<{ backend: string; docs: string }> {
  const backend = bench.repository("backend", { "src/app.ts": "export const a = 1;\n", "README.md": "# backend\n" });
  const docs = bench.directory("docs");
  await bench.run({ action: "add", path: backend, mode: "write" });
  await bench.run({ action: "add", path: docs });
  return { backend, docs };
}

test("zmiana składu i trybów wymaga roli Operatora; agent czyta", async () => {
  bench = openBench();
  const root = bench.directory("a");
  for (const input of [{ action: "add", path: root }, { action: "remove", alias: "a" }, { action: "set", alias: "a", mode: "write" }]) {
    const receipt = bench.harness.executor.submit("SessionWorkspace", input);
    expect([receipt.accepted, receipt.error?.code]).toEqual([false, "operator_required"]);
  }
  const receipt = bench.harness.executor.submit("SessionWorkspace", {});
  expect(receipt.accepted).toBe(true);
  expect(bench.harness.channel.of("result")).toHaveLength(0);
  expect((await bench.harness.channel.result(receipt.id)).text).toStartWith("Przestrzeń robocza jest pusta: zapis nie jest ograniczony do korzeni.");
});

test("dodanie dwóch korzeni: alias, tryb, rodzaj, korzeń główny i stan trwały w katalogu sesji", async () => {
  bench = openBench({ env: { DANACO_TOOLS_SESSION_WORKSPACE_MAX_ROOTS: "3" } });
  const backend = bench.repository("Backend API");
  const docs = bench.directory("docs");
  const first = await bench.run({ action: "add", path: backend, mode: "write" });
  expect(first.text).toBe("Dodano korzeń backend-api* [zapis] repozytorium " + backend + "\nAdres: backend-api:ścieżka; zmienna terminala DANACO_WORKSPACE_BACKEND_API. Korzeni: 1.");
  const second = await bench.run({ action: "add", path: docs, alias: "dok" });
  expect(second.text).toStartWith("Dodano korzeń dok [tylko odczyt] katalog " + docs);
  const list = await bench.run({ action: "list" }, false);
  expect(list.text).toBe("Przestrzeń robocza: korzeni 2, główny backend-api (*)\nbackend-api* [zapis] repozytorium " + backend + "\ndok [tylko odczyt] katalog " + docs);
  const saved = JSON.parse(readFileSync(join(bench.harness.sessionDir, "native", "session", "workspace", "state.json"), "utf8")) as { primary: string; roots: unknown[] };
  expect([saved.primary, saved.roots.length]).toEqual(["backend-api", 2]);
  expect((await bench.run({ action: "add", path: docs, alias: "inny" })).text).toStartWith("ERR exists: Katalog " + docs + " jest już korzeniem dok.");
  expect((await bench.run({ action: "add", path: bench.directory("x"), alias: "dok" })).text).toStartWith("ERR exists: Alias dok jest już zajęty.");
  expect((await bench.run({ action: "add", path: join(backend, "README.md") })).text).toStartWith("ERR not_directory");
  expect((await bench.run({ action: "add", path: bench.directory("___"), primary: true })).text).toStartWith("Dodano korzeń root* [tylko odczyt] katalog");
  expect((await bench.run({ action: "add", path: bench.directory("y") })).text).toStartWith("ERR too_many: Przestrzeń robocza ma już 3 korzeni.");
});

test("status: stan git każdego repozytorium jednym wynikiem", async () => {
  bench = openBench();
  const { backend } = await twoRoots();
  const origin = bench.directory("origin.git");
  bench.git(origin, "init", "--quiet", "--bare");
  bench.git(backend, "remote", "add", "origin", origin);
  bench.git(backend, "push", "--quiet", "--set-upstream", "origin", "main");
  bench.write(join(backend, "src/new.ts"), "export {};\n");
  bench.git(backend, "add", "src/new.ts");
  bench.git(backend, "commit", "--quiet", "-m", "druga");
  bench.write(join(backend, "src/app.ts"), "export const a = 2;\n");
  bench.write(join(backend, "staged.txt"), "x\n");
  bench.git(backend, "add", "staged.txt");
  bench.write(join(backend, "notatka.txt"), "y\n");
  const status = await bench.run({ action: "status" }, false);
  expect(status.text).toBe("backend [zapis] main (przed 1, za 0): w poczekalni 1, zmienione 1, nieśledzone 1\ndocs [tylko odczyt] katalog bez repozytorium");
  const clean = bench.repository("czyste");
  await bench.run({ action: "add", path: clean });
  expect((await bench.run({ action: "status", aliases: ["czyste"] }, false)).text).toBe("czyste [tylko odczyt] main (bez gałęzi zdalnej): czysto");
  expect((await bench.run({ action: "status", aliases: ["brak"] }, false)).text).toStartWith("ERR not_found: Przestrzeń robocza nie ma korzenia brak.");
});

test("diff: podsumowanie zmian we wszystkich repozytoriach", async () => {
  bench = openBench();
  const { backend } = await twoRoots();
  const frontend = bench.repository("frontend", { "a.css": "a {}\n", "b.css": "b {}\n", "c.css": "c {}\n", "d.css": "d {}\n" });
  await bench.run({ action: "add", path: frontend, mode: "write" });
  expect((await bench.run({ action: "diff" }, false)).text).toBe("Zmiany w 0 z 3 korzeni: plików 0, +0 −0\nbackend: bez zmian\ndocs: katalog bez repozytorium\nfrontend: bez zmian");
  bench.write(join(backend, "src/app.ts"), "export const a = 2;\nexport const b = 3;\n");
  bench.write(join(backend, "nowy.txt"), "n\n");
  for (const [name, lines] of [["a.css", 1], ["b.css", 4], ["c.css", 3], ["d.css", 2]] as const) bench.write(join(frontend, name), "x {}\n".repeat(lines));
  const diff = await bench.run({ action: "diff" }, false);
  expect(diff.text.split("\n")).toEqual([
    "Zmiany w 2 z 3 korzeni: plików 5, +12 −5",
    "backend: plików 1, +2 −1, nieśledzone 1",
    "  src/app.ts +2 −1",
    "docs: katalog bez repozytorium",
    "frontend: plików 4, +10 −4",
    "  b.css +4 −1",
    "  c.css +3 −1",
    "  d.css +2 −1",
  ]);
  const empty = bench.directory("pusty");
  bench.git(empty, "init", "--quiet");
  bench.write(join(empty, "a.txt"), "a\n");
  bench.git(empty, "add", "a.txt");
  await bench.run({ action: "add", path: empty });
  expect((await bench.run({ action: "diff", aliases: ["pusty"] }, false)).text).toContain("pusty: plików 1, +1 −0");
});

test("set: tryb, repozytorium główne i zakres zapisu", async () => {
  bench = openBench();
  const { backend } = await twoRoots();
  const changed = await bench.run({ action: "set", alias: "docs", mode: "write", primary: true, write_scope: ["api/", "./", "guides"] });
  expect(changed.text.split("\n")[0]).toBe("Zmieniono docs: tryb zapis; zakres zapisu api, guides; repozytorium główne");
  expect((await bench.run({ action: "list" }, false)).text).toContain("docs* [zapis] katalog " + join(bench.base, "docs") + " (zakres zapisu: api, guides)");
  expect((await bench.run({ action: "set", alias: "docs", write_scope: [] })).text).toContain("zakres zapisu cały korzeń");
  expect((await bench.run({ action: "set", alias: "docs" })).text).toStartWith("ERR invalid_argument: Polecenie set wymaga parametru mode, primary albo write_scope.");
  expect((await bench.run({ action: "set", alias: "docs", write_scope: ["../backend"] })).text).toStartWith("ERR invalid_argument: Zakres zapisu ../backend");
  expect((await bench.run({ action: "set", alias: "docs", write_scope: ["/etc"] })).text).toStartWith("ERR invalid_argument");
  expect((await bench.run({ action: "set", alias: "brak", mode: "read" })).text).toStartWith("ERR not_found");
  expect(loadState(new SessionStore(bench.harness.env)).roots.map((root) => [root.alias, root.mode, root.path])).toEqual([["backend", "write", backend], ["docs", "write", join(bench.base, "docs")]]);
});

test("remove: odłączenie korzenia bez zmiany plików; korzeń główny wymaga wskazania następcy", async () => {
  bench = openBench();
  const { backend, docs } = await twoRoots();
  expect((await bench.run({ action: "remove", alias: "backend" })).text).toStartWith("ERR primary_root");
  expect((await bench.run({ action: "remove", alias: "docs" })).text).toBe("Odłączono korzeń docs (" + docs + "); pliki pozostały bez zmian. Korzeni: 1.");
  expect((await bench.run({ action: "remove", alias: "backend" })).text).toContain("Korzeni: 0.");
  expect(existsSync(join(backend, "README.md"))).toBe(true);
  expect((await bench.run({ action: "status" }, false)).text).toStartWith("ERR workspace_empty");
});

test("interfejs przestrzeni: adres alias:ścieżka, odmowa zapisu w trybie tylko do odczytu, poza korzeniami i poza zakresem", async () => {
  bench = openBench();
  const free = access();
  expect(free.active()).toBe(false);
  expect(free.check("write", "/dowolna/sciezka")).toBe("/dowolna/sciezka");
  expect([free.primary(), free.environment()]).toEqual([null, {}]);
  const { backend, docs } = await twoRoots();
  const nested = bench.directory("backend/vendor");
  await bench.run({ action: "add", path: nested, alias: "vendor" });
  await bench.run({ action: "set", alias: "backend", write_scope: ["src"] });
  const workspace = access();
  expect([workspace.active(), workspace.roots().length, workspace.primary()?.alias]).toEqual([true, 3, "backend"]);
  expect(workspace.check("write", "backend:src/app.ts")).toBe(join(backend, "src/app.ts"));
  expect(workspace.check("write", "src/nowy.ts")).toBe(join(backend, "src/nowy.ts"));
  expect(workspace.check("write", "nowy.ts", join(backend, "src"))).toBe(join(backend, "src/nowy.ts"));
  expect(workspace.resolve("backend:/src/app.ts")).toMatchObject({ path: join(backend, "src/app.ts"), relative: "src/app.ts" });
  expect(workspace.resolve("backend:").relative).toBe("");
  expect(workspace.resolve("nieznany:plik").path).toBe(join(backend, "nieznany:plik"));
  expect(codeOf(() => workspace.check("write", "backend:README.md"))).toBe("workspace_scope");
  expect(codeOf(() => workspace.check("delete", "docs:plan.md"))).toBe("workspace_read_only");
  expect(workspace.check("read", "docs:plan.md")).toBe(join(docs, "plan.md"));
  expect(codeOf(() => workspace.check("write", "backend:vendor/lib.js"))).toBe("workspace_read_only");
  expect(workspace.locate(join(nested, "lib.js"))?.alias).toBe("vendor");
  expect(workspace.locate("/etc/hosts")).toBeNull();
  expect(codeOf(() => workspace.check("write", "backend:../docs/x"))).toBe("workspace_outside");
  symlinkSync("/etc", join(backend, "src", "wyjscie"));
  expect(codeOf(() => workspace.check("write", "backend:src/wyjscie/hosts"))).toBe("workspace_outside");
  expect(codeOf(() => workspace.check("write", join(bench.base, "inne", "plik.txt")))).toBe("workspace_outside");
  expect([workspace.allows("write", "docs:a"), workspace.allows("write", "backend:src/a"), workspace.allows("read", "/etc/hosts")]).toEqual([false, true, true]);
  expect(workspace.check("write", join(bench.harness.sessionDir, "work", "notatka.md"))).toBe(join(bench.harness.sessionDir, "work", "notatka.md"));
  const extra = access({ TMPDIR: join(bench.base, "tmp"), DANACO_TOOLS_SESSION_WORKSPACE_EXTRA_WRITE: join(bench.base, "inne") + ":" });
  expect(extra.allows("write", join(bench.base, "inne", "plik.txt"))).toBe(true);
  expect(extra.allows("write", join(bench.base, "tmp", "x"))).toBe(true);
  expect(workspace.environment()).toEqual({ DANACO_WORKSPACE_BACKEND: backend, DANACO_WORKSPACE_DOCS: docs, DANACO_WORKSPACE_VENDOR: nested, DANACO_WORKSPACE_PRIMARY: backend });
});

test("resolve: ścieżka bezwzględna, korzeń i rozstrzygnięcie zapisu", async () => {
  bench = openBench();
  const { backend, docs } = await twoRoots();
  expect((await bench.run({ action: "resolve", address: "backend:src/app.ts" }, false)).text).toBe(join(backend, "src/app.ts") + "\nkorzeń backend [zapis]; zapis dozwolony");
  expect((await bench.run({ action: "resolve", address: "docs:a.md" }, false)).text).toBe(join(docs, "a.md") + "\nkorzeń docs [tylko odczyt]; zapis niedozwolony (workspace_read_only)");
  expect((await bench.run({ action: "resolve", address: "/etc/hosts" }, false)).text).toBe("/etc/hosts\npoza korzeniami; zapis niedozwolony (workspace_outside)");
  expect((await bench.run({ action: "resolve", address: "backend:../../x" }, false)).text).toStartWith("ERR workspace_outside: Adres backend:../../x wychodzi poza korzeń backend.");
  expect((await bench.run({ action: "resolve", address: "backend:.env" }, false)).text).toStartWith("ERR protected_path");
});

test("search: pliki i treść we wszystkich korzeniach z grupowaniem według aliasu", async () => {
  const calls: unknown[] = [];
  const search = {
    files: async (request: { root: string; pattern: string; limit: number }) => {
      calls.push(request);
      return request.root.endsWith("backend") ? [join(request.root, "src/app.ts"), join(request.root, ".env"), "wzgledna.ts"] : [];
    },
    content: async (request: { root: string; pattern: string; glob?: string; limit: number }) => {
      calls.push(request);
      return Array.from({ length: request.limit }, (_, index) => ({ path: join(request.root, "plik-" + String(index) + ".md"), line: index + 1, text: "  trafienie " + "x".repeat(index === 0 ? 150 : 3) }));
    },
  };
  bench = openBench({ services: { workspace_search: search } });
  const { backend, docs } = await twoRoots();
  const files = await bench.run({ action: "search", name: "*.ts" }, false);
  expect(files.text).toBe("backend: trafień 2\n  backend:src/app.ts\n  backend:wzgledna.ts\ndocs: brak trafień");
  expect(calls[0]).toEqual({ root: backend, pattern: "*.ts", limit: 6 });
  const content = await bench.run({ action: "search", pattern: "trafienie", name: "*.md", limit: 2, aliases: ["docs"] }, false);
  expect(content.text.split("\n")).toEqual(["docs: trafień 2 (pokazano 2, jest więcej)", "  docs:plik-0.md:1 trafienie " + "x".repeat(90) + "…", "  docs:plik-1.md:2 trafienie xxx"]);
  expect(calls.at(-1)).toEqual({ root: docs, pattern: "trafienie", glob: "*.md", limit: 3 });
  await bench.run({ action: "search", pattern: "a" }, false);
  expect(calls.at(-1)).toEqual({ root: docs, pattern: "a", limit: 6 });
  expect((await bench.run({ action: "search" }, false)).text).toStartWith("ERR invalid_argument: Polecenie search wymaga parametru pattern albo name.");
});

test("checkpoint: wspólny punkt wszystkich korzeni przez podłączony interfejs", async () => {
  const made: unknown[] = [];
  const checkpoints = {
    create: async (request: { alias: string; label: string }) => {
      made.push(request);
      if (request.label === "awaria" && request.alias === "docs") throw new Error("brak miejsca");
      return { id: "cp-" + request.alias + "-" + String(made.length) };
    },
  };
  bench = openBench({ services: { workspace_checkpoint: checkpoints } });
  const { backend } = await twoRoots();
  const done = await bench.run({ action: "checkpoint", label: "przed migracją" }, false);
  expect(done.text).toBe("wcp-1 „przed migracją”: punktów 2 z 2\n  backend: cp-backend-1\n  docs: cp-docs-2");
  expect(made[0]).toEqual({ alias: "backend", path: backend, label: "przed migracją", repository: true });
  const record = JSON.parse(readFileSync(join(bench.harness.sessionDir, "native", "session", "workspace", "checkpoints", "wcp-1.json"), "utf8")) as { id: string; points: unknown[] };
  expect([record.id, record.points.length]).toEqual(["wcp-1", 2]);
  const failed = await bench.run({ action: "checkpoint", label: "awaria" }, false);
  expect(failed.isError).toBe(true);
  expect(failed.text).toBe("wcp-2 „awaria”: punktów 1 z 2\n  backend: cp-backend-3\n  docs: BŁĄD brak miejsca");
  expect((await bench.run({ action: "checkpoint", aliases: ["docs"] }, false)).text).toStartWith("wcp-3 „punkt wspólny”: punktów 1 z 1");
});

test("search i checkpoint bez podłączonego interfejsu dają błąd usługi", async () => {
  bench = openBench();
  await twoRoots();
  expect((await bench.run({ action: "search", name: "*" }, false)).text).toContain("service_missing");
  expect((await bench.run({ action: "checkpoint" }, false)).text).toContain("service_missing");
});

test("stan trwały: plik uszkodzony i wpisy niepoprawne są pomijane", async () => {
  bench = openBench();
  const session = new SessionStore(bench.harness.env);
  const file = join(bench.harness.sessionDir, "native", "session", "workspace", "state.json");
  mkdirSync(join(file, ".."), { recursive: true });
  writeFileSync(file, "{nie json");
  expect(loadState(session)).toEqual({ primary: null, roots: [] });
  writeFileSync(file, JSON.stringify({ primary: "brak", roots: [{ alias: "a", path: "/a", mode: "read", scope: [] }, { alias: 1 }, null] }));
  expect(loadState(session)).toMatchObject({ primary: "a", roots: [{ alias: "a" }] });
  writeFileSync(file, JSON.stringify({ roots: "x" }));
  expect(loadState(session).roots).toEqual([]);
});

test("rozbiór wyjścia git: konflikty, zmiany nazw i pliki binarne", () => {
  const status = parseStatus("# branch.oid abc\n# branch.head feature/x\n# branch.upstream origin/feature/x\n# branch.ab +3 -2\n1 M. N... 1 1 1 a b plik.ts\n2 R. N... 1 1 1 a b R100 nowy.ts\tstary.ts\n1 .M N... 1 1 1 a b inny.ts\nu UU N... 1 1 1 1 a b c konflikt.ts\n? nowy.txt\n! ignorowany\n");
  expect(status).toEqual({ repository: true, branch: "feature/x", upstream: "origin/feature/x", ahead: 3, behind: 2, staged: 2, unstaged: 1, untracked: 1, conflicted: 1 });
  expect(parseNumstat("3\t1\tsrc/a.ts\n-\t-\tobraz.png\n\n")).toEqual([{ path: "src/a.ts", added: 3, removed: 1 }, { path: "obraz.png", added: 0, removed: 0 }]);
});
