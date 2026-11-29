// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { existsSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { PromptQueue, readStoreSettings } from "../index.ts";
import { order, session } from "./helpers.ts";
import type { Session } from "./helpers.ts";

let active: Session | null = null;

function open(extra: Record<string, string> = {}): Session {
  active = session(extra);
  return active;
}

afterEach(() => {
  active?.close();
  active = null;
});

function area(opened: Session): string {
  return join(opened.dir, "native", "prompt-query");
}

/** Identyfikator procesu, który na pewno nie istnieje: proces potomny po zakończeniu. */
async function deadPid(): Promise<number> {
  const child = Bun.spawn([process.execPath, "-e", "0"], { stdout: "ignore", stderr: "ignore" });
  await child.exited;
  return child.pid;
}

test("stan jest zapisywany atomowo w katalogu sesji i odczytywany po restarcie", async () => {
  const opened = open();
  const queue = opened.queue();
  await queue.add(["a", "b"]);
  await queue.edit("2", "b po zmianie");
  expect(readdirSync(area(opened)).sort()).toEqual(["queue.json"]);
  const stored = JSON.parse(readFileSync(join(area(opened), "queue.json"), "utf8")) as { version: number; pending: Array<{ id: string; content: string; updated_at: number | null }> };
  expect(stored.version).toBe(1);
  expect(stored.pending.map((item) => item.content)).toEqual(["a", "b po zmianie"]);
  expect(stored.pending[1]?.updated_at).not.toBeNull();
  const restarted = new PromptQueue({ env: opened.env });
  expect(order(restarted)).toEqual(["prompt-1", "prompt-2"]);
  expect((await restarted.add(["c"])).items[0]?.id).toBe("prompt-3");
});

test("blokada po procesie, który już nie istnieje, jest zdejmowana", async () => {
  const opened = open();
  const queue = opened.queue();
  writeFileSync(join(area(opened), "queue.lock"), JSON.stringify({ pid: await deadPid(), at: Date.now() }));
  await queue.add(["a"]);
  expect(order(queue)).toEqual(["prompt-1"]);
  expect(existsSync(join(area(opened), "queue.lock"))).toBe(false);
});

test("blokada nieczytelna, niepełna albo przeterminowana jest zdejmowana", async () => {
  const opened = open({ DANACO_TOOLS_PROMPT_QUERY_LOCK_STALE_MS: "1000" });
  const queue = opened.queue();
  const lock = join(area(opened), "queue.lock");
  writeFileSync(lock, "nie-json");
  await queue.add(["a"]);
  writeFileSync(lock, JSON.stringify({ pid: "x" }));
  await queue.add(["b"]);
  writeFileSync(lock, JSON.stringify({ pid: process.pid, at: Date.now() - 5000 }));
  await queue.add(["c"]);
  expect(order(queue)).toEqual(["prompt-1", "prompt-2", "prompt-3"]);
});

test("blokada żywego procesu daje błąd queue_busy po limicie i nie zmienia stanu", async () => {
  const opened = open({ DANACO_TOOLS_PROMPT_QUERY_LOCK_TIMEOUT_MS: "40" });
  const queue = opened.queue();
  await queue.add(["a"]);
  const lock = join(area(opened), "queue.lock");
  writeFileSync(lock, JSON.stringify({ pid: process.pid, at: Date.now() }));
  await expect(queue.add(["b"])).rejects.toThrow("Kolejka jest zablokowana przez inny proces.");
  expect(existsSync(lock)).toBe(true);
  expect(order(queue)).toEqual(["prompt-1"]);
});

test("blokada zwolniona w trakcie oczekiwania pozwala dokończyć zmianę", async () => {
  const opened = open();
  const queue = opened.queue();
  const lock = join(area(opened), "queue.lock");
  writeFileSync(lock, JSON.stringify({ pid: process.pid, at: Date.now() }));
  const pending = queue.add(["a"]);
  setTimeout(() => rmSync(lock), 25);
  expect((await pending).items[0]?.id).toBe("prompt-1");
});

test("błąd w zmianie pozostawia plik stanu bez zmian i zwalnia blokadę", async () => {
  const opened = open();
  const queue = opened.queue();
  await queue.add(["a"]);
  const before = readFileSync(join(area(opened), "queue.json"), "utf8");
  await expect(queue.move("prompt-9", 1)).rejects.toThrow("Brak pozycji prompt-9 w kolejce.");
  expect(readFileSync(join(area(opened), "queue.json"), "utf8")).toBe(before);
  expect(existsSync(join(area(opened), "queue.lock"))).toBe(false);
});

test("uszkodzony plik stanu zastany przy starcie procesu jest zgłaszany i nie jest nadpisywany", async () => {
  for (const broken of ["{ucięty", "[]", "null", '{"version":2}', '{"version":1,"counter":0,"turn_counter":0,"paused":false,"pending":[{"id":1}],"history":[],"turns":[]}']) {
    const opened = open();
    const queue = opened.queue();
    const path = join(area(opened), "queue.json");
    writeFileSync(path, broken);
    expect(() => queue.snapshot()).toThrow("Plik stanu kolejki jest uszkodzony");
    await expect(queue.add(["a"])).rejects.toThrow("Plik stanu kolejki jest uszkodzony");
    expect(readFileSync(path, "utf8")).toBe(broken);
    opened.close();
  }
});

test("uszkodzenie pliku stanu poza uprawnionym kodem jest odrzucane: kolejka wraca do wersji zapieczętowanej", async () => {
  const opened = open();
  const queue = opened.queue();
  await queue.add(["a", "b"]);
  const path = join(area(opened), "queue.json");
  const sealed = readFileSync(path, "utf8");
  for (const broken of ["{ucięty", "[]", '{"version":2}']) {
    writeFileSync(path, broken);
    expect(order(queue)).toEqual(["prompt-1", "prompt-2"]);
    expect(readFileSync(path, "utf8")).toBe(sealed);
  }
  expect((await queue.add(["c"])).state.pending).toHaveLength(3);
});

test("ustawienia Operatora mają wartości domyślne i odrzucają wartości błędne", () => {
  expect(readStoreSettings({})).toEqual({ queueMax: 500, contentMax: 100_000, historyMax: 1000, lockTimeoutMs: 5000, lockStaleMs: 30_000 });
  const custom = readStoreSettings({ DANACO_TOOLS_PROMPT_QUERY_QUEUE_MAX: "3", DANACO_TOOLS_PROMPT_QUERY_CONTENT_MAX: "-1", DANACO_TOOLS_PROMPT_QUERY_HISTORY_MAX: "x", DANACO_TOOLS_PROMPT_QUERY_LOCK_TIMEOUT_MS: " 70 " });
  expect(custom).toEqual({ queueMax: 3, contentMax: 100_000, historyMax: 1000, lockTimeoutMs: 70, lockStaleMs: 30_000 });
});

test("brak katalogu sesji jest błędem", () => {
  expect(() => new PromptQueue({ env: {} })).toThrow("DANACO_SESSION");
});
