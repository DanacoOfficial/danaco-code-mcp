// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { ManualClock, createHarness } from "../../core/testing.ts";
import type { HarnessOptions, TestHarness } from "../../core/testing.ts";
import { undo } from "../../safety/index.ts";
import { tools } from "../index.ts";
import type { EvidenceItem } from "../index.ts";

const DAY_MS = 86_400_000;
let harness: TestHarness;
let clock: ManualClock;

function start(options: HarnessOptions = {}): void {
  clock = new ManualClock(Date.parse("2026-11-19T10:00:00Z"));
  harness = createHarness([...tools, undo], { program: "tasks", clock, ...options });
}

afterEach(async () => {
  await harness.executor.shutdown();
  harness.cleanup();
});

/** Wywołuje narzędzie i zwraca tekst doręczonego wyniku. */
async function call(tool: string, input: Record<string, unknown> = {}): Promise<string> {
  const receipt = harness.executor.submit(tool, input);
  if (!receipt.accepted) return receipt.text;
  return (await harness.channel.result(receipt.id)).text;
}

async function data(tool: string, input: Record<string, unknown> = {}): Promise<Record<string, unknown>> {
  return JSON.parse(await call(tool, { ...input, format: "json" })) as Record<string, unknown>;
}

function sessionFile(...segments: string[]): string {
  return join(harness.sessionDir, "native", "tasks", ...segments);
}

test("TaskCreate tworzy jedno zadanie i zwraca potwierdzenie jednowierszowe", async () => {
  start();
  expect(await call("TaskCreate", { subject: "  Pierwsze  ", priority: "high", tags: ["api", "api"], owner: 7 })).toBe("#1 pending");
  expect(await call("TaskGet", { taskId: "#1" })).toBe("#1 ○ high Pierwsze [api] @7 · rev 1");
  expect(await call("TaskCreate", { subject: "Zamknięte", status: "completed" })).toBe("#2 completed");
  expect(await call("TaskCreate", {})).toStartWith("ERR invalid_argument: Pole subject nie może być puste.");
});

test("wywołanie zwraca sterowanie natychmiast, a wynik przychodzi zdarzeniem", async () => {
  start();
  const receipt = harness.executor.submit("TaskCreate", { subject: "W tle" });
  expect(receipt.accepted).toBe(true);
  expect(harness.channel.of("result")).toHaveLength(0);
  expect(existsSync(sessionFile("store.json"))).toBe(false);
  const event = await harness.channel.result(receipt.id);
  expect(event.text).toBe("#1 pending");
  expect(event.resultPath.startsWith(harness.sessionDir)).toBe(true);
});

test("wsad tworzy zadania atomowo z zależnościami przez ref", async () => {
  start();
  const batch = [
    { ref: "a", subject: "Projekt", estimate_min: 30 },
    { ref: "b", subject: "Kod", blockedBy: ["a"], estimate_min: 60, parent_id: "a" },
    { ref: "c", subject: "Testy", blockedBy: ["b"], estimate_min: 20 },
    { subject: "Dokumentacja", blocks: ["c"] },
  ];
  expect(await call("TaskCreate", { tasks: batch, verbosity: "verbose" })).toBe("#1-#4 (4)\nref: a=#1 b=#2 c=#3");
  expect(await call("TaskGet", { taskId: 3 })).toContain("czeka na: #2 #4");
  expect(await call("TaskList", { critical_path: true })).toBe("ścieżka krytyczna (3, 110 min): #1 → #2 → #3");
  expect(await call("TaskList", { critical_path: true, verbosity: "verbose" })).toContain("#2 ○ Kod czeka:#1");
  expect(await call("TaskList", { view: "tree" })).toBe("#1 ○ Projekt\n  #2 ○ Kod czeka:#1\n#3 ○ Testy czeka:#2,#4\n#4 ○ Dokumentacja");
  const failed = await call("TaskCreate", { tasks: [{ subject: "X" }, { subject: "Y", blockedBy: ["brak"] }] });
  expect(failed).toStartWith("ERR not_found: Pole blockedBy wskazuje nieistniejące zadanie albo ref: brak.");
  expect(await call("TaskList", { view: "list", verbosity: "quiet" })).toBe("#1 #2 #3 #4");
});

test("wsad odrzuca cykl, powtórzony ref, sprzeczne parametry i przekroczenie limitu", async () => {
  start({ env: { DANACO_TOOLS_TASKS_MAX: "2" } });
  const cycle = [
    { ref: "a", subject: "A", blockedBy: ["b"] },
    { ref: "b", subject: "B", blockedBy: ["a"] },
  ];
  expect(await call("TaskCreate", { tasks: cycle })).toStartWith("ERR cycle: Zależność tworzy cykl: #1 → #2 → #1.");
  expect(await call("TaskCreate", { tasks: [{ ref: "a", subject: "A" }, { ref: "a", subject: "B" }] })).toStartWith("ERR invalid_argument: Nazwa ref a powtarza się");
  expect(await call("TaskCreate", { subject: "S", tasks: [{ subject: "A" }] })).toStartWith("ERR invalid_argument: Parametry subject i tasks wykluczają się.");
  expect(await call("TaskCreate", { tasks: [{ subject: "A" }, { subject: "B" }, { subject: "C" }] })).toStartWith("ERR limit: Lista przekroczyłaby limit 2 zadań.");
  expect(await call("TaskCreate", { subject: "A", metadata: { big: "x".repeat(9000) } })).toStartWith("ERR invalid_argument: Pole metadata może mieć najwyżej 8192");
  expect(await call("TaskCreate", { subject: "A", done_when: { command: "make", evidence: "e" } })).toStartWith("ERR invalid_argument: Pole done_when");
  expect(await call("TaskList")).toBe("0 · r0");
});

