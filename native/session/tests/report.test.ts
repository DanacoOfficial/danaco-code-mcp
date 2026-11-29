// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import type { TestHarness } from "../../core/testing.ts";
import type { EvidenceEntry, RevisionEntry, TaskEntry } from "../index.ts";
import { call, dispose, sessionHarness } from "./support.ts";

const TASKS: TaskEntry[] = [
  { id: "1", subject: "Zbuduj rdzeń", status: "completed", summary: "gotowe" },
  { id: "2", subject: "Napisz testy", status: "in_progress" },
  { id: "3", subject: "Scal gałąź", status: "pending", blockedBy: ["2"] },
  { id: "4", subject: "Opisz zmiany", status: "pending" },
];

const EVIDENCE: EvidenceEntry[] = [
  { id: "ev-1", kind: "test", verdict: "pass", text: "bun test: 40 zaliczonych", ref: "1" },
  { id: "ev-2", kind: "gate", verdict: "fail", text: "pokrycie 71%" },
];

const REVISIONS: RevisionEntry[] = [{ hash: "0123456789abcdef", subject: "feat(session): dodaj raport", files: 4 }, { hash: "fedcba9876543210", subject: "test(session): dodaj testy" }];

function services(): Record<string, unknown> {
  return { tasks: { list: () => TASKS }, verify: { list: () => EVIDENCE }, git: { revisions: () => REVISIONS } };
}

let harness: TestHarness;
const extraDirs: string[] = [];

afterEach(async () => {
  await dispose(harness);
  for (const directory of extraDirs.splice(0)) rmSync(directory, { recursive: true, force: true });
});

function reportDir(): string {
  return join(harness.sessionDir, "native", "session", "report");
}

test("add dopisuje wpisy, pomija powtórzone i zapisuje tytuł ze streszczeniem", async () => {
  harness = sessionHarness();
  const first = await call(harness, "Report", { action: "add", title: "Etap  pierwszy", summary: "Rdzeń gotowy.", items: [{ kind: "done", text: "Dodano   test" }, { kind: "next", text: "Scalić gałąź", ref: "3" }] });
  expect(first.text).toBe("dodano 2 (done 1, next 1); razem 2");
  const second = await call(harness, "Report", { action: "add", items: [{ kind: "done", text: "Dodano test" }, { kind: "problem", text: "Brak pokrycia" }] });
  expect(second.text).toBe("dodano 1 (problem 1), pominięto powtórzone 1; razem 3");
  const meta = await call(harness, "Report", { action: "add", summary: "Nowe streszczenie." });
  expect(meta.text).toBe("zapisano tytuł i streszczenie");
  const shown = await call(harness, "Report", { action: "show" });
  expect(shown.text.split("\n")).toEqual(["wpisy 3: done 1, problem 1, next 1 | Etap pierwszy", "1 [done] Dodano test", "2 [next] Scalić gałąź [3]", "3 [problem] Brak pokrycia"]);
  expect((shown.data as { summary: string }).summary).toBe("Nowe streszczenie.");
  const quiet = await call(harness, "Report", { action: "show", verbosity: "quiet" });
  expect(quiet.text).toBe("wpisy 3: done 1, problem 1, next 1 | Etap pierwszy");
});

test("add odrzuca wywołanie bez treści, wpis zbyt długi i pola ponad limit Operatora", async () => {
  harness = sessionHarness({ env: { DANACO_TOOLS_SESSION_ITEM_TEXT_MAX: "10", DANACO_TOOLS_SESSION_ITEMS_PER_CALL: "2", DANACO_TOOLS_SESSION_TITLE_MAX: "5", DANACO_TOOLS_SESSION_SUMMARY_MAX: "5", DANACO_TOOLS_SESSION_ITEM_REF_MAX: "3" } });
  expect((await call(harness, "Report", { action: "add" })).text).toContain("ERR invalid_argument: Polecenie add wymaga items, title albo summary.");
  expect((await call(harness, "Report", { action: "add", items: [{ kind: "done", text: "zdecydowanie za długi wpis" }] })).text).toContain("text do 10 znaków");
  expect((await call(harness, "Report", { action: "add", items: [{ kind: "done", text: "a" }, { kind: "done", text: "b" }, { kind: "done", text: "c" }] })).text).toContain("najwyżej 2 wpisów");
  expect((await call(harness, "Report", { action: "add", items: [{ kind: "done", text: "a", ref: "długi" }] })).text).toContain("Pole ref wpisu");
  expect((await call(harness, "Report", { action: "add", title: "za długi tytuł", items: [{ kind: "done", text: "a" }] })).text).toContain("Pole title");
  expect((await call(harness, "Report", { action: "add", summary: "za długie" })).text).toContain("Pole summary");
  expect(existsSync(join(reportDir(), "items.jsonl"))).toBe(false);
  const receipt = harness.executor.submit("Report", { action: "add", items: [{ kind: "inny", text: "a" }] });
  expect(receipt.accepted).toBe(false);
  expect(harness.executor.submit("Report", { action: "show", export_format: "md" }).accepted).toBe(false);
});

