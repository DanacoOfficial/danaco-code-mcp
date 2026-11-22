// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, describe, expect, test } from "bun:test";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import type { ModelReply } from "../index.ts";
import { PROMPT, fixture, plantState, promptReply, writeSealed } from "./helpers.ts";
import type { Fixture } from "./helpers.ts";

let open: Fixture[] = [];

function start(options: Parameters<typeof fixture>[0] = {}): Fixture {
  const created = fixture(options);
  open.push(created);
  return created;
}

afterEach(async () => {
  for (const item of open) await item.close();
  open = [];
});

const QUESTION = "<pytanie>\nKtóra gałąź?\n</pytanie>";

describe("trwałość", () => {
  test("rozmowa boczna, propozycje, wersje i pytania przetrwają restart", async () => {
    const first = fixture();
    first.model.script(PROMPT, promptReply("Wersja druga."), QUESTION);
    await first.operator({ action: "compose", content: "pierwsza treść" });
    await first.operator({ action: "revise", remarks: "krócej" });
    await first.operator({ action: "compose", content: "druga treść" });
    const before = first.state();
    await first.close(true);

    const second = start({ sessionDir: first.sessionDir });
    expect(second.state()).toEqual(before);
    const listed = await second.operator({ action: "list" });
    expect(listed.text).toContain("proposal-1 [gotowa do decyzji] wersji: 2; Wersja druga.");
    expect(listed.text).toContain("proposal-2 [czeka na Operatora] wersji: 0; druga treść");
    const shown = await second.operator({ action: "show", proposal_id: "proposal-1", version: 1 });
    expect(shown.text).toContain("1. Popraw test w pliku");
    second.model.script(PROMPT);
    const resumed = await second.operator({ action: "answer", answer: "main" });
    expect(resumed.text).toContain("proposal-2 [gotowa do decyzji]");
    const history = second.model.requests[0]?.messages.map((message) => message.content).join("\n") ?? "";
    for (const part of ["pierwsza treść", "krócej", "Wersja druga.", "druga treść", "Która gałąź?", "<odpowiedz>\nmain"]) expect(history).toContain(part);
    const sent = await second.operator({ action: "approve", proposal_id: "proposal-1", target: "queue" });
    expect(sent.text).toContain("wysłano do kolejki: prompt-1 nr 1 (wersja 2)");
    const events = await second.operator({ action: "events" });
    const seqs = (events.data as { events: Array<{ seq: number }> }).events.map((event) => event.seq);
    expect(seqs).toEqual(seqs.map((_seq, index) => index + 1));
    expect(seqs.length).toBeGreaterThan(second.window.length);
  });

  test("redakcja przerwana restartem przechodzi w błąd z zachowaną treścią i daje się ponowić", async () => {
    const first = fixture();
    await first.operator({ action: "open" });
    const path = join(first.sessionDir, "native", "sub-assist", "subprom", "state.json");
    const state = first.state();
    state.counters.proposal = 1;
    state.proposals.push({ id: "proposal-1", state: "drafting", source: "treść sprzed restartu", versions: [], created_at: 1, updated_at: 1, error: null, dispatch: null, reject_reason: null });
    state.messages.push({ role: "operator", kind: "content", proposal_id: "proposal-1", text: "treść sprzed restartu", at: 1 });
    state.proposals.push({ id: "proposal-2", state: "drafting", source: "tura innego procesu", versions: [], created_at: 1, updated_at: 1, error: null, dispatch: null, reject_reason: null, host: process.ppid });
    state.proposals.push({ id: "proposal-3", state: "drafting", source: "proces zakończony", versions: [], created_at: 1, updated_at: 1, error: null, dispatch: null, reject_reason: null, host: 2 ** 22 + 1 });
    state.counters.proposal = 3;
    writeSealed(first.sessionDir, "sub-assist/subprom/state.json", JSON.stringify(state));
    expect(existsSync(path)).toBe(true);
    await first.close(true);

    const second = start({ sessionDir: first.sessionDir });
    const shown = await second.operator({ action: "show", proposal_id: "proposal-1" });
    expect(second.state().proposals.map((proposal) => proposal.state)).toEqual(["failed", "drafting", "failed"]);
    expect(shown.text).toContain("proposal-1 [błąd redakcji]");
    expect(shown.text).toContain("błąd: Redakcja została przerwana");
    expect(second.window.find((item) => item.type === "proposal_state")?.data).toMatchObject({ state: "failed" });
    second.model.script(PROMPT);
    const retried = await second.operator({ action: "revise", proposal_id: "proposal-1" });
    expect(retried.text).toContain("proposal-1 [gotowa do decyzji]");
    expect(second.model.requests[0]?.messages[0]?.content).toContain("treść sprzed restartu");
  });

  test("uszkodzony plik stanu zastany przy starcie procesu jest zgłaszany, a nie nadpisywany", async () => {
    const f = start();
    const path = plantState(f.sessionDir, "sub-assist/subprom/state.json", "{nie json");
    expect(path).toBe(join(f.sessionDir, "native", "sub-assist", "subprom", "state.json"));
    const event = await f.operator({ action: "status" });
    expect(event.text).toStartWith("ERR state_corrupt");
    expect(readFileSync(path, "utf8")).toBe("{nie json");
  });

  test("uszkodzenie pliku stanu poza uprawnionym kodem jest odrzucane: okno wraca do wersji zapieczętowanej", async () => {
    const f = start();
    await f.operator({ action: "open" });
    const path = join(f.sessionDir, "native", "sub-assist", "subprom", "state.json");
    const sealed = readFileSync(path, "utf8");
    writeFileSync(path, "{nie json");
    const event = await f.operator({ action: "status" });
    expect(event.text).toStartWith("okno: otwarte");
    expect(readFileSync(path, "utf8")).toBe(sealed);
  });
});