test("dedupe zwraca istniejące otwarte zadanie", async () => {
  start();
  await call("TaskCreate", { subject: "Raport" });
  expect(await call("TaskCreate", { subject: "raport ", dedupe: true })).toBe("#1 pending (istniejące)");
  expect(await call("TaskCreate", { tasks: [{ subject: "Raport" }, { subject: "Nowe" }, { subject: "nowe" }], dedupe: true })).toBe("#2 (1); istniejące: #1 #2");
  expect(await call("TaskCreate", { tasks: [{ subject: "P" }, { subject: "Q" }] })).toBe("#3 #4 (2)");
});

test("dedupe podaje bieżący status istniejącego zadania", async () => {
  start();
  await call("TaskCreate", { subject: "Dodać walidację" });
  await call("TaskUpdate", { taskId: "1", status: "in_progress" });
  expect(await call("TaskCreate", { subject: "dodać walidację ", dedupe: true })).toBe("#1 in_progress (istniejące)");
  expect(await call("TaskCreate", { subject: "dodać walidację", status: "pending", dedupe: true })).toBe("#1 in_progress (istniejące)");
});

test("szablon wbudowany i szablon zapisany w sesji tworzą łańcuch zadań", async () => {
  start();
  expect(await call("TaskCreate", { template: "change", subject: "Logowanie", priority: "high" })).toBe("#1-#3 (3)");
  expect(await call("TaskList", { view: "list" })).toBe("#1 ○ high Logowanie: zmiana\n#2 ○ high Logowanie: testy czeka:#1\n#3 ○ high Logowanie: przegląd czeka:#2");
  const batch = [
    { ref: "x", subject: "krok 1" },
    { subject: "krok 2", blockedBy: ["x"] },
  ];
  expect(await call("TaskCreate", { tasks: batch, save_template: "dwa" })).toBe("#4 #5 (2)\nszablon dwa zapisany");
  expect(await call("TaskCreate", { template: "dwa" })).toBe("#6 #7 (2)");
  expect(await call("TaskGet", { taskId: 7, verbosity: "quiet" })).toBe("#7 ○ krok 2 czeka:#6");
  expect(await call("TaskCreate", { template: "brak" })).toStartWith("ERR not_found: Brak szablonu brak.");
  expect(await call("TaskCreate", { template: "change", tasks: batch })).toStartWith("ERR invalid_argument: Parametry template i tasks");
  expect(await call("TaskCreate", { subject: "S", save_template: "zly" })).toContain("ERR invalid_argument: Parametr save_template wymaga wsadu tasks.");
});

test("TaskUpdate zmienia status i zgłasza odblokowane zadania", async () => {
  start();
  await call("TaskCreate", { tasks: [{ ref: "a", subject: "A" }, { subject: "B", blockedBy: ["a"] }, { subject: "C", blockedBy: ["a"], status: "blocked" }] });
  expect(await call("TaskUpdate", { taskId: 1, status: "in_progress", activeForm: "Robię A" })).toBe("#1 pending→in_progress activeForm");
  expect(await call("TaskUpdate", { taskId: 1, status: "completed", done_summary: "gotowe" })).toBe("#1 in_progress→completed done_summary; odblokowane: #2 #3");
  expect(await call("TaskUpdate", { taskId: 1, status: "completed" })).toBe("#1 bez zmian");
  expect(await call("TaskUpdate", { taskId: 1, comment: "sam komentarz" })).toBe("#1 komentarz");
  expect(await call("TaskUpdate", { taskId: 1, status: "pending" })).toBe("#1 completed→pending");
  expect(await call("TaskUpdate", { taskId: 9, priority: "low" })).toStartWith("ERR not_found: Brak zadań: #9.");
  expect(await call("TaskUpdate", { priority: "low" })).toStartWith("ERR invalid_argument: Podaj taskId albo ids");
  expect(await call("TaskUpdate", { taskId: 1 })).toStartWith("ERR invalid_argument: Brak zmian do wykonania.");
});

