// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, beforeEach, expect, test } from "bun:test";
import { appendFileSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { checkHeaders, toolProblems } from "../../../core/index.ts";
import type { DeliveryEvent, WorkRecord } from "../../../core/index.ts";
import { ManualClock, temporarySession } from "../../../core/testing.ts";
import { MonitorHub, WORK_DEFAULTS, readWorkSettings, tools } from "../index.ts";
import { filterLines, formatCursor, parseCursor, progressPercent, readStream, shapeOutput, tailText, withoutSessionMeta } from "../output.ts";
import { ageMs, lastOutputAt, scanOneWork, scanWorkFiles, shortDuration, stateCode, workNumber } from "../records.ts";
import type { OutputFile } from "../records.ts";

let directory: string;

beforeEach(() => {
  directory = temporarySession("danaco-native-units-");
});

afterEach(() => {
  rmSync(directory, { recursive: true, force: true });
});

function record(id: string, state: WorkRecord["state"], extra: Partial<WorkRecord> = {}): WorkRecord {
  return { id, tool: "Bash", command: null, state, priority: 0, host: process.pid, acceptedAt: 1000, startedAt: 2000, endedAt: null, pids: [], timer: false, note: "", resultPath: "", chars: 0, inputHash: "", ...extra };
}

function outputFile(name: string, text: string): OutputFile {
  const path = join(directory, name);
  writeFileSync(path, text);
  const match = /\.(\d+)\.(stdout|stderr)$/.exec(name);
  return { path, sequence: Number(match?.[1] ?? 1), stream: match?.[2] === "stderr" ? "stderr" : "stdout" };
}

test("narzędzia przechodzą kontrolę nazw rdzenia, a pliki kontrolę nagłówków", () => {
  for (const tool of tools) expect(toolProblems(tool)).toEqual([]);
  expect(tools.map((tool) => tool.name)).toEqual(["Work", "Monitor"]);
  expect(checkHeaders(join(import.meta.dir, ".."))).toEqual([]);
  for (const tool of tools) {
    const text = JSON.stringify(tool.inputSchema) + tool.description;
    expect(text).not.toMatch(new RegExp(["wait_s", "wait_for", "wait_any", "until", "\\bj" + "obs?\\b", "j" + "ob_id"].join("|"), "i"));
    expect(tool.control).toBe(true);
  }
});

test("ustawienia Operatora: wartości domyślne, granice i przełączniki", () => {
  expect(readWorkSettings({})).toEqual(WORK_DEFAULTS);
  const settings = readWorkSettings({
    DANACO_TOOLS_TERMINAL_MONITOR_MAX: "3",
    DANACO_TOOLS_TERMINAL_MONITOR_POLL_MS: "1",
    DANACO_TOOLS_TERMINAL_WORK_STALL_S: "abc",
    DANACO_TOOLS_TERMINAL_WORK_KEEP_INPUT: "off",
    DANACO_TOOLS_TERMINAL_WORK_OPERATOR_CONTROL: "OFF",
    DANACO_TOOLS_TERMINAL_WORK_PROGRESS_REGEX: "(\\d+)%",
  });
  expect(settings.monitorMax).toBe(3);
  expect(settings.monitorPollMs).toBe(20);
  expect(settings.stallS).toBe(300);
  expect(settings.keepInput).toBe(false);
  expect(settings.operatorControl).toBe("off");
  expect(settings.progressRegex).toBe("(\\d+)%");
  expect(readWorkSettings({ DANACO_TOOLS_TERMINAL_WORK_KEEP_INPUT: "" }).keepInput).toBe(true);
});

test("czas, stan i numer zadania", () => {
  expect([0, 1500, 9999, 42_000, 192_000, 7_500_000].map(shortDuration)).toEqual(["0s", "1.5s", "10s", "42s", "3m12s", "2h5m"]);
  expect(workNumber("work-17")).toBe(17);
  expect(ageMs(record("work-1", "queued", { startedAt: null }), 4000)).toBe(3000);
  expect(ageMs(record("work-1", "done", { endedAt: 5000 }), 9000)).toBe(3000);
  expect(stateCode(record("work-1", "lost"), [], 0, 300)).toBe("LOST");
  expect(stateCode(record("work-1", "running"), [], 10 ** 15, 300)).toBe("RUN");
  expect(lastOutputAt([{ path: join(directory, "brak"), stream: "stdout", sequence: 1 }])).toBeNull();
  expect(scanWorkFiles(join(directory, "nie-ma")).states.size).toBe(0);
});

test("wiersz danych sesji terminala znika z wyjścia czytanego z pliku, także doklejony do treści", () => {
  expect(withoutSessionMeta("a\nb\n")).toBe("a\nb\n");
  expect(withoutSessionMeta("uwaga\n\u001edanaco 1 0 /srv/app\n")).toBe("uwaga\n");
  expect(withoutSessionMeta("\u001edanaco 0 0 /srv\n")).toBe("\n");
  expect(withoutSessionMeta("bez końca wiersza\u001edanaco 2 0 /srv")).toBe("bez końca wiersza");
  const shaped = shapeOutput("wynik\n", "błąd programu\n\u001edanaco 1 0 /srv/app\n", { mode: "auto", filter: null, context: 0, dedupe: true, summaryLines: 5, filterMax: 10 });
  expect(shaped.text).not.toContain("danaco");
  expect(shaped.text).toContain("błąd programu");
});

test("pliki jednego zadania są odnajdywane po nazwach bez odczytu katalogu", () => {
  outputFile("work-3.json", "{}");
  outputFile("work-3.0.stdout", "sesja\n");
  outputFile("work-3.1.stdout", "a\n");
  outputFile("work-3.1.stderr", "b\n");
  outputFile("work-3.2.stderr", "c\n");
  outputFile("work-30.1.stdout", "inne\n");
  const one = scanOneWork(directory, "work-3");
  expect([...one.states]).toEqual(["work-3"]);
  expect(one.outputs.get("work-3")).toEqual(scanWorkFiles(directory).outputs.get("work-3"));
  expect(one.outputs.get("work-3")?.map((file) => file.sequence + file.stream)).toEqual(["0stdout", "1stdout", "1stderr", "2stderr"]);
  const missing = scanOneWork(directory, "work-4");
  expect(missing.states.size + missing.outputs.size).toBe(0);
});

test("strumień złożony z plików kolejnych procesów czyta się od przesunięcia", () => {
  const files = [outputFile("work-1.2.stdout", "trzy\ncztery\n"), outputFile("work-1.1.stdout", "raz\ndwa\n"), outputFile("work-1.1.stderr", "e\n")];
  const scanned = scanWorkFiles(directory).outputs.get("work-1") ?? [];
  expect(scanned.map((file) => file.sequence)).toEqual([1, 1, 2]);
  expect(readStream(scanned, "stdout", 0, 1000, true)).toEqual({ text: "raz\ndwa\ntrzy\ncztery\n", next: 20, skipped: 0 });
  expect(readStream(scanned, "stdout", 4, 1000, true).text).toBe("dwa\ntrzy\ncztery\n");
  expect(readStream(scanned, "stdout", 999, 1000, true)).toEqual({ text: "", next: 20, skipped: 0 });
  expect(readStream(files, "stderr", 0, 1000, false).text).toBe("e\n");
  expect(tailText(scanned, 8)).toBe("cztery\n\ne\n");
});

test("zakres ponad limit oddaje początek i koniec z liczbą pominiętych bajtów", () => {
  const lines = Array.from({ length: 200 }, (_, index) => "wiersz " + String(index).padStart(3, "0")).join("\n") + "\nniepełny";
  const file = outputFile("work-2.1.stdout", lines);
  const complete = readStream([file], "stdout", 0, 400, true);
  expect(complete.text).toStartWith("wiersz 000\n");
  expect(complete.text).toMatch(/…\[pominięto \d+ B\]\n/);
  expect(complete.text).toEndWith("niepełny");
  expect(complete.next).toBe(Buffer.byteLength(lines));
  const running = readStream([file], "stdout", 0, 400, false);
  expect(running.text).toEndWith("wiersz 199\n");
  expect(running.next).toBe(Buffer.byteLength(lines) - Buffer.byteLength("niepełny"));
  expect(running.skipped).toBeGreaterThan(0);
});

test("kursor, filtr, postęp i tryby składania", () => {
  expect(parseCursor(undefined)).toEqual({ stdout: 0, stderr: 0 });
  expect(parseCursor("12.7")).toEqual({ stdout: 12, stderr: 7 });
  expect(formatCursor({ stdout: 1, stderr: 2 })).toBe("1.2");
  expect(() => parseCursor("12")).toThrow();
  expect(filterLines("a\nb\na\na", /a/, 0, 2)).toBe("a\na\n(+1 trafień)");
  expect(progressPercent("5% potem 80.5% i tekst", /([\d.]+)%/)).toBe(80.5);
  expect(progressPercent("brak", /(\d+)%/g)).toBeNull();
  expect(progressPercent("10%", null)).toBeNull();
  const options = { mode: "head_tail" as const, filter: null, context: 0, dedupe: true, summaryLines: 2, filterMax: 10 };
  expect(shapeOutput("\u001b[31mczerwony\u001b[0m\r\nok", "FATAL: x", options)).toEqual({ text: "czerwony\nok\nFATAL: x", keep: "both", errors: 1 });
  expect(shapeOutput("a", "", { ...options, mode: "head" }).keep).toBe("head");
});

interface FakeHub {
  hub: MonitorHub;
  clock: ManualClock;
  events: DeliveryEvent[];
  works: WorkRecord[];
}

function fakeHub(overrides: Partial<typeof WORK_DEFAULTS> = {}): FakeHub {
  const clock = new ManualClock(Date.now());
  const events: DeliveryEvent[] = [];
  const works: WorkRecord[] = [];
  const hub = new MonitorHub({
    works: () => works,
    work: (id) => works.find((item) => item.id === id),
    directory,
    clock,
    settings: { ...WORK_DEFAULTS, ...overrides },
    deliver: (event) => events.push(event),
    resultLimit: () => 1000,
    logPath: (subscription) => join(directory, "nie-ma-katalogu", subscription + ".log"),
  });
  return { hub, clock, events, works };
}

const REQUEST = { id: "work-9", workId: "work-1", pattern: null, patternStop: null, stream: "all" as const, maxLines: 50, minIntervalMs: 0, silenceMs: 0 };

test("centrala: zadanie usunięte w trakcie obserwacji kończy subskrypcję", () => {
  const fake = fakeHub();
  fake.works.push(record("work-1", "running"));
  const view = fake.hub.subscribe(REQUEST);
  expect(view.target).toBe("work-1");
  fake.works.length = 0;
  fake.clock.advance(500);
  expect(fake.events.map((event) => event.text)).toEqual(["[koniec subskrypcji work-9: zadanie usunięte; wierszy 0]"]);
  expect(fake.hub.size).toBe(0);
});

test("centrala: zaległość ponad limit odczytu i pamięci jest pomijana z licznikiem, brak pliku zapisu nie przerywa", () => {
  const fake = fakeHub({ monitorReadBytes: 1024, monitorLinesMax: 5 });
  fake.works.push(record("work-1", "running"));
  const path = join(directory, "work-1.1.stdout");
  writeFileSync(path, "");
  fake.hub.subscribe({ ...REQUEST, maxLines: 5 });
  appendFileSync(path, Array.from({ length: 500 }, (_, index) => "wiersz " + index).join("\n") + "\n");
  fake.clock.advance(500);
  const text = fake.events[0]?.text ?? "";
  expect(text.split("\n")[0]).toMatch(/^\(\+\d+ wierszy\)$/);
  expect(text).toEndWith("wiersz 499");
  expect(fake.hub.list()[0]?.logPath).toBe("");
  writeFileSync(path, "po obcięciu\n");
  fake.clock.advance(500);
  expect(fake.events[1]?.text).toBe("po obcięciu");
  fake.hub.close();
  expect(fake.clock.pending).toBe(0);
});
