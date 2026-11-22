// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, describe, expect, test } from "bun:test";
import { existsSync, readFileSync } from "node:fs";
import type { ResultEvent } from "../../core/index.ts";
import type { ProposalView, WindowEvent } from "../index.ts";
import { PROMPT, fixture, promptReply } from "./helpers.ts";
import type { Fixture } from "./helpers.ts";

let current: Fixture | null = null;

function start(options: Parameters<typeof fixture>[0] = {}): Fixture {
  current = fixture(options);
  return current;
}

afterEach(async () => {
  await current?.close();
  current = null;
});

function view(event: ResultEvent): ProposalView {
  return (event.data as { proposal: ProposalView }).proposal;
}

function types(events: readonly WindowEvent[]): string[] {
  return events.map((event) => event.type).filter((type) => type !== "assistant_chunk");
}

const CONTENT = "niech poprawi ten test w kronie";

describe("przepływ dwukrokowy", () => {
  test("treść Operatora daje propozycję i nic nie zostaje wysłane bez zatwierdzenia", async () => {
    const f = start();
    f.model.script(PROMPT);
    const event = await f.operator({ action: "compose", content: CONTENT });
    expect(event.isError).toBe(false);
    expect(event.text).toContain("proposal-1 [gotowa do decyzji] wersja 1 z 1 (asystent)");
    expect(event.text).toContain("przyciski: Zatwierdź → do kolejki | Zatwierdź → od razu do agenta głównego | Popraw | Zmień | Odrzuć");
    expect(event.text).toContain("1. Popraw test w pliku `native/cron/tests/schedule.test.ts`.");
    expect(view(event).actions.map((action) => action.id)).toEqual(["approve_queue", "approve_main", "revise", "edit", "reject"]);
    expect(f.main.events).toEqual([]);
    expect(f.queue.added).toEqual([]);
    expect(f.state().proposals[0]?.dispatch).toBeNull();
    expect(types(f.window)).toEqual(["window_opened", "operator_message", "assistant_started", "proposal", "proposal_state"]);
    expect(f.window.filter((item) => item.type === "assistant_chunk").map((item) => item.data["text"]).join("")).toBe(PROMPT);
    expect(f.window.map((item) => item.seq)).toEqual(f.window.map((_item, index) => index + 1));
  });

  test("Zatwierdź → do kolejki przekazuje treść i pozycję docelową, wynik niesie numer w kolejce", async () => {
    const f = start();
    f.model.script(PROMPT);
    await f.operator({ action: "compose", content: CONTENT });
    const event = await f.operator({ action: "approve", target: "queue", position: 2 });
    expect(event.isError).toBe(false);
    expect(f.queue.added).toEqual([{ content: "## Polecenia\n1. Popraw test w pliku `native/cron/tests/schedule.test.ts`.", position: 2 }]);
    expect(event.text).toContain("proposal-1 [wysłana]");
    expect(event.text).toContain("wysłano do kolejki: prompt-1 nr 2 (wersja 1)");
    expect(f.main.events).toEqual([]);
    const sent = f.window.find((item) => item.type === "dispatch");
    expect(sent?.data).toMatchObject({ target: "queue", queue_id: "prompt-1", queue_number: 2, version: 1 });
    expect(view(event).actions).toEqual([]);
    expect(f.state().proposals[0]?.state).toBe("sent");
  });

  test("Zatwierdź → do kolejki bez pozycji dodaje na koniec", async () => {
    const f = start();
    f.model.script(PROMPT);
    await f.operator({ action: "compose", content: CONTENT });
    await f.operator({ action: "approve", proposal_id: "proposal-1", target: "queue" });
    expect(f.queue.added[0]?.position).toBeUndefined();
  });

  test("Zatwierdź → od razu do agenta głównego doręcza wiadomość Operatora kanałem, bez kolejki", async () => {
    const f = start();
    f.model.script(PROMPT);
    await f.operator({ action: "compose", content: CONTENT });
    const event = await f.operator({ action: "approve", target: "main" });
    expect(event.text).toContain("wysłano od razu do agenta głównego (wersja 1)");
    expect(f.queue.added).toEqual([]);
    expect(f.main.events).toHaveLength(1);
    const delivered = f.main.events[0] as ResultEvent;
    expect(delivered).toMatchObject({ type: "result", id: "proposal-1", tool: "SubpromAssist", command: "dispatch", state: "done", isError: false });
    expect(delivered.text).toBe("## Polecenia\n1. Popraw test w pliku `native/cron/tests/schedule.test.ts`.");
    expect(delivered.data).toMatchObject({ kind: "operator_message", origin: "operator", proposal_id: "proposal-1", version: 1 });
    expect(readFileSync(delivered.resultPath, "utf8").trim()).toBe(delivered.text);
    expect(delivered.resultPath.startsWith(f.sessionDir)).toBe(true);
  });

  test("position przy wysyłce od razu i ponowne zatwierdzenie są odrzucane", async () => {
    const f = start();
    f.model.script(PROMPT);
    await f.operator({ action: "compose", content: CONTENT });
    const wrong = await f.operator({ action: "approve", target: "main", position: 1 });
    expect(wrong.text).toStartWith("ERR invalid_argument");
    expect(f.main.events).toEqual([]);
    await f.operator({ action: "approve", target: "main" });
    const again = await f.operator({ action: "approve", proposal_id: "proposal-1", target: "main" });
    expect(again.text).toStartWith("ERR not_ready");
    expect(f.main.events).toHaveLength(1);
  });

  test("Popraw tworzy nową wersję z uwag Operatora", async () => {
    const f = start();
    f.model.script(PROMPT, promptReply("Popraw test i uruchom testy z pliku `schedule.test.ts`."));
    await f.operator({ action: "compose", content: CONTENT });
    const missing = await f.operator({ action: "revise" });
    expect(missing.text).toStartWith("ERR invalid_argument");
    const event = await f.operator({ action: "revise", remarks: "dopisz uruchomienie testów" });
    expect(event.text).toContain("wersja 2 z 2 (asystent)");
    expect(event.text).toContain("Popraw test i uruchom testy z pliku `schedule.test.ts`.");
    const last = f.model.requests[1]?.messages.at(-1);
    expect(last?.content).toContain("[proposal-1 · UWAGI DO PROPOZYCJI]\ndopisz uruchomienie testów");
    expect(f.main.events).toEqual([]);
    const shown = await f.operator({ action: "show", version: 1 });
    expect(shown.text).toContain("wersja 1 z 2");
    expect((shown.data as { versions: unknown[] }).versions).toHaveLength(2);
    const absent = await f.operator({ action: "show", version: 9 });
    expect(absent.text).toStartWith("ERR not_found");
  });

  test("Zmień zapisuje brzmienie Operatora jako wersję i pozwala je zatwierdzić", async () => {
    const f = start();
    f.model.script(PROMPT);
    await f.operator({ action: "compose", content: CONTENT });
    const edited = await f.operator({ action: "edit", content: "Popraw test harmonogramu. Nie zmieniaj implementacji." });
    expect(edited.text).toContain("wersja 2 z 2 (Operator)");
    expect(f.model.requests).toHaveLength(1);
    expect(existsSync(f.state().proposals[0]?.versions[1]?.path ?? "")).toBe(true);
    await f.operator({ action: "approve", target: "main" });
    expect((f.main.events[0] as ResultEvent).text).toBe("Popraw test harmonogramu. Nie zmieniaj implementacji.");
  });

  test("Zmień z oddaniem asystentowi uruchamia ponowną redakcję", async () => {
    const f = start();
    f.model.script(PROMPT, promptReply("Popraw test harmonogramu."));
    await f.operator({ action: "compose", content: CONTENT });
    const event = await f.operator({ action: "edit", content: "popraw test harmonogramu", handoff: true });
    expect(event.text).toContain("wersja 3 z 3 (asystent)");
    const last = f.model.requests[1]?.messages.at(-1);
    expect(last?.content).toContain("[proposal-1 · ZMIANA RĘCZNA PROPOZYCJI]");
    expect(last?.content).toContain("Operator oddaje tę wersję asystentowi");
    expect(f.state().proposals[0]?.versions.map((item) => item.author)).toEqual(["assistant", "operator", "assistant"]);
  });

  test("Odrzuć zamyka propozycję bez wysyłki", async () => {
    const f = start();
    f.model.script(PROMPT);
    await f.operator({ action: "compose", content: CONTENT });
    const event = await f.operator({ action: "reject", reason: "nieaktualne" });
    expect(event.text).toContain("proposal-1 [odrzucona]");
    expect(event.text).toContain("powód odrzucenia: nieaktualne");
    expect(f.main.events).toEqual([]);
    expect(f.queue.added).toEqual([]);
    const after = await f.operator({ action: "approve", proposal_id: "proposal-1", target: "main" });
    expect(after.text).toStartWith("ERR not_ready");
    expect(f.main.events).toEqual([]);
    const revise = await f.operator({ action: "revise", proposal_id: "proposal-1", remarks: "x" });
    expect(revise.text).toStartWith("ERR invalid_state");
  });
});