test("TaskUpdate zmienia pola, tagi, metadane, zależności i pola usuwalne", async () => {
  start();
  await call("TaskCreate", { tasks: [{ subject: "A", tags: ["x"], metadata: { a: 1, b: 2 }, due: "2026-11-25", owner: "ala" }, { subject: "B" }, { subject: "C" }] });
  const changed = await call("TaskUpdate", { taskId: 1, add_tags: ["y"], remove_tags: ["x"], metadata: { a: null, c: 3 }, due: "", owner: "", progress: 40, estimate_min: 15, comment: "zmiana pól" });
  expect(changed).toBe("#1 assignee,due,estimate_min,metadata,progress,tags");
  const view = (await data("TaskGet", { taskId: 1 }))["tasks"] as Array<Record<string, unknown>>;
  expect(view[0]?.["tags"]).toEqual(["y"]);
  expect(view[0]?.["metadata"]).toEqual({ b: 2, c: 3 });
  expect(view[0]?.["due"]).toBeUndefined();
  expect(view[0]?.["owner"]).toBeUndefined();
  expect(await call("TaskUpdate", { taskId: 1, addBlockedBy: [2], addBlocks: ["#3"], parent_id: 2 })).toBe("#1 blockedBy,blocks,parent_id");
  expect(await call("TaskGet", { taskId: 1, with_blockers: true, history: "none" })).toBe("#1 ○ A [y] 40% · rev 3\nczeka na: #2 ○ B\nblokuje: #3\nnadrzędne: #2\nszacunek: 15 min\nmetadata: {\"b\":2,\"c\":3}");
  expect(await call("TaskUpdate", { taskId: 2, addBlockedBy: [1] })).toStartWith("ERR cycle:");
  expect(await call("TaskUpdate", { taskId: 2, parent_id: 1 })).toStartWith("ERR cycle:");
  expect(await call("TaskUpdate", { taskId: 2, parent_id: 2 })).toStartWith("ERR invalid_argument: Zadanie #2 nie może być własnym");
  expect(await call("TaskUpdate", { taskId: 2, addBlockedBy: [2] })).toStartWith("ERR invalid_argument: Zadanie #2 nie może zależeć od siebie.");
  expect(await call("TaskUpdate", { taskId: 1, removeBlockedBy: [2], removeBlocks: [3, 2], parent_id: "", metadata: { b: null, c: null } })).toBe("#1 blockedBy,blocks,metadata,parent_id");
  expect(await call("TaskUpdate", { taskId: 1, tags: Array.from({ length: 20 }, (_item, index) => "t" + String(index)), add_tags: ["nadmiar"] })).toStartWith("ERR invalid_argument: Zadanie może mieć najwyżej 20 tagów.");
});

test("ids stosuje tę samą zmianę, expect_rev chroni przed nadpisaniem", async () => {
  start();
  await call("TaskCreate", { tasks: [{ subject: "A" }, { subject: "B" }, { subject: "C", priority: "low" }] });
  expect(await call("TaskUpdate", { taskId: 1, ids: [2, 3], priority: "low" })).toBe("#1 #2 priority\n#3 bez zmian");
  expect(await call("TaskUpdate", { taskId: 1, ids: [2], subject: "X" })).toStartWith("ERR invalid_argument: Pola subject, description i expect_rev dotyczą jednego zadania.");
  expect(await call("TaskUpdate", { taskId: 1, subject: "A2", expect_rev: 1 })).toStartWith("ERR conflict: Zadanie #1 ma rewizję 2, oczekiwano 1.");
  expect(await call("TaskUpdate", { taskId: 1, subject: "A2", description: "opis", expect_rev: 2, verbosity: "quiet" })).toBe("#1 description,subject");
});

test("updates wykonuje różne zmiany jako jedną transakcję", async () => {
  start();
  await call("TaskCreate", { tasks: [{ subject: "A" }, { subject: "B" }, { subject: "C" }] });
  const failed = await call("TaskUpdate", { updates: [{ taskId: 1, status: "completed" }, { taskId: 99, priority: "high" }] });
  expect(failed).toStartWith("ERR not_found: Brak zadań: #99.");
  expect(await call("TaskGet", { taskId: 1, verbosity: "quiet" })).toBe("#1 ○ A");
  const done = await call("TaskUpdate", { taskId: 3, priority: "urgent", updates: [{ taskId: 1, status: "completed" }, { ids: [2], status: "in_progress", owner: "ola" }] });
  expect(done).toBe("#3 priority\n#1 pending→completed\n#2 pending→in_progress assignee");
  expect(await call("TaskUpdate", { updates: [{ priority: "low" }] })).toStartWith("ERR invalid_argument: Każdy element updates wymaga taskId albo ids.");
  expect(await call("TaskUpdate", { updates: [{ taskId: 1, status: "deleted" }] })).toStartWith("ERR invalid_argument: Usunięcie nie łączy się z wsadem updates.");
  expect(await call("TaskUpdate", { taskId: 1, status: "deleted", updates: [{ taskId: 2, priority: "low" }] })).toStartWith("ERR invalid_argument: Usunięcie nie łączy się z wsadem updates.");
});

