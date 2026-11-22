// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { existsSync, readFileSync } from "node:fs";
import { defineTool } from "../../../core/index.ts";
import { createHarness } from "../../../core/testing.ts";
import { sessionBudget } from "../index.ts";
import { findPrice, normalizeUsage, readCostSettings } from "../usage.ts";
import { START, createOperatorHarness, writeJsonLines } from "./support.ts";
import type { OperatorHarness } from "./support.ts";

const PRICES = JSON.stringify({ "model-a": { input: 10, output: 50, cache_read: 1, cache_write: 12 }, "fast-*": { input: 1, output: 2 } });

const USAGE = [
  { at: START - 3_600_000, model: "model-a", agent: "main", input_tokens: 100_000, output_tokens: 10_000, cache_read_tokens: 1_000_000, cache_write_tokens: 100_000 },
  { at: START - 1_800_000, model: "model-a", agent: "agent-2", inputTokens: 50_000, outputTokens: 4_000 },
  { at: START - 600_000, model: "fast-1", agent: "agent-2", input_tokens: 200_000, output_tokens: 100_000 },
  { at: START - 300_000, model: "billed", agent: "main", input_tokens: 5, output_tokens: 5, cost_usd: 0.25 },
];

const METRICS = [
  { id: "work-1", tool: "Bash", command: null, state: "done", at: START - 900_000, queuedMs: 1, runMs: 40, totalMs: 41, chars: 50_000, delivered: 1000, omitted: 49_000 },
  { id: "work-2", tool: "Work", command: "list", state: "error", at: START - 800_000, queuedMs: 1, runMs: 4, totalMs: 5, chars: 400, delivered: 400, omitted: 0 },
  { id: "work-3", tool: "Bash", command: null, state: "done", at: START - 100_000, queuedMs: 1, runMs: 10, totalMs: 11, chars: 800, delivered: 800, omitted: 0 },
];

let harness: OperatorHarness | null = null;
/** Wszystkie sesje otwarte w teście; każda jest zamykana i usuwana po teście. */
const opened: OperatorHarness[] = [];

function open(env: Record<string, string> = {}, usage: readonly unknown[] | null = USAGE): OperatorHarness {
  const options = usage === null ? { env } : { env, services: { usage: { records: () => usage } } };
  harness = createOperatorHarness(options);
  writeJsonLines(harness.native("metrics.jsonl"), METRICS);
  opened.push(harness);
  return harness;
}

afterEach(async () => {
  for (const item of opened.splice(0)) {
    await item.executor.shutdown();
    item.cleanup();
  }
  harness = null;
});

test("summary liczy koszt, oszczędność pamięci podręcznej i pozostały budżet", async () => {
  const session = open({ DANACO_TOOLS_SESSION_COST_PRICES: PRICES, DANACO_TOOLS_SESSION_COST_BUDGET_USD: "10" });
  const event = await session.call("SessionCost");
  expect(event.isError).toBe(false);
  const lines = event.text.split("\n");
  expect(lines[0]).toBe("koszt $5.05 (4 żądań) | budżet $10.00, pozostało $4.95 (49.5%), stan ok");
  expect(lines[1]).toBe("tokeny: wejście 350.0k, wyjście 114.0k, pamięć odczyt 1.0M, zapis 100.0k | oszczędność z pamięci podręcznej $8.80");
  expect(lines[2]).toBe("modele: model-a $4.40; fast-1 $0.4000; billed $0.2500");
  expect(lines[3]).toBe("agenci: main $3.95; agent-2 $1.10");
  expect(lines[4]).toStartWith("narzędzia (szac., cena wejścia model-a): Bash $0.0045/2 wyw.; Work $0.0010/1 wyw.");
  expect(lines[4]).toEndWith("ucięcie wyników oszczędziło $0.1225");
  expect(lines[5]).toBe("tempo $5.05/h; budżet wystarczy na 59 min");
  expect(event.text.length).toBeLessThan(1000);
});

test("filtr zawęża koszt, a pierwszy wiersz podaje nadal budżet całej sesji", async () => {
  const session = open({ DANACO_TOOLS_SESSION_COST_PRICES: PRICES, DANACO_TOOLS_SESSION_COST_BUDGET_USD: "10" });
  const event = await session.call("SessionCost", { agent: "main" });
  expect(event.text.split("\n")[0]).toBe("koszt $3.95 (2 żądań) | budżet całej sesji $10.00, pozostało $4.95 (49.5%), stan ok");
  const json = await session.call("SessionCost", { agent: "main", format: "json" });
  expect(JSON.parse(json.text)).toMatchObject({ costUsd: 3.95, budget: { limitUsd: 10 } });
});

