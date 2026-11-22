// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { existsSync, mkdirSync, readFileSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { ManualClock } from "../../../core/testing.ts";
import type { ModelReply } from "../index.ts";
import { command, createFixture, end, numbered, read, readBase, scripted } from "./helpers.ts";
import type { Fixture, Step } from "./helpers.ts";

let fixture: Fixture | null = null;

afterEach(async () => {
  await fixture?.dispose();
  fixture = null;
});

/** Krok modelu, który nie kończy się przed zatrzymaniem; `reached` spełnia się po jego rozpoczęciu. */
function hanging(): { step: Step; reached: Promise<void> } {
  const gate = Promise.withResolvers<void>();
  return {
    reached: gate.promise,
    step: (request) => {
      gate.resolve();
      return new Promise<ModelReply>((_resolve, reject) => request.signal.addEventListener("abort", () => reject(new Error("przerwano"))));
    },
  };
}

test("uruchomienie wraca natychmiast, a start i wynik końcowy są doręczane zdarzeniami", async () => {
  fixture = createFixture(scripted(readBase()));
  const receipt = fixture.harness.executor.submit("AgentDebug", { action: "start", repository: fixture.repository.root, goal: "Znajdź przyczynę błędu." });
  expect(receipt.accepted).toBe(true);
  expect(["running", "queued"]).toContain(receipt.state);
  expect(fixture.harness.channel.of("result")).toHaveLength(0);
  const event = await fixture.result(receipt.id ?? "");
  const notice = fixture.harness.channel.of("notice")[0];
  expect(notice?.text).toBe("run-1 uruchomiony: plików 4, wierszy 12, limit: bez limitu.");
  expect(event.text.split("\n")[0]).toMatch(/^run-1 ukończony \(pełne pokrycie\): pokrycie 100%, plików 4\/4 \(pozostało 0\), wierszy 12\/12 \(pozostało 0\), edycji 0, ustaleń 0, kroków 5, czas \d+s, tokeny 75, limit: bez limitu$/);
  expect(event.text.length).toBeLessThanOrEqual(1000);
  const directory = join(fixture.harness.sessionDir, "native", "agents", "debug", "run-1");
  for (const name of ["record.json", "scope.json", "coverage.json", "findings.json", "edits.json", "transcript.jsonl"]) expect(existsSync(join(directory, name))).toBe(true);
  expect(readFileSync(join(directory, "transcript.jsonl"), "utf8").trim().split("\n")).toHaveLength(10);
});

test("limit czasu zatrzymuje pracę ze stanem niedokończonym i wykazem nieodczytanych wierszy", async () => {
  const clock = new ManualClock();
  const wait = hanging();
  fixture = createFixture(scripted([() => read("src/alpha.ts"), wait.step]), { clock });
  const id = fixture.start({ time_limit_s: 30 });
  await wait.reached;
  clock.advance(29_000);
  expect(fixture.record().state).toBe("working");
  clock.advance(1000);
  const event = await fixture.result(id);
  expect(event.text).toContain("run-1 niedokończony (limit czasu 30 s): pokrycie 25.0%, plików 1/4 (pozostało 3), wierszy 3/12 (pozostało 9)");
  expect(event.text).toContain("limit: czas 30 s");
  expect(event.text).toContain("pokrycie niepełne; nieodczytane:\n.gitignore: 1\ndocs/guide.md: 1-3\nsrc/beta.ts: 1-5\n");
  expect(event.isError).toBe(false);
  expect(fixture.record()).toMatchObject({ state: "unfinished", reason: "limit czasu 30 s", limit: { seconds: 30, tokens: 0 } });
  expect(event.data).toMatchObject({ complete: false, unread: [{ path: ".gitignore" }, { path: "docs/guide.md" }, { path: "src/beta.ts", ranges: [[1, 5]], lines: 5 }] });
});

test("limit tokenów zatrzymuje pracę ze stanem niedokończonym", async () => {
  const model = scripted(readBase());
  fixture = createFixture(model);
  const event = await fixture.result(fixture.start({ token_limit: 40 }));
  expect(model.steps).toBe(3);
  expect(event.text).toContain("run-1 niedokończony (limit tokenów 40)");
  expect(event.text).toContain("tokeny 45, limit: tokeny 40");
  expect(event.text).toContain("nieodczytane:\n.gitignore: 1\n");
  expect(fixture.record().state).toBe("unfinished");
});

