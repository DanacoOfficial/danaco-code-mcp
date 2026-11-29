// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { expect, test } from "bun:test";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { categoryNames } from "../index.ts";
import { programsHarness } from "./helpers.ts";

const DATA = join(import.meta.dir, "..", "data");
const MCP = join(import.meta.dir, "..", "..", "..", "programs", "danaco_programs");

test("kopia podkategorii jest identyczna z plikiem programu MCP", () => {
  const original = join(MCP, "subcategories.json");
  expect(existsSync(original)).toBe(true);
  expect(readFileSync(join(DATA, "subcategories.json"), "utf8")).toBe(readFileSync(original, "utf8"));
});

test("tabela narzędzi kategorii zawiera nazwy nadane w programie MCP i nie powtarza członów", () => {
  const table = JSON.parse(readFileSync(join(DATA, "categories.json"), "utf8")) as Record<string, { member: string; summary: string }>;
  const renamed = JSON.parse(readFileSync(join(MCP, "categories-names.json"), "utf8")) as Record<string, string>;
  for (const [category, member] of Object.entries(renamed)) expect(table[category]?.member).toBe(member);
  const members = Object.values(table).map((item) => item.member);
  expect(new Set(members).size).toBe(members.length);
  expect(Object.values(table).every((item) => item.summary.endsWith("."))).toBe(true);
  expect(members.every((member) => /^[A-Z0-9][A-Za-z0-9]*$/.test(member))).toBe(true);
  expect(categoryNames()).toEqual(table);
});

test("kategoria rejestru spoza tabeli narzędzi jest dostępna przez ProgramsCatalog i SearchPrograms", async () => {
  const harness = programsHarness();
  try {
    const entry = { command: "nowinka", path: "/opt/bin/nowinka", purpose: "Program nowej kategorii.", short_description: "Program nowej kategorii.", when_to_use: ["nowe zadanie"] };
    writeFileSync(join(harness.catalog, "registry", "nowa.json"), JSON.stringify({ category: "nowa", tools: [entry] }));
    expect((await harness.call("ProgramsCatalog", {})).text).toContain("nowa (1)");
    expect((await harness.call("ProgramsCatalog", { category: "nowa" })).text).toStartWith("nowinka [karta] — Program nowej kategorii.");
    expect((await harness.call("SearchPrograms", { query: "nowe zadanie", category: "nowa" })).text).toStartWith("nowinka [nowa][karta] — ");
  } finally {
    await harness.close();
  }
});