test("brak danych zużycia jest zgłaszany wprost, a narzędzia są nadal rozliczane", async () => {
  const session = open({}, null);
  const event = await session.call("SessionCost");
  expect(event.text).toStartWith("koszt modeli: brak danych zużycia");
  expect(event.text).toContain("narzędzia (szac., cena wejścia *): Bash $0.00/2 wyw.");
});

test("zużycie jest czytane z pliku sesji, gdy usługa nie jest podłączona", async () => {
  const session = open({ DANACO_TOOLS_SESSION_COST_PRICES: JSON.stringify({ "*": { input: 2 } }) }, null);
  writeJsonLines(session.native("session", "usage.jsonl"), [{ ts: "2027-01-15T07:00:00Z", model: "m", input_tokens: 1_000_000 }, "śmieci", { input_tokens: 5 }]);
  const event = await session.call("SessionCost", { format: "json" });
  const data = event.data as { report: { origin: string; totalUsd: number; requests: number; agents: { key: string }[] } };
  expect(JSON.parse(event.text)).toMatchObject({ costUsd: 2, requests: 1, budget: null, notes: [] });
  expect(data.report.origin).toBe("file");
  expect(data.report.totalUsd).toBe(2);
  expect(data.report.requests).toBe(1);
  expect(data.report.agents[0]?.key).toBe("main");
});

test("model bez cennika i błędne ustawienia trafiają do uwag", async () => {
  const session = open({ DANACO_TOOLS_SESSION_COST_PRICES: "{zły", DANACO_TOOLS_SESSION_COST_LIMITS: "[1]" });
  const event = await session.call("SessionCost");
  expect(event.text).toContain("koszt $0.2500 (4 żądań) | budżet nieustawiony");
  expect(event.text).toContain("ustawienie DANACO_TOOLS_SESSION_COST_PRICES nie jest poprawnym JSON");
  expect(event.text).toContain("ustawienie DANACO_TOOLS_SESSION_COST_LIMITS nie jest obiektem JSON");
  expect(event.text).toContain("brak cennika dla: model-a, fast-1");
});

test("breakdown dzieli według modelu, agenta, narzędzia i polecenia", async () => {
  const session = open({ DANACO_TOOLS_SESSION_COST_PRICES: PRICES });
  const models = await session.call("SessionCost", { action: "breakdown", sort: "tokens", top: 1 });
  expect(models.text.split("\n")[0]).toBe("model-a $4.40 | żądań 2 | wej 150.0k wyj 14.0k odczyt 1.0M zapis 100.0k | pamięć $8.80");
  expect(models.text).toContain("+2 dalszych (parametr top)");
  const agents = await session.call("SessionCost", { action: "breakdown", by: "agent", sort: "calls" });
  expect(agents.text.split("\n")).toHaveLength(2);
  const toolRows = await session.call("SessionCost", { action: "breakdown", by: "tool", sort: "calls" });
  expect(toolRows.text.split("\n")[0]).toBe("Bash $0.0045 | wyw. 2 | kontekst 1800 zn. z 50.8k | ucięcie $0.1225 | czas 52 ms");
  expect(toolRows.text).toContain("Work $0.0010 | wyw. 1 (błędy 1)");
  const commands = await session.call("SessionCost", { action: "breakdown", by: "command", sort: "tokens", tool: "Work" });
  expect(commands.text).toStartWith("Work.list $0.0010");
  const empty = await session.call("SessionCost", { action: "breakdown", by: "command", tool: "Read" });
  expect(empty.text).toBe("brak danych dla wymiaru command");
});

test("filtry zawężają okres, model, agenta i narzędzie", async () => {
  const session = open({ DANACO_TOOLS_SESSION_COST_PRICES: PRICES, DANACO_TOOLS_SESSION_COST_BUDGET_USD: "10" });
  const recent = await session.call("SessionCost", { since: "20m", agent: "agent-2" });
  expect(recent.text.split("\n")[0]).toBe("koszt $0.4000 (1 żądań) | budżet całej sesji $10.00, pozostało $4.95 (49.5%), stan ok");
  const model = await session.call("SessionCost", { model: "billed", until: "2027-01-15T08:00:00Z", tool: "Work", format: "json" });
  const data = model.data as { report: { totalUsd: number; tools: { key: string }[] }; limits: { spentUsd: number }[] };
  expect(data.report.totalUsd).toBe(0.25);
  expect(data.report.tools.map((row) => row.key)).toEqual(["Work"]);
  expect(data.limits[0]?.spentUsd).toBeCloseTo(5.05, 6);
  const wrong = await session.call("SessionCost", { since: "wczoraj" });
  expect(wrong.isError).toBe(true);
  expect(wrong.text).toStartWith("ERR invalid_argument: Parametr since");
});