test("usunięcie ma dwa kroki, alarm o zadaniach spoza celu, kosz i przywrócenie", async () => {
  start();
  await call("TaskCreate", { tasks: [{ ref: "a", subject: "A" }, { subject: "B", blockedBy: ["a"], description: "po #1 i #12" }, { subject: "C", parent_id: "a" }, { subject: "D" }] });
  const plan = await call("TaskUpdate", { taskId: 1, status: "deleted" });
  expect(plan).toBe(
    "!!! ALARM: usunięcie zmieni zadania spoza celu — tracą zależność: #2; tracą zadanie nadrzędne: #3. Wykonanie wymaga intended z tymi numerami.\n" +
      "plan-1 usunięcie 1: #1 A\npozostaną wzmianki o usuwanych numerach w: #2\nwykonanie: TaskUpdate action=apply plan_id=plan-1 intended=[2,3]",
  );
  expect(await call("TaskGet", { taskId: 1, verbosity: "quiet" })).toBe("#1 ○ A");
  const blocked = await call("TaskUpdate", { action: "apply", plan_id: "plan-1", intended: [2] });
  expect(blocked).toStartWith("!!! ALARM: wstrzymano, tracą zależność: #2; tracą zadanie nadrzędne: #3. Niepotwierdzone: #3;");
  const applied = await call("TaskUpdate", { action: "apply", plan_id: "plan-1", intended: [2, 3] });
  expect(applied).toBe("usunięto #1 (op-1); odblokowane: #2\npozostały wzmianki o usuniętych numerach w: #2\ncofnięcie: TaskUpdate action=restore ids=[1] albo Undo op-1");
  expect(await call("TaskUpdate", { action: "apply", plan_id: "plan-1", intended: [2, 3] })).toStartWith("ERR plan_used:");
  expect(await call("TaskList", { view: "trash" })).toBe("#1 A (usunięto 2026-11-19T10:00, plan-1)");
  expect(await call("TaskGet", { taskId: 2, history: "full" })).toContain("„usunięto zadanie #1”");
  expect(readFileSync(sessionFile("tasks.md"), "utf8")).toContain("Kosz sesji: 1");
  expect(await call("TaskUpdate", { action: "restore", taskId: 1 })).toBe("przywrócono #1");
  expect(await call("TaskList", { view: "tree" })).toBe("#1 ○ A\n  #3 ○ C\n#2 ○ B czeka:#1\n#4 ○ D");
  expect(await call("TaskUpdate", { action: "restore", taskId: 1 })).toStartWith("ERR not_found: Brak zadania #1 w koszu sesji.");
  expect(await call("TaskUpdate", { action: "restore" })).toStartWith("ERR invalid_argument: Podaj taskId albo ids zadań z kosza.");
});

test("plan usunięcia traci ważność po zmianie zadań, a Undo cofa usunięcie", async () => {
  start();
  await call("TaskCreate", { tasks: [{ subject: "A" }, { subject: "B" }] });
  expect(await call("TaskUpdate", { action: "plan", ids: [1, 2] })).toBe("plan-1 usunięcie 2: #1 A; #2 B\nwykonanie: TaskUpdate action=apply plan_id=plan-1");
  await call("TaskUpdate", { taskId: 2, priority: "high" });
  expect(await call("TaskUpdate", { action: "apply", plan_id: "plan-1" })).toStartWith("ERR plan_stale: Plan plan-1 jest nieaktualny");
  expect(await call("TaskUpdate", { action: "plan" })).toStartWith("ERR invalid_argument: Podaj taskId albo ids usuwanych zadań.");
  expect(await call("TaskUpdate", { action: "plan", taskId: 7 })).toStartWith("ERR not_found:");
  expect(await call("TaskUpdate", { action: "apply", plan_id: "plan-9" })).toStartWith("ERR plan_not_found:");
  await call("TaskUpdate", { action: "plan", taskId: 1 });
  expect(await call("TaskUpdate", { action: "apply", plan_id: "plan-2", verbosity: "quiet" })).toBe("usunięto #1 (op-1)");
  expect(await call("TaskList", { view: "list", verbosity: "quiet" })).toBe("#2");
  expect(readFileSync(sessionFile("tasks.md"), "utf8")).toContain("Kosz sesji: 1");
  expect(await call("Undo", { action: "operation", operation_id: "op-1" })).toContain("cofnięto op-1");
  expect(await call("TaskList", { view: "list", verbosity: "quiet" })).toBe("#1 #2");
  const board = readFileSync(sessionFile("tasks.md"), "utf8");
  expect(board).not.toContain("Kosz sesji");
  expect(board).toContain("1. A");
  await call("TaskUpdate", { action: "plan", taskId: 2 });
  await call("TaskUpdate", { action: "plan", taskId: 2 });
  await call("TaskUpdate", { action: "apply", plan_id: "plan-3" });
  expect(await call("TaskUpdate", { action: "apply", plan_id: "plan-4" })).toStartWith("ERR plan_stale:");
});

test("plan innego narzędzia jest odrzucany przed użyciem jego danych", async () => {
  start();
  await call("TaskCreate", { subject: "A" });
  const plans = join(harness.sessionDir, "native", "safety", "plans");
  mkdirSync(plans, { recursive: true });
  const foreign = { id: "plan-5", tool: "Delete", kind: "delete", summary: "usunięcie plików", createdAt: clock.now(), expiresAt: clock.now() + 60_000, files: {}, payload: { paths: [] } };
  writeFileSync(join(plans, "plan-5.json"), JSON.stringify(foreign));
  expect(await call("TaskUpdate", { action: "apply", plan_id: "plan-5" })).toBe("ERR plan_mismatch: Plan plan-5 należy do narzędzia Delete. Plan usunięcia zadań tworzy TaskUpdate action=plan.");
  expect(await call("TaskList", { view: "list", verbosity: "quiet" })).toBe("#1");
});

