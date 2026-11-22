// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { mkdirSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import type { DeliveryEvent, ResultEvent } from "../core/index.ts";
import { MemoryChannel, temporarySession } from "../core/testing.ts";
import { createNative, createRegistry } from "../index.ts";
import type { Native } from "../index.ts";

const FAKE_CLI = join(import.meta.dir, "..", "agents", "tests", "fixtures", "fake-cli.ts");
const AGENT_TASK = "Sprawdź katalog projektu i opisz jego stan w jednym zdaniu. ";

interface Bench {
  native: Native;
  channel: MemoryChannel;
  sessionDir: string;
  project: string;
  call(tool: string, input: Record<string, unknown>): Promise<ResultEvent>;
}

let opened: Bench | null = null;

/** Sesja z pełnym PATH, katalogiem projektu w katalogu tymczasowym i mockiem Code CLI dla agentów. */
function open(env: Record<string, string> = {}): Bench {
  const sessionDir = temporarySession("danaco-native-wiring-");
  const project = join(sessionDir, "projekt");
  mkdirSync(project);
  const channel = new MemoryChannel();
  const native = createNative({
    env: {
      PATH: process.env["PATH"],
      HOME: process.env["HOME"],
      TMPDIR: sessionDir,
      DANACO_SESSION: sessionDir,
      DANACO_TOOLS_AGENTS_CLI_COMMAND: process.execPath,
      DANACO_TOOLS_AGENTS_CLI_ARGS: JSON.stringify([FAKE_CLI]),
      DANACO_TOOLS_CORE_WORK_STOP_GRACE_MS: "200",
      ...env,
    },
    cwd: project,
    channel,
  });
  const call = (tool: string, input: Record<string, unknown>): Promise<ResultEvent> => {
    const receipt = native.submit(tool, input);
    if (!receipt.accepted) throw new Error(tool + ": " + receipt.text);
    return channel.result(receipt.id);
  };
  opened = { native, channel, sessionDir, project, call };
  return opened;
}

/** Pomoc testowa: czeka, aż wykaz agentów pokaże agenta o podanym numerze. */
async function agentListed(bench: Bench, number: number): Promise<void> {
  for (let attempt = 0; attempt < 200; attempt += 1) {
    if ((await bench.call("AgentList", {})).text.includes("#" + String(number))) return;
    await Bun.sleep(20);
  }
  throw new Error("agent #" + String(number) + " nie pojawił się w wykazie");
}

afterEach(async () => {
  if (opened === null) return;
  await opened.native.shutdown();
  rmSync(opened.sessionDir, { recursive: true, force: true });
  opened = null;
});

test("Edit wymaga odczytu narzędziem Read, a zapis odnotowuje nową treść jako znaną", async () => {
  const bench = open();
  const path = join(bench.project, "uwagi.txt");
  writeFileSync(path, "pierwszy wiersz\ndrugi wiersz\n");
  const refused = await bench.call("Edit", { file_path: path, old_string: "pierwszy", new_string: "zmieniony" });
  expect(refused.text).toStartWith("ERR not_read");
  expect((await bench.call("Read", { file_path: path })).isError).toBe(false);
  const first = await bench.call("Edit", { file_path: path, old_string: "pierwszy", new_string: "zmieniony" });
  expect([first.text, first.isError]).toEqual([first.text, false]);
  const second = await bench.call("Edit", { file_path: path, old_string: "drugi", new_string: "kolejny" });
  expect([second.text, second.isError]).toEqual([second.text, false]);
});