test("tokeny bez danych usługi modelu są szacowane", async () => {
  const model = scripted([], (request) => {
    const unread = ["src/alpha.ts", "src/beta.ts", "docs/guide.md", ".gitignore"][request.messages.filter((message) => message.role === "tool").length];
    return unread === undefined ? { text: end().text, calls: [] } : { text: "", calls: [{ id: "c", name: "Read", input: { file_path: unread } }] };
  });
  fixture = createFixture(model);
  const event = await fixture.result(fixture.start());
  expect(event.text).toContain("(szac.)");
  expect(fixture.record()).toMatchObject({ state: "complete", tokensEstimated: true });
});

test("uruchomienie przez agenta: zatrzymać może uruchamiający i Operator", async () => {
  const wait = hanging();
  fixture = createFixture(scripted([() => read("src/beta.ts"), wait.step]));
  const id = fixture.start();
  await wait.reached;
  expect(fixture.record().launcher).toBe("agent:main");
  const status = await command(fixture, { action: "status" });
  expect(status.text).toMatch(/^run-1 pracuje: pokrycie 41\.6%, plików 1\/4 \(pozostało 3\), wierszy 5\/12 \(pozostało 7\), edycji 0, ustaleń 0, kroków 1, /);
  const coverage = await command(fixture, { action: "coverage", run_id: "run-1" });
  expect(coverage.text).toBe("run-1 pokrycie 41.6%: nieodczytanych plików 3, wierszy 7\n.gitignore: 1\ndocs/guide.md: 1-3\nsrc/alpha.ts: 1-3");
  const stop = await command(fixture, { action: "stop", run_id: "run-1", reason: "dość" }, "operator");
  expect(stop.text).toContain("run-1: zatrzymywanie; wynik końcowy z wykazem nieodczytanych wierszy zostanie doręczony zdarzeniem zadania " + id);
  const event = await fixture.result(id);
  expect(event.text).toContain("run-1 zatrzymany (zatrzymano): pokrycie 41.6%");
  expect(event.text).toContain("nieodczytane:\n.gitignore: 1\ndocs/guide.md: 1-3\nsrc/alpha.ts: 1-3");
  expect(fixture.record().state).toBe("stopped");
  const again = await command(fixture, { action: "stop", run_id: "run-1" });
  expect(again.text).toStartWith("run-1 zatrzymany");
});

test("uruchomienie przez Operatora: agent nie może zatrzymać, Operator może", async () => {
  const wait = hanging();
  fixture = createFixture(scripted([wait.step]));
  const id = fixture.start({}, "operator");
  await wait.reached;
  expect(fixture.record().launcher).toBe("operator");
  const denied = await command(fixture, { action: "stop", run_id: "run-1" });
  expect(denied.text).toBe("ERR not_launcher: Przebieg run-1 może zatrzymać uruchamiający (operator) albo Operator.");
  expect(fixture.record().state).toBe("working");
  await command(fixture, { action: "stop", run_id: "run-1" }, "operator");
  await fixture.result(id);
  expect(fixture.record()).toMatchObject({ state: "stopped", launcher: "operator" });
});

test("uruchamiający agent zatrzymuje własny przebieg, inny agent nie", async () => {
  const wait = hanging();
  fixture = createFixture(scripted([wait.step]), { env: { DANACO_TOOLS_AGENTS_NUMBER: "7", DANACO_TOOLS_AGENTS_DEBUG_MAX_PARALLEL: "1" } });
  const id = fixture.start();
  await wait.reached;
  expect(fixture.record().launcher).toBe("agent:7");
  const second = await command(fixture, { action: "start", repository: fixture.repository.root, goal: "Drugi przebieg równolegle." });
  expect(second.text).toBe("ERR limit: Pracuje już 1 przebiegów; limit sesji to 1.");
  const path = join(fixture.harness.sessionDir, "native", "agents", "debug", "run-1", "record.json");
  const saved = readFileSync(path, "utf8");
  writeFileSync(path, saved.replace('"agent:7"', '"agent:3"'));
  expect((await command(fixture, { action: "stop", run_id: "run-1" })).text).toStartWith("ERR not_launcher");
  writeFileSync(path, saved);
  await command(fixture, { action: "stop", run_id: "run-1" });
  const event = await fixture.result(id);
  expect(event.text).toStartWith("run-1 zatrzymany");
});