test("budget pokazuje stany limitów Operatora i prognozę", async () => {
  const limits = JSON.stringify({ session: 6, model: { "model-a": 4 }, agent: { main: 100 }, tool: { Bash: 0.005, Read: 1 } });
  const session = open({ DANACO_TOOLS_SESSION_COST_PRICES: PRICES, DANACO_TOOLS_SESSION_COST_LIMITS: limits, DANACO_TOOLS_SESSION_COST_WARN_RATIO: "0.8" });
  const event = await session.call("SessionCost", { action: "budget" });
  const lines = event.text.split("\n");
  expect(lines[0]).toBe("session session: ostrzeżenie, $5.05 z $6.00, pozostało $0.9500");
  expect(lines[1]).toBe("model model-a: przekroczony, $4.40 z $4.00, pozostało -$0.4000");
  expect(lines[2]).toBe("agent main: ok, $3.95 z $100.00, pozostało $96.05");
  expect(lines[3]).toBe("tool Bash: ostrzeżenie, $0.0045 z $0.0050, pozostało $0.0005");
  expect(lines[4]).toBe("tool Read: ok, $0.00 z $1.00, pozostało $1.00");
  expect(lines[5]).toBe("tempo $5.05/h; budżet wystarczy na 11 min");
  expect(lines[6]).toBe("próg ostrzeżenia 80.0% limitu; limity ustawia Operator");
  const summary = await session.call("SessionCost");
  expect(summary.text).toContain("limity: model model-a: przekroczony");
});

test("budget bez limitów i bez prognozy przy krótkim okresie", async () => {
  const session = open({}, [{ at: START - 1000, model: "x", cost_usd: 1 }]);
  const event = await session.call("SessionCost", { action: "budget" });
  expect(event.text.split("\n")[0]).toBe("limity nieustawione; wydano $1.00");
  expect(event.text).not.toContain("tempo");
});

test("timeline grupuje koszt w przedziały i wskazuje szczyt", async () => {
  const session = open({ DANACO_TOOLS_SESSION_COST_PRICES: PRICES });
  const event = await session.call("SessionCost", { action: "timeline", bucket_min: 30 });
  const lines = event.text.split("\n");
  expect(lines).toHaveLength(2);
  expect(lines[0]).toBe("2027-01-15T07:00:00Z $3.70 | żądań 1 | tokeny 1.2M | szczyt");
  expect(lines[1]).toBe("2027-01-15T07:30:00Z $1.35 | żądań 3 | tokeny 354.0k");
  const dense = await session.call("SessionCost", { action: "timeline", bucket_min: 1, since: "5m" });
  expect(dense.text.split("\n")).toHaveLength(1);
  const none = await session.call("SessionCost", { action: "timeline", since: "1m" });
  expect(none.text).toBe("brak wpisów zużycia w okresie");
});

test("timeline pomija najstarsze przedziały ponad limit wierszy", async () => {
  const many = Array.from({ length: 30 }, (_, index) => ({ at: START - (index + 1) * 60_000, model: "x", cost_usd: 0.01 }));
  const session = open({}, many);
  const event = await session.call("SessionCost", { action: "timeline", bucket_min: 1, max_chars: 5000 });
  expect(event.text.split("\n")[0]).toBe("pominięto 6 wcześniejszych przedziałów (parametr since)");
  expect(event.text.split("\n")).toHaveLength(25);
});

test("export zapisuje zestawienie JSON i CSV wyłącznie w katalogu sesji", async () => {
  const session = open({ DANACO_TOOLS_SESSION_COST_PRICES: PRICES });
  const json = await session.call("SessionCost", { action: "export" });
  const jsonPath = (json.data as { path: string }).path;
  expect(jsonPath.startsWith(session.native("session") + "/cost-work-")).toBe(true);
  expect(json.text.split("\n")[0]).toMatch(/^\$DANACO_SESSION\/native\/session\/cost-work-\d+\.json$/);
  expect((JSON.parse(readFileSync(jsonPath, "utf8")) as { report: { requests: number } }).report.requests).toBe(4);
  expect(json.text).toContain("wierszy: modele 3, agenci 2, narzędzia 2, polecenia 1 | koszt $5.05");
});