describe("wysyłka bez kolejki", () => {
  test("narzędzie działa bez podłączonej kolejki; wysyłka od razu pozostaje dostępna", async () => {
    const f = start({ queue: null });
    f.model.script(PROMPT);
    await f.operator({ action: "compose", content: CONTENT });
    const refused = await f.operator({ action: "approve", target: "queue" });
    expect(refused.text).toStartWith("ERR queue_missing");
    expect(f.state().proposals[0]?.state).toBe("ready");
    const sent = await f.operator({ action: "approve", target: "main" });
    expect(sent.isError).toBe(false);
    expect(f.main.events).toHaveLength(1);
  });

  test("błąd kolejki i brak kanału agenta głównego zostawiają propozycję gotową", async () => {
    const f = start({
      queue: {
        add: () => {
          throw new Error("kolejka pełna");
        },
      },
      extra: { sub_assist_main_agent: undefined },
    });
    f.model.script(PROMPT);
    await f.operator({ action: "compose", content: CONTENT });
    const queue = await f.operator({ action: "approve", target: "queue" });
    expect(queue.text).toStartWith("ERR queue_failed: Kolejka promptów odrzuciła pozycję: kolejka pełna");
    const main = await f.operator({ action: "approve", target: "main" });
    expect(main.text).toStartWith("ERR main_agent_missing");
    expect(f.state().proposals[0]?.state).toBe("ready");
  });
});