test("polecenia status, coverage, findings i list po zakończeniu czytają stan z katalogu sesji", async () => {
  const finding = '```json\n{"findings":[{"place":"src/alpha.ts:2","description":"stała zamiast obliczenia","evidence":"return 1;","edit":null}]}\n```';
  fixture = createFixture(scripted([() => ({ text: finding, calls: [{ id: "a", name: "Read", input: { file_path: "src/alpha.ts" } }] }), ...readBase()]));
  await fixture.result(fixture.start());
  expect((await command(fixture, { action: "list" })).text).toMatch(/^run-1 ukończony 100% plików 4\/4 edycji 0 ustaleń 1 \d+s agent:main \/.+\/repo$/);
  expect((await command(fixture, { action: "coverage" })).text).toBe("run-1 pokrycie 100%: nieodczytanych plików 0, wierszy 0");
  expect((await command(fixture, { action: "findings" })).text).toBe("run-1 ustaleń 1\n1. src/alpha.ts:2 — stała zamiast obliczenia\n   dowód: return 1;");
  expect((await command(fixture, { action: "status" })).text).toStartWith("run-1 ukończony (pełne pokrycie): pokrycie 100%");
  expect((await command(fixture, { action: "status", run_id: "run-9" })).text).toBe("ERR not_found: Brak przebiegu run-9.");
});

test("polecenia bez przebiegów i przebieg bez zadania prowadzącego", async () => {
  fixture = createFixture(scripted(readBase()));
  expect((await command(fixture, { action: "list" })).text).toBe("brak przebiegów");
  expect((await command(fixture, { action: "status" })).text).toBe("ERR not_found: Sesja nie ma żadnego przebiegu.");
  await fixture.result(fixture.start());
  const directory = join(fixture.harness.sessionDir, "native", "agents", "debug");
  mkdirSync(join(directory, "run-2"));
  writeFileSync(join(directory, "run-2", "record.json"), JSON.stringify({ ...fixture.record(), id: "run-2", state: "working", work: "work-999", reason: "" }));
  expect((await command(fixture, { action: "status", run_id: "run-2" })).text).toStartWith("run-2 błąd (zadanie prowadzące nie działa)");
  expect((await command(fixture, { action: "findings", run_id: "run-2" })).text).toBe("run-2 ustaleń 0\nbrak ustaleń");
  expect(fixture.record("run-2").state).toBe("failed");
});

test("zakres: pliki śledzone tekstowe, bez binarnych, ignorowanych, nieśledzonych, dowiązań i usuniętych; zawężenie wzorcem", async () => {
  const model = scripted([], (request) => {
    const listed = [...(request.messages[0]?.text ?? "").matchAll(/\n(\S+): \d/g)].map((match) => match[1] ?? "");
    const next = listed[request.messages.filter((message) => message.role === "tool").length];
    return next === undefined ? end() : read(next);
  });
  fixture = createFixture(model, { files: { "image.bin": new Uint8Array([0, 1]), "build/out.js": "ignored\n", "src/gone.ts": "gone\n", "lib/util.ts": "export {};\n" } });
  symlinkSync(join(fixture.repository.root, "src/alpha.ts"), join(fixture.repository.root, "src/link.ts"));
  fixture.repository.commit();
  rmSync(join(fixture.repository.root, "src/gone.ts"));
  fixture.repository.write("src/untracked.ts", "untracked\n");
  await fixture.result(fixture.start());
  const scope = JSON.parse(readFileSync(join(fixture.harness.sessionDir, "native", "agents", "debug", "run-1", "scope.json"), "utf8")) as { files: { path: string; lines: number }[]; skipped: unknown };
  expect(scope.files.map((file) => file.path + ":" + file.lines)).toEqual([".gitignore:1", "docs/guide.md:3", "lib/util.ts:1", "src/alpha.ts:3", "src/beta.ts:5"]);
  expect(scope.skipped).toEqual({ binary: 1, protected: 0, missing: 1, links: 1 });
  const narrowed = await fixture.result(fixture.start({ scope: ["src/**", "./lib/*.ts"] }));
  expect(narrowed.text).toContain("run-2 ukończony");
  expect(fixture.record("run-2")).toMatchObject({ patterns: ["src/**", "./lib/*.ts"], totals: { files: 3, lines: 9 } });
});