describe("uprawnienia", () => {
  test("bez roli Operatora każde polecenie kończy się odmową i niczego nie zmienia", async () => {
    const f = start();
    f.model.script(PROMPT);
    await f.operator({ action: "compose", content: "treść Operatora" });
    const before = f.state();
    const inputs: Array<Record<string, unknown>> = [
      {},
      { action: "open" },
      { action: "close" },
      { action: "compose", content: "treść agenta" },
      { action: "revise", remarks: "uwagi agenta" },
      { action: "edit", content: "treść agenta" },
      { action: "approve", target: "main" },
      { action: "approve", target: "queue" },
      { action: "reject" },
      { action: "answer", answer: "odpowiedź agenta" },
      { action: "list" },
      { action: "show" },
      { action: "events" },
    ];
    for (const input of inputs) {
      const event = await f.agent(input);
      expect(event.isError).toBe(true);
      expect(event.text).toStartWith("ERR operator_required: Polecenie " + String(input["action"] ?? "status") + " wymaga roli Operatora.");
    }
    expect(f.state()).toEqual(before);
    expect(f.model.requests).toHaveLength(1);
    expect(f.main.events).toEqual([]);
    expect(f.queue.added).toEqual([]);
    expect(f.audit().filter((row) => row["event"] === "sub_assist_denied")).toHaveLength(inputs.length);
  });

  test("rola jest jednorazowa dla wywołania i niedostępna bez przekazania roli rdzenia", async () => {
    const f = start();
    const receipt = f.submit({ action: "status" });
    expect(f.gate.owns(receipt.id ?? "")).toBe(true);
    await f.channel.result(receipt.id);
    const other = f.executor.submit("SubpromAssist", { action: "status" });
    expect(f.gate.owns(other.id ?? "")).toBe(false);
    expect((await f.channel.result(other.id)).text).toStartWith("ERR operator_required");
    const disconnected = start({ operator: false });
    expect((await disconnected.operator({ action: "status" })).text).toStartWith("ERR operator_required");
  });
});