describe("okno i wykazy", () => {
  test("otwarcie, zamknięcie, stan, wykaz i zdarzenia", async () => {
    const f = start();
    const empty = await f.operator({});
    expect(empty.text).toContain("okno: zamknięte; model: claude-haiku-5-5");
    expect((await f.operator({ action: "list" })).text).toBe("brak propozycji");
    expect((await f.operator({ action: "events" })).text).toBe("brak nowych zdarzeń");
    const opened = await f.operator({ action: "open" });
    expect(opened.text).toContain("okno: otwarte");
    await f.operator({ action: "open" });
    expect(f.window.filter((item) => item.type === "window_opened")).toHaveLength(1);
    f.model.script(PROMPT, PROMPT);
    await f.operator({ action: "compose", content: CONTENT });
    await f.operator({ action: "compose", content: "druga treść" });
    await f.operator({ action: "reject", proposal_id: "proposal-2" });
    const all = await f.operator({ action: "list" });
    expect(all.text.split("\n")[0]).toStartWith("proposal-1 [gotowa do decyzji] wersji: 1; ## Polecenia 1. Popraw test");
    expect((await f.operator({ action: "list", scope: "closed" })).text).toStartWith("proposal-2 [odrzucona]");
    const status = await f.operator({ action: "status" });
    expect(status.text).toContain("gotowe 1");
    expect((status.data as { view: { open: boolean; model: string; proposals: unknown[] } }).view).toMatchObject({ open: true, model: "claude-haiku-5-5" });
    const events = await f.operator({ action: "events", after: 2 });
    expect((events.data as { events: WindowEvent[] }).events[0]?.seq).toBe(3);
    const closed = await f.operator({ action: "close" });
    expect(closed.text).toContain("okno: zamknięte");
    await f.operator({ action: "close" });
    expect(f.window.filter((item) => item.type === "window_closed")).toHaveLength(1);
  });

  test("polecenie bez wskazania propozycji wymaga jednoznaczności", async () => {
    const f = start();
    expect((await f.operator({ action: "show" })).text).toStartWith("ERR invalid_argument: Nie ma propozycji otwartej.");
    f.model.script(PROMPT, PROMPT);
    await f.operator({ action: "compose", content: CONTENT });
    await f.operator({ action: "compose", content: "druga treść" });
    expect((await f.operator({ action: "approve", target: "main" })).text).toStartWith("ERR invalid_argument: Otwartych propozycji jest 2");
    expect((await f.operator({ action: "show", proposal_id: "proposal-9" })).text).toStartWith("ERR not_found");
    expect(f.main.events).toEqual([]);
  });

  test("treść pusta, za długa i limit propozycji", async () => {
    const f = start({ env: { DANACO_TOOLS_SUB_ASSIST_CONTENT_MAX: "10", DANACO_TOOLS_SUB_ASSIST_PROPOSALS_MAX: "1" } });
    expect((await f.operator({ action: "compose", content: "   " })).text).toStartWith("ERR invalid_argument: Treść jest pusta.");
    expect((await f.operator({ action: "compose", content: "x".repeat(11) })).text).toStartWith("ERR invalid_argument: Treść ma 11 zn.");
    f.model.script(PROMPT);
    await f.operator({ action: "compose", content: "krótka" });
    expect((await f.operator({ action: "compose", content: "kolejna" })).text).toStartWith("ERR limit");
    expect(f.model.requests).toHaveLength(1);
  });
});