test("zadania, dowody i pulpit sesji korzystają z tych samych danych", async () => {
  const bench = open();
  expect((await bench.call("TaskCreate", { subject: "Zbuduj moduł", done_when: { evidence: "budowa" } })).text).toStartWith("#1 pending");
  const recorded = await bench.call("EvidenceRecord", { claim: "moduł się buduje", command: "true", taskId: "1", name: "budowa" });
  expect([recorded.text, recorded.isError]).toEqual([recorded.text, false]);
  const card = await bench.call("TaskGet", { taskId: "1", with_evidence: true });
  expect(card.text).toContain("moduł się buduje");
  expect(card.text).not.toContain("brak usługi");
  const verified = await bench.call("EvidenceVerify", { taskId: "1" });
  expect(verified.text).not.toContain("niepodłączona");
  const closed = await bench.call("TaskUpdate", { taskId: "1", status: "completed" });
  expect([closed.text, closed.isError]).toEqual([closed.text, false]);
  const status = await bench.call("Status", { sections: ["tasks", "budget"], format: "json" });
  const sections = JSON.parse(status.text) as Record<string, unknown>;
  expect(sections["tasks"]).toBeDefined();
  expect(sections["budget"]).toBeDefined();
  const report = await bench.call("Report", { action: "render" });
  expect([report.text, report.isError]).toEqual([report.text, false]);
});

test("Work ponawia wywołanie przyjęte przez złożone narzędzia, widzi sesje terminala, a Cron ma wykonawcę", async () => {
  const bench = open();
  const echoed = await bench.call("Bash", { command: "echo natywne" });
  expect(echoed.text).toContain("natywne");
  const rerun = await bench.call("Work", { action: "rerun", work_id: echoed.id });
  expect(rerun.text).toContain("ponowienie " + echoed.id);
  const again = await bench.channel.next((event: DeliveryEvent) => event.type === "result" && event.tool === "Bash" && event.id !== echoed.id);
  expect(again.text).toContain("natywne");
  expect((await bench.call("Work", { action: "sessions" })).text).not.toContain("service_missing");
  const cron = await bench.call("CronCreate", { at: "2h", message: "sprawdź stan budowy" });
  expect(cron.text).not.toContain("service_missing");
});

test("SessionPolicy ocenia wywołanie na rejestrze, a ProgramsRun stosuje strażnicę terminala", async () => {
  const bench = open();
  const unknown = await bench.call("SessionPolicy", { tool: "NieMaTakiego", input: {} });
  expect(unknown.text).toContain("NieMaTakiego");
  const invalid = await bench.call("SessionPolicy", { tool: "Read", input: { nieznane: 1 } });
  expect(invalid.text).toContain("nieznane");
  const rejected = await bench.call("ProgramsRun", { command: "vim notatka.txt" });
  expect(rejected.text).toStartWith("ERR command_rejected");
});

test("AgentWorkflow prowadzi agentów przez interfejs agents, a AgentWait dostaje zmianę stanu z AgentStop", async () => {
  const bench = open();
  const flow = await bench.call("AgentWorkflow", { shape: "fanout", tasks: [AGENT_TASK + "A", AGENT_TASK + "B"], name: "dwa" });
  expect([flow.text, flow.state]).toEqual([flow.text, "done"]);
  expect((await bench.call("AgentList", {})).text).toContain("#2");
  const hanging = bench.native.submit("AgentStart", { task: AGENT_TASK + "FAKE:hang" });
  await agentListed(bench, 3);
  const waiting = await bench.call("AgentWait", { agents: [3] });
  expect(waiting.text).toContain("wait-1");
  const stopped = await bench.call("AgentStop", { work_id: hanging.id });
  expect(stopped.isError).toBe(false);
  const settled = await bench.channel.next((event: DeliveryEvent) => event.type === "notice" && event.tool === "AgentWait" && event.topic === "barrier");
  expect(settled.text).toContain("wait-1");
}, 30_000);

