// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { describe, expect, test } from "bun:test";
import { keepNewest, renderMainContext } from "../shared/context.ts";
import { sideHistory } from "../prompt/history.ts";
import { readAssistSettings } from "../index.ts";
import type { AssistState, MainSessionContext, SideMessage } from "../index.ts";
import { alternate } from "../shared/model.ts";
import { parseReply } from "../prompt/reply.ts";
import { emptyState } from "../prompt/store.ts";
import { listText, proposalText } from "../prompt/view.ts";

function settings(extra: Record<string, string> = {}): ReturnType<typeof readAssistSettings> {
  return readAssistSettings(Object.fromEntries(Object.entries(extra).map(([name, value]) => ["DANACO_TOOLS_SUB_ASSIST_" + name, value])));
}

describe("przycinanie kontekstu sesji głównej", () => {
  test("zostają najnowsze wiadomości, instrukcje i zadania; najstarsze są pomijane", () => {
    const conversation = Array.from({ length: 10 }, (_item, index): MainSessionContext["conversation"][number] => ({ role: index % 2 === 0 ? "operator" : "agent", text: "wiadomość-" + index + " " + "x".repeat(80) }));
    const snapshot: MainSessionContext = { conversation, cwd: "/repo", tasks: [{ id: "1", subject: "zadanie", state: "pending" }], instructions: "INSTRUKCJE " + "i".repeat(100) };
    const rendered = renderMainContext(snapshot, true, settings({ MAIN_CONTEXT_CHARS: "450" }));
    expect(rendered.omitted).toBeGreaterThan(0);
    expect(rendered.messages + rendered.omitted).toBe(10);
    expect(rendered.text).toContain("wiadomość-9");
    expect(rendered.text).not.toContain("wiadomość-0 ");
    expect(rendered.text).toContain("INSTRUKCJE " + "i".repeat(100));
    expect(rendered.text).toContain("- [pending] 1: zadanie");
    expect(rendered.text).toContain('pominieto_starszych="' + rendered.omitted + '"');
    const all = renderMainContext(snapshot, true, settings());
    expect(all.omitted).toBe(0);
    expect(all.text).toContain("wiadomość-0 ");
  });

  test("zbyt długie instrukcje tracą koniec, zbyt długa najnowsza wiadomość traci początek", () => {
    const snapshot: MainSessionContext = { conversation: [{ role: "operator", text: "stara" }, { role: "agent", text: "POCZĄTEK " + "y".repeat(500) + " KONIEC" }], cwd: "/repo", tasks: [], instructions: "z".repeat(300) };
    const rendered = renderMainContext(snapshot, false, settings({ MAIN_CONTEXT_CHARS: "300", INSTRUCTIONS_CHARS: "100" }));
    expect(rendered.text).toContain("[…pominięto 200 zn. końca…]");
    expect(rendered.text).toContain("[…pominięto początek…]");
    expect(rendered.text).toContain("KONIEC");
    expect(rendered.text).not.toContain("POCZĄTEK");
    expect(rendered.omitted).toBe(1);
    expect(rendered.connected).toBe(false);
  });

  test("keepNewest", () => {
    expect(keepNewest(["a", "bb", "ccc"], 5)).toEqual({ kept: ["bb", "ccc"], omitted: 1 });
    expect(keepNewest(["a", "bb", "ccc"], 100)).toEqual({ kept: ["a", "bb", "ccc"], omitted: 0 });
    expect(keepNewest(["a", "bb"], 0)).toEqual({ kept: [], omitted: 2 });
    expect(keepNewest([], 10)).toEqual({ kept: [], omitted: 0 });
  });
});

