// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { existsSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { AUDIT_GENESIS, auditDigest, verifyAudit } from "../../../core/index.ts";
import { GENESIS, inspectChain } from "../chain.ts";
import { START, chainText, createOperatorHarness, isoOf, readLines, writeAudit } from "./support.ts";
import type { OperatorHarness } from "./support.ts";

let harness: OperatorHarness | null = null;
/** Wszystkie sesje otwarte w teście; każda jest zamykana i usuwana po teście. */
const opened: OperatorHarness[] = [];

function open(env: Record<string, string> = {}): OperatorHarness {
  harness = createOperatorHarness({ env });
  opened.push(harness);
  return harness;
}

afterEach(async () => {
  for (const item of opened.splice(0)) {
    await item.executor.shutdown();
    item.cleanup();
  }
  harness = null;
});

const HISTORY: Record<string, unknown>[] = [
  { event: "accept", work: "work-1", tool: "Bash", command: null, input: "aa11" },
  { event: "path", tool: "Bash", work: "work-1", op: "read", decision: "allow", path_hash: "p1" },
  { event: "finish", work: "work-1", tool: "Bash", state: "done", ms: 40, chars: 10, omitted: 0 },
  { event: "reject", tool: "Bash", code: "waiting_command", input: "bb22" },
  { event: "accept", work: "work-2", tool: "Edit", command: null, input: "cc33" },
  { event: "path", tool: "Edit", work: "work-2", op: "write", decision: "deny", path_hash: "p2" },
  { event: "finish", work: "work-2", tool: "Edit", state: "error", ms: 900, chars: 60, omitted: 0 },
  { event: "permission", tool: "Write", work: "work-3", behavior: "deny" },
  { event: "impact_alarm", tool: "Edit", work: "work-4" },
];

test("verify potwierdza spójny łańcuch i zgadza się z kontrolą rdzenia", async () => {
  const session = open();
  writeAudit(session, HISTORY.slice(0, 3));
  const event = await session.call("SessionAudit");
  const lines = event.text.split("\n");
  expect(lines[0]).toBe("OK łańcuch skrótów spójny: 4 wpisów, seq 1–4, " + isoOf(START - 600_000) + " – " + isoOf(START));
  expect(lines[1]).toStartWith("kotwica: brak");
  expect(lines[2]).toBe("odmowy 0, anomalie 0 (wysokie 0); szczegóły: polecenia denials i anomalies");
  const text = readFileSync(session.native("audit.jsonl"), "utf8");
  expect(verifyAudit(text).ok).toBe(inspectChain(text).ok);
});

test("verify wskazuje zmienioną treść, usunięty wpis i wiersz nieczytelny", async () => {
  const session = open();
  const lines = chainText(session.sessionDir, HISTORY).trim().split("\n");
  lines[1] = (lines[1] ?? "").replace('"allow"', '"deny"');
  lines.splice(4, 1);
  lines[6] = "{uszkodzony";
  writeFileSync(session.native("audit.jsonl"), lines.join("\n") + "\n");
  const event = await session.call("SessionAudit", { action: "verify" });
  const out = event.text.split("\n");
  expect(out[0]).toStartWith("ALARM łańcuch skrótów zerwany w 4 miejscach: 9 wpisów");
  expect(out[1]).toBe("wiersz 2 (seq 2): treść wpisu zmieniona po zapisie");
  expect(out[2]).toBe("wiersz 5 (seq 6): skrót poprzednika niezgodny (wpis usunięty, wstawiony albo przestawiony)");
  expect(out[3]).toBe("wiersz 7 (seq 0): wiersz nieczytelny");
  expect(out[4]).toStartWith("wiersz 8 (seq 9): skrót poprzednika niezgodny");
  const stored = readLines(session.native("audit.jsonl")).map((line) => line.includes("audit_alarm"));
  expect(stored.includes(true)).toBe(true);
  const json = await session.call("SessionAudit", { format: "json" });
  expect((JSON.parse(json.text) as { ok: boolean; breaks: unknown[] }).ok).toBe(false);
  const listing = await session.call("SessionAudit", { action: "extract", limit: 1 });
  expect(listing.text).toStartWith("ALARM dziennik nie przeszedł kontroli integralności");
});

test("verify pokazuje najwyżej pięć zerwań i liczbę pozostałych", async () => {
  const session = open();
  const lines = chainText(session.sessionDir, HISTORY).trim().split("\n").map((line) => line.replace('"tool":', '"tool" :'));
  writeFileSync(session.native("audit.jsonl"), lines.map((line, index) => (index < 7 ? "{x" : line)).join("\n") + "\n");
  const event = await session.call("SessionAudit");
  expect(event.text).toContain("+3 dalszych zerwań");
});