test("Undo przywracające definicję zadania cyklicznego od razu uzgadnia terminy cichym odczytem", async () => {
  const bench = open();
  await bench.call("CronCreate", { schedule: "every 10m", message: "sprawdź kolejkę" });
  const armed = (): boolean => bench.native.executor.deferred().some((item) => item.tool === "CronCreate");
  const reads = (): number => bench.native.executor.works().filter((work) => work.tool === "CronList").length;
  expect(armed()).toBe(true);
  const removed = await bench.call("CronDelete", { id: "cron-1" });
  expect(removed.text).toContain("przywraca Undo");
  expect(armed()).toBe(false);
  const before = reads();
  expect((await bench.call("Undo", { action: "last" })).isError).toBe(false);
  for (let attempt = 0; attempt < 100 && !armed(); attempt += 1) await Bun.sleep(10);
  expect(reads()).toBe(before + 1);
  expect(armed()).toBe(true);
  expect(bench.channel.events.some((event) => event.type === "result" && event.tool === "CronList")).toBe(false);
});

test("zatrzymanie agenta uruchomionego przez AgentWorkflow nie kończy całego przebiegu", async () => {
  const bench = open();
  const receipt = bench.native.submit("AgentWorkflow", { shape: "fanout", tasks: [AGENT_TASK + "FAKE:hang", AGENT_TASK + "B"], name: "mieszany" });
  await agentListed(bench, 2);
  await bench.call("AgentStop", { number: 1 });
  const flow = await bench.channel.result(receipt.id);
  expect(flow.state).toBe("error");
  expect(flow.text).toContain("agent stopped #1");
  expect(flow.text).toContain("agent done #2");
}, 30_000);

test("TaskDispatch planuje z listy zadań, CodeRename i zapis kodu działają z interfejsem lsp", async () => {
  const bench = open();
  await bench.call("TaskCreate", { subject: "Opisz moduł", write_scope: [bench.project] });
  const plan = await bench.call("TaskDispatch", { action: "plan" });
  expect(plan.text).toContain("1 do przekazania");
  const source = join(bench.project, "math.ts");
  const written = await bench.call("Write", { file_path: source, content: "export function total(a: number, b: number): number {\n  return a + b;\n}\n\nexport const twice = total(1, 1);\n" });
  expect([written.text, written.isError]).toEqual([written.text, false]);
  const preview = await bench.call("CodeRename", { file: source, symbol: "total", new_name: "sumAll" });
  expect([preview.text, preview.isError]).toEqual([preview.text, false]);
  expect(preview.text).toContain("plan-");
  const profile = await bench.call("CodeProfile", { root: bench.project });
  expect([profile.text, profile.isError]).toEqual([profile.text, false]);
}, 30_000);

test("AgentReview uruchamia agentów przeglądu przez interfejs agents", async () => {
  const bench = open();
  const git = (...args: string[]): void => {
    const done = Bun.spawnSync(["git", "-C", bench.project, "-c", "user.name=Test", "-c", "user.email=test@example.com", ...args]);
    if (done.exitCode !== 0) throw new Error("git " + args.join(" ") + ": " + done.stderr.toString());
  };
  git("init", "-q");
  writeFileSync(join(bench.project, "kod.ts"), "export const stawka = 23;\n");
  git("add", "kod.ts");
  git("commit", "-q", "-m", "feat: dodaj stawkę");
  writeFileSync(join(bench.project, "kod.ts"), "export const stawka = 8;\n");
  const review = await bench.call("AgentReview", { checklist: ["security"] });
  expect(review.text).not.toContain("service_missing");
  const listed = await bench.call("AgentList", {});
  expect(listed.text).toContain("#1");
  expect(listed.text).toContain("weryfikator");
}, 30_000);

test("wyłączenie wyszukiwania w sieci usuwa SearchWeb z rejestru", () => {
  expect(createRegistry({}).get("SearchWeb")?.name).toBe("SearchWeb");
  expect(createRegistry({ DANACO_TOOLS_WEB_SEARCH_ENABLED: "0" }).get("SearchWeb")).toBeUndefined();
  expect(createRegistry({ DANACO_TOOLS_WEB_SEARCH_ENABLED: "0" }).get("Fetch")?.name).toBe("Fetch");
});
