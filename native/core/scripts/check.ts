#!/usr/bin/env bun
// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { resolve } from "node:path";
import { checkAll, writeLicenses } from "../checks.ts";
import type { LocatedTool } from "../checks.ts";
import { checkPlugins } from "../plugins.ts";

const KINDS = ["names", "headers", "licenses", "plugins"] as const;
type Kind = (typeof KINDS)[number];

interface Arguments {
  kinds: Kind[];
  root: string;
  list: boolean;
  json: boolean;
  write: boolean;
  strict: boolean;
}

const USAGE = "Użycie: bun native/core/scripts/check.ts [all|names|headers|licenses|plugins] [--root <katalog native>] [--list] [--json] [--write-licenses] [--strict]";

function parseArguments(argv: string[]): Arguments | null {
  const parsed: Arguments = { kinds: [...KINDS], root: resolve(import.meta.dir, "..", ".."), list: false, json: false, write: false, strict: false };
  for (let index = 0; index < argv.length; index += 1) {
    const item = argv[index] ?? "";
    if (item === "all") parsed.kinds = [...KINDS];
    else if ((KINDS as readonly string[]).includes(item)) parsed.kinds = [item as Kind];
    else if (item === "--root") parsed.root = resolve(argv[(index += 1)] ?? ".");
    else if (item === "--list") parsed.list = true;
    else if (item === "--json") parsed.json = true;
    else if (item === "--write-licenses") parsed.write = true;
    else if (item === "--strict") parsed.strict = true;
    else return null;
  }
  return parsed;
}

/**
 * Kontrola pluginów działa zawsze w trybie ścisłym: naruszeniem jest rozjazd z kodem, opis krótki ponad cel długości
 * oraz każdy brak treści (opis krótki, skill, pola opisowe pluginu). Flaga `--strict` jest przyjmowana dla zgodności i niczego nie zmienia.
 */
function pluginLines(options: Arguments, located: readonly LocatedTool[]): { structure: string[]; failing: string[] } {
  if (!options.kinds.includes("plugins")) return { structure: [], failing: [] };
  const report = checkPlugins(options.root, located);
  return { structure: report.structure, failing: [...report.limits.map((problem) => "plugins (długość): " + problem), ...report.content.map((problem) => "plugins (treść): " + problem)] };
}

/** Kod wyjścia 0 oznacza brak naruszeń, 1 naruszenia (wypisane na stderr), 2 błędne użycie. */
async function main(argv: string[]): Promise<number> {
  const options = parseArguments(argv);
  if (options === null) {
    console.error(USAGE);
    return 2;
  }
  let report = await checkAll(options.root);
  if (options.write) {
    writeLicenses(options.root, report.discovery.located);
    report = await checkAll(options.root);
  }
  const located = report.discovery.located;
  if (options.json) console.log(JSON.stringify(located.map((item) => ({ program: item.program, tool: item.tool.name, directory: item.directory }))));
  else if (options.list) for (const item of located) console.log(item.program + "\t" + item.tool.name);
  const plugins = pluginLines(options, located);
  const sources = { names: report.names, headers: report.headers, licenses: report.licenses, plugins: plugins.structure };
  const problems = [...options.kinds.flatMap((kind) => sources[kind].map((problem) => kind + ": " + problem)), ...plugins.failing];
  if (problems.length > 0) {
    console.error(problems.join("\n"));
    return 1;
  }
  const programs = new Set(located.map((item) => item.program)).size;
  console.error("OK (" + options.kinds.join(", ") + "): " + located.length + " narzędzi w " + programs + " programach");
  return 0;
}

if (import.meta.main) process.exit(await main(process.argv.slice(2)));

export { main };