test("render jest poleceniem domyślnym: plik w katalogu sesji, liczniki sekcji i ostatnie pozycje", async () => {
  harness = sessionHarness({ services: services() });
  await call(harness, "SessionProbe");
  await call(harness, "SessionProbe", { mode: "fail" });
  await call(harness, "SessionProbe", { mode: "edit", path: join(harness.sessionDir, "plik.txt") });
  const event = await call(harness, "Report", { title: "Raport etapu", items: [{ kind: "done", text: "Testy przechodzą", ref: "ev-1" }, { kind: "decision", text: "Zostajemy przy Bun" }] });
  const lines = event.text.split("\n");
  expect(lines[0]).toMatch(/^raport: wykonane 3, problemy 2, decyzje 1, następne 2, dowody 2, zmiany 3 \| etag=[0-9a-f]{12}$/);
  const file = join(reportDir(), "report.md");
  expect(lines[1]).toBe("plik: $DANACO_SESSION/native/session/report/report.md");
  expect(lines.length).toBe(7);
  expect(lines[2]).toBe("[problemy] Zadanie 3 zablokowane: Scal gałąź (czeka na 2)");
  expect(event.text.length).toBeLessThanOrEqual(1000);
  const markdown = readFileSync(file, "utf8");
  expect(markdown).toContain("# Raport etapu");
  expect(markdown).toContain("## Wykonane (3)");
  expect(markdown).toContain("- Testy przechodzą [ev-1] [dowód ev-1: pass]");
  expect(markdown).toContain("- Zadanie 1: Zbuduj rdzeń — gotowe [dowód ev-1: pass]");
  expect(markdown).toContain("- Wywołania narzędzi: SessionProbe ×2");
  expect(markdown).toContain("- SessionProbe error ×1");
  expect(markdown).toContain("- ev-2 gate fail: pokrycie 71%");
  expect(markdown).toContain("- W toku 2: Napisz testy");
  expect(markdown).toContain("- Do podjęcia 4: Opisz zmiany");
  expect(markdown).toMatch(/- op-1 SessionProbe: plików 1 \+2 −0 — zmiana próbna \[.*plik\.txt\]/);
  expect(markdown).toContain("- rewizja 0123456789: feat(session): dodaj raport (plików 4)");
  expect(markdown).toContain("Źródła: zdarzeń 3, zadań 4, wpisów 2, dowodów 2, operacji 1, rewizji 2. Zakres: session.");
  const data = event.data as { etag: string; report_file: string; counts: { done: number } };
  expect(data.report_file).toBe(file);
  expect(data.counts.done).toBe(3);
  const again = await call(harness, "Report", { unchanged_since: data.etag });
  expect(again.text).toBe("bez zmian etag=" + data.etag + "\nplik: $DANACO_SESSION/native/session/report/report.md");
  const verbose = await call(harness, "Report", { action: "render", verbosity: "verbose", max_chars: 20000 });
  expect(verbose.text).toContain("## Problemy (2)");
  expect(verbose.text.split("\n")[1]).toBe("plik: " + file);
  const json = await call(harness, "Report", { format: "json", fields: ["counts.problem", "scope"] });
  expect(JSON.parse(json.text)).toEqual({ counts: { problem: 2 }, scope: "session" });
});

