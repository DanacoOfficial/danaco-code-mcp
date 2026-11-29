// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { expect, test } from "bun:test";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { checkHeaders, checkLicenses, toolProblems } from "../../core/index.ts";
import { activityLine, attachExits, beforeCursor, countActivity, matchesStatus, readActivity, scopeDirectories, scopeStart, withoutCall } from "../activity.ts";
import type { ActivityEvent } from "../activity.ts";
import { clip, clockTime, compactCount, counterText, etagOf, sessionRef, fileStamp, parseSince, selectFields, shapeOutput, shortDuration } from "../common.ts";
import { tools } from "../index.ts";
import { capLines } from "../report-build.ts";
import { countTasks } from "../services.ts";
import { configRows, sessionSettings } from "../settings.ts";

const PROGRAM_DIR = dirname(import.meta.dir);

function temporaryDir(): string {
  return mkdtempSync(join(process.env["TMPDIR"] ?? tmpdir(), "danaco-session-unit-"));
}

test("definicje narzędzi przechodzą kontrolę nazw, nagłówków, licencji i manifestu", () => {
  expect(tools.map((tool) => tool.name).sort()).toEqual(["Report", "Status"]);
  expect(tools.flatMap((tool) => toolProblems(tool))).toEqual([]);
  expect(checkHeaders(PROGRAM_DIR)).toEqual([]);
  const located = tools.map((tool) => ({ program: "session", directory: PROGRAM_DIR, tool }));
  expect(checkLicenses(dirname(PROGRAM_DIR), located)).toEqual([]);
  const manifest = readFileSync(join(PROGRAM_DIR, "PROGRAM.md"), "utf8");
  for (const tool of tools) expect(manifest).toContain("`" + tool.name + "`");
  for (const command of Object.keys(tools.find((tool) => tool.name === "Report")?.commands?.entries ?? {})) expect(manifest).toContain("`" + command + "`");
});

test("żadne narzędzie nie ma parametru oczekiwania ani trybu pierwszoplanowego", () => {
  const names = tools.flatMap((tool) => Object.keys(tool.inputSchema.properties));
  expect(names.filter((name) => /wait|timeout|background|foreground|save_to/.test(name))).toEqual([]);
  for (const tool of tools) for (const property of Object.values(tool.inputSchema.properties)) expect(property.description).toMatch(/Domyślnie /);
});

test("pomoce tekstowe: skracanie, czas trwania, liczniki, etag, odcisk pliku", () => {
  expect(clip("  jeden\n dwa  ", 20)).toBe("jeden dwa");
  expect(clip("abcdefghij", 5)).toBe("abcd…");
  expect([shortDuration(12), shortDuration(1500), shortDuration(61_000), shortDuration(3_720_000)]).toEqual(["12ms", "1.5s", "1m1s", "1h2m"]);
  expect(clockTime("2026-11-19T10:11:12Z")).toBe("10:11:12");
  expect(clockTime("krótki")).toBe("krótki");
  expect(counterText({ a: 0, b: 2, c: 0 }, ["a"])).toBe("a 0, b 2");
  expect(etagOf(["a"], 2)).toHaveLength(6);
  expect(etagOf(["a"], 12)).not.toBe(etagOf(["b"], 12));
  expect(fileStamp("/nie/istnieje")).toBe("-");
  expect(fileStamp(import.meta.path)).toMatch(/^\d+:\d+$/);
});

test("parseSince przyjmuje datę i znacznik czasu, odrzuca inne postaci", () => {
  expect(parseSince("2026-11-19")).toBe(Date.parse("2026-11-19T00:00:00Z"));
  expect(parseSince("2026-11-19T10:30Z")).toBe(Date.parse("2026-11-19T10:30:00Z"));
  expect(parseSince(" 2026-11-19T10:30:15Z ")).toBe(Date.parse("2026-11-19T10:30:15Z"));
  expect(() => parseSince("19.11.2026")).toThrow("Pole since");
});

test("selectFields i shapeOutput wybierają pola oraz postać wyniku", () => {
  const source = { a: 1, b: { c: 2, d: { e: 3 } }, f: null };
  expect(selectFields(source, undefined)).toBe(source);
  expect(selectFields(source, ["b.d.e", "a", "f.g", "b.x", "a.z"])).toEqual({ b: { d: { e: 3 } }, a: 1 });
  expect(shapeOutput({ format: "json" }, "tekst", source).text).toBe(JSON.stringify(source));
  expect(shapeOutput({ verbosity: "quiet" }, "pierwszy\ndrugi", source).text).toBe("pierwszy");
  expect(shapeOutput({}, "pierwszy\ndrugi", source)).toEqual({ text: "pierwszy\ndrugi", data: source });
});