describe("wykonanie w tle", () => {
  test("wywołanie wraca natychmiast, wynik przychodzi zdarzeniem po odpowiedzi modelu", async () => {
    const f = start();
    let release: (reply: Partial<ModelReply>) => void = () => undefined;
    f.model.script(() => new Promise<Partial<ModelReply>>((resolve) => (release = resolve)));
    const receipt = f.submit({ action: "compose", content: "treść" });
    expect(receipt).toMatchObject({ accepted: true, tool: "SubpromAssist", command: "compose" });
    expect(receipt.id).toMatch(/^work-\d+$/);
    expect(f.channel.of("result")).toEqual([]);
    await f.channel.result(f.submit({ action: "status" }).id);
    expect(f.state().proposals[0]?.state).toBe("drafting");
    expect(f.channel.of("result").filter((event) => event.id === receipt.id)).toEqual([]);
    const busy = await f.operator({ action: "revise", remarks: "x" });
    expect(busy.text).toStartWith("ERR proposal_busy");
    release({ text: PROMPT });
    const event = await f.channel.result(receipt.id);
    expect(event.text).toContain("proposal-1 [gotowa do decyzji]");
  });

  test("zatrzymanie zadania w trakcie redakcji zostawia treść w propozycji", async () => {
    const f = start({
      model: {
        stream: (_request, _chunk, signal) => new Promise((_resolve, reject) => signal.addEventListener("abort", () => reject(new Error("przerwano")))),
      },
    });
    const receipt = f.submit({ action: "compose", content: "treść zatrzymana" });
    await f.channel.result(f.submit({ action: "status" }).id);
    f.executor.stop(receipt.id ?? "", "test");
    await f.channel.result(receipt.id);
    expect(f.state().proposals[0]).toMatchObject({ state: "failed", source: "treść zatrzymana" });
    expect(f.state().proposals[0]?.error).toContain("Redakcję zatrzymano");
  });

  test("wynik w kontekście ma limit 1000 znaków, pełny wynik i stan leżą w katalogu sesji", async () => {
    const f = start();
    const long = "Zdanie promptu numer jeden. ".repeat(120).trim();
    f.model.script(promptReply(long), promptReply(long));
    const event = await f.operator({ action: "compose", content: "długa treść" });
    expect(event.omitted).toBeGreaterThan(0);
    expect(event.text).toContain("[pominięto " + event.omitted + " zn.; pełny wynik: " + event.resultPath + "]");
    expect(event.text.split("\n[pominięto")[0]?.length).toBe(1000);
    expect(event.resultPath.startsWith(join(f.sessionDir, "native", "operator-results"))).toBe(true);
    expect(readFileSync(event.resultPath, "utf8")).toContain(long);
    const wider = await f.operator({ action: "show", max_chars: 5000 });
    expect(wider.omitted).toBe(0);
    expect(wider.text).toContain(long);
    const area = join(f.sessionDir, "native", "sub-assist", "subprom");
    for (const file of ["state.json", "events.jsonl", "proposals/proposal-1.v1.md"]) expect(existsSync(join(area, file))).toBe(true);
    expect(readFileSync(join(area, "proposals/proposal-1.v1.md"), "utf8").trim()).toBe(long);
    expect(f.state().proposals[0]?.versions[0]?.path).toBe(join(area, "proposals/proposal-1.v1.md"));
  });

  test("awaria odbiorcy zdarzeń okna nie przerywa redakcji", async () => {
    const f = start({
      extra: {
        sub_assist_window: {
          push: () => {
            throw new Error("okno zamknięte");
          },
        },
      },
    });
    f.model.script(PROMPT);
    const event = await f.operator({ action: "compose", content: "treść" });
    expect(event.text).toContain("[gotowa do decyzji]");
    expect(readFileSync(join(f.sessionDir, "native", "sub-assist", "subprom", "events.jsonl"), "utf8").split("\n").length).toBeGreaterThan(4);
  });
});