test("export zapisuje md, html i json w katalogu sesji; format domyślny ustawia Operator", async () => {
  harness = sessionHarness({ env: { DANACO_TOOLS_CORE_REPORT_EXPORT_FORMAT: "json" } });
  const html = await call(harness, "Report", { action: "export", export_format: "html", items: [{ kind: "problem", text: "Znak <b> & \"cudzysłów\"" }] });
  const htmlFile = join(reportDir(), "report.html");
  expect(html.text.split("\n")[1]).toMatch(/^plik: \$DANACO_SESSION\/native\/session\/report\/report\.html \(\d+ zn\.\)$/);
  expect((html.data as { export: { path: string } }).export.path).toBe(htmlFile);
  expect(readFileSync(htmlFile, "utf8")).toContain("<li>Znak &lt;b&gt; &amp; &quot;cudzysłów&quot;</li>");
  await call(harness, "Report", { action: "export" });
  const parsed = JSON.parse(readFileSync(join(reportDir(), "report.json"), "utf8")) as { sections: { problem: string[] } };
  expect(parsed.sections.problem.length).toBe(1);
  await call(harness, "Report", { action: "export", export_format: "md", summary: "Krótko." });
  expect(readFileSync(join(reportDir(), "report.md"), "utf8")).toContain("Krótko.");
});

test("eksport poza katalog sesji wymaga zgody bramki uprawnień", async () => {
  const outside = mkdtempSync(join(process.env["TMPDIR"] ?? tmpdir(), "danaco-session-export-"));
  extraDirs.push(outside);
  let behavior: "allow" | "deny" = "deny";
  harness = sessionHarness({ env: { DANACO_TOOLS_SESSION_EXPORT_DIR: join(outside, "raporty") }, overrides: { permission: () => Promise.resolve({ behavior, reason: "poza zakresem" }) } });
  const denied = await call(harness, "Report", { action: "export" });
  expect(denied.text).toContain("ERR permission_denied");
  expect(existsSync(join(outside, "raporty"))).toBe(false);
  behavior = "allow";
  const allowed = await call(harness, "Report", { action: "export" });
  const copy = allowed.text.split("\n")[2] ?? "";
  expect(copy.startsWith("kopia: " + join(outside, "raporty", "report-"))).toBe(true);
  expect(existsSync(copy.slice("kopia: ".length))).toBe(true);
  await dispose(harness);
  harness = sessionHarness({ env: { DANACO_TOOLS_SESSION_EXPORT_DIR: "wzgledny" } });
  expect((await call(harness, "Report", { action: "export" })).text).toContain("ERR invalid_setting");
});

test("stats liczy zdarzenia oraz czas i znaki na narzędzie z pomiarów rdzenia", async () => {
  harness = sessionHarness({ services: services(), env: { DANACO_TOOLS_SESSION_STATS_TOOLS_SHOWN: "1" } });
  await call(harness, "SessionProbe");
  await call(harness, "SessionProbe", { mode: "big" });
  await call(harness, "SessionProbe", { mode: "fail" });
  await call(harness, "TestProbe", { mode: "deny" });
  harness.executor.submit("TestProbe", { nieznane: 1 });
  await call(harness, "Report", { action: "add", items: [{ kind: "done", text: "wpis" }] });
  const event = await call(harness, "Report", { action: "stats" });
  const lines = event.text.split("\n");
  expect(lines[0]).toMatch(/^events=7 errors=2 denied=1 rejected=1 cut=1 czas=\S+$/);
  expect(lines[1]).toMatch(/^narzędzia: SessionProbe 3× \S+ \d+→\d+zn ucięte 1 błędy 1; \+2$/);
  expect(lines[2]).toBe("wpisy: done 1");
  expect(lines[3]).toBe("zadania: open 3, in_progress 1, blocked 1, ready 1, done 1");
  const verbose = await call(harness, "Report", { action: "stats", verbosity: "verbose" });
  expect(verbose.text).toContain("TestProbe 1×");
  const data = event.data as { by_tool: Record<string, { calls: number }>; tasks: { open: number } };
  expect(data.by_tool["SessionProbe"]?.calls).toBe(3);
  expect(data.tasks.open).toBe(3);
});

