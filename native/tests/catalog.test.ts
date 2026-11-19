// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterAll, expect, test } from "bun:test";
import { rmSync } from "node:fs";
import { resolve } from "node:path";
import { discoverTools } from "../core/index.ts";
import type { DefinitionEvent } from "../core/index.ts";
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
  expect(report.plugins.reduce((sum, plugin) => sum + plugin.tools, 0)).toBe(discovery.located.length);
  expect(report.content.filter((problem) => problem.startsWith("files/tools/Stat/"))).toEqual([]);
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
