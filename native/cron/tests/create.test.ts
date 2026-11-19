// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { existsSync, mkdirSync, readFileSync, rmSync } from "node:fs";
import { join } from "node:path";
import { cronHarness } from "./helpers.ts";
import type { CronHarness } from "./helpers.ts";

let active: CronHarness | null = null;

function open(options: Parameters<typeof cronHarness>[0] = {}): CronHarness {
  active = cronHarness(options);
  return active;
}

afterEach(async () => {
  await active?.close();
  active = null;
});

test("przypomnienie cykliczne: zwięzłe potwierdzenie i samoczynne doręczenie w terminie", async () => {
  const cron = open();
  const receipt = cron.harness.executor.submit("CronCreate", { schedule: "every 10m", message: "sprawdź kolejkę" });
  expect(receipt.accepted).toBe(true);
  expect(cron.harness.channel.of("result")).toHaveLength(0);
  const created = await cron.harness.channel.result(receipt.id);
  expect(created.text).toBe("cron-1 every 10m następne 08:10");
  cron.clock.advance(600_000);
  const reminder = await cron.delivered("cron-1: ");
  expect(reminder.text).toBe("cron-1: sprawdź kolejkę");
  expect(reminder.isError).toBe(false);
  const inbox = readFileSync(join(cron.harness.sessionDir, "native", "cron", "inbox.jsonl"), "utf8");
  expect(JSON.parse(inbox.trim())).toMatchObject({ id: "cron-1", message: "sprawdź kolejkę" });
  const listed = await cron.call("CronList");
  expect(listed.text).toBe("cron-1 active every 10m następne 08:20 ostatnie 08:10 (1×)");
});

