// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { existsSync, mkdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { defineTool } from "../../core/index.ts";
import { agentsService } from "../index.ts";
import type { AgentView } from "../index.ts";
import { agentsHarness, task } from "./helpers.ts";
import type { AgentsHarness } from "./helpers.ts";

let harness: AgentsHarness;

afterEach(async () => {
  await harness.executor.shutdown();
  harness.cleanup();
});

function initRepository(directory: string): void {
  mkdirSync(directory, { recursive: true });
  const env = { ...process.env, GIT_AUTHOR_NAME: "Test", GIT_AUTHOR_EMAIL: "test@example.com", GIT_COMMITTER_NAME: "Test", GIT_COMMITTER_EMAIL: "test@example.com" };
  for (const args of [["init", "-q"], ["commit", "-q", "--allow-empty", "-m", "start"]]) Bun.spawnSync(["git", ...args], { cwd: directory, env });
}

test("AgentStart wraca od razu, a wynik tury nadchodzi sam", async () => {
  harness = agentsHarness({ FAKE_PASSED: "tak", DANACO_TOOLS_AGENTS_PASS_ENV: "FAKE_PASSED" });
  const receipt = harness.executor.submit("AgentStart", { task: task(), description: "przegląd katalogu" });
  expect(receipt.accepted).toBe(true);
  expect(receipt.text).toMatch(/^work-\d+$/);
  const event = await harness.channel.result(receipt.id);
  expect(event.state).toBe("done");
  expect(event.text).toStartWith("#1 finished ogolny ");
  expect(event.text).toContain("3 tur 0.25$");
  expect(event.text).toContain("--session-id");
  expect(event.text).toContain("env=1:1:tak");
  expect((event.data as { agent: AgentView }).agent.number).toBe(1);
  const record = harness.record(1);
  expect(record?.steps).toBe(1);
  expect(record?.lastStep).toContain("Bash: ls -la");
  expect(readFileSync(record?.resultPath ?? "", "utf8")).toContain("new ");
  expect(record?.resultPath.startsWith(harness.sessionDir.replace(/\/$/, "")) || record?.resultPath.includes("/native/agents/agent-1/")).toBe(true);
});

test("model, limit tur i wysiłek trafiają do wiersza poleceń Code CLI", async () => {
  harness = agentsHarness({ DANACO_TOOLS_AGENTS_CLI_EFFORT_FLAG: "--effort", DANACO_TOOLS_AGENTS_MODELS: "sonnet-5-5,opus-5-5" });
  const event = await harness.run("AgentStart", { task: task(), model: "sonnet-5-5", max_turns: 7, effort: "high", role: "researcher" });
  expect(event.text).toStartWith("#1 finished rozpoznanie sonnet-5-5 ");
  expect(event.text).toContain("--model sonnet-5-5 --max-turns 7 --effort high");
  const refused = await harness.run("AgentStart", { task: task(), model: "inny" });
  expect(refused.text).toContain("ERR invalid_argument: model");
});

test("raport dzieli wynik na sekcje, a AgentResult czyta wybraną część", async () => {
  harness = agentsHarness();
  const event = await harness.run("AgentStart", { task: task("FAKE:sections") });
  expect(event.text).toContain("Zrobiono trzy rzeczy.");
  expect(event.text).toContain("zmiany: a.ts, b.ts");
  expect(event.text).toContain("testy: 12 zaliczonych");
  expect(event.text).toContain("pytania: Czy scalić gałąź?");
  expect(event.text).toContain("pełny wynik: ");
  expect(event.text.length).toBeLessThan(400);
  expect((await harness.run("AgentResult", { number: 1, section: "questions" })).text).toEndWith("Czy scalić gałąź?");
  expect((await harness.run("AgentResult", { number: 1, section: "tests" })).text).toEndWith("12 zaliczonych");
  expect((await harness.run("AgentResult", { number: 1, section: "log" })).text).toContain("1 Bash: ls -la");
  expect((await harness.run("AgentResult", { number: 1, full: true })).text).toContain("Wstęp agenta.");
  expect((await harness.run("AgentResult", { number: 1 })).text).toStartWith("#1 finished");
  expect((await harness.run("AgentResult", { number: 1, diff: true })).text).toContain("zmiany");
  expect((await harness.run("AgentResult", { number: 9 })).text).toContain("ERR not_found");
  expect((await harness.run("AgentResult", {})).text).toContain("ERR invalid_argument");
  expect((await harness.run("AgentResult", { work_id: "work-999" })).text).toContain("ERR not_found");
});

