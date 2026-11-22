// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterAll, expect, test } from "bun:test";
import { readFileSync, rmSync } from "node:fs";
import { resolve } from "node:path";
import { discoverTools } from "../core/index.ts";
import type { DefinitionEvent } from "../core/index.ts";
import { ESSENTIAL_SECTIONS, SHORT_TARGET, schemaDocument, serialize } from "../core/catalog.ts";
import { DEFAULTS } from "../core/settings.ts";
import { checkPlugins } from "../core/plugins.ts";
import { MemoryChannel, temporarySession } from "../core/testing.ts";
import { createNative } from "../index.ts";

const NATIVE_ROOT = resolve(import.meta.dir, "..");
const sessions: string[] = [];

afterAll(() => {
  for (const directory of sessions) rmSync(directory, { recursive: true, force: true });
});

test("pluginy repozytorium są zgodne z kodem i obejmują każde narzędzie dokładnie raz", async () => {
  const discovery = await discoverTools(NATIVE_ROOT);
  const report = checkPlugins(NATIVE_ROOT, discovery.located);
  expect(report.structure).toEqual([]);
  expect(report.limits).toEqual([]);
  expect(report.plugins.reduce((sum, plugin) => sum + plugin.tools, 0)).toBe(discovery.located.length);
  expect(report.content).toEqual([]);
  expect(report.plugins).toHaveLength(19);
});

function nativeSession(): { native: ReturnType<typeof createNative>; channel: MemoryChannel } {
  const sessionDir = temporarySession();
  sessions.push(sessionDir);
  const channel = new MemoryChannel();
  return { native: createNative({ env: { PATH: process.env["PATH"], HOME: sessionDir, TMPDIR: sessionDir, DANACO_SESSION: sessionDir }, cwd: sessionDir, channel }), channel };
}

/** Oddaje sterowanie pętli zdarzeń, aby rdzeń doręczył zdarzenia odroczone. */
function settle(): Promise<void> {
  return new Promise((resolve) => setImmediate(resolve));
}

test("każde narzędzie rejestru ma opis krótki do 350 znaków, schemat z pluginu zgodny z kodem i kompletny skill", async () => {
  const { native } = nativeSession();
  try {
    const start = native.executor.catalog();
    const shorts = new Map(start.plugins.flatMap((plugin) => plugin.tools.map((tool) => [tool.name, tool.short] as const)));
    expect([...shorts.keys()].sort()).toEqual(native.registry.names());
    expect(new Set(shorts.values()).size).toBe(shorts.size);
    for (const tool of native.registry.list()) {
      const loaded = native.executor.load(tool.name);
      const short = shorts.get(tool.name) ?? "";
      expect([tool.name, short.length >= 40 && short.length <= SHORT_TARGET]).toEqual([tool.name, true]);
      expect([tool.name, start.text.includes("- " + tool.name + ": " + short)]).toEqual([tool.name, true]);
      expect([tool.name, loaded.schemaSource]).toEqual([tool.name, "plugin"]);
      expect(serialize(loaded.schema)).toBe(serialize(schemaDocument(tool)));
      expect([tool.name, loaded.skill !== null && loaded.skillPath !== null]).toEqual([tool.name, true]);
      expect([tool.name, loaded.essential.length > 0 && loaded.essential.length <= DEFAULTS.definitionSkillLimit]).toEqual([tool.name, true]);
      for (const heading of ESSENTIAL_SECTIONS) expect([tool.name, loaded.essential.includes("## " + heading)]).toEqual([tool.name, true]);
    }
  } finally {
    await native.shutdown();
  }
});

test("pierwsze wywołanie każdego narzędzia doręcza schemat i skill dokładnie raz, kolejne sam schemat", async () => {
  const { native, channel } = nativeSession();
  try {
    const names = native.registry.names();
    for (const name of names) {
      const first = native.submit(name, { nieznany_parametr: true });
      expect([name, first.accepted, first.text.startsWith("ERR invalid_argument")]).toEqual([name, false, true]);
    }
    await settle();
    for (const name of names) expect(native.submit(name, { nieznany_parametr: true }).accepted).toBe(false);
    await settle();
    const events = channel.events.filter((event): event is DefinitionEvent => event.type === "definition");
    expect(native.executor.definitions()).toEqual(names);
    for (const name of names) {
      const own = events.filter((event) => event.tool === name);
      expect([name, own.map((event) => event.skill)]).toEqual([name, [true, false]]);
      expect([name, own.map((event) => event.reason)]).toEqual([name, ["invalid_arguments", "invalid_arguments"]]);
      expect([name, own[0]?.text.includes("Schemat wejścia:") && own[0]?.text.includes("Skill, część zasadnicza:")]).toEqual([name, true]);
      expect([name, own[1]?.text.includes("Schemat wejścia:") && !own[1]?.text.includes("Skill, część zasadnicza:")]).toEqual([name, true]);
      expect([name, readFileSync(own[0]?.definitionPath ?? "", "utf8").includes("## Narzędzia powiązane")]).toEqual([name, true]);
    }
  } finally {
    await native.shutdown();
  }
});

test("sesja dostaje wykaz całego rejestru bez parametrów, a pierwsze wywołanie doręcza definicję i wykonuje się od razu", async () => {
  const sessionDir = temporarySession();
  sessions.push(sessionDir);
  const channel = new MemoryChannel();
  const native = createNative({ env: { PATH: process.env["PATH"], HOME: sessionDir, TMPDIR: sessionDir, DANACO_SESSION: sessionDir }, cwd: sessionDir, channel });
  try {
    const start = native.executor.catalog();
    const listed = start.plugins.flatMap((plugin) => plugin.tools.map((tool) => tool.name)).sort();
    expect(listed).toEqual(native.registry.names());
    expect(start.plugins).toHaveLength(19);
    for (const tool of start.plugins.flatMap((plugin) => plugin.tools)) expect(tool.short.length).toBeLessThanOrEqual(500);
    expect(start.text).not.toContain("input_schema");
    expect(start.text).not.toContain('"properties"');
    const measure = native.executor.catalogMeasure();
    expect(measure.catalogChars).toBe(start.chars);
    expect(measure.ratio).toBeLessThan(0.1);
    const receipt = native.submit("Stat", { paths: [sessionDir] });
    expect(receipt.accepted).toBe(true);
    const result = await channel.result(receipt.id);
    expect(result.text).toContain("dir");
    const kinds = channel.events.filter((event) => event.id === receipt.id).map((event) => event.type);
    expect(kinds).toEqual(["definition", "result"]);
    const definition = channel.events.find((event) => event.type === "definition") as DefinitionEvent;
    expect(definition).toMatchObject({ tool: "Stat", plugin: "files", reason: "first_call", skill: true });
    expect(definition.text).toContain("## Zasady działania");
    const again = native.submit("Stat", { paths: [sessionDir] });
    await channel.result(again.id);
    expect(channel.events.filter((event) => event.type === "definition")).toHaveLength(1);
  } finally {
    await native.shutdown();
  }
});