test("polecenie cykliczne: wiersz stanu i wyjście doręczane po każdym terminie", async () => {
  const cron = open();
  const created = await cron.call("CronCreate", { schedule: "30s", command: "echo hej", confirm_command: true, name: "puls" });
  expect(created.text).toBe("cron-1 every 30s następne 08:00:30");
  cron.clock.advance(30_000);
  const first = await cron.delivered("cron-1 #1 ");
  expect(first.text).toMatch(/^cron-1 #1 OK \d+(\.\d)? m?s\nhej$/);
  expect(first.data).toMatchObject({ id: "cron-1", trigger: "schedule", state: "ok", exit: 0 });
  cron.clock.advance(30_000);
  expect((await cron.delivered("cron-1 #2 ")).text).toContain("hej");
  const listed = await cron.call("CronList");
  expect(listed.text).toBe("cron-1 [puls] active every 30s następne 08:01:30 ostatnie 0 (2×)");
});

test("akcja i harmonogram: dokładnie jedno pole z każdej pary", async () => {
  const cron = open();
  expect((await cron.call("CronCreate", { schedule: "every 10m" })).text).toContain("dokładnie jedno z pól command i message");
  expect((await cron.call("CronCreate", { schedule: "every 10m", command: "true", message: "x" })).text).toContain("command i message");
  expect((await cron.call("CronCreate", { message: "x" })).text).toContain("dokładnie jedno z pól schedule i at");
  expect((await cron.call("CronCreate", { schedule: "every 10m", at: "1h", message: "x" })).text).toContain("schedule i at");
  expect((await cron.call("CronCreate", { schedule: "bzdura", message: "x" })).text).toStartWith("ERR invalid_schedule");
  expect((await cron.call("CronList")).text).toBe("brak zadań");
});

test("polecenie wymaga zgody, a polecenia czekające są odrzucane", async () => {
  const cron = open();
  const unconfirmed = await cron.call("CronCreate", { schedule: "every 10m", command: "date" });
  expect(unconfirmed.text).toStartWith("ERR confirmation_required");
  const waiting = await cron.call("CronCreate", { schedule: "every 10m", command: "sleep 5 && date", confirm_command: true });
  expect(waiting.text).toStartWith("ERR waiting_command");
  expect((await cron.call("CronList")).text).toBe("brak zadań");
});

test("odmowa zgody Code CLI nie tworzy zadania", async () => {
  const cron = open({ deny: true });
  const denied = await cron.call("CronCreate", { schedule: "every 10m", command: "date", confirm_command: true });
  expect(denied.text).toBe("ERR permission_denied: Brak zgody na zadanie cykliczne: polityka sesji.");
  expect((await cron.call("CronCreate", { schedule: "every 10m", message: "bez polecenia" })).text).toStartWith("cron-1 ");
  expect((await cron.call("CronDelete", { id: "cron-1" })).text).toStartWith("ERR permission_denied");
  expect((await cron.call("CronList")).text).toStartWith("cron-1 active");
});

test("alarm wstrzymuje polecenie usuwające pliki do wskazania wzorców w intended", async () => {
  const cron = open();
  const alarmed = await cron.call("CronCreate", { schedule: "every 1h", command: "rm -rf build", confirm_command: true });
  expect(alarmed.isError).toBe(true);
  expect(alarmed.text).toStartWith("!!! ALARM");
  expect(alarmed.text).toContain("Zadanie NIE zostało utworzone");
  expect(alarmed.text).toContain('intended=["rm-recursive"]');
  expect((await cron.call("CronList")).text).toBe("brak zadań");
  const intended = await cron.call("CronCreate", { schedule: "every 1h", command: "rm -rf build", confirm_command: true, intended: ["rm-recursive"] });
  expect(intended.text).toBe("cron-1 every 1h następne 09:00");
});

test("deliver=change pomija wyjście niezmienione, deliver=error wyjście udane, deliver=none każde", async () => {
  const cron = open();
  await cron.call("CronCreate", { schedule: "30s", command: "echo stale", confirm_command: true, deliver: "change" });
  await cron.call("CronCreate", { schedule: "30s", command: "echo dobrze", confirm_command: true, deliver: "error" });
  await cron.call("CronCreate", { schedule: "30s", command: "echo cicho", confirm_command: true, deliver: "none" });
  cron.clock.advance(30_000);
  expect((await cron.delivered("cron-1 #1 ")).text).toContain("\nstale");
  expect((await cron.delivered("cron-2 #1 ")).text).toMatch(/^cron-2 #1 OK [^\n]+$/);
  expect((await cron.delivered("cron-3 #1 ")).text).toMatch(/^cron-3 #1 OK [^\n]+$/);
  cron.clock.advance(30_000);
  expect((await cron.delivered("cron-1 #2 ")).text).toMatch(/^cron-1 #2 OK [^\n]+ bez zmian$/);
});

test("błąd polecenia: kod wyjścia w wierszu stanu, wyjście mimo deliver=error, last_exit w wykazie", async () => {
  const cron = open();
  await cron.call("CronCreate", { schedule: "30s", command: "echo zle >&2; exit 3", confirm_command: true, deliver: "error" });
  cron.clock.advance(30_000);
  const failed = await cron.delivered("cron-1 #1 ");
  expect(failed.isError).toBe(true);
  expect(failed.text).toMatch(/^cron-1 #1 EXIT 3 [^\n]+\nzle$/);
  const listed = await cron.call("CronList", { format: "json", fields: ["id", "last_exit", "run_count"] });
  expect(JSON.parse(listed.text)).toEqual([{ id: "cron-1", last_exit: 3, run_count: 1 }]);
});

test("max_runs kończy zadanie stanem completed", async () => {
  const cron = open();
  await cron.call("CronCreate", { schedule: "every 1m", message: "raz-dwa", max_runs: 2 });
  cron.clock.advance(60_000);
  await cron.delivered("cron-1: ");
  cron.clock.advance(60_000);
  await cron.delivered("cron-1: ");
  cron.clock.advance(600_000);
  expect((await cron.call("CronList")).text).toBe("cron-1 completed every 1m ostatnie 08:02 (2×)");
  expect((await cron.call("CronList", { state: "active" })).text).toBe("brak zadań");
  expect((await cron.call("CronList", { state: "completed", verbosity: "quiet" })).text).toBe("cron-1 completed");
});

test("expires kończy zadanie stanem expired bez dalszych uruchomień", async () => {
  const cron = open();
  await cron.call("CronCreate", { schedule: "every 10m", message: "do czasu", expires: "15m" });
  cron.clock.advance(600_000);
  await cron.delivered("cron-1: ");
  cron.clock.advance(1_200_000);
  const listed = await cron.call("CronList", { verbosity: "verbose" });
  expect(listed.text).toBe("cron-1 expired every 10m ostatnie 08:10 (1×)\n  komunikat: do czasu (wygasa 08:15)");
  expect(cron.harness.channel.of("result").filter((event) => event.text.startsWith("cron-1: "))).toHaveLength(1);
});

test("at uruchamia zadanie jeden raz o wskazanym czasie", async () => {
  const cron = open();
  const created = await cron.call("CronCreate", { at: "2027-01-15T08:05", message: "spotkanie" });
  expect(created.text).toBe("cron-1 jednorazowo 08:05");
  cron.clock.advance(300_000);
  expect((await cron.delivered("cron-1: ")).text).toBe("cron-1: spotkanie");
  cron.clock.advance(3_600_000);
  expect((await cron.call("CronList")).text).toBe("cron-1 completed jednorazowo 08:05 ostatnie 08:05 (1×)");
});

test("run uruchamia zadanie ręcznie poza terminem i limitem, run_now robi to przy tworzeniu", async () => {
  const cron = open();
  const created = await cron.call("CronCreate", { schedule: "every 1h", command: "echo teraz", confirm_command: true, max_runs: 1, run_now: true });
  expect(created.text).toMatch(/^cron-1 every 1h następne 09:00 ręcznie work-\d+$/);
  expect((await cron.delivered("cron-1 ręcznie ")).text).toMatch(/^cron-1 ręcznie OK [^\n]+\nteraz$/);
  const manual = await cron.call("CronCreate", { action: "run", id: "cron-1" });
  expect(manual.text).toContain("cron-1 ręcznie OK");
  expect(manual.data).toMatchObject({ trigger: "manual" });
  expect((await cron.call("CronList")).text).toBe("cron-1 active every 1h następne 09:00 ostatnie 0");
  expect((await cron.call("CronCreate", { action: "run", id: "cron-9" })).text).toStartWith("ERR not_found");
});

test("katalog roboczy polecenia: używany, sprawdzany i chroniony strażnicą", async () => {
  const cron = open();
  const directory = join(cron.harness.sessionDir, "robocze");
  mkdirSync(directory);
  await cron.call("CronCreate", { schedule: "every 1h", command: "pwd", confirm_command: true, cwd: directory, timeout_s: 60 });
  expect((await cron.call("CronCreate", { action: "run", id: "cron-1" })).text).toEndWith("robocze");
  const verbose = await cron.call("CronList", { verbosity: "verbose" });
  expect(verbose.text).toContain("  polecenie: pwd (limit 60 s, cwd " + directory + ")");
  const missing = await cron.call("CronCreate", { schedule: "every 1h", command: "pwd", confirm_command: true, cwd: join(directory, "brak") });
  expect(missing.text).toContain("Katalog roboczy nie istnieje");
  const guarded = await cron.call("CronCreate", { schedule: "every 1h", command: "pwd", confirm_command: true, cwd: "/etc/danaco/secrets" });
  expect(guarded.text).toStartWith("ERR protected_path");
});

test("limity Operatora: liczba zadań, najkrótszy interwał, najdłuższy czas uruchomienia", async () => {
  const cron = open({ env: { DANACO_TOOLS_CRON_MAX_ACTIVE: "1", DANACO_TOOLS_CRON_MIN_INTERVAL_S: "300", DANACO_TOOLS_CRON_MAX_RUNTIME_S: "120" } });
  expect((await cron.call("CronCreate", { schedule: "every 1m", message: "x" })).text).toContain("Najkrótszy interwał to 300 s.");
  expect((await cron.call("CronCreate", { schedule: "every 5m", command: "date", confirm_command: true, timeout_s: 600 })).text).toContain("timeout_s najwyżej 120");
  expect((await cron.call("CronCreate", { schedule: "every 5m", message: "x" })).text).toStartWith("cron-1 ");
  expect((await cron.call("CronCreate", { schedule: "every 5m", message: "y" })).text).toStartWith("ERR limit_reached");
});

test("brak podłączonego wykonawcy jest zgłaszany przy tworzeniu", async () => {
  const cron = open({ connected: false });
  expect((await cron.call("CronCreate", { schedule: "every 5m", message: "x" })).text).toStartWith("ERR service_missing");
  expect((await cron.call("CronList")).text).toBe("brak zadań");
});

test("odrzucone zlecenie uruchomienia trafia do historii zadania", async () => {
  let reject = false;
  const cron = open({ intercept: () => (reject ? { accepted: false, id: null, text: "ERR queue_full: kolejka pełna" } : null) });
  await cron.call("CronCreate", { schedule: "every 1m", message: "x" });
  reject = true;
  cron.clock.advance(60_000);
  reject = false;
  const details = await cron.call("CronList", { id: "cron-1" });
  expect(details.text).toContain("  08:01 termin odrzucone 0 ms ERR queue_full: kolejka pełna");
});

test("zadanie usunięte tuż przed startem uruchomienia jest pomijane bez błędu", async () => {
  const state: { path: string } = { path: "" };
  const cron = open({
    intercept: (_name, input) => {
      if ((input as { action?: string }).action === "run" && existsSync(state.path)) rmSync(state.path);
      return null;
    },
  });
  await cron.call("CronCreate", { schedule: "every 1m", message: "x" });
  state.path = join(cron.harness.sessionDir, "native", "cron", "tasks", "cron-1.json");
  cron.clock.advance(60_000);
  const skipped = await cron.delivered("cron-1 usunięte");
  expect(skipped.text).toBe("cron-1 usunięte, uruchomienie pominięte");
  expect(skipped.isError).toBe(false);
});
