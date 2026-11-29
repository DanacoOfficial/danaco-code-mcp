// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, describe, expect, test } from "bun:test";
import { readFileSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { temporarySession } from "../../core/testing.ts";
import { USAGE, main, parse } from "../cli.ts";
import type { CliIo } from "../cli.ts";
import { SERVICES, toolsService } from "../index.ts";
import { MAIN_CONTEXT, PROMPT, ScriptedModel } from "./helpers.ts";

interface Terminal {
  io: CliIo;
  out: string[];
  err: string[];
  model: ScriptedModel;
  runs: Array<{ argv: string[]; stdin: string }>;
  dir: string;
}

let dirs: string[] = [];

function terminal(options: { interactive?: boolean; input?: string; queueOutput?: string; queueCode?: number } = {}): Terminal {
  const dir = temporarySession("danaco-sub-assist-cli-");
  dirs.push(dir);
  const out: string[] = [];
  const err: string[] = [];
  const model = new ScriptedModel();
  const runs: Terminal["runs"] = [];
  const io: CliIo = {
    env: { DANACO_SESSION: dir, PATH: process.env["PATH"] },
    interactive: options.interactive ?? true,
    out: (text) => void out.push(text),
    err: (text) => void err.push(text),
    write: (text) => void out.push(text),
    input: async () => options.input ?? "",
    services: { [SERVICES.model]: model },
    run: async (argv, stdin) => {
      runs.push({ argv, stdin });
      return { code: options.queueCode ?? 0, stdout: options.queueOutput ?? "dodano: prompt-4 nr 2\n" };
    },
  };
  return { io, out, err, model, runs, dir };
}

afterEach(() => {
  for (const dir of dirs) rmSync(dir, { recursive: true, force: true });
  dirs = [];
});

describe("polecenie konsolowe", () => {
  test("pełny przepływ: treść, pytanie, odpowiedź, poprawka, zmiana i wysyłka do kolejki", async () => {
    const t = terminal({ input: "popraw ten test\n" });
    t.model.script("<pytanie>\nKtóry test?\n- schedule\n- create\n</pytanie>", PROMPT, "<prompt>\nWersja druga.\n</prompt>");
    expect(await main(["compose", "-"], t.io)).toBe(0);
    expect(t.out.join("\n")).toContain("[pytanie question-1] Który test?");
    expect(t.out.at(-1)).toContain("proposal-1 [czeka na Operatora]");
    expect(await main(["answer", "schedule", "--question", "question-1"], t.io)).toBe(0);
    expect(t.out.at(-1)).toContain("proposal-1 [gotowa do decyzji] wersja 1 z 1");
    expect(await main(["revise", "krócej", "proszę"], t.io)).toBe(0);
    expect(t.model.requests[2]?.messages.at(-1)?.content).toContain("krócej proszę");
    expect(await main(["edit", "Wersja", "Operatora.", "--proposal", "proposal-1"], t.io)).toBe(0);
    expect(t.out.at(-1)).toContain("wersja 3 z 3 (Operator)");
    expect(await main(["show", "--version", "2"], t.io)).toBe(0);
    expect(t.out.at(-1)).toContain("Wersja druga.");
    expect(await main(["approve", "queue", "--position", "2", "--queue-command", "bun kolejka.ts"], t.io)).toBe(0);
    expect(t.runs).toEqual([{ argv: ["bun", "kolejka.ts", "--position", "2", "add", "-"], stdin: "Wersja Operatora." }]);
    expect(t.out.at(-1)).toContain("wysłano do kolejki: prompt-4 nr 2 (wersja 3)");
    expect(await main(["list", "closed"], t.io)).toBe(0);
    expect(t.out.at(-1)).toStartWith("proposal-1 [wysłana]");
    expect(await main(["events", "--after", "3"], t.io)).toBe(0);
    expect(await main(["status"], t.io)).toBe(0);
    expect(t.out.at(-1)).toContain("wysłane 1");
    expect(t.err).toEqual([]);
  });

  test("wysyłka od razu w trybie konsolowym, odrzucenie, okno i kontekst z pliku", async () => {
    const t = terminal();
    const contextFile = join(t.dir, "kontekst.json");
    writeFileSync(contextFile, JSON.stringify(MAIN_CONTEXT));
    t.model.script(PROMPT, PROMPT);
    expect(await main(["open"], t.io)).toBe(0);
    expect(await main(["--context", contextFile, "compose", "popraw", "test"], t.io)).toBe(0);
    expect(t.model.requests[0]?.main_context).toContain("INSTRUKCJE-PROJEKTU");
    expect(t.out.join("")).toContain("<prompt>");
    expect(await main(["approve", "main"], t.io)).toBe(0);
    const line = t.out.find((text) => text.startsWith("[agent główny] tryb konsolowy: treść zapisano w ")) ?? "";
    expect(readFileSync(line.replace("[agent główny] tryb konsolowy: treść zapisano w ", ""), "utf8")).toContain("1. Popraw test");
    expect(await main(["compose", "druga"], t.io)).toBe(0);
    expect(await main(["reject", "nieaktualne"], t.io)).toBe(0);
    expect(t.out.at(-1)).toContain("powód odrzucenia: nieaktualne");
    expect(await main(["close"], t.io)).toBe(0);
    expect(t.out.at(-1)).toContain("okno: zamknięte");
  });

  test("kolejka bez polecenia, błąd polecenia kolejki i zmienna Operatora", async () => {
    const t = terminal({ queueCode: 1 });
    t.model.script(PROMPT);
    await main(["compose", "treść"], t.io);
    t.io.env["DANACO_TOOLS_SUB_ASSIST_CLI_QUEUE_COMMAND"] = "kolejka";
    expect(await main(["approve", "queue"], t.io)).toBe(1);
    expect(t.err.at(-1)).toStartWith("ERR queue_failed: Kolejka promptów odrzuciła pozycję: polecenie kolejki zakończyło się kodem 1");
    expect(t.runs[0]?.argv).toEqual(["kolejka", "add", "-"]);
  });

  test("polecenie kolejki jest uruchamiane jako proces z treścią na wejściu", async () => {
    const t = terminal();
    delete t.io.run;
    t.model.script(PROMPT);
    await main(["compose", "treść"], t.io);
    const script = join(import.meta.dir, "fixtures", "mock-queue.ts");
    expect(await main(["approve", "queue", "--queue-command", process.execPath + " " + script], t.io)).toBe(0);
    expect(t.out.at(-1)).toContain("wysłano do kolejki: prompt-7 nr 3 (wersja 1)");
  });

  test("błąd redakcji wypisuje zdarzenie błędu i zwraca kod 1", async () => {
    const t = terminal();
    t.model.script(new Error("429 rate limit"));
    expect(await main(["compose", "treść"], t.io)).toBe(1);
    expect(t.out.join("\n")).toContain("[błąd] Brama modelu odrzuciła żądanie z powodu limitu.");
    expect(t.err.at(-1)).toStartWith("ERR assistant_limit");
  });

  test("bez terminala Operatora polecenia są odrzucane", async () => {
    const t = terminal({ interactive: false });
    t.model.script(PROMPT);
    expect(await main(["compose", "treść"], t.io)).toBe(2);
    expect(t.err[0]).toStartWith("Polecenia asystentów bocznych wymagają terminala Operatora.");
    expect(await main(["approve", "main"], t.io)).toBe(2);
    expect(t.model.requests).toEqual([]);
  });

  test("błędne użycie, pomoc i odrzucenie przez schemat", async () => {
    const t = terminal();
    expect(await main(["--help"], t.io)).toBe(0);
    expect(t.out[0]).toBe(USAGE);
    expect(await main([], t.io)).toBe(2);
    expect(await main(["nieznane"], t.io)).toBe(2);
    expect(await main(["status", "--model", "inny"], t.io)).toBe(2);
    expect(t.err.at(-1)).toStartWith("Nieznana opcja --model.");
    expect(await main(["status", "--position"], t.io)).toBe(2);
    expect(await main(["status", "nadmiar"], t.io)).toBe(2);
    expect(await main(["approve", "gdziekolwiek"], t.io)).toBe(1);
    expect(t.err.at(-1)).toStartWith("ERR invalid_argument");
    expect(await main(["status", "--session", "/nie/ma/katalogu"], t.io)).toBe(1);
    expect(t.err.at(-1)).toStartWith("ERR session_missing");
    expect(parse(["compose", "a", "b", "--handoff"])).toMatchObject({ command: "compose", args: ["a", "b"], flags: ["handoff"] });
  });

  test("zdarzenia sprawdzeń są wypisywane w terminalu", async () => {
    const t = terminal();
    t.io.services = {
      ...t.io.services,
      [toolsService("subprom")]: {
        definitions: () => [{ name: "Stat", description: "metadane", input_schema: { type: "object", properties: {} } }],
        call: async () => ({ text: "plik istnieje", is_error: false }),
      },
    };
    t.model.script({ text: "Sprawdzam.", tool_calls: [{ id: "c1", name: "Stat", input: { file_path: "/a" } }, { id: "c2", name: "Bash", input: {} }] }, PROMPT);
    expect(await main(["compose", "treść"], t.io)).toBe(0);
    const printed = t.out.join("\n");
    expect(printed).toContain('[sprawdzenie] Stat {"file_path":"/a"}');
    expect(printed).toContain("[wynik sprawdzenia] Stat, 13 zn.");
    expect(printed).toContain("[wynik sprawdzenia] Bash (błąd)");
  });
});