test("export CSV zawiera wiersz na każdy wymiar", async () => {
  const session = open({ DANACO_TOOLS_SESSION_COST_PRICES: PRICES });
  const csv = await session.call("SessionCost", { action: "export", file_format: "csv" });
  const csvPath = (csv.data as { path: string }).path;
  expect(existsSync(csvPath)).toBe(true);
  const rows = readFileSync(csvPath, "utf8").trim().split("\n");
  expect(rows).toHaveLength(9);
  expect(rows[1]).toBe('model,"model-a",2,150000,14000,1000000,100000,0,4.400000,8.800000');
  expect(rows.at(-1)).toStartWith('command,"Work.list",1,0,0,0,0,400,');
});

test("sessionBudget zwraca stan budżetu dla innych programów", async () => {
  const states: unknown[] = [];
  const probe = defineTool<Record<string, unknown>>({
    name: "Status",
    description: "Narzędzie pomocnicze testu budżetu.",
    sideEffects: "read",
    inputSchema: { type: "object", properties: {}, additionalProperties: false },
    async run(_input, context) {
      states.push(await sessionBudget(context));
      return { text: "ok" };
    },
  });
  for (const env of [{ DANACO_TOOLS_SESSION_COST_BUDGET_USD: "0.2" }, {}] as Record<string, string>[]) {
    const local = createHarness([probe], { program: "session", env, services: { usage: { records: () => [{ model: "x", cost_usd: 0.25 }] } } });
    const receipt = local.executor.submit("Status", {});
    await local.channel.result(receipt.id);
    await local.executor.shutdown();
    local.cleanup();
  }
  expect(states[0]).toMatchObject({ spentUsd: 0.25, limitUsd: 0.2, state: "exceeded" });
  expect((states[0] as { remainingUsd: number }).remainingUsd).toBeCloseTo(-0.05, 9);
  expect(states[1]).toEqual({ spentUsd: 0.25, limitUsd: null, remainingUsd: null, state: "unset" });
});

test("cennik dobiera wpis dokładny, wzorzec z gwiazdką i wpis domyślny", () => {
  const settings = readCostSettings({ DANACO_TOOLS_SESSION_COST_PRICES: JSON.stringify({ "a-1": { input: 1 }, "a-*": { input: 2 }, "*": { input: 3 }, zly: { output: 1 } }), DANACO_TOOLS_SESSION_COST_CHARS_PER_TOKEN: "x" });
  expect(findPrice(settings.prices, "a-1")?.input).toBe(1);
  expect(findPrice(settings.prices, "a-2")?.input).toBe(2);
  expect(findPrice(settings.prices, "b")?.input).toBe(3);
  expect(findPrice({}, "b")).toBeNull();
  expect(settings.problems).toEqual(["cennik modelu zly nie ma pola input"]);
  expect(settings.charsPerToken).toBe(4);
  expect(normalizeUsage("tekst")).toBeNull();
  expect(normalizeUsage({ model: "m", at: "nie-data" })?.at).toBe(0);
});

test("breakdown bez parametru top mieści osiem wierszy w limicie znaków i pomija wartości zerowe", async () => {
  const usage = Array.from({ length: 12 }, (_unused, index) => ({ at: START - 60_000 * (index + 1), model: "model-dostawcy-" + String(index).padStart(2, "0"), agent: "agent-" + index, input_tokens: 150_000 + index, output_tokens: 14_000, cache_read_tokens: index === 0 ? 1_000_000 : 0 }));
  const session = open({ DANACO_TOOLS_SESSION_COST_PRICES: JSON.stringify({ "model-*": { input: 10, output: 50, cache_read: 1 } }) }, usage);
  const models = await session.call("SessionCost", { action: "breakdown", sort: "tokens" });
  const lines = models.text.split("\n");
  expect(models.omitted).toBe(0);
  expect(models.text.length).toBeLessThanOrEqual(1000);
  expect(lines[0]).toStartWith("model-dostawcy-00 ");
  expect(lines[0]).toContain(" odczyt 1.0M zapis 0 | pamięć ");
  expect(lines[1]).toMatch(/^model-dostawcy-11 \$\S+ \| żądań 1 \| wej 150\.0k wyj 14\.0k$/);
  expect(lines[8]).toBe("+4 dalszych (parametr top)");
  expect((models.data as { rows: unknown[] }).rows).toHaveLength(12);
  const toolRows = await session.call("SessionCost", { action: "breakdown", by: "tool" });
  expect(toolRows.text).toMatch(/Work \$\S+ \| wyw\. 1 \(błędy 1\) \| 400 zn\. \| czas 5 ms/);
});