test("kotwica wykrywa skrócenie dziennika i nie daje się zapisać na dzienniku zerwanym", async () => {
  const session = open();
  writeAudit(session, HISTORY.slice(0, 3));
  const anchored = await session.call("SessionAudit", { action: "anchor" });
  expect(anchored.text).toStartWith("kotwica zapisana: 4 wpisów, seq 4, skrót ");
  expect(anchored.text.split("\n")[1]).toBe("$DANACO_SESSION/native/session/audit-anchor.json");
  expect((anchored.data as { path: string }).path).toBe(session.native("session", "audit-anchor.json"));
  const fine = await session.call("SessionAudit");
  expect(fine.text).toContain("kotwica: zgodna (4 wpisów, " + isoOf(START) + ")");

  const path = session.native("audit.jsonl");
  writeFileSync(path, readLines(path).slice(0, 2).join("\n") + "\n");
  const cut = await session.call("SessionAudit");
  expect(cut.text).toStartWith("ALARM dziennik niezgodny z kotwicą");
  expect(cut.text).toContain("kotwica: NIEZGODNA — ");
  const anomalies = await session.call("SessionAudit", { action: "anomalies", severity: "high" });
  expect(anomalies.text).toContain("[wysoka] anchor_mismatch");
  const again = await session.call("SessionAudit", { action: "anchor" });
  expect(again.isError).toBe(true);
  expect(again.text).toStartWith("ERR audit_broken:");
});

test("kotwica o innym skrócie albo uszkodzona oznacza dziennik przepisany", async () => {
  const session = open();
  writeAudit(session, HISTORY.slice(0, 3));
  writeFileSync(session.native("session", "audit-anchor.json"), JSON.stringify({ records: 2, seq: 2, hash: "ff", at: "x" }));
  const rewritten = await session.call("SessionAudit");
  expect(rewritten.text).toContain("wpis 2 ma inny skrót niż kotwica (dziennik przepisany)");
  writeFileSync(session.native("session", "audit-anchor.json"), "{zepsuta");
  expect((await session.call("SessionAudit")).text).toContain("kotwica: NIEZGODNA");
  writeFileSync(session.native("session", "audit-anchor.json"), "[]");
  expect((await session.call("SessionAudit")).text).toContain("kotwica: NIEZGODNA");
});

test("denials grupuje odmowy rdzenia, strażnicy ścieżek, decyzji i alarmy", async () => {
  const session = open();
  writeAudit(session, [...HISTORY, { event: "reject", tool: "Bash", code: "waiting_command", input: "dd44" }]);
  const event = await session.call("SessionAudit", { action: "denials" });
  const lines = event.text.split("\n");
  expect(lines[0]).toBe("odmów 5 w 4 grupach");
  expect(lines[1]).toBe("2× Bash reject waiting_command (ostatnia seq 10, " + isoOf(START - 591_000) + ")");
  expect(lines).toContain("1× Edit path protected_path:write (ostatnia seq 6, " + isoOf(START - 595_000) + ")");
  expect(lines).toContain("1× Write decision permission (ostatnia seq 8, " + isoOf(START - 593_000) + ")");
  expect(lines).toContain("1× Edit alarm impact_alarm (ostatnia seq 9, " + isoOf(START - 592_000) + ")");
  const narrowed = await session.call("SessionAudit", { action: "denials", tool: "Edit", limit: 1 });
  expect(narrowed.text.split("\n")[0]).toBe("odmów 2 w 2 grupach");
  expect(narrowed.text).toContain("+1 dalszych");
  const none = await session.call("SessionAudit", { action: "denials", work_id: "work-1" });
  expect(none.text).toBe("brak odmów w okresie");
});