test("odmowy uruchomienia: katalog spoza repozytorium, podkatalog, pusty zakres, wzorzec poza repozytorium, brak usługi modelu, brak zgody", async () => {
  fixture = createFixture(scripted([]));
  const start = (input: Record<string, unknown>): Promise<string> => command(fixture as Fixture, { action: "start", repository: fixture?.repository.root, goal: "Znajdź przyczynę błędu.", ...input }).then((event) => event.text);
  expect(await start({ repository: fixture.repository.base })).toStartWith("ERR not_repository: Katalog nie jest repozytorium git");
  expect(await start({ repository: join(fixture.repository.root, "src") })).toStartWith("ERR not_repository: Katalog nie jest katalogiem głównym repozytorium");
  expect(await start({ repository: join(fixture.repository.root, "none") })).toStartWith("ERR not_found");
  expect(await start({ scope: ["nomatch/**"] })).toBe("ERR empty_scope: Zakres nie zawiera żadnego pliku tekstowego śledzonego przez git. Wzorce: nomatch/**.");
  expect(await start({ scope: ["../*"] })).toStartWith("ERR outside_repository: Wzorzec zakresu zawiera człon „..”");
  expect(await start({ scope: ["/etc/*"] })).toStartWith("ERR outside_repository: Wzorzec zakresu jest ścieżką bezwzględną");
  expect(fixture.harness.executor.submit("AgentDebug", { action: "start", repository: fixture.repository.root, goal: "krótki" }).accepted).toBe(false);
  expect(fixture.harness.executor.submit("AgentDebug", { action: "status", wait_s: 3 }).accepted).toBe(false);
  await fixture.dispose();
  fixture = createFixture(scripted([]), { withoutModel: true });
  expect(await start({})).toStartWith("ERR service_missing");
  await fixture.dispose();
  fixture = createFixture(scripted([]), { permission: async () => ({ behavior: "deny", reason: "test" }) });
  expect(await start({})).toBe("ERR permission_denied: Brak zgody na pracę agenta debugowania w repozytorium: test.");
});

test("błąd usługi modelu kończy przebieg stanem błędu z wykazem braków", async () => {
  fixture = createFixture(
    scripted([
      () => read("src/alpha.ts"),
      () => {
        throw new Error("usługa niedostępna");
      },
    ]),
  );
  const event = await fixture.result(fixture.start({ model: "model-x" }));
  expect(event.isError).toBe(true);
  expect(event.text).toContain("run-1 błąd (błąd usługi modelu: usługa niedostępna): pokrycie 25.0%");
  expect(fixture.record()).toMatchObject({ state: "failed", model: "model-x" });
});

test("rozmowa ponad limit jest skracana ze streszczeniem stanu, a praca trwa do pełnego pokrycia", async () => {
  const files: Record<string, string> = {};
  for (let index = 0; index < 8; index += 1) files["big/file" + index + ".txt"] = numbered(40, "wiersz pliku " + index);
  const summaries: string[] = [];
  const order = Object.keys(files);
  const model = scripted([...order.map((path): Step => () => read(path)), ...readBase()], (request) => {
    summaries.push(...request.messages.filter((message) => message.role === "user" && message.text.startsWith("[Wcześniejsze kroki")).map((message) => message.text));
    return end();
  });
  const sizes: number[] = [];
  const original = model.step.bind(model);
  model.step = (request) => {
    sizes.push(request.messages.reduce((sum, message) => sum + message.text.length, 0));
    return original(request);
  };
  fixture = createFixture(model, { env: { DANACO_TOOLS_AGENTS_DEBUG_CONTEXT_CHARS: "2500" }, files });
  const event = await fixture.result(fixture.start());
  expect(event.text).toContain("run-1 ukończony");
  expect(Math.max(...sizes)).toBeLessThan(4500);
  expect(summaries[0]).toContain("[Wcześniejsze kroki usunięto z rozmowy.] Stan: pokrycie 100% (wierszy 332 z 332, plików 12 z 12).");
  expect(summaries[0]).toContain("Nieodczytane:\nbrak\nUstalenia przyjęte:\nbrak ustaleń\nEdycje: brak");
});
