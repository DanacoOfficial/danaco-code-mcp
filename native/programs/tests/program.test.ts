// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterAll, beforeAll, expect, test } from "bun:test";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { checkHeaders, checkLicenses, checkNames } from "../../core/index.ts";
import type { ToolContext } from "../../core/index.ts";
import { defineTool } from "../../core/index.ts";
import { createHarness } from "../../core/testing.ts";
import { categoryNames, categoryTools, programsCards, tools } from "../index.ts";
import type { CommandReview } from "../index.ts";
import { makeCatalog, programsHarness } from "./helpers.ts";
import type { ProgramsHarness } from "./helpers.ts";

const PROGRAM_DIRECTORY = join(import.meta.dir, "..");
let harness: ProgramsHarness;

beforeAll(() => {
  harness = programsHarness();
});

afterAll(() => harness.close());

test("program eksportuje cztery narzędzia wspólne i szesnaście kategorii", () => {
  const names = tools.map((tool) => tool.name);
  expect(names.slice(0, 4)).toEqual(["SearchPrograms", "ProgramsCatalog", "ProgramsDescribe", "ProgramsRun"]);
  expect(names.length).toBe(20);
  expect(names).toContain("ProgramsOwn");
  expect(names).toContain("Programs3d");
  expect(Object.keys(categoryNames()).length).toBe(16);
  expect(categoryTools({ nowa: { member: "Nowa", summary: "Nowa kategoria." } }).map((tool) => tool.name)).toEqual(["ProgramsNowa"]);
});

test("nazwy, nagłówki, licencja i manifest przechodzą kontrole rdzenia", () => {
  expect(checkNames({ programs: tools })).toEqual([]);
  expect(checkHeaders(PROGRAM_DIRECTORY)).toEqual([]);
  const located = tools.map((tool) => ({ program: "programs", directory: PROGRAM_DIRECTORY, tool }));
  expect(checkLicenses(join(PROGRAM_DIRECTORY, ".."), located)).toEqual([]);
  const manifest = readFileSync(join(PROGRAM_DIRECTORY, "PROGRAM.md"), "utf8");
  for (const tool of tools) expect(manifest).toContain("`" + tool.name + "`");
});

test("usługa programs podaje brakujące karty i dostarcza karty skrócone", async () => {
  let missingBefore: string[] = [];
  let delivered = "";
  let missingAfter: string[] = [];
  const probe = defineTool<Record<string, unknown>>({
    name: "TestProbe",
    description: "Narzędzie próbne usługi kart.",
    sideEffects: "read",
    inputSchema: { type: "object", properties: {}, additionalProperties: false },
    async run(_input, context: ToolContext) {
      missingBefore = programsCards.missing("ffx9 -i a | shot && cat x", context);
      delivered = programsCards.deliver(["ffx9", "nieznany"], context);
      missingAfter = programsCards.missing("ffx9 -i a | shot && cat x", context);
      return { text: "ok" };
    },
  });
  const local = createHarness([probe], { program: "core", env: { ...harness.env, DANACO_SESSION: undefined } });
  try {
    await local.channel.result(local.executor.submit("TestProbe", {}).id);
  } finally {
    await local.executor.shutdown();
    local.cleanup();
  }
  expect(missingBefore).toEqual(["ffx", "shot"]);
  expect(delivered).toStartWith("ffx [video] 9.1 /opt/bin/ffx etag=");
  expect(missingAfter).toEqual(["shot"]);
});

test("strażnica programu terminal i bramka uprawnień zatrzymują uruchomienie", async () => {
  const review: CommandReview = { review: (command) => (command.includes("zakazane") ? "Polecenie interaktywne." : null) };
  const guarded = programsHarness({}, { services: { terminal: review }, overrides: { permission: async () => ({ behavior: "deny", reason: "tryb odczytu" }) } });
  try {
    expect((await guarded.call("ProgramsRun", { command: "zakazane" })).text).toBe("ERR command_rejected: Polecenie interaktywne.");
    expect((await guarded.call("ProgramsRun", { command: "true" })).text).toBe("ERR permission_denied: Brak zgody na uruchomienie polecenia: tryb odczytu.");
  } finally {
    await guarded.close();
  }
});

test("przydział profilu odrzuca polecenie z programem spoza przydziału", async () => {
  const file = join(harness.root, "przydzial.json");
  (await import("node:fs")).writeFileSync(file, JSON.stringify({ categories: ["video"] }));
  const limited = programsHarness({ DANACO_ASSIGNMENT: file });
  try {
    const event = await limited.call("ProgramsRun", { command: "gitx status" });
    expect(event.text).toBe("ERR outside_assignment: Polecenie używa programów spoza przydziału profilu: gitx. Wybierz program z ProgramsCatalog albo SearchPrograms.");
    expect((await limited.call("ProgramsCatalog", {})).text).toBe("video (3) — Kodowanie, montaż i animacja wideo.");
  } finally {
    await limited.close();
  }
  expect(makeCatalog).toBeFunction();
});