test("wynik dłuższy niż podsumowanie jest skracany ze wskazaniem pliku", async () => {
  harness = agentsHarness();
  const event = await harness.run("AgentStart", { task: task("FAKE:long") });
  expect(event.text).toContain("…");
  expect(event.text).toContain("pełny wynik: ");
  expect(event.omitted).toBe(0);
});

test("result_schema: wynik zgodny daje dane strukturalne, niezgodny błąd z naruszeniami", async () => {
  harness = agentsHarness();
  const schema = { type: "object", properties: { ok: { type: "boolean" }, count: { type: "integer" } }, required: ["ok"] };
  const good = await harness.run("AgentStart", { task: task("FAKE:json"), result_schema: schema });
  expect(good.isError).toBe(false);
  expect((good.data as { structured: unknown }).structured).toEqual({ ok: true, count: 2 });
  const bad = await harness.run("AgentStart", { task: task("FAKE:badjson"), result_schema: schema });
  expect(bad.isError).toBe(true);
  expect(bad.text).toContain("wynik niezgodny z result_schema: ok");
  const none = await harness.run("AgentStart", { task: task(), result_schema: schema });
  expect(none.text).toContain("brak bloku JSON");
});

test("błąd tury i awaria Code CLI dają stan failed z przyczyną", async () => {
  harness = agentsHarness();
  const failed = await harness.run("AgentStart", { task: task("FAKE:error") });
  expect(failed.isError).toBe(true);
  expect(failed.text).toStartWith("#1 failed");
  expect(failed.text).toContain("błąd: Nie udało się wykonać zadania");
  const crashed = await harness.run("AgentStart", { task: task("FAKE:crash") });
  expect(crashed.text).toContain("kodem 3 bez wyniku tury: fatal: brak konfiguracji");
  expect(crashed.text).toContain("Wynik częściowy");
});

test("brak programu Code CLI kończy agenta błędem", async () => {
  harness = agentsHarness({ DANACO_TOOLS_AGENTS_CLI_COMMAND: "/nie/ma/takiego/programu" });
  const event = await harness.run("AgentStart", { task: task() });
  expect(event.text).toStartWith("#1 failed");
  expect(event.text).toContain("błąd: ");
});

test("AgentSend wznawia zakończonego agenta i doręcza odpowiedź jako własny wynik", async () => {
  harness = agentsHarness();
  const started = harness.submit("AgentStart", { task: task() });
  await harness.channel.result(started);
  const reply = await harness.run("AgentSend", { work_id: started, text: "Dokończ drugi etap" });
  expect(reply.text).toStartWith("#1 finished");
  expect(reply.text).toContain("wznowiony wiadomością");
  expect(reply.text).toContain("resume Dokończ drugi etap");
  expect(reply.text).toContain("--resume");
  expect(reply.text).toContain("6 tur 0.50$");
  expect(harness.record(1)?.runs).toBe(2);
  const many = await harness.run("AgentSend", { numbers: [1, 7], text: "Kolejny etap" });
  expect(many.isError).toBe(true);
  expect(many.text).toContain("ERR not_found");
  expect((await harness.run("AgentSend", { number: 1, text: "   " })).text).toContain("ERR invalid_argument");
});

