// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { existsSync, readFileSync } from "node:fs";
import { ManualClock } from "../../../core/testing.ts";
import { createBench, settle } from "./helpers.ts";
import type { Bench } from "./helpers.ts";

let bench: Bench;

afterEach(async () => {
  await bench.close();
});

test("wykaz bez zadań jest jednym wierszem", async () => {
  bench = createBench();
  const event = await bench.call("Work", {});
  expect(event.text).toBe("brak zadań");
  expect(event.command).toBe("list");
});

test("wykaz podaje zadania czynne przed zakończonymi i pomija wywołania sterujące", async () => {
  bench = createBench();
  await bench.call("TestProbe", { action: "echo", text: "a", description: "pierwsze zadanie o długiej etykiecie" });
  const held = bench.start("TestProbe", { action: "hold", note: "krok 2", description: "budowanie" });
  await settle();
  await bench.call("Work", { action: "status" });
  const event = await bench.call("Work", { action: "list" });
  const lines = event.text.split("\n");
  expect(lines).toHaveLength(2);
  expect(lines[0]).toMatch(new RegExp("^" + held + " RUN TestProbe:hold \\S+ budowanie \\| krok 2$"));
  expect(lines[1]).toMatch(/^work-1 DONE TestProbe:echo \S+ pierwsze zadani…$/);
  const verbose = await bench.call("Work", { action: "list", verbosity: "verbose" });
  expect(verbose.text).toContain("Work:status");
});

test("wykaz czterech zakończonych zadań mieści się w 120 znakach", async () => {
  bench = createBench();
  for (const text of ["a", "b", "c", "d"]) await bench.call("TestProbe", { action: "echo", text });
  const event = await bench.call("Work", {});
  expect(event.text.split("\n")).toHaveLength(4);
  expect(event.text.length).toBeLessThanOrEqual(120);
});

test("wykaz zwija stare zakończone zadania do licznika, filtruje i stronicuje", async () => {
  const clock = new ManualClock();
  bench = createBench({ clock });
  await bench.call("TestProbe", { action: "echo", text: "a" });
  await bench.call("TestProbe", { action: "echo", text: "awaria" });
  clock.advance(11 * 60_000);
  await bench.call("TestProbe", { action: "echo", text: "b" });
  const folded = await bench.call("Work", {});
  expect(folded.text).toBe("work-3 DONE TestProbe:echo 0s\n+2 starszych zakończonych (FAIL 1, DONE 1); wykaz: state=finished");
  const finished = await bench.call("Work", { state: "finished", limit: 2 });
  expect(finished.text.split("\n")).toEqual(["work-3 DONE TestProbe:echo 0s", "work-2 FAIL TestProbe:echo 0s", "cursor=2"]);
  const rest = await bench.call("Work", { state: "finished", limit: 2, cursor: "2" });
  expect(rest.text).toBe("work-1 DONE TestProbe:echo 0s");
  expect((await bench.call("Work", { state: "running" })).text).toBe("brak zadań");
  expect((await bench.call("Work", { tool: "Bash", state: "finished" })).text).toBe("brak zadań");
  expect((await bench.call("Work", { state: "queued" })).text).toBe("brak zadań");
});

test("wykaz domyślny pokazuje najwyżej pięć ostatnio zakończonych zadań, resztę zwija do licznika", async () => {
  bench = createBench();
  for (let index = 0; index < 8; index += 1) await bench.call("TestProbe", { action: "echo", text: "wynik " + index });
  const lines = (await bench.call("Work", {})).text.split("\n");
  expect(lines.slice(0, 5).map((line) => line.split(" ")[0])).toEqual(["work-8", "work-7", "work-6", "work-5", "work-4"]);
  expect(lines[5]).toBe("+3 starszych zakończonych (DONE 3); wykaz: state=finished");
  expect(lines).toHaveLength(6);
  expect((await bench.call("Work", { state: "finished" })).text.split("\n")).toHaveLength(8);
  await bench.close();
  bench = createBench({ env: { DANACO_TOOLS_TERMINAL_WORK_LIST_FINISHED_MAX: "1" } });
  for (let index = 0; index < 3; index += 1) await bench.call("TestProbe", { action: "echo", text: "wynik" });
  expect((await bench.call("Work", {})).text.split("\n")).toEqual(["work-3 DONE TestProbe:echo 0s", "+2 starszych zakończonych (DONE 2); wykaz: state=finished"]);
});

