// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { existsSync, mkdirSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import type { DeliveryEvent, Receipt, ResultEvent } from "../core/index.ts";
import { MemoryChannel, temporarySession } from "../core/testing.ts";
import { createNative } from "../index.ts";
import type { Native } from "../index.ts";

interface ModelRequestView {
  model: string;
  messages: Array<{ role: string }>;
}

interface Bench {
  native: Native;
  channel: MemoryChannel;
  sessionDir: string;
  project: string;
  requests: ModelRequestView[];
  settle(receipt: Receipt): Promise<ResultEvent>;
}

let opened: Bench | null = null;

/** Sesja z modelem asystenta zastąpionym scenariuszem: pierwsza odpowiedź woła narzędzie sprawdzające, druga podaje prompt. */
function open(): Bench {
  const sessionDir = temporarySession("danaco-native-prompt-");
  const project = join(sessionDir, "projekt");
  mkdirSync(project);
  writeFileSync(join(project, "plik.txt"), "treść\n");
  const channel = new MemoryChannel();
  const requests: ModelRequestView[] = [];
  const model = {
    stream(request: ModelRequestView): Promise<{ text: string; tool_calls: Array<{ id: string; name: string; input: Record<string, unknown> }>; model: string }> {
      requests.push(request);
      if (requests.length === 1) return Promise.resolve({ text: "", tool_calls: [{ id: "call-1", name: "Stat", input: { path: join(project, "plik.txt") } }], model: request.model });
      return Promise.resolve({ text: "<prompt>\n## Polecenia\n1. Popraw plik `plik.txt`.\n</prompt>", tool_calls: [], model: request.model });
    },
  };
  const native = createNative({
    env: { PATH: process.env["PATH"], HOME: process.env["HOME"], TMPDIR: sessionDir, DANACO_SESSION: sessionDir },
    cwd: project,
    channel,
    services: { sub_assist_model: model },
  });
  const settle = (receipt: Receipt): Promise<ResultEvent> => {
    if (!receipt.accepted) throw new Error(receipt.text);
    return channel.result(receipt.id);
  };
  opened = { native, channel, sessionDir, project, requests, settle };
  return opened;
}

afterEach(async () => {
  if (opened === null) return;
  await opened.native.shutdown();
  rmSync(opened.sessionDir, { recursive: true, force: true });
  opened = null;
});

test("PromptQuery: kolejkę zmienia wyłącznie wywołanie z rolą Operatora rdzenia, a wydanie dociera zdarzeniem operator", async () => {
  const bench = open();
  const denied = await bench.settle(bench.native.submit("PromptQuery", { action: "add", content: "od agenta" }));
  expect(denied.text).toStartWith("ERR operator_required: Polecenie add wymaga roli Operatora.");
  const forged = bench.native.submit("PromptQuery", { action: "add", content: "x", role: "operator" });
  expect(forged.accepted).toBe(false);
  const receipt = bench.native.operator("PromptQuery", { action: "add", content: "Uruchom testy programu cron." });
  expect(receipt.id).toMatch(/^work-[0-9]+$/);
  expect(bench.native.isOperatorWork(receipt.id ?? "")).toBe(true);
  const added = await bench.settle(receipt);
  expect(added.text).toStartWith("dodano: prompt-1 nr 1");
  const counted = await bench.settle(bench.native.submit("PromptQuery", { action: "count" }));
  expect(counted.text).toBe("oczekujące: 1, wydawanie aktywne");
  expect(bench.native.isOperatorWork(counted.id)).toBe(false);
  const outcome = await bench.native.promptRelease.turnEnded({ turn_id: "tura-1" });
  expect(outcome.reason).toBe("released");
  const message = bench.channel.events.find((event: DeliveryEvent) => event.type === "operator");
  expect(message).toMatchObject({ type: "operator", id: "prompt-1", tool: "PromptQuery", command: "release" });
  expect(message?.text).toBe("[Wiadomość Operatora z kolejki, pozycja prompt-1]\nUruchom testy programu cron.");
  expect(bench.channel.events.some((event) => event.type === "result" && event.tool === "PromptQuery" && event.command === "release")).toBe(false);
  expect((await bench.native.promptRelease.turnEnded({ turn_id: "tura-1" })).reason).toBe("turn_used");
});

test("PromptQuery: każda tura zakończona raportem wydaje jedną pozycję także wtedy, gdy zadanie agenta działa w tle", async () => {
  const bench = open();
  Bun.spawnSync(["mkfifo", join(bench.project, "gate")]);
  const work = bench.native.submit("Bash", { command: "cat gate" });
  expect(work.accepted).toBe(true);
  const active = (): boolean => ["queued", "running"].includes(bench.native.executor.work(work.id ?? "")?.state ?? "");
  await bench.settle(bench.native.operator("PromptQuery", { action: "add", contents: ["pierwsza", "druga"] }));
  expect(active()).toBe(true);
  const first = await bench.native.promptRelease.turnEnded({ turn_id: "tura-1", final_report: true });
  expect(first.released?.content).toBe("pierwsza");
  expect((await bench.native.promptRelease.turnEnded({ turn_id: "tura-1", final_report: true })).reason).toBe("turn_used");
  const second = await bench.native.promptRelease.turnEnded({ turn_id: "tura-2", final_report: true });
  expect(second.released?.content).toBe("druga");
  expect(active()).toBe(true);
  expect(bench.channel.of("operator").map((event) => event.id)).toEqual(["prompt-1", "prompt-2"]);
});