test("błąd wejścia wykryty przed zapisem nie zostawia utworzonych zadań", async () => {
  start();
  expect(await call("TaskCreate", { subject: "A", save_template: "moj" })).toStartWith("ERR invalid_argument: Parametr save_template wymaga wsadu tasks.");
  expect(await call("TaskCreate", { template: "change", save_template: "moj" })).toStartWith("ERR invalid_argument: Parametr save_template wymaga wsadu tasks.");
  expect(await call("TaskCreate", { tasks: [{ subject: "B" }, { subject: "C", status: "completed", done_when: { command: "bun test" } }] })).toStartWith("ERR evidence_missing: Zadanie „C” ze sprawdzalnym done_when nie może powstać jako completed.");
  expect(await call("TaskList")).toBe("0 · r0");
  expect(existsSync(sessionFile("templates", "moj.json"))).toBe(false);
  await harness.executor.shutdown();
  harness.cleanup();
  start({ env: { DANACO_TOOLS_TASKS_REQUIRE_EVIDENCE: "0" } });
  expect(await call("TaskCreate", { subject: "C", status: "completed", done_when: { command: "bun test" } })).toBe("#1 completed");
});

test("wynik zmiany niesie w danych zdarzenie dla panelu Operatora bez wzrostu tekstu", async () => {
  start();
  const event = async (tool: string, input: Record<string, unknown>): Promise<unknown> => {
    const result = await harness.channel.result(harness.executor.submit(tool, input).id);
    return (result.data as { event?: unknown }).event;
  };
  const board = sessionFile("tasks.md");
  expect(await event("TaskCreate", { tasks: [{ subject: "A" }, { subject: "B" }] })).toEqual({ kind: "task", action: "create", ids: ["1", "2"], rev: 1, board_path: board });
  expect(await event("TaskUpdate", { ids: [1, 2], priority: "high" })).toEqual({ kind: "task", action: "update", ids: ["1", "2"], rev: 2, board_path: board });
  expect(await event("TaskUpdate", { taskId: 1, priority: "high" })).toBeUndefined();
  await call("TaskUpdate", { action: "plan", taskId: 2 });
  expect(await event("TaskUpdate", { action: "apply", plan_id: "plan-1" })).toEqual({ kind: "task", action: "delete", ids: ["2"], rev: 3, board_path: board });
  expect(await event("TaskUpdate", { action: "restore", taskId: 2 })).toEqual({ kind: "task", action: "restore", ids: ["2"], rev: 4, board_path: board });
  expect(await call("TaskUpdate", { taskId: 1, priority: "low", format: "json" })).not.toContain("board_path");
});

test("usunięcie bez zgody Code CLI nie zmienia listy", async () => {
  start({ overrides: { permission: async () => ({ behavior: "deny", reason: "tryb odczytu" }) } });
  await call("TaskCreate", { subject: "A" });
  await call("TaskUpdate", { action: "plan", taskId: 1 });
  expect(await call("TaskUpdate", { action: "apply", plan_id: "plan-1" })).toStartWith("ERR permission_denied: Brak zgody na usunięcie zadań: tryb odczytu.");
  expect(await call("TaskList", { view: "list", verbosity: "quiet" })).toBe("#1");
});

test("zamknięcie zadania ze sprawdzalnym done_when wymaga aktualnego dowodu", async () => {
  const evidence: Record<string, EvidenceItem[]> = {};
  start({ services: { verify: { evidence: (id: string) => evidence[id] ?? [] } } });
  await call("TaskCreate", { tasks: [{ subject: "A", done_when: { evidence: "testy-zielone" } }, { subject: "B", done_when: { command: "bun test" } }, { subject: "C", done_when: "opis słowny" }] });
  expect(await call("TaskUpdate", { taskId: 1, status: "completed" })).toStartWith("ERR evidence_missing: Zamknięcie wymaga aktualnego dowodu: #1 — dowód testy-zielone (brak).");
  evidence["1"] = [{ id: "ev-1", claim: "testy-zielone", passed: true, fresh: false }];
  expect(await call("TaskUpdate", { taskId: 1, status: "completed" })).toContain("(nieaktualny)");
  evidence["2"] = [{ id: "ev-2", claim: "x", passed: false, fresh: true, command: "bun test" }];
  expect(await call("TaskUpdate", { taskId: 2, status: "completed" })).toContain("#2 — polecenie `bun test` z kodem 0 (niezaliczony)");
  evidence["1"] = [{ id: "ev-1", claim: "testy-zielone", passed: true, fresh: true }];
  evidence["2"] = [{ id: "ev-2", claim: "x", passed: true, fresh: true, command: "bun test" }];
  expect(await call("TaskUpdate", { ids: [1, 2, 3], status: "completed" })).toBe("#1 #2 #3 pending→completed");
  expect(await call("TaskGet", { taskId: 1, with_evidence: true, history: "none" })).toBe("#1 ✓ A · rev 2\nukończone, gdy: dowód testy-zielone\ndowody: ev-1 ✓ aktualny „testy-zielone”");
  expect(await call("TaskGet", { taskId: 3, with_evidence: true, history: "none" })).toContain("dowody: brak");
});