test("wiersz stanu podaje niezerowy kod wyjścia i sygnał z rekordu zadania", async () => {
  bench = createBench();
  const failed = await bench.call("TestProbe", { action: "spawn", argv: ["sh", "-c", "exit 7"] });
  const ok = await bench.call("TestProbe", { action: "spawn", argv: ["true"] });
  const killed = await bench.call("TestProbe", { action: "spawn", argv: ["sh", "-c", "kill -KILL $$"] });
  expect((await bench.call("Work", { action: "status", work_id: failed.id, verbosity: "quiet" })).text).toMatch(new RegExp("^" + failed.id + " FAIL kod=7 TestProbe:spawn "));
  expect((await bench.call("Work", { action: "status", work_id: ok.id, verbosity: "quiet" })).text).toMatch(new RegExp("^" + ok.id + " DONE TestProbe:spawn "));
  expect((await bench.call("Work", { action: "status", work_id: killed.id, verbosity: "quiet" })).text).toMatch(new RegExp("^" + killed.id + " FAIL sig=KILL TestProbe:spawn "));
  const data = (await bench.call("Work", { action: "status", work_id: failed.id, format: "json" })).text;
  expect(JSON.parse(data)).toMatchObject({ exit_code: 7, signal: null });
});

test("format json i wybór pól działają na danych strukturalnych", async () => {
  bench = createBench();
  await bench.call("TestProbe", { action: "echo", text: "a" });
  const json = await bench.call("Work", { format: "json", fields: ["id", "state"] });
  expect(JSON.parse(json.text)).toEqual([{ id: "work-1", state: "DONE" }]);
  const plain = await bench.call("Work", { fields: ["id", "state"] });
  expect(plain.text).toBe("work-1 DONE");
  const status = await bench.call("Work", { action: "status", fields: ["state"], format: "json" });
  expect(JSON.parse(status.text)).toEqual({ state: "DONE" });
});

test("stan zadania działającego niesie postęp, koniec wyjścia i wykrywa zastój", async () => {
  const clock = new ManualClock(Date.now());
  bench = createBench({ clock, env: { DANACO_TOOLS_TERMINAL_WORK_SUMMARY_LINES: "2" } });
  const id = bench.start("TestProbe", { action: "hold" });
  await settle();
  const path = bench.write(id, "start\npostęp 10%\npostęp 40%\n");
  const status = await bench.call("Work", { action: "status", progress_regex: "(\\d+)%" });
  expect(status.text.split("\n")).toEqual([id + " RUN TestProbe:hold 0s 40%", "postęp 10%", "postęp 40%"]);
  const quiet = await bench.call("Work", { action: "status", work_id: id, verbosity: "quiet" });
  expect(quiet.text).toBe(id + " RUN TestProbe:hold 0s");
  const verbose = await bench.call("Work", { action: "status", work_id: id, verbosity: "verbose" });
  expect(verbose.text).toContain("wyjście: " + path);
  expect(verbose.text).toContain("priorytet 0");
  clock.advance(301_000);
  const stalled = await bench.call("Work", { action: "status", work_id: id, verbosity: "quiet" });
  expect(stalled.text).toBe(id + " STALL TestProbe:hold 5m1s timer");
});

test("stan wielu zadań i błąd nieznanego zadania", async () => {
  bench = createBench();
  await bench.call("TestProbe", { action: "echo", text: "abc" });
  await bench.call("TestProbe", { action: "echo", text: "awaria" });
  const many = await bench.call("Work", { action: "status", work_ids: ["work-1", "work-2"], verbosity: "verbose" });
  expect(many.text).toContain("work-1 DONE TestProbe:echo 0s wynik 3 zn.");
  expect(many.text).toContain("work-2 FAIL TestProbe:echo 0s wynik 6 zn.");
  expect(many.text).toContain("wynik: " + bench.sessionDir);
  const missing = await bench.call("Work", { action: "status", work_id: "work-99" });
  expect(missing.isError).toBe(true);
  expect(missing.text).toStartWith("ERR not_found");
});

test("stan bez zadań w sesji jest błędem z jasnym komunikatem", async () => {
  bench = createBench();
  const event = await bench.call("Work", { action: "status" });
  expect(event.text).toStartWith("ERR not_found: Brak zadań w tle");
});

test("wyjście przyrostowe oddaje tylko pełne nowe wiersze i kursor", async () => {
  bench = createBench();
  const id = bench.start("TestProbe", { action: "hold" });
  await settle();
  bench.write(id, "raz\ndwa\nniepeł");
  const first = await bench.call("Work", { action: "output" });
  expect(first.text).toBe(id + " RUN TestProbe:hold 0s cursor=8.0\nraz\ndwa");
  const idle = await bench.call("Work", { action: "output", cursor: "8.0" });
  expect(idle.text).toBe(id + " RUN TestProbe:hold 0s cursor=8.0\n(brak nowego wyjścia)");
  bench.write(id, "ny\n");
  bench.write(id, "ostrzeżenie\n", "stderr");
  const second = await bench.call("Work", { action: "output", work_id: id, cursor: "8.0" });
  expect(second.text).toBe(id + " RUN TestProbe:hold 0s cursor=18.13\nniepełny\nostrzeżenie");
  expect((second.data as { next_cursor: string }).next_cursor).toBe("18.13");
  const bad = await bench.call("Work", { action: "output", cursor: "x" });
  expect(bad.text).toStartWith("ERR invalid_argument: cursor");
});