test("anomalies wykrywa luki, obcą sesję, cofnięcie czasu, zadania i serie odmów", async () => {
  const session = open({ DANACO_TOOLS_SESSION_AUDIT_BURST_COUNT: "4", DANACO_TOOLS_SESSION_AUDIT_REPEAT_COUNT: "3" });
  const rejected = { event: "reject", tool: "Bash", code: "waiting_command", input: "same" };
  writeAudit(session, [
    { event: "accept", work: "work-41", tool: "Bash", input: "a" },
    { event: "finish", work: "work-9", tool: "Read", state: "done", ms: 1 },
    { event: "lost", work: "work-5", tool: "Bash" },
    { event: "delivery_failed", work: "work-6", reason: "kanał zamknięty" },
    { event: "configure", keys: ["parallel"] },
    { event: "accept", work: "work-7", tool: "Read", seq: 9 },
    { event: "accept", work: "work-8", tool: "Read", seq: 10, session: "inna-sesja" },
    { event: "accept", work: "work-10", tool: "Read", seq: 11, ts: isoOf(START - 3_600_000) },
    { ...rejected, seq: 12 },
    { ...rejected, seq: 13 },
    { ...rejected, seq: 14 },
    { ...rejected, seq: 15, input: "other" },
  ]);
  const event = await session.call("SessionAudit", { action: "anomalies", format: "json" });
  const data = event.data as { total: number; anomalies: { kind: string; severity: string; seq: number; detail: string }[] };
  const kinds = data.anomalies.map((item) => item.kind);
  for (const kind of ["sequence_gap", "foreign_session", "time_regression", "orphan_finish", "lost_work", "delivery_failed", "limits_changed", "unfinished_work", "denial_burst", "repeated_rejection"])
    expect(kinds).toContain(kind);
  expect(kinds).not.toContain("chain_break");
  expect(data.anomalies[0]?.severity).toBe("high");
  expect(data.anomalies.at(-1)?.kind).toBe("limits_changed");
  expect(data.anomalies.filter((item) => item.kind === "unfinished_work").map((item) => item.detail)).toHaveLength(4);
  expect(data.anomalies.find((item) => item.kind === "repeated_rejection")?.detail).toBe("to samo odrzucone wywołanie Bash ponowione 3 razy (waiting_command)");
  expect(data.anomalies.find((item) => item.kind === "denial_burst")?.detail).toBe("4 odmów narzędzia Bash w 60 s");

  const high = await session.call("SessionAudit", { action: "anomalies", severity: "high", limit: 2 });
  expect(high.text.split("\n")[0]).toBe("anomalii 5");
  expect(high.text).toContain("[wysoka] orphan_finish seq 2: zakończenie work-9 bez wpisu przyjęcia");
  expect(high.text).toContain("+3 dalszych");
  const narrowed = await session.call("SessionAudit", { action: "anomalies", tool: "Bash", since: "2027-01-15T07:00:00Z" });
  expect(narrowed.text).not.toContain("foreign_session");
  expect(narrowed.text).toContain("lost_work");
});

test("anomalies na czystym dzienniku nie zgłasza własnego wywołania", async () => {
  const session = open();
  await session.call("SessionAudit", { action: "stats" });
  const event = await session.call("SessionAudit", { action: "anomalies" });
  expect(event.text).toBe("brak anomalii");
});

test("extract zwraca wyciąg według zdarzeń, numerów, zadania i kolejności", async () => {
  const session = open();
  writeAudit(session, HISTORY);
  const newest = await session.call("SessionAudit", { action: "extract", event: ["finish", "reject"], limit: 2 });
  const lines = newest.text.split("\n");
  expect(lines[0]).toBe("7 " + isoOf(START - 594_000).slice(11, 19) + " finish Edit work-2 state=error ms=900 chars=60");
  expect(lines[1]).toBe("4 " + isoOf(START - 597_000).slice(11, 19) + " reject Bash code=waiting_command input=bb22");
  expect(lines[2]).toBe("+1 dalszych (parametr limit albo polecenie export)");
  const oldest = await session.call("SessionAudit", { action: "extract", order: "oldest", seq_from: 2, seq_to: 3, work_id: "work-1" });
  expect(oldest.text.split("\n").map((line) => line.split(" ")[0])).toEqual(["2", "3"]);
  const period = await session.call("SessionAudit", { action: "extract", until: "2027-01-15T07:50:01Z", format: "json" });
  expect((period.data as { total: number }).total).toBe(2);
  const empty = await session.call("SessionAudit", { action: "extract", tool: "Fetch" });
  expect(empty.text).toBe("brak wpisów spełniających filtr");
  const long = await session.call("SessionAudit", { action: "extract", seq_to: 1 });
  expect(long.text).toContain("input=aa11");
});

test("extract skraca długie szczegóły wpisu i oznacza wiersz nieczytelny", async () => {
  const session = open();
  writeFileSync(session.native("audit.jsonl"), chainText(session.sessionDir, [{ event: "note", tool: "Bash", text: "x".repeat(300), list: [1, 2] }]) + "nie-json\n");
  const event = await session.call("SessionAudit", { action: "extract", order: "oldest", limit: 2, max_chars: 4000 });
  const lines = event.text.split("\n");
  expect(lines[1]?.endsWith("…")).toBe(true);
  expect((lines[1] ?? "").length).toBeLessThan(140);
  expect(lines[2]).toBe("wiersz 2 nieczytelny");
});

test("stats zlicza zdarzenia, narzędzia i zadania zakończone", async () => {
  const session = open();
  writeAudit(session, HISTORY);
  const event = await session.call("SessionAudit", { action: "stats" });
  const lines = event.text.split("\n");
  expect(lines[0]).toBe("wpisów 10");
  expect(lines[1]).toBe("zdarzenia: accept 3, path 2, finish 2, reject 1, permission 1, impact_alarm 1");
  expect(lines[2]).toBe("narzędzia: Bash 4, Edit 4, Write 1, SessionAudit 1");
  expect(lines[3]).toBe("zakończone 2, w tym nieudane 1; najdłuższe work-2 Edit 900 ms");
  const narrowed = await session.call("SessionAudit", { action: "stats", tool: "Write" });
  expect(narrowed.text).toBe("wpisów 1\nzdarzenia: permission 1\nnarzędzia: Write 1");
});