test("brak usługi verify pomija kontrolę dowodów z notą, Operator może ją wyłączyć", async () => {
  start();
  await call("TaskCreate", { subject: "A", done_when: { evidence: "e" }, owner: "agent-1", work_ids: ["work-1", "work-999"] });
  expect(await call("TaskUpdate", { taskId: 1, status: "completed" })).toBe("#1 pending→completed\nuwaga: dowody niesprawdzone (brak usługi verify): #1");
  const cardText = await call("TaskGet", { taskId: 1, with_evidence: true, with_work: true, history: "none" });
  expect(cardText).toContain("dowody: pominięto, brak usługi verify");
  expect(cardText).toContain("w tle: work-1 done TaskCreate");
  expect(cardText).toContain("w tle: work-999 nieznane");
  expect(cardText).toContain("agent: pominięto, brak usługi agents");
  await harness.executor.shutdown();
  harness.cleanup();
  start({ env: { DANACO_TOOLS_TASKS_REQUIRE_EVIDENCE: "0" }, services: { agents: { describe: (name: string) => (name === "a1" ? { id: "a1", state: "running", note: "krok 2" } : null) } } });
  await call("TaskCreate", { tasks: [{ subject: "A", done_when: { evidence: "e" }, owner: "a1" }, { subject: "B", owner: "nikt" }] });
  expect(await call("TaskUpdate", { taskId: 1, status: "completed" })).toBe("#1 pending→completed");
  expect(await call("TaskGet", { taskId: 1, with_work: true, history: "none" })).toContain("agent: a1 running krok 2");
  expect(await call("TaskGet", { taskId: 2, with_work: true })).toBe("#2 ○ B @nikt · rev 1");
});

test("TaskGet zwraca karty, historię, pola i potwierdzenie braku zmian", async () => {
  start();
  await call("TaskCreate", { tasks: [{ subject: "A", description: "Opis\nzadania", done_when: "testy przechodzą", write_scope: ["src/"], budget: { tokens: 1000, minutes: 5 } }, { subject: "B" }] });
  await call("TaskUpdate", { taskId: 1, status: "in_progress", comment: "start" });
  await call("TaskUpdate", { taskId: 1, priority: "high" });
  expect(await call("TaskGet", { taskId: 1 })).toBe(
    "#1 ▶ high A · rev 3\nOpis\nzadania\nukończone, gdy: testy przechodzą\nzakres zapisu: src/\nbudżet: tokens=1000 minutes=5\nhistoria: r3 2026-11-19T10:00 priority normal→high",
  );
  expect(await call("TaskGet", { taskId: 1, history: "full" })).toContain("historia:\n  r2 2026-11-19T10:00 status pending→in_progress „start”\n  r3");
  expect(await call("TaskGet", { taskId: 1, since_rev: 2 })).toContain("historia: r3");
  expect(await call("TaskGet", { taskId: 1, ids: [2], fields: ["status", "priority", "blockedBy"] })).toBe("#1 status=in_progress priority=high blockedBy=[]\n#2 status=pending priority=normal blockedBy=[]");
  expect(await call("TaskGet", { ids: [1, 2], verbosity: "quiet" })).toBe("#1 ▶ high A\n#2 ○ B");
  expect(await call("TaskGet", { taskId: 2, verbosity: "verbose" })).toBe("#2 ○ B · rev 1");
  expect(await call("TaskGet", { taskId: 1, unchanged_since: "r3" })).toBe("bez zmian r3");
  expect(await call("TaskGet", { taskId: 2, unchanged_since: "1" })).toBe("bez zmian r3");
  expect(await call("TaskGet", { taskId: 1, unchanged_since: "r1" })).toStartWith("#1 ▶ high A");
  expect(await call("TaskGet", {})).toStartWith("ERR invalid_argument: Podaj taskId albo ids.");
  expect(await call("TaskGet", { taskId: 5 })).toStartWith("ERR not_found: Brak zadań: #5.");
  expect(await call("TaskGet", { taskId: "abc" })).toStartWith("ERR invalid_argument");
  const json = await data("TaskGet", { taskId: 1, fields: ["status"] });
  expect(json).toEqual({ rev: 3, tasks: [{ id: "1", status: "in_progress" }] });
});