test("AgentSend wysyła tę samą wiadomość wielu agentom", async () => {
  harness = agentsHarness();
  await harness.run("AgentStart", { task: task() });
  await harness.run("AgentStart", { task: task() });
  const reply = await harness.run("AgentSend", { numbers: [1, 2], text: "Podaj stan" });
  expect(reply.isError).toBe(false);
  expect(reply.text).toContain("#1 finished");
  expect(reply.text).toContain("#2 finished");
});

test("worktree daje osobną gałąź, a diff pokazuje zmiany poza rewizją", async () => {
  harness = agentsHarness();
  const repository = join(harness.sessionDir, "repo");
  initRepository(repository);
  const event = await harness.run("AgentStart", { task: task("FAKE:write=nowy.txt"), directory: repository, worktree: true });
  const record = harness.record(1);
  expect(record?.branch).toStartWith("agent/");
  expect(record?.directory).toContain("/native/agents/agent-1/worktree");
  expect(existsSync(join(record?.directory ?? "", "nowy.txt"))).toBe(true);
  expect(existsSync(join(repository, "nowy.txt"))).toBe(false);
  expect(event.text).toContain("worktree: " + String(record?.directory) + " (gałąź " + String(record?.branch) + ")");
  const diff = await harness.run("AgentResult", { number: 1, diff: true });
  expect(diff.text).toContain("poza rewizją: 1 plików (nowy.txt)");
});

test("worktree poza repozytorium: jawne żądanie jest błędem, wartość z roli notą", async () => {
  harness = agentsHarness({ GIT_CEILING_DIRECTORIES: "/" });
  const plain = join(harness.sessionDir, "plain");
  mkdirSync(plain);
  const refused = await harness.run("AgentStart", { task: task(), directory: plain, worktree: true });
  expect(refused.text).toContain("ERR invalid_argument: worktree");
  expect(harness.record(1)?.state).toBe("failed");
  const noted = await harness.run("AgentStart", { task: task(), directory: plain, role: "executor" });
  expect(noted.text).toContain("worktree pominięty");
  expect(noted.text).toStartWith("#2 finished wykonawca");
});

test("tasks przypisuje zadania przez usługę, a jej brak daje notę", async () => {
  const updates: unknown[] = [];
  harness = agentsHarness({}, { services: { tasks: { update: (change: unknown) => updates.push(change) } } });
  const event = await harness.run("AgentStart", { task: task(), tasks: ["4", "5"] });
  expect(event.text).toContain("zadania 4,5 przypisane");
  expect(updates).toEqual([
    { taskId: "4", owner: "agent-1", status: "in_progress" },
    { taskId: "5", owner: "agent-1", status: "in_progress" },
  ]);
  await harness.executor.shutdown();
  harness.cleanup();
  harness = agentsHarness();
  expect((await harness.run("AgentStart", { task: task(), tasks: ["4"] })).text).toContain("zadania nieprzypisane: brak usługi tasks");
});

test("usługa agents udostępnia start, wykaz i koszt innym programom", async () => {
  const probe = defineTool({
    name: "AgentProbe",
    description: "Narzędzie testowe usługi agents.",
    sideEffects: "exec",
    inputSchema: { type: "object", properties: {}, additionalProperties: false },
    async run(_input, context) {
      const started = await agentsService.start(context, { task: task() });
      const view = await started.finished;
      const cost = agentsService.cost(context);
      return { text: [started.number, view.state, agentsService.list(context).length, agentsService.get(context, 1)?.number, agentsService.get(context, 5), cost.spentUsd, cost.remainingUsd].join(" ") };
    },
  });
  harness = agentsHarness({ DANACO_TOOLS_AGENTS_BUDGET_USD_TOTAL: "2" }, {}, [probe]);
  const event = await harness.run("AgentProbe", {});
  expect(event.text).toBe("1 finished 1 1  0.25 1.75");
});