test("export zapisuje wyciąg JSONL w katalogu sesji", async () => {
  const session = open();
  writeAudit(session, HISTORY);
  const event = await session.call("SessionAudit", { action: "export", event: ["path"] });
  const [shown, summary] = event.text.split("\n");
  const path = (event.data as { path: string }).path;
  expect(summary).toBe("wpisów 2");
  expect(shown).toMatch(/^\$DANACO_SESSION\/native\/session\/audit-work-\d+\.jsonl$/);
  expect(path.startsWith(session.native("session") + "/audit-work-")).toBe(true);
  expect(existsSync(path)).toBe(true);
  expect(readLines(path).map((line) => (JSON.parse(line) as { seq: number }).seq)).toEqual([2, 6]);
});

test("anchor odmawia na pustym dzienniku, a parametr spoza polecenia jest odrzucany", async () => {
  const session = open();
  const receipt = session.executor.submit("SessionAudit", { action: "verify", limit: 5 });
  expect(receipt.accepted).toBe(false);
  expect(receipt.text).toContain("nieznane pole");
  expect(inspectChain("").entries).toHaveLength(0);
});

test("extract bez parametru limit mieści dwanaście zwięzłych wierszy w limicie znaków", async () => {
  const session = open();
  writeAudit(session, Array.from({ length: 5 }, () => HISTORY).flat());
  const event = await session.call("SessionAudit", { action: "extract" });
  const lines = event.text.split("\n");
  expect(event.omitted).toBe(0);
  expect(event.text.length).toBeLessThanOrEqual(1000);
  expect(lines).toHaveLength(13);
  expect(lines[0]).toMatch(/^46 \d\d:\d\d:\d\d accept SessionAudit work-1 command=extract input=[0-9a-f]{16}$/);
  expect(lines[12]).toBe("+34 dalszych (parametr limit albo polecenie export)");
  expect((event.data as { entries: unknown[]; total: number }).total).toBe(46);
  const older = await session.call("SessionAudit", { action: "extract", until: isoOf(START - 86_400_000), limit: 1 });
  expect(older.text).toBe("brak wpisów spełniających filtr");
});

test("verify ze skrótem przechowanym poza sesją wykrywa przepisanie dziennika po usunięciu kotwicy", async () => {
  const session = open();
  writeAudit(session, HISTORY.slice(0, 3));
  const anchored = await session.call("SessionAudit", { action: "anchor" });
  const kept = (anchored.data as { anchor: { hash: string } }).anchor.hash.slice(0, 16);
  expect(anchored.text).toContain("skrót " + kept);
  const fine = await session.call("SessionAudit", { anchor_hash: kept });
  expect(fine.text).toStartWith("OK ");
  expect(fine.text).toContain("skrót zewnętrzny: zgodny (wpis 4 z ");
  rmSync(session.native("session", "audit-anchor.json"));
  writeAudit(session, HISTORY.slice(3, 5));
  const silent = await session.call("SessionAudit");
  expect(silent.text).toStartWith("OK ");
  const alarm = await session.call("SessionAudit", { anchor_hash: kept.toUpperCase() });
  expect(alarm.text).toStartWith("ALARM dziennik niezgodny ze skrótem zewnętrznym: ");
  expect(alarm.text).toContain("skrót zewnętrzny: NIEZGODNY — brak wpisu o skrócie " + kept);
  expect(alarm.data).toMatchObject({ ok: false });
  const rejected = harness?.executor.submit("SessionAudit", { anchor_hash: "xyz" });
  expect(rejected?.accepted).toBe(false);
});

test("kontrola łańcucha używa reguły skrótu rdzenia także na dzienniku zmienionym", () => {
  expect(GENESIS).toBe(AUDIT_GENESIS);
  const text = chainText("/sesja", HISTORY);
  const lines = text.trim().split("\n");
  const first = JSON.parse(lines[0] ?? "{}") as Record<string, unknown>;
  const { hash, ...body } = first;
  expect(hash).toBe(auditDigest(AUDIT_GENESIS, JSON.stringify(body)));
  const changed = [lines[0], (lines[1] ?? "").replace("allow", "deny"), ...lines.slice(2)].join("\n") + "\n";
  expect(inspectChain(changed).breaks.map((item) => item.reason)).toEqual(["content"]);
  expect(verifyAudit(changed).ok).toBe(false);
  const removed = [lines[0], ...lines.slice(2)].join("\n") + "\n";
  expect(inspectChain(removed).ok).toBe(verifyAudit(removed).ok);
});