test("TaskList domyślnie zwraca podsumowanie z zadaniami gotowymi", async () => {
  start({ env: { DANACO_TOOLS_TASKS_READY_LIMIT: "2" } });
  expect(await call("TaskList")).toBe("0 · r0");
  expect(await call("TaskList", { next: true })).toBe("brak zadań gotowych do podjęcia");
  expect(await call("TaskList", { critical_path: true })).toBe("brak otwartych zadań");
  await call("TaskCreate", { tasks: [{ ref: "a", subject: "A", status: "in_progress" }, { subject: "B", blockedBy: ["a"] }, { subject: "C", priority: "urgent" }, { subject: "D", status: "completed" }, { subject: "E", status: "cancelled" }, { subject: "F" }, { subject: "G", priority: "high", due: "2026-11-20" }] });
  expect(await call("TaskList")).toBe("zadań 7 · ▶1 ○4 ✓1 ✗1 · postęp 17% · r1\ngotowe 3:\n#3 ○ urgent C\n#7 ○ high G termin:2026-11-20\n… +1");
  expect(await call("TaskList", { limit: 5 })).toContain("#6 ○ F");
  expect(await call("TaskList", { unchanged_since: "r1" })).toBe("bez zmian r1");
  expect(await call("TaskList", { unchanged_since: "r0", status: "completed" })).toBe("zadań 1 · ✓1 · postęp 100% · r1");
  expect(await call("TaskList", { next: true })).toBe("#3 ○ urgent C — priorytet urgent, gotowych 3");
  await call("TaskUpdate", { taskId: 3, status: "completed" });
  await call("TaskUpdate", { taskId: 6, priority: "high", addBlocks: [7] });
  expect(await call("TaskList", { next: true })).toBe("#6 ○ high F — priorytet high, odblokowuje 1, gotowych 1");
  expect((await data("TaskList", { next: true }))["next"]).toBe("6");
});

test("TaskList filtruje, sortuje, grupuje i dzieli widok list na strony", async () => {
  start();
  await call("TaskCreate", { tasks: [{ subject: "Alfa", tags: ["api"], owner: "ala", priority: "low" }, { subject: "Beta", tags: ["ui", "api"], description: "szukany tekst" }, { subject: "Gamma", status: "blocked", priority: "urgent" }, { subject: "Delta", status: "completed" }] });
  expect(await call("TaskList", { view: "list" })).toBe("#1 ○ low Alfa [api] @ala\n#2 ○ Beta [ui,api]\n#3 ■ urgent Gamma\n#4 ✓ Delta");
  expect(await call("TaskList", { view: "list", status: "open", sort: "priority" })).toBe("#3 ■ urgent Gamma\n#2 ○ Beta [ui,api]\n#1 ○ low Alfa [api] @ala");
  expect(await call("TaskList", { view: "list", status: "completed" })).toBe("#4 ✓ Delta");
  expect(await call("TaskList", { view: "list", tag: "ui" })).toBe("#2 ○ Beta [ui,api]");
  expect(await call("TaskList", { view: "list", owner: "ala", verbosity: "quiet" })).toBe("#1");
  expect(await call("TaskList", { view: "list", search: "SZUKANY", verbosity: "quiet" })).toBe("#2");
  expect(await call("TaskList", { view: "list", ready: true, sort: "created", order: "desc", verbosity: "quiet" })).toBe("#2 #1");
  expect(await call("TaskList", { view: "list", search: "nic takiego" })).toBe("0");
  expect(await call("TaskList", { view: "list", search: "nic takiego", verbosity: "quiet" })).toBe("0");
  expect(await call("TaskList", { view: "list", group_by: "tag" })).toBe("api (2)\n  #1 ○ low Alfa [api] @ala\n  #2 ○ Beta [ui,api]\nui (1)\n  #2 ○ Beta [ui,api]\nbez tagu (2)\n  #3 ■ urgent Gamma\n  #4 ✓ Delta");
  expect(await call("TaskList", { view: "list", group_by: "status", status: "open" })).toBe("pending (2)\n  #1 low Alfa [api] @ala\n  #2 Beta [ui,api]\nblocked (1)\n  #3 urgent Gamma");
  expect(await call("TaskList", { view: "list", group_by: "owner", status: "pending" })).toStartWith("ala (1)\n  #1");
  expect(await call("TaskList", { view: "list", group_by: "priority", format: "markdown", status: "open" })).toBe("## low (1)\n- #1 ○ low Alfa [api] @ala\n## normal (1)\n- #2 ○ Beta [ui,api]\n## urgent (1)\n- #3 ■ urgent Gamma");
  expect(await call("TaskList", { view: "list", limit: 2 })).toBe("#1 ○ low Alfa [api] @ala\n#2 ○ Beta [ui,api]\ndalej: cursor=o2 (pozostało 2)");
  expect(await call("TaskList", { view: "list", limit: 2, cursor: "o2", verbosity: "verbose" })).toBe("#3 ■ urgent Gamma\n#4 ✓ Delta\nzadań 4 · ○2 ■1 ✓1 · postęp 25% · r1");
  expect(await call("TaskList", { view: "list", offset: 3 })).toBe("#4 ✓ Delta");
  expect(await call("TaskList", { view: "list", fields: ["status", "owner"] })).toStartWith("#1 status=pending owner=ala\n#2 status=pending");
  await call("TaskUpdate", { taskId: 2, priority: "high" });
  expect(await call("TaskList", { view: "list", changed_since: 1, sort: "updated" })).toBe("#2 ○ high Beta [ui,api]");
  const json = await data("TaskList", { view: "list", limit: 1 });
  expect(json["total"]).toBe(4);
  expect(json["next_cursor"]).toBe("o1");
});