test("config wypisuje zmienne ustawione przez Operatora, verbose wszystkie", async () => {
  harness = sessionHarness({ env: { DANACO_TOOLS_SESSION_RECENT_SHOWN: "2", DANACO_TOOLS_SESSION_ETAG_LEN: "x" } });
  const event = await call(harness, "Report", { action: "config" });
  expect(event.text.split("\n")).toEqual(["zmienne 21, ustawione przez Operatora 2", "DANACO_TOOLS_SESSION_RECENT_SHOWN=2", "DANACO_TOOLS_SESSION_ETAG_LEN=x"]);
  const verbose = await call(harness, "Report", { action: "config", verbosity: "verbose", max_chars: 5000 });
  expect(verbose.text).toContain("DANACO_TOOLS_SESSION_RECENT_SHOWN=2 (env)");
  expect(verbose.text).toContain("DANACO_TOOLS_SESSION_REPORT_ENABLED=1");
  const render = await call(harness, "Report", { items: [{ kind: "done", text: "a" }, { kind: "next", text: "b" }, { kind: "problem", text: "c" }] });
  expect(render.text.split("\n").length).toBe(4);
  expect(render.text.split("\n")[0]).toMatch(/etag=[0-9a-f]{12}$/);
});

test("activity filtruje zdarzenia, stronicuje kursorem i pilnuje granicy Operatora", async () => {
  harness = sessionHarness({ env: { DANACO_TOOLS_SESSION_ACTIVITY_LIMIT_MAX: "10" } });
  for (const mode of ["ok", "fail", "big", "ok", "deny"]) await call(harness, mode === "deny" ? "TestProbe" : "SessionProbe", { mode });
  const all = await call(harness, "Report", { action: "activity", tools: ["SessionProbe", "TestProbe"] });
  const lines = all.text.split("\n");
  expect(lines[0]).toBe("zdarzenia 6 z 6");
  expect(lines[1]).toMatch(/^\d\d:\d\d:\d\d TestProbe error \S+ \d+zn work-5$/);
  expect(lines[2]).toMatch(/^\d\d:\d\d:\d\d TestProbe denied work-5 read/);
  const errors = await call(harness, "Report", { action: "activity", statuses: ["error", "limit"], tools: ["SessionProbe"] });
  expect(errors.text.split("\n")[0]).toBe("zdarzenia 2 z 2");
  expect(errors.text).toContain("SessionProbe ok");
  expect(errors.text).toContain("SessionProbe error");
  expect((await call(harness, "Report", { action: "activity", statuses: ["exited"], tools: ["TestProbe"] })).text.split("\n")[0]).toBe("zdarzenia 0 z 0");
  const page = await call(harness, "Report", { action: "activity", tools: ["SessionProbe"], limit: 3 });
  const head = page.text.split("\n")[0] ?? "";
  expect(head).toMatch(/^zdarzenia 3 z 4 \| cursor=\S+#\d+$/);
  const cursor = (page.data as { next_cursor: string }).next_cursor;
  const older = await call(harness, "Report", { action: "activity", tools: ["SessionProbe"], limit: 3, cursor });
  expect(older.text.split("\n")[0]).toBe("zdarzenia 1 z 4");
  expect(older.text).toContain("work-1");
  expect((await call(harness, "Report", { action: "activity", cursor: "zły" })).text).toContain("ERR invalid_argument: Pole cursor");
  const lowered = await call(harness, "Report", { action: "activity", limit: 11 });
  expect(lowered.isError).toBe(false);
  expect(lowered.text.split("\n")[0]).toMatch(/^zdarzenia 10 z \d+ \| cursor=\S+ \| limit 11 obniżono do limitu Operatora 10$/);
  expect((lowered.data as { limit: number }).limit).toBe(10);
});

test("zakres today i all obejmuje sąsiednie sesje, since ustawia dolną granicę", async () => {
  const root = mkdtempSync(join(process.env["TMPDIR"] ?? tmpdir(), "danaco-session-root-"));
  extraDirs.push(root);
  const other = join(root, "sesja-inna", "native");
  mkdirSync(join(other, "session", "report"), { recursive: true });
  mkdirSync(join(root, "bez-native"), { recursive: true });
  const old = "2020-01-01T10:00:00Z";
  writeFileSync(join(other, "audit.jsonl"), [{ seq: 1, ts: old, session: "sesja-inna", event: "accept", work: "work-1", tool: "Bash", command: null }, { seq: 2, ts: old, session: "sesja-inna", event: "finish", work: "work-1", tool: "Bash", state: "done", ms: 5, chars: 9, omitted: 0 }, { seq: 3, ts: old, session: "sesja-inna", event: "lost", work: "work-1", tool: "Bash" }].map((row) => JSON.stringify(row)).join("\n") + "\nzepsuty wiersz\n[1]\n");
  writeFileSync(join(other, "session", "report", "items.jsonl"), JSON.stringify({ ts: old, kind: "decision", text: "Decyzja dawna" }) + "\n" + JSON.stringify({ kind: "zły" }) + "\n");
  writeFileSync(join(other, "metrics.jsonl"), JSON.stringify({ id: "work-1", tool: "Bash", command: null, state: "done", at: Date.parse(old), queuedMs: 0, runMs: 5, totalMs: 5, chars: 9, delivered: 9, omitted: 0 }) + "\n");
  harness = sessionHarness({ env: { DANACO_TOOLS_SESSION_SESSIONS_DIR: root } });
  await call(harness, "Report", { action: "add", items: [{ kind: "done", text: "Wpis bieżący" }] });
  const all = await call(harness, "Report", { action: "show", scope: "all" });
  expect(all.text).toContain("wpisy 2: done 1, decision 1");
  const today = await call(harness, "Report", { action: "show", scope: "today" });
  expect(today.text.split("\n")[0]).toBe("wpisy 1: done 1");
  const since = await call(harness, "Report", { action: "show", scope: "all", since: "2021-01-01" });
  expect(since.text.split("\n")[0]).toBe("wpisy 1: done 1");
  const stats = await call(harness, "Report", { action: "stats", scope: "all", since: "2019-12-31T00:00:00Z" });
  expect(stats.text).toContain("Bash 1× 5ms 9zn");
  const activity = await call(harness, "Report", { action: "activity", scope: "all", tools: ["Bash"] });
  expect(activity.text.split("\n")[0]).toBe("zdarzenia 1 z 1");
  const render = await call(harness, "Report", { scope: "all" });
  expect((render.data as { report_file: string }).report_file).toBe(join(reportDir(), "report-all.md"));
  expect((await call(harness, "Report", { action: "show", since: "wczoraj" })).text).toContain("ERR invalid_argument: Pole since");
  expect((await call(harness, "Report", { action: "show", since: "2026-13-45" })).text).toContain("ERR invalid_argument: Pole since");
});

test("błędy interfejsów trafiają do sekcji problemów, wyłączenie narzędzia zgłasza błąd", async () => {
  const failing = { tasks: { list: () => Promise.reject(new Error("magazyn niedostępny")) }, verify: { list: () => Promise.reject("brak") }, git: { revisions: () => Promise.reject(new Error("brak repozytorium")) } };
  harness = sessionHarness({ services: failing });
  const event = await call(harness, "Report");
  const markdown = readFileSync((event.data as { report_file: string }).report_file, "utf8");
  expect(markdown).toContain("- zadania: błąd odczytu (magazyn niedostępny)");
  expect(markdown).toContain("- dowody: błąd odczytu (brak)");
  expect(markdown).toContain("- rewizje: błąd odczytu (brak repozytorium)");
  await dispose(harness);
  harness = sessionHarness({ env: { DANACO_TOOLS_SESSION_REPORT_ENABLED: "off" } });
  expect((await call(harness, "Report")).text).toContain("ERR disabled");
});

test("raport dużej sesji: streszczenie w limicie znaków, sekcje pliku ograniczone ustawieniem Operatora", async () => {
  harness = sessionHarness({ env: { DANACO_TOOLS_SESSION_REPORT_MAX_LINES: "5" } });
  const items = Array.from({ length: 40 }, (_unused, index) => ({ kind: "done", text: "Pozycja numer " + index + " " + "opis ".repeat(30) }));
  const event = await call(harness, "Report", { items });
  expect(event.omitted).toBe(0);
  expect(event.text.length).toBeLessThanOrEqual(1000);
  expect(event.text.split("\n")[0]).toMatch(/^raport: wykonane 40 \| etag=/);
  const markdown = readFileSync(join(reportDir(), "report.md"), "utf8");
  expect(markdown).toContain("## Wykonane (40)");
  expect(markdown).toContain("- … +35");
  expect(event.resultPath.startsWith(harness.sessionDir)).toBe(true);
});

test("render pomija puste sekcje, a ścieżkę pliku podaje względem katalogu sesji", async () => {
  harness = sessionHarness();
  const empty = await call(harness, "Report");
  expect(empty.text.split("\n")).toEqual([expect.stringMatching(/^raport: pusty \| etag=[0-9a-f]{12}$/), "plik: $DANACO_SESSION/native/session/report/report.md"]);
  await call(harness, "SessionProbe");
  const filled = await call(harness, "Report");
  const lines = filled.text.split("\n");
  expect(lines[0]).toMatch(/^raport: wykonane 1 \| etag=[0-9a-f]{12}$/);
  expect(lines[2]).toBe("[wykonane] Wywołania narzędzi: SessionProbe ×1");
  expect(filled.text.length).toBeLessThan(160);
  expect((filled.data as { report_file: string }).report_file).toBe(join(reportDir(), "report.md"));
  const long = await call(harness, "Report", { items: [{ kind: "next", text: "krok ".repeat(60) }] });
  expect(long.text.split("\n").every((line) => line.length <= 123)).toBe(true);
});

test("stats i activity pomijają własne wywołanie, a exited wskazuje kod wyjścia z rejestru rdzenia", async () => {
  harness = sessionHarness();
  await call(harness, "SessionProbe");
  await call(harness, "SessionProbe", { mode: "exit" });
  await call(harness, "SessionProbe", { mode: "fail" });
  const stats = await call(harness, "Report", { action: "stats" });
  expect(stats.text.split("\n")[0]).toMatch(/^events=3 errors=1 exited=1 czas=\S+$/);
  expect(stats.data).toMatchObject({ events: 3, running: 0, exited: 1 });
  const exited = await call(harness, "Report", { action: "activity", statuses: ["exited"] });
  const lines = exited.text.split("\n");
  expect(lines[0]).toBe("zdarzenia 1 z 1");
  expect(lines[1]).toMatch(/^\d\d:\d\d:\d\d SessionProbe ok \S+ \d+zn work-2 exit=3$/);
  const all = await call(harness, "Report", { action: "activity" });
  expect(all.text).not.toContain("running");
  expect(all.text).toContain("Report.stats ok");
});

test("stats skraca wiersz narzędzia: znaki doręczone tylko przy różnicy, duże liczby w tysiącach", async () => {
  harness = sessionHarness();
  for (let index = 0; index < 3; index += 1) await call(harness, "SessionProbe", { mode: "big" });
  await call(harness, "TestProbe");
  const stats = await call(harness, "Report", { action: "stats" });
  expect(stats.text.split("\n")[1]).toMatch(/^narzędzia: SessionProbe 3× \S+ 15\.0k→\d+zn ucięte 3; TestProbe 1× \S+ 2zn$/);
  expect((stats.data as { by_tool: Record<string, { chars: number }> }).by_tool["SessionProbe"]?.chars).toBe(15000);
});

test("polecenia odczytu raportu startują poza kolejką zadań", async () => {
  harness = sessionHarness();
  for (const action of ["show", "stats", "config", "activity"]) {
    const id = harness.executor.submit("Report", { action }).id ?? "";
    expect(harness.executor.work(id)?.control).toBe(true);
    await harness.channel.result(id);
  }
  const render = harness.executor.submit("Report", {}).id ?? "";
  expect(harness.executor.work(render)?.control).toBe(false);
  await harness.channel.result(render);
});

test("odmowa strażnicy i błąd tego samego zadania dają jedną pozycję problemów", async () => {
  harness = sessionHarness();
  await call(harness, "TestProbe", { mode: "deny" });
  await call(harness, "SessionProbe", { mode: "fail" });
  const event = await call(harness, "Report", { format: "json", fields: ["sections.problem", "counts.problem"] });
  const picked = JSON.parse(event.text) as { sections: { problem: string[] }; counts: { problem: number } };
  expect(picked.counts.problem).toBe(2);
  expect(picked.sections.problem).toEqual(["SessionProbe error ×1", "TestProbe denied (read) ×1"]);
});
