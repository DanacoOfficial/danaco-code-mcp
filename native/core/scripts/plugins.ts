#!/usr/bin/env bun
// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { join, relative, resolve } from "node:path";
import { PLUGINS_DIRECTORY, SHORT_TARGET, ToolCatalog } from "../catalog.ts";
import { discoverTools } from "../checks.ts";
import type { LocatedTool } from "../checks.ts";
import { checkPlugins, generatePlugins } from "../plugins.ts";
import { ToolRegistry } from "../registry.ts";

const ACTIONS = ["generate", "check", "measure", "catalog"] as const;
type Action = (typeof ACTIONS)[number];

interface Arguments {
  action: Action;
  root: string;
  strict: boolean;
  json: boolean;
}

const USAGE = "Użycie: bun native/core/scripts/plugins.ts [generate|check|measure|catalog] [--check] [--strict] [--json] [--root <katalog native>]";

function parseArguments(argv: string[]): Arguments | null {
  const parsed: Arguments = { action: "generate", root: resolve(import.meta.dir, "..", ".."), strict: false, json: false };
  for (let index = 0; index < argv.length; index += 1) {
    const item = argv[index] ?? "";
    if ((ACTIONS as readonly string[]).includes(item)) parsed.action = item as Action;
    else if (item === "--check") parsed.action = "check";
    else if (item === "--strict") parsed.strict = true;
    else if (item === "--json") parsed.json = true;
    else if (item === "--root") parsed.root = resolve(argv[(index += 1)] ?? ".");
    else return null;
  }
  return parsed;
}

function registryOf(located: readonly LocatedTool[]): ToolRegistry {
  const registry = new ToolRegistry();
  for (const item of located) registry.register(item.program, item.tool);
  return registry;
}

function generate(options: Arguments, located: readonly LocatedTool[]): number {
  const outcome = generatePlugins(options.root, located);
  if (options.json) console.log(JSON.stringify(outcome));
  else for (const path of outcome.written) console.log(relative(options.root, path));
  const tools = outcome.plugins.reduce((sum, plugin) => sum + plugin.tools, 0);
  console.error("OK: " + outcome.plugins.length + " pluginów, " + tools + " narzędzi, zapisano " + outcome.written.length + " plików (" + outcome.plugins.map((plugin) => plugin.name + " " + plugin.tools).join(", ") + ")");
  return 0;
}

/** Rozjazd z kodem i opis krótki ponad cel długości kończą kontrolę kodem 1; braki treści tylko w trybie ścisłym. */
function check(options: Arguments, located: readonly LocatedTool[]): number {
  const report = checkPlugins(options.root, located);
  if (options.json) console.log(JSON.stringify(report));
  const lines = [...report.structure.map((problem) => "plugins: " + problem), ...report.limits.map((problem) => "plugins (długość): " + problem), ...report.content.map((problem) => "plugins (treść): " + problem)];
  if (lines.length > 0) console.error(lines.join("\n"));
  const failed = report.structure.length > 0 || report.limits.length > 0 || (options.strict && report.content.length > 0);
  console.error((failed ? "NARUSZENIA" : "OK") + " (plugins): " + report.plugins.length + " pluginów, rozjazd z kodem: " + report.structure.length + ", opisy krótkie ponad " + SHORT_TARGET + " znaków: " + report.limits.length + ", braki treści: " + report.content.length + (options.strict ? " (tryb ścisły)" : ""));
  return failed ? 1 : 0;
}

function measure(options: Arguments, located: readonly LocatedTool[]): number {
  const catalog = new ToolCatalog(registryOf(located), join(options.root, PLUGINS_DIRECTORY));
  const result = catalog.measure();
  if (options.json) console.log(JSON.stringify(result));
  else {
    console.log("narzędzia: " + result.tools + " w " + result.plugins + " pluginach");
    console.log("wykaz startowy: " + result.catalogChars + " zn.");
    console.log("pełne definicje (nazwa, opis, schemat): " + result.wireChars + " zn.");
    console.log("skille: " + result.skillChars + " zn.");
    console.log("wykaz wobec pełnych definicji ze skillami: " + (result.ratio * 100).toFixed(2) + "%");
  }
  return 0;
}

/** Kod wyjścia 0 oznacza brak naruszeń, 1 naruszenia (stderr), 2 błędne użycie. */
async function main(argv: string[]): Promise<number> {
  const options = parseArguments(argv);
  if (options === null) {
    console.error(USAGE);
    return 2;
  }
  const discovery = await discoverTools(options.root);
  if (discovery.problems.length > 0) {
    console.error(discovery.problems.join("\n"));
    return 1;
  }
  if (options.action === "generate") return generate(options, discovery.located);
  if (options.action === "check") return check(options, discovery.located);
  if (options.action === "measure") return measure(options, discovery.located);
  console.log(new ToolCatalog(registryOf(discovery.located), join(options.root, PLUGINS_DIRECTORY)).catalog().text);
  return 0;
}

if (import.meta.main) process.exit(await main(process.argv.slice(2)));

export { main };