test("widoki board i timeline oraz filtr overdue", async () => {
  start({ env: { DANACO_TOOLS_TASKS_PROGRESS_BAR: "1" } });
  await call("TaskCreate", { tasks: [{ subject: "Stare", due: "2026-11-10", estimate_min: 30 }, { subject: "Dziś", due: "2026-11-19T18:00", status: "in_progress", progress: 50 }, { subject: "Tydzień", due: "2026-11-22", estimate_min: 15 }, { subject: "Potem", due: "2027-01-01" }, { subject: "Bez", priority: "high" }] });
  expect(await call("TaskList", { view: "timeline" })).toBe(
    "po terminie (1) · 30 min\n  #1 ○ Stare termin:2026-11-10\ndziś (1)\n  #2 ▶ Dziś termin:2026-11-19T18:00 [█████░░░░░] 50%\nten tydzień (1) · 15 min\n  #3 ○ Tydzień termin:2026-11-22\npóźniej (1)\n  #4 ○ Potem termin:2027-01-01\nbez terminu (1)\n  #5 ○ high Bez",
  );
  expect(await call("TaskList", { view: "board" })).toBe("▶ in_progress 1\n  #2 Dziś termin:2026-11-19T18:00 [█████░░░░░] 50%\n○ pending 4\n  #5 high Bez\n  #1 Stare termin:2026-11-10\n  #3 Tydzień termin:2026-11-22\n  #4 Potem termin:2027-01-01");
  expect(await call("TaskList", { view: "list", overdue: true, verbosity: "quiet" })).toBe("#1");
  expect(await call("TaskList", { view: "timeline", group_by: "tag" })).toBe("ERR invalid_argument: Parametr group_by nie łączy się z view=timeline. Grupowanie działa w view=list.");
  expect(await call("TaskGet", { taskId: 2, history: "none" })).toBe("#2 ▶ Dziś termin:2026-11-19T18:00 [█████░░░░░] 50% · rev 1");
  expect(readFileSync(sessionFile("tasks.md"), "utf8")).toContain("postęp [█████░░░░░] 50%");
});

test("timeline: zadanie zamknięte z minionym terminem nie jest po terminie", async () => {
  start();
  await call("TaskCreate", { subject: "Uzgodnić nazwy kolumn", due: "2026-11-10" });
  await call("TaskUpdate", { taskId: "1", status: "completed" });
  const timeline = await call("TaskList", { view: "timeline" });
  expect(timeline).not.toContain("po terminie");
  expect(timeline).toStartWith("zamknięte (1)\n  #1 ✓");
  expect(await call("TaskList", { overdue: true, view: "list" })).toBe("0");
});

test("zadania zamknięte dawniej niż 7 dni są ukryte bez include_done", async () => {
  start();
  await call("TaskCreate", { tasks: [{ subject: "Dawne", status: "completed" }, { subject: "Otwarte" }] });
  clock.advance(8 * DAY_MS);
  expect(await call("TaskList", { view: "list", verbosity: "quiet" })).toBe("#2");
  expect(await call("TaskList", { view: "list", include_done: true, verbosity: "quiet" })).toBe("#1 #2");
  expect(await call("TaskList", { view: "list", status: "all", verbosity: "quiet" })).toBe("#1 #2");
});

test("tablica tasks.md dla Operatora powstaje po każdej zmianie w katalogu sesji", async () => {
  start();
  await call("TaskCreate", { tasks: [{ ref: "a", subject: "A", owner: "ala", priority: "high", due: "2026-12-01", tags: ["x"], done_when: "testy" }, { subject: "B", blockedBy: ["a"] }, { subject: "C", status: "cancelled" }] });
  await call("TaskUpdate", { taskId: 1, status: "completed", done_summary: "zrobione w całości" });
  const board = readFileSync(sessionFile("tasks.md"), "utf8");
  expect(board).toStartWith("# Zadania sesji ");
  expect(board).toContain("Licznik: **1/2** · w toku 0 · zablokowane 0 · anulowane 1 · postęp 50%");
  expect(board).toContain("Gotowe do podjęcia: 2");
  expect(board).toContain("## Zrobione (1)\n- [x] 1. ~~A~~ — wykonawca ala · priorytet high · termin 2026-12-01 · tagi x · zrobione w całości");
  expect(board).toContain("## Anulowane (1)\n- [-] 3. C");
  await harness.executor.shutdown();
  harness.cleanup();
  start({ env: { DANACO_TOOLS_TASKS_BOARD_SYNC: "0" } });
  await call("TaskCreate", { subject: "A" });
  expect(existsSync(sessionFile("tasks.md"))).toBe(false);
  expect(existsSync(sessionFile("store.json"))).toBe(true);
});

test("schemat odrzuca nieznane pola i błędne wartości bez tworzenia zadania", async () => {
  start();
  expect(await call("TaskCreate", { subject: "A", wait_s: 5 })).toContain("nieznane pole");
  expect(await call("TaskCreate", { subject: "A", priority: "pilne" })).toContain("dozwolone: low, normal, high, urgent");
  expect(await call("TaskCreate", { subject: "A", due: "jutro" })).toContain("ERR invalid_argument");
  expect(await call("TaskUpdate", { action: "apply" })).toContain("plan_id");
  expect(await call("TaskUpdate", { action: "restore", priority: "low" })).toContain("nieznane pole");
  expect(harness.executor.works()).toHaveLength(0);
});