test("tryby wyjścia, filtr z kontekstem i zwijanie powtórzeń", async () => {
  bench = createBench();
  const id = bench.start("TestProbe", { action: "hold" });
  await settle();
  bench.write(id, "a\nb\nerror: zły plik\nc\nx\nx\nx\nd\n");
  bench.write(id, "stderr 1\n", "stderr");
  const body = async (input: Record<string, unknown>): Promise<string[]> => (await bench.call("Work", { action: "output", work_id: id, ...input })).text.split("\n");
  expect(await body({})).toEqual([id + " RUN TestProbe:hold 0s cursor=31.9", "a", "b", "error: zły plik", "c", "x (×3)", "d", "stderr 1"]);
  expect((await body({ dedupe_lines: false })).filter((line) => line === "x")).toHaveLength(3);
  expect(await body({ output: "stderr" })).toEqual(["stderr 1", id + " RUN TestProbe:hold 0s cursor=31.9"]);
  expect(await body({ output: "errors" })).toEqual(["stderr 1", "error: zły plik", id + " RUN TestProbe:hold 0s cursor=31.9"]);
  expect(await body({ output: "none" })).toEqual([id + " RUN TestProbe:hold 0s cursor=31.9"]);
  expect((await body({ output: "summary" })).slice(0, -1)).toEqual(["error: zły plik", "c", "x (×3)", "d", "stderr 1"]);
  expect((await body({ output_filter: "^(a|d)$", filter_context: 1 })).slice(1)).toEqual(["a", "b", "--", "x", "d", "stderr 1"]);
  expect((await body({ output_filter: "error" })).slice(1)).toEqual(["error: zły plik"]);
  const invalid = await bench.call("Work", { action: "output", output_filter: "(" });
  expect(invalid.text).toStartWith("ERR invalid_argument: output_filter");
});

test("wynik ponad limit jest ucinany, a pełny trafia do pliku w katalogu sesji", async () => {
  bench = createBench();
  const id = bench.start("TestProbe", { action: "hold" });
  await settle();
  bench.write(id, Array.from({ length: 400 }, (_, index) => "wiersz " + index).join("\n") + "\n");
  const event = await bench.call("Work", { action: "output", output: "head", max_output_chars: 120 });
  expect(event.omitted).toBeGreaterThan(0);
  expect(event.text).toStartWith(id + " RUN TestProbe:hold 0s cursor=");
  expect(event.text).toContain("pełny wynik: " + bench.sessionDir);
  expect(event.resultPath.startsWith(bench.sessionDir)).toBe(true);
  expect(readFileSync(event.resultPath, "utf8")).toContain("wiersz 399");
  const tail = await bench.call("Work", { action: "output", output: "tail", max_chars: 150 });
  expect(tail.text).toContain("wiersz 399\n" + id + " RUN TestProbe:hold 0s cursor=");
  const standard = await bench.call("Work", { action: "output" });
  expect(standard.text.length).toBeLessThan(1200);
});

test("zadanie bez procesów oddaje zapisany wynik, także ponownie z filtrem", async () => {
  bench = createBench();
  await bench.call("TestProbe", { action: "echo", text: "alfa\nbeta\ngamma" });
  const output = await bench.call("Work", { action: "output" });
  expect(output.text).toBe("work-1 DONE TestProbe:echo 0s wynik 15 zn.\nalfa\nbeta\ngamma");
  const filtered = await bench.call("Work", { action: "result", work_id: "work-1", output_filter: "^b" });
  expect(filtered.text).toBe("beta");
  expect((filtered.data as { path: string }).path).toEndWith("work-1.txt");
  const empty = await bench.call("Work", { action: "result", work_id: "work-1", output: "none" });
  expect(empty.text).toBe("(wynik pusty)");
  const held = bench.start("TestProbe", { action: "hold" });
  await settle();
  const running = await bench.call("Work", { action: "result", work_id: held });
  expect(running.text).toStartWith("ERR not_finished");
});

test("wyjście zakończonego procesu jest kompletne i nie niesie kursora", async () => {
  bench = createBench();
  const event = await bench.call("TestProbe", { action: "spawn", argv: ["sh", "-c", "printf 'bez końca wiersza'; printf 'blad\\n' >&2"] });
  const output = await bench.call("Work", { action: "output", work_id: event.id });
  expect(output.text.split("\n").slice(1)).toEqual(["bez końca wiersza", "blad"]);
  expect(output.text).not.toContain("cursor=");
  expect((output.data as { errors: number }).errors).toBe(1);
  expect(existsSync(event.resultPath)).toBe(true);
});