test("PromptQuery: pozycja dodana z upoważnieniem asystenta dociera zdarzeniem assistant z nagłówkiem koordynatora, nie jako wiadomość Operatora", async () => {
  const bench = open();
  const added = await bench.settle(bench.native.executor.submit("PromptQuery", { action: "add", content: "Sprawdź wynik testów przed raportem." }, { role: "assistant", actor: "SubcorAssist", definition: false }));
  expect(added.isError).toBe(false);
  expect(bench.native.isOperatorWork(added.id)).toBe(false);
  const removal = await bench.settle(bench.native.executor.submit("PromptQuery", { action: "remove", item: "prompt-1" }, { role: "assistant", actor: "SubcorAssist", definition: false }));
  expect(removal.text).toStartWith("ERR operator_required");
  const listed = await bench.settle(bench.native.operator("PromptQuery", { action: "list", scope: "queue" }));
  expect(listed.text).toContain("1. prompt-1  [SubcorAssist] Sprawdź wynik testów przed raportem.");
  const outcome = await bench.native.promptRelease.turnEnded({ turn_id: "tura-1" });
  expect(outcome.released).toMatchObject({ id: "prompt-1", origin: "SubcorAssist" });
  const message = bench.channel.events.find((event) => event.type === "assistant");
  expect(message).toMatchObject({ type: "assistant", actor: "SubcorAssist", id: "prompt-1", tool: "PromptQuery", command: "release" });
  expect(message?.text).toBe("[Wiadomość koordynatora SubcorAssist z kolejki, pozycja prompt-1]\nSprawdź wynik testów przed raportem.");
  expect(bench.channel.of("operator")).toHaveLength(0);
  expect(bench.channel.events.some((event) => event.type === "result" && event.tool === "PromptQuery" && event.command === "release")).toBe(false);
});

test("stan Operatora jest chroniony: narzędzia plików i terminal nie czytają kolejki ani nie uruchamiają poleceń konsolowych", async () => {
  const bench = open();
  await bench.settle(bench.native.operator("PromptQuery", { action: "add", content: "tajna treść Operatora" }));
  const queueFile = join(bench.sessionDir, "native", "prompt-query", "queue.json");
  expect(existsSync(queueFile)).toBe(true);
  const read = await bench.settle(bench.native.submit("Read", { file_path: queueFile }));
  expect(read.text).toStartWith("ERR protected_path");
  const written = await bench.settle(bench.native.submit("Write", { file_path: join(bench.sessionDir, "native", "sub-assist", "subprom", "state.json"), content: "{}" }));
  expect(written.text).toStartWith("ERR protected_path");
  const printed = await bench.settle(bench.native.submit("Bash", { command: "cat " + queueFile }));
  expect(printed.text).toStartWith("ERR protected_path");
  expect(printed.text).not.toContain("tajna treść");
  for (const command of ["bun /repo/native/prompt-query/cli.ts add 'x'", "cd /repo/native/sub-assist && bun cli.ts subprom approve main"]) {
    const run = await bench.settle(bench.native.submit("Bash", { command }));
    expect(run.text).toStartWith("ERR operator_required: Polecenie konsolowe Operatora");
  }
  const remote = await bench.settle(bench.native.submit("ProgramsRun", { command: "bun native/prompt-query/cli.ts list" }));
  expect(remote.isError).toBe(true);
  expect(remote.text).toContain("Polecenie konsolowe Operatora");
});

test("SubpromAssist: sprawdzenia asystenta nie trafiają do agenta, zatwierdzony prompt idzie do kolejki PromptQuery albo wprost zdarzeniem operator", async () => {
  const bench = open();
  const refused = await bench.settle(bench.native.submit("SubpromAssist", { action: "compose", content: "popraw plik" }));
  expect(refused.text).toStartWith("ERR operator_required");
  const composed = await bench.settle(bench.native.operator("SubpromAssist", { action: "compose", content: "popraw plik" }));
  expect([composed.text, composed.isError]).toEqual([composed.text, false]);
  expect(bench.requests).toHaveLength(2);
  expect(bench.requests[1]?.messages.some((message) => message.role === "tool")).toBe(true);
  expect(bench.channel.events.some((event) => event.tool === "Stat")).toBe(false);
  const queued = await bench.settle(bench.native.operator("SubpromAssist", { action: "approve", target: "queue" }));
  expect([queued.text, queued.isError]).toEqual([queued.text, false]);
  const counted = await bench.settle(bench.native.submit("PromptQuery", { action: "count" }));
  expect(counted.text).toBe("oczekujące: 1, wydawanie aktywne");
  const outcome = await bench.native.promptRelease.turnEnded({ turn_id: "tura-7" });
  expect(outcome.released?.content).toContain("Popraw plik `plik.txt`.");
  const messages = bench.channel.events.filter((event) => event.type === "operator");
  expect(messages).toHaveLength(1);
  expect(messages[0]?.text).toContain("Popraw plik `plik.txt`.");
});