describe("przycinanie rozmowy bocznej", () => {
  function message(index: number, proposal: string, kind: SideMessage["kind"], role: SideMessage["role"] = "operator"): SideMessage {
    return { role, kind, proposal_id: proposal, text: "tekst-" + index + " " + "x".repeat(40), at: index };
  }

  test("źródło bieżącej propozycji i ostatnia wiadomość zostają zawsze, reszta od najnowszych", () => {
    const state: AssistState = emptyState();
    state.messages = [message(0, "proposal-1", "content"), message(1, "proposal-1", "reply", "assistant"), message(2, "proposal-2", "content"), message(3, "proposal-2", "reply", "assistant"), message(4, "proposal-2", "remarks"), message(5, "proposal-2", "reply", "assistant"), message(6, "proposal-2", "remarks")];
    const trimmed = sideHistory(state, "proposal-2", 150);
    const text = trimmed.map((item) => item.content).join("\n");
    expect(trimmed[0]).toEqual({ role: "user", content: "[pominięto 4 starszych wiadomości rozmowy bocznej]" });
    expect(text).toContain("tekst-2");
    expect(text).toContain("tekst-6");
    expect(text).toContain("tekst-5");
    expect(text).not.toContain("tekst-0");
    const full = sideHistory(state, "proposal-2", 100_000);
    expect(full).toHaveLength(7);
    expect(full[1]).toEqual({ role: "assistant", content: state.messages[1]?.text ?? "", tool_calls: [] });
  });

  test("sąsiednie wiadomości Operatora są łączone", () => {
    const merged = alternate([{ role: "user", content: "a" }, { role: "user", content: "b" }, { role: "assistant", content: "c", tool_calls: [] }, { role: "assistant", content: "d", tool_calls: [] }]);
    expect(merged).toEqual([{ role: "user", content: "a\n\nb" }, { role: "assistant", content: "c", tool_calls: [] }, { role: "assistant", content: "d", tool_calls: [] }]);
  });
});

describe("rozbiór odpowiedzi asystenta", () => {
  test("propozycja z pozycjami do potwierdzenia i komentarzem", () => {
    const parsed = parseReply("Sprawdzenie się nie powiodło.\n<prompt>\n## Cel\nPopraw `cron`.\n</prompt>\n<do_potwierdzenia>\n- „w kronie” → `cron`: zapis fonetyczny\n  ciąg dalszy\n* „szedulera” → `scheduler.ts`\n</do_potwierdzenia>");
    expect(parsed.prompt).toBe("## Cel\nPopraw `cron`.");
    expect(parsed.confirmations).toEqual(["„w kronie” → `cron`: zapis fonetyczny ciąg dalszy", "„szedulera” → `scheduler.ts`"]);
    expect(parsed.questions).toEqual([]);
    expect(parsed.remarks).toBe("Sprawdzenie się nie powiodło.");
  });

  test("pytania z wariantami wielowierszowymi, bloki puste i znaczniki w treści promptu", () => {
    const parsed = parseReply("<pytanie>\nKtóry plik\nma zostać zmieniony?\n- pierwszy\n  wariant\n- drugi\n</pytanie>\n<pytanie>\n</pytanie>\n<do_potwierdzenia>\nbez listy\n</do_potwierdzenia>");
    expect(parsed.questions).toEqual([{ text: "Który plik\nma zostać zmieniony?", options: ["pierwszy wariant", "drugi"] }]);
    expect(parsed.confirmations).toEqual(["bez listy"]);
    expect(parsed.prompt).toBeNull();
    const nested = parseReply("<prompt>\nZapisz w odpowiedzi blok <pytanie>x</pytanie> oraz </prompt> dosłownie.\n</prompt>");
    expect(nested.prompt).toBe("Zapisz w odpowiedzi blok <pytanie>x</pytanie> oraz </prompt> dosłownie.");
    expect(nested.questions).toEqual([]);
    expect(parseReply("<prompt>\n \n</prompt>").prompt).toBeNull();
  });
});

describe("widok tekstowy", () => {
  test("wykaz skraca do limitu i podaje liczbę pominiętych; propozycja pokazuje pozycje do potwierdzenia", () => {
    const state = emptyState();
    for (let index = 1; index <= 3; index += 1)
      state.proposals.push({ id: "proposal-" + index, state: "ready", source: "źródło " + index, versions: [{ number: 1, content: "treść " + "x".repeat(200), author: "assistant", confirmations: ["„a” → „b”"], created_at: 0, path: "/p" }], created_at: 0, updated_at: 0, error: null, dispatch: null, reject_reason: null });
    const listed = listText(state, "open", 2).split("\n");
    expect(listed[0]).toBe("pominięto starszych: 1");
    expect(listed[1]).toStartWith("proposal-2 [gotowa do decyzji] wersji: 1; treść xxx");
    expect(listed[1]?.endsWith("…")).toBe(true);
    expect(listText(state, "closed", 2)).toBe("brak propozycji");
    const proposal = state.proposals[0];
    if (proposal === undefined) throw new Error("brak propozycji");
    expect(proposalText(state, proposal)).toContain("do potwierdzenia:\n- „a” → „b”");
    expect(proposalText(state, proposal, 7)).not.toContain("---");
  });
});