test("ustawienia Operatora: wartości domyślne, niepoprawne i przełączniki", () => {
  const defaults = sessionSettings({});
  expect([defaults.ACTIVITY_LINES_DEFAULT, defaults.ATTENTION_SHOWN, defaults.REPORT_EXPORT_FORMAT, defaults.STATUS_ENABLED]).toEqual([3, 3, "md", true]);
  const custom = sessionSettings({ DANACO_TOOLS_SESSION_ATTENTION_SHOWN: "7", DANACO_TOOLS_SESSION_ETAG_LEN: "-4", DANACO_TOOLS_SESSION_ITEMS_SHOWN: "1.5", DANACO_TOOLS_SESSION_REPORT_ENABLED: "false", DANACO_TOOLS_SESSION_REPORT_EXPORT_FORMAT: "PDF", DANACO_TOOLS_SESSION_EXPORT_DIR: " /tmp/x " });
  expect([custom.ATTENTION_SHOWN, custom.ETAG_LEN, custom.ITEMS_SHOWN, custom.REPORT_ENABLED, custom.REPORT_EXPORT_FORMAT, custom.EXPORT_DIR]).toEqual([7, 12, 8, false, "md", "/tmp/x"]);
  expect(sessionSettings({ DANACO_TOOLS_SESSION_REPORT_EXPORT_FORMAT: "HTML" }).REPORT_EXPORT_FORMAT).toBe("html");
  const rows = configRows({ DANACO_TOOLS_SESSION_SESSIONS_DIR: "/dane" });
  expect(rows.find((row) => row.name.endsWith("SESSIONS_DIR"))).toEqual({ name: "DANACO_TOOLS_SESSION_SESSIONS_DIR", value: "/dane", source: "env" });
  expect(rows.filter((row) => row.source === "default").length).toBe(rows.length - 1);
});

test("dziennik aktywności: przyjęcie bez zakończenia, odmowa, odrzucenie i utrata bez powtórzeń", () => {
  const directory = temporaryDir();
  const rows = [
    { seq: 1, ts: "2026-11-19T10:00:00Z", session: "s", event: "accept", work: "work-1", tool: "Report", command: "render" },
    { seq: 2, ts: "2026-11-19T10:00:01Z", session: "s", event: "path", work: "work-1", tool: "Report", op: "read", decision: "allow" },
    { seq: 3, ts: "2026-11-19T10:00:02Z", session: "s", event: "path", work: "work-1", tool: "Report", op: "write", decision: "deny", reason: "protected" },
    { seq: 4, ts: "2026-11-19T10:00:03Z", session: "s", event: "lost", work: "work-1", tool: "Report" },
    { seq: 5, ts: "2026-11-19T10:00:04Z", session: "s", event: "finish", work: "work-1", tool: "Report", state: "lost", ms: 3, chars: 0, omitted: 0 },
    { seq: 6, ts: "2026-11-19T10:00:05Z", session: "s", event: "reject", tool: "Bash", code: "invalid_argument" },
    { seq: 7, ts: "2026-11-19T10:00:06Z", session: "s", event: "accept", work: "work-2", tool: "Bash", command: null },
    { seq: 8, ts: "2026-11-19T10:00:07Z", session: "s", event: "finish", work: "work-3", tool: "Edit", state: "dziwny", ms: "x" },
    { seq: 9, ts: "2026-11-19T10:00:08Z", session: "s", event: "configure" },
  ];
  writeFileSync(join(directory, "audit.jsonl"), rows.map((row) => JSON.stringify(row)).join("\n"));
  const events = readActivity(directory);
  expect(events.map((event) => event.status)).toEqual(["denied", "lost", "rejected", "error", "running"]);
  expect(events[0]?.command).toBe("render");
  expect(countActivity(events)).toEqual({ events: 5, ok: 0, errors: 1, denied: 1, rejected: 1, stopped: 0, lost: 1, running: 1, cut: 0, exited: 0 });
  expect(activityLine(events[0] as ActivityEvent)).toBe("10:00:02 Report.render denied work-1 write protected");
  expect(activityLine(events[2] as ActivityEvent)).toBe("10:00:05 Bash rejected invalid_argument");
  expect(activityLine(events[4] as ActivityEvent)).toBe("10:00:06 Bash running work-2");
  expect(beforeCursor(events, "bez-numeru")).toBeNull();
  expect(beforeCursor(events, "2026-11-19T10:00:05Z#6")?.length).toBe(2);
  expect(readActivity(join(directory, "brak"))).toEqual([]);
  rmSync(directory, { recursive: true, force: true });
});

test("zakres sesji: katalog nieczytelny daje sesję bieżącą, today zaczyna się o północy UTC", () => {
  const settings = sessionSettings({ DANACO_TOOLS_SESSION_SESSIONS_DIR: "/nie/istnieje" });
  expect(scopeDirectories("all", "/dane/sesja", settings)).toEqual(["/dane/sesja/native"]);
  expect(scopeDirectories("session", "/dane/sesja", settings)).toEqual(["/dane/sesja/native"]);
  const root = temporaryDir();
  expect(scopeDirectories("all", "/dane/sesja", sessionSettings({ DANACO_TOOLS_SESSION_SESSIONS_DIR: root }))).toEqual(["/dane/sesja/native"]);
  rmSync(root, { recursive: true, force: true });
  const now = Date.parse("2026-11-19T15:00:00Z");
  expect(scopeStart("today", null, now)).toBe(Date.parse("2026-11-19T00:00:00Z"));
  expect(scopeStart("today", now - 1000, now)).toBe(now - 1000);
  expect(scopeStart("all", null, now)).toBe(0);
  expect(scopeStart("session", 5, now)).toBe(5);
});

test("liczniki zadań: zamknięte, zablokowane statusem i zależnością, gotowe", () => {
  const counters = countTasks([
    { id: "1", subject: "a", status: "done" },
    { id: "2", subject: "b", status: "blocked" },
    { id: "3", subject: "c", status: "pending", blockedBy: ["1", "9"] },
    { id: "4", subject: "d", status: "cancelled" },
    { id: "5", subject: "e", status: "in_progress", blockedBy: ["2"] },
    { id: "6", subject: "f", status: "inny" },
  ]);
  expect(counters).toEqual({ open: 4, in_progress: 0, blocked: 2, ready: 1, done: 1, overdue: 0 });
  expect(capLines(["a", "b", "c"], 2)).toEqual(["a", "b", "… +1"]);
  expect(capLines(["a"], 0)).toEqual(["a"]);
});

test("zapis zwięzły: ścieżka względem katalogu sesji i liczby w tysiącach", () => {
  expect(sessionRef("/sesje/a", "/sesje/a/native/results")).toBe("$DANACO_SESSION/native/results");
  expect(sessionRef("/sesje/a/", "/sesje/a")).toBe("$DANACO_SESSION");
  expect(sessionRef("/sesje/a", "/sesje/ab/plik")).toBe("/sesje/ab/plik");
  expect(sessionRef("", "/sesje/a")).toBe("/sesje/a");
  expect([0, 9999, 10_000, 227_144, 3_400_000].map(compactCount)).toEqual(["0", "9999", "10.0k", "227.1k", "3.4M"]);
});

test("kod wyjścia trafia tylko do zakończonych zdarzeń własnej sesji, a własne przyjęcie jest pomijane", () => {
  const event = (work: string, status: ActivityEvent["status"], session = "s"): ActivityEvent => ({ ts: "2026-11-19T10:00:00Z", seq: 1, session, tool: "Bash", command: null, status, work, ms: 1, chars: 1, omitted: 0, detail: "" });
  const events = [event("work-1", "ok"), event("work-2", "error"), event("work-3", "error"), event("work-1", "ok", "inna"), event("work-4", "running"), event("work-1", "denied")];
  const works = new Map([["work-1", { exitCode: 2 }], ["work-2", { exitCode: null }], ["work-4", { exitCode: 1 }]]);
  attachExits(events, "s", (id) => works.get(id));
  expect(events.map((item) => item.exit)).toEqual([2, null, undefined, undefined, undefined, undefined]);
  expect(events.map((item) => matchesStatus(item, "exited"))).toEqual([true, false, true, false, false, false]);
  expect(countActivity(events).exited).toBe(1);
  expect(activityLine(events[0] as ActivityEvent)).toBe("10:00:00 Bash ok 1ms 1zn work-1 exit=2");
  expect(withoutCall(events, "s", "work-4")).toHaveLength(5);
  expect(withoutCall(events, "inna", "work-4")).toHaveLength(6);
});
