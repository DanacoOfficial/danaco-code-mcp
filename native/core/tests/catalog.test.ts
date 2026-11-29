// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterAll, afterEach, beforeEach, describe, expect, spyOn, test } from "bun:test";
import { cpSync, existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { SHORT_TARGET, ToolCatalog, fallbackShort, parseSkill, pluginOf, sentenceCount, skillName } from "../catalog.ts";
import type { LocatedTool } from "../checks.ts";
import { CATALOG_AREA } from "../definitions.ts";
import type { DefinitionEvent, DeliveryEvent } from "../delivery.ts";
import { Executor, HEADER, ToolError, defineCommandTool, defineTool, eventHeading, licenseText } from "../index.ts";
import type { ToolDefinition } from "../index.ts";
import { checkPlugins, generatePlugins, licenseReference, planPlugins, pluginVariables, readmeVariables, shortLengthProblems, shortProblems } from "../plugins.ts";
import { main as checkMain } from "../scripts/check.ts";
import { main as pluginsMain } from "../scripts/plugins.ts";
import { MemoryChannel, createHarness, temporarySession } from "../testing.ts";
import type { TestHarness } from "../testing.ts";

const BASE_LICENSE = "Licencja wzorcowa.\nWszelkie prawa zastrzeżone.\n";
const SHORT = "Zwraca metadane ścieżki bez czytania treści pliku. Użyj przed odczytem dużego pliku.";
const roots: string[] = [];
const harnesses: TestHarness[] = [];

const stat = defineTool<{ path: string }>({
  name: "Stat",
  description: "Zwraca metadane ścieżki. Drugie zdanie opisu z kodu.",
  sideEffects: "read",
  inputSchema: { type: "object", properties: { path: { type: "string", minLength: 1, description: "Ścieżka pliku. Domyślnie brak (wymagany)." } }, required: ["path"], additionalProperties: false },
  run: async (input) => ({ text: "stat " + input.path }),
});

const searchFile = defineTool<{ pattern: string }>({
  name: "SearchFile",
  description: "Wyszukuje pliki po nazwie.",
  sideEffects: "read",
  inputSchema: { type: "object", properties: { pattern: { type: "string", description: "Wzorzec nazwy. Domyślnie brak (wymagany)." } }, required: ["pattern"], additionalProperties: false },
  run: async (input) => ({ text: "szukam " + input.pattern }),
});

const work = defineCommandTool({
  name: "Work",
  description: "Zarządza zadaniami w tle.",
  sideEffects: "exec",
  defaultCommand: "list",
  commands: {
    list: { description: "wykaz zadań", sideEffects: "read", run: async () => ({ text: "brak zadań" }) },
    stop: { description: "zatrzymuje zadanie", operator: true, properties: { work_id: { type: "string", description: "Identyfikator zadania. Domyślnie brak (wymagany)." } }, required: ["work_id"], run: async () => ({ text: "zatrzymano" }) },
  },
});

const TOOLS: readonly ToolDefinition[] = [stat, searchFile, work];

function put(path: string, text: string): void {
  mkdirSync(dirname(path), { recursive: true });
  writeFileSync(path, text);
}

function locate(root: string, tools: readonly ToolDefinition[] = TOOLS): LocatedTool[] {
  return tools.map((tool) => ({ program: "files", directory: join(root, "files", tool.name === "Work" ? "work" : ""), tool }));
}

const README = [
  "# Program files",
  "",
  "Ustawienia Operatora (`DANACO_TOOLS_FILES_<NAZWA>`).",
  "",
  "| Zmienna | Znaczenie | Domyślnie |",
  "|---|---|---|",
  "| `READ_MAX_BYTES` | największy plik \\| odczyt | 10000000 |",
  "| `A_S`, `B_S` | limity czasu | 30, 60 |",
  "| `C_S`, `D_S` | wspólna wartość | wyłączone |",
  "| `DANACO_SESSION` | katalog sesji | brak |",
  "",
  "| Kolumna | Opis |",
  "|---|---|",
  "| `POMIJANA` | tabela bez kolumny wartości domyślnej |",
  "",
].join("\n");

/** Drzewo wzorcowe z licencją, README programu i wygenerowanymi pluginami trzech narzędzi. */
function tree(tools: readonly ToolDefinition[] = TOOLS): { root: string; plugins: string; located: LocatedTool[] } {
  const root = temporarySession("danaco-native-tree-");
  roots.push(root);
  put(join(root, "LICENSE"), BASE_LICENSE);
  put(join(root, "files", "README.md"), README);
  put(join(root, "files", "work", "README.md"), "| Zmienna | Domyślnie |\n|---|---|\n| `BEZ_PRZEDROSTKA` | 1 |\n| `DANACO_TOOLS_FILES_WORK_MAX` | 4 |\n");
  const located = locate(root, tools);
  generatePlugins(root, located);
  return { root, plugins: join(root, "plugins"), located };
}

function session(plugins: string, env: Record<string, string> = {}, definitions = true): TestHarness {
  const harness = createHarness(TOOLS, { program: "files", env, overrides: { plugins, definitions } });
  harnesses.push(harness);
  return harness;
}

function definitions(events: readonly DeliveryEvent[]): DefinitionEvent[] {
  return events.filter((event): event is DefinitionEvent => event.type === "definition");
}

function editJson(path: string, change: (value: Record<string, unknown>) => void): void {
  const value = JSON.parse(readFileSync(path, "utf8")) as Record<string, unknown>;
  change(value);
  writeFileSync(path, JSON.stringify(value, null, 2) + "\n");
}

interface SkillParts {
  front?: string;
  title?: string;
  sections?: Record<string, string>;
  order?: string[];
}

const SECTIONS: Record<string, string> = {
  "Do czego służy": "Zwraca metadane ścieżki.",
  "Kiedy używać, a kiedy innego narzędzia": "| Zadanie | Narzędzie |\n|---|---|\n| metadane | `Stat` |\n| wykaz plików | `SearchFile` |",
  "Polecenia i parametry": "Parametr `path` jest wymagany.",
  Przykłady: '```json\n{ "path": "/etc/hosts" }\n```\n\n```text\nstat /etc/hosts\n```\n\n```json\n{ "path": "/etc/hostname", "max_chars": 200 }\n```\n\n```text\nstat /etc/hostname\n```',
  "Zasady działania": "Wywołanie działa w tle, a do kontekstu trafia najwyżej 1000 znaków wyniku; pełny wynik leży w pliku sesji.",
  "Pułapki i typowe błędy": "- `ERR invalid_argument: path: wymagane` — brak ścieżki.",
  "Narzędzia powiązane": "- `SearchFile` — wykaz plików.",
};

function skillText(parts: SkillParts = {}): string {
  const front = parts.front ?? ["name: stat", 'description: "Metadane ścieżki. Używaj, gdy pada „czy plik istnieje” albo „ile waży”."', 'license: "' + licenseReference("files") + '"', "metadata:", "  tool: Stat", "  plugin: files", '  version: "1.1.0"'].join("\n");
  const sections = { ...SECTIONS, ...parts.sections };
  const body = (parts.order ?? Object.keys(sections)).map((heading) => "## " + heading + "\n\n" + (sections[heading] ?? "") + "\n").join("\n");
  return "---\n" + front + "\n---\n\n# " + (parts.title ?? "Stat — metadane") + "\n\n" + body;
}

/** Uzupełnia treść narzędzia Stat tak, aby kontrola treści nie zgłaszała dla niego braków. */
function complete(root: string, parts: SkillParts = {}): { toolFile: string; skillFile: string } {
  const directory = join(root, "plugins", "files", "tools", "Stat");
  const toolFile = join(directory, "tool.json");
  editJson(toolFile, (value) => Object.assign(value, { short: SHORT, related: ["SearchFile"] }));
  writeFileSync(join(directory, "SKILL.md"), skillText(parts));
  generatePlugins(root, locate(root));
  return { toolFile, skillFile: join(directory, "SKILL.md") };
}

function statGaps(root: string): string[] {
  return checkPlugins(root, locate(root)).content.filter((problem) => problem.startsWith("files/tools/Stat/"));
}

afterEach(async () => {
  for (const harness of harnesses.splice(0)) {
    await harness.executor.shutdown();
    harness.cleanup();
  }
});

afterAll(() => {
  for (const root of roots) rmSync(root, { recursive: true, force: true });
});

describe("wykaz startowy", () => {
  test("zawiera wszystkie narzędzia rejestru według pluginu i żadnych parametrów", () => {
    const { plugins } = tree();
    const start = session(plugins).executor.catalog();
    expect(start.plugins.map((plugin) => plugin.name)).toEqual(["files", "search"]);
    expect(start.plugins.flatMap((plugin) => plugin.tools.map((tool) => tool.name)).sort()).toEqual(["SearchFile", "Stat", "Work"]);
    expect(start.tools).toBe(3);
    expect(start.chars).toBe(start.text.length);
    for (const parameter of ["path", "pattern", "work_id", "max_chars", "action", "input_schema"]) expect(start.text).not.toContain(parameter);
    expect(Object.keys(start.plugins[0]?.tools[0] ?? {})).toEqual(["name", "short"]);
    expect(start.text).toContain('{"definition": true}');
    expect(start.text).toContain("- Stat: Zwraca metadane ścieżki.");
  });

  test("opis krótki pochodzi z pluginu, a jego brak zastępuje pierwsze zdanie opisu z kodu", () => {
    const { root, plugins } = tree();
    complete(root);
    const start = session(plugins).executor.catalog();
    expect(start.text).toContain("- Stat: " + SHORT);
    expect(start.text).toContain("[files] Pliki");
    expect(start.text).toContain("- SearchFile: Wyszukuje pliki po nazwie.");
    const bare = session(join(root, "brak-katalogu")).executor.catalog();
    expect(bare.text).toContain("[files] files");
    expect(fallbackShort("a".repeat(600))).toHaveLength(500);
    expect(fallbackShort("Bez kropki")).toBe("Bez kropki");
  });

  test("przydział do pluginu, nazwa skilla i liczenie zdań", () => {
    expect(pluginOf("SearchFile", "files")).toBe("search");
    expect(pluginOf("Programs3d", "programs")).toBe("programs");
    expect(pluginOf("Stat", "files")).toBe("files");
    expect(skillName("SearchContent")).toBe("search-content");
    expect(skillName("VmDesignStudioExec")).toBe("vm-design-studio-exec");
    expect(sentenceCount("Jedno zdanie, np. takie. Drugie zdanie z plikiem plugin.json!")).toBe(2);
    expect(planPlugins(locate("/x")).map((plan) => [plan.name, plan.kind, plan.family, plan.items.length])).toEqual([
      ["files", "program", null, 2],
      ["search", "family", "Search", 1],
    ]);
  });

  test("pomiar porównuje wykaz z pełnymi definicjami", () => {
    const { root, plugins } = tree();
    complete(root);
    const executor = session(plugins).executor;
    const measure = executor.catalogMeasure();
    expect(measure.tools).toBe(3);
    expect(measure.plugins).toBe(2);
    expect(measure.catalogChars).toBe(executor.catalog().chars);
    expect(measure.skillChars).toBeGreaterThan(0);
    expect(measure.fullChars).toBe(measure.wireChars + measure.skillChars);
    expect(measure.ratio).toBeCloseTo(measure.catalogChars / measure.fullChars, 3);
  });
});

describe("ładowanie definicji", () => {
  test("load zwraca schemat i skill z plików pluginu", () => {
    const { root, plugins } = tree();
    const executor = session(plugins).executor;
    const skeleton = executor.load("Stat");
    expect(skeleton.schemaSource).toBe("plugin");
    expect(Object.keys(skeleton.schema.input_schema.properties)).toEqual(["path", "max_chars"]);
    expect(skeleton.skill).toBeNull();
    expect(skeleton.essential).toBe("");
    complete(root);
    const loaded = executor.load("Stat");
    expect(loaded.plugin).toBe("files");
    expect(loaded.skill).toContain("## Przykłady");
    expect(loaded.skill).not.toContain("metadata:");
    expect(loaded.essential).toContain("## Zasady działania");
    expect(loaded.essential).not.toContain("## Przykłady");
    expect(loaded.skillPath).toBe(join(plugins, "files", "tools", "Stat", "SKILL.md"));
    expect(executor.load("Work").schema.commands?.entries["stop"]).toEqual({ description: "zatrzymuje zadanie", required: ["work_id"], parameters: ["work_id"] });
  });

  test("brak albo uszkodzenie pliku schematu zastępuje schemat z kodu, nieznane narzędzie jest błędem", () => {
    const { plugins } = tree();
    const executor = session(plugins).executor;
    writeFileSync(join(plugins, "files", "tools", "Stat", "schema.json"), "{ uszkodzony");
    expect(executor.load("Stat").schemaSource).toBe("code");
    writeFileSync(join(plugins, "files", "tools", "Stat", "schema.json"), JSON.stringify({ tool: "Inne" }));
    expect(executor.load("Stat").schema.tool).toBe("Stat");
    expect(() => executor.load("Nieznane")).toThrow(ToolError);
    expect(() => new ToolCatalog(session(plugins).registry, plugins).plugin("Nieznane")).toThrow("nie jest zarejestrowane");
    expect(() => executor.describe("Nieznane")).toThrow(ToolError);
  });

  test("nagłówek skilla bez YAML i sekcje w blokach kodu", () => {
    const plain = parseSkill("# Tytuł\n\n## A\n\n```bash\n## nie sekcja\n```\n\n## B\r\n\r\ntreść\n");
    expect(plain.front).toEqual({});
    expect(plain.title).toBe("Tytuł");
    expect(plain.sections.map((section) => section.heading)).toEqual(["A", "B"]);
    expect(plain.sections[0]?.body).toContain("## nie sekcja");
    const fronted = parseSkill('---\nname: x\ndescription: "a \\"b\\""\nmetadata:\n  tool: T\nlicense: L\n  wcięte: pomijane\nbez dwukropka\n---\nTreść bez sekcji');
    expect(fronted.front).toEqual({ name: "x", description: 'a "b"', license: "L" });
    expect(fronted.metadata).toEqual({ tool: "T" });
    expect(fronted.sections).toEqual([]);
  });
});

describe("pierwsze wywołanie", () => {
  let fixture: ReturnType<typeof tree>;
  beforeEach(() => {
    fixture = tree();
    complete(fixture.root);
  });

  test("ładuje schemat i skill raz i wykonuje się bez dodatkowej rundy", async () => {
    const harness = session(fixture.plugins);
    const first = harness.executor.submit("Stat", { path: "/etc/hosts" });
    expect(first.accepted).toBe(true);
    expect(first.definitionPath).toBe(join(harness.sessionDir, "native", CATALOG_AREA, "Stat.md"));
    expect(harness.channel.events).toHaveLength(0);
    expect((await harness.channel.result(first.id)).text).toBe("stat /etc/hosts");
    expect(harness.channel.events.map((event) => event.type)).toEqual(["definition", "result"]);
    const [event] = definitions(harness.channel.events);
    expect(event).toMatchObject({ id: first.id, tool: "Stat", plugin: "files", reason: "first_call", skill: true, command: null });
    expect(event?.text).toContain("pierwsze wywołanie w sesji; wywołanie " + first.id + " zostało przyjęte i jest wykonywane.");
    expect(event?.text).toContain('Schemat wejścia:\n{"type":"object","properties":{"path"');
    expect(event?.text).toContain("Skill, część zasadnicza:\n## Do czego służy");
    expect(event?.text).not.toContain("## Przykłady");
    expect(event?.text).toEndWith("Pełna definicja (schemat i cały skill): " + first.definitionPath);
    const full = readFileSync(first.definitionPath ?? "", "utf8");
    expect(full).toContain("## Przykłady");
    expect(full).toContain('"input_schema"');
    expect(event?.chars).toBe(full.length);
    expect(event?.omitted).toBe(full.length - (event?.text.length ?? 0));
    expect(eventHeading(event as DefinitionEvent)).toBe(first.id + " Stat [definicja]");
    const second = harness.executor.submit("Stat", { path: "/etc/hostname" });
    expect(second.definitionPath).toBeUndefined();
    await harness.channel.result(second.id);
    expect(definitions(harness.channel.events)).toHaveLength(1);
    expect(harness.executor.definitions()).toEqual(["Stat"]);
    expect(readFileSync(harness.executor.auditPath, "utf8")).toContain('"event":"definition"');
  });

  test("narzędzie z poleceniami dostaje wykaz poleceń, a szkielet skilla nie trafia do kontekstu", async () => {
    const harness = session(fixture.plugins);
    const receipt = harness.executor.submit("Work", {});
    await harness.channel.result(receipt.id);
    const [event] = definitions(harness.channel.events);
    expect(event?.command).toBe("list");
    expect(event?.skill).toBe(false);
    expect(event?.text).toContain("Polecenia (parametr action, domyślnie list):\n- list: wykaz zadań; wymagane: brak; parametry: brak\n- stop: zatrzymuje zadanie; wymagane: work_id; parametry: work_id");
    expect(event?.text).toContain("Skill: brak treści w pluginie.");
    expect(readFileSync(event?.definitionPath ?? "", "utf8")).toContain("Skill narzędzia nie ma jeszcze treści w pluginie files.");
  });

  test("błędne argumenty zwracają schemat z wykazem błędów i niczego nie wykonują", async () => {
    const harness = session(fixture.plugins);
    const rejected = harness.executor.submit("Stat", { sciezka: "/etc/hosts" });
    expect(rejected.accepted).toBe(false);
    expect(rejected.error?.code).toBe("invalid_argument");
    expect(rejected.text).toContain("Schemat narzędzia doręczono zdarzeniem definition; pełna definicja: " + rejected.definitionPath);
    const event = (await harness.channel.next((item) => item.type === "definition")) as DefinitionEvent;
    expect(event).toMatchObject({ reason: "invalid_arguments", tool: "Stat", skill: true });
    expect(event.id).toBe("definition-1");
    expect(event.text).toContain("wywołanie odrzucone, niczego nie wykonano.\nBłędy wywołania: ");
    expect(event.text).toContain("sciezka");
    expect(event.text).toContain('"required":["path"]');
    expect(harness.executor.works()).toHaveLength(0);
    const accepted = harness.executor.submit("Stat", { path: "/etc/hosts" });
    await harness.channel.result(accepted.id);
    const again = harness.executor.submit("Stat", {});
    expect(again.accepted).toBe(false);
    const events = definitions(harness.channel.events);
    await harness.channel.next((item) => item.type === "definition" && item.id === "definition-2");
    expect(definitions(harness.channel.events)).toHaveLength(events.length + 1);
    const repeated = definitions(harness.channel.events).at(-1);
    expect(repeated?.skill).toBe(false);
    expect(repeated?.text).not.toContain("Skill");
    expect(repeated?.text).toContain("Schemat wejścia:");
  });

  test("odrzucenia inne niż błąd argumentów nie doręczają definicji", async () => {
    const harness = session(fixture.plugins);
    expect(harness.executor.submit("Nieznane", { definition: true }).error?.code).toBe("unknown_tool");
    expect(harness.executor.submit("Work", { action: "stop", work_id: "work-1" }).error?.code).toBe("operator_required");
    await harness.channel.result(harness.executor.submit("SearchFile", { pattern: "*.ts" }).id);
    expect(definitions(harness.channel.events).map((event) => event.tool)).toEqual(["SearchFile"]);
  });

  test("jawna prośba zwraca definicję bez wykonania narzędzia", async () => {
    const harness = session(fixture.plugins);
    const receipt = harness.executor.submit("Stat", { definition: true });
    expect(receipt).toMatchObject({ accepted: true, id: "definition-1", tool: "Stat", command: null, text: "definition-1 (definicja narzędzia Stat, bez wykonania)" });
    const event = (await harness.channel.next((item) => item.type === "definition")) as DefinitionEvent;
    expect(event.reason).toBe("explicit");
    expect(event.text).toContain("definicja na żądanie, narzędzie nie zostało wykonane.");
    expect(harness.executor.works()).toHaveLength(0);
    await harness.channel.result(harness.executor.submit("Stat", { path: "/etc/hosts" }).id);
    expect(definitions(harness.channel.events)).toHaveLength(1);
    expect(harness.executor.describe("Stat").id).toBe("definition-2");
  });

  test("stan załadowania przetrwa ponowne uruchomienie i jest osobny dla zlecającego", async () => {
    const harness = session(fixture.plugins);
    await harness.channel.result(harness.executor.submit("Stat", { path: "/etc/hosts" }).id);
    await harness.executor.shutdown();
    const channel = new MemoryChannel();
    const restarted = new Executor({ registry: harness.registry, env: harness.env, cwd: harness.sessionDir, channel, plugins: fixture.plugins, definitions: true });
    expect(restarted.definitions()).toEqual(["Stat"]);
    await channel.result(restarted.submit("Stat", { path: "/etc/hostname" }).id);
    expect(definitions(channel.events)).toHaveLength(0);
    await channel.result(restarted.submit("SearchFile", { pattern: "a" }).id);
    expect(definitions(channel.events).map((event) => event.id)).toEqual(["work-3"]);
    await restarted.shutdown();
    const other = new Executor({ registry: harness.registry, env: harness.env, cwd: harness.sessionDir, channel: new MemoryChannel(), plugins: fixture.plugins, definitions: true, origin: "inna-rozmowa" });
    expect(other.definitions()).toEqual([]);
    await other.shutdown();
    writeFileSync(join(harness.sessionDir, "native", CATALOG_AREA, "loaded-session.json"), "{ uszkodzony");
    const repaired = new Executor({ registry: harness.registry, env: harness.env, cwd: harness.sessionDir, plugins: fixture.plugins, definitions: true });
    expect(repaired.definitions()).toEqual([]);
    writeFileSync(join(harness.sessionDir, "native", CATALOG_AREA, "loaded-session.json"), '"napis"');
    expect(new Executor({ registry: harness.registry, env: harness.env, cwd: harness.sessionDir, plugins: fixture.plugins }).definitions()).toEqual([]);
    await repaired.shutdown();
  });

  test("kompakcja zeruje stan i od razu doręcza wskazane definicje", async () => {
    const harness = session(fixture.plugins);
    await harness.channel.result(harness.executor.submit("Stat", { path: "/a" }).id);
    await harness.channel.result(harness.executor.submit("SearchFile", { pattern: "a" }).id);
    expect(harness.executor.compacted(["Stat", "Stat", "Nieznane"])).toEqual(["SearchFile", "Stat"]);
    const event = (await harness.channel.next((item) => item.type === "definition" && item.reason === "compaction")) as DefinitionEvent;
    expect(event.tool).toBe("Stat");
    expect(event.text).toContain("ponowne doręczenie po kompakcji kontekstu.");
    expect(harness.executor.definitions()).toEqual(["Stat"]);
    await harness.channel.result(harness.executor.submit("SearchFile", { pattern: "b" }).id);
    expect(definitions(harness.channel.events).filter((item) => item.tool === "SearchFile")).toHaveLength(2);
    expect(harness.executor.compacted()).toEqual(["SearchFile", "Stat"]);
    expect(harness.executor.definitions()).toEqual([]);
  });

  test("limity zdarzenia ucinają skill i całość, a pełna treść zostaje w pliku", async () => {
    const cut = session(fixture.plugins, { DANACO_TOOLS_CORE_DEFINITION_SKILL_LIMIT: "40" });
    const event = cut.executor.describe("Stat");
    expect(event.text).toContain("## Do czego służy\nZwraca metadane ścieżk\n[pominięto ");
    expect(event.text).toContain("pełny wynik: " + event.definitionPath);
    expect(event.text).toContain('"required":["path"]');
    const tight = session(fixture.plugins, { DANACO_TOOLS_CORE_DEFINITION_LIMIT: "200" });
    const short = tight.executor.describe("Stat");
    expect(short.text.startsWith("Definicja narzędzia Stat (plugin files)")).toBe(true);
    expect(short.text).toContain("[pominięto ");
    expect(short.omitted).toBeGreaterThan(0);
    expect(existsSync(short.definitionPath)).toBe(true);
  });

  test("wyłączenie przez integratora, Operatora, rolę i opcję wywołania", async () => {
    const off = session(fixture.plugins, {}, false);
    await off.channel.result(off.executor.submit("Stat", { path: "/a" }).id);
    expect(off.executor.submit("Stat", { definition: true }).error?.code).toBe("invalid_argument");
    expect(definitions(off.channel.events)).toHaveLength(0);
    const operator = session(fixture.plugins, { DANACO_TOOLS_CORE_DEFINITION_DELIVERY: "0" });
    await operator.channel.result(operator.executor.submit("Stat", { path: "/a" }).id);
    expect(definitions(operator.channel.events)).toHaveLength(0);
    const harness = session(fixture.plugins);
    await harness.channel.result(harness.executor.submit("Stat", { path: "/a" }, { role: "operator" }).id);
    await harness.channel.result(harness.executor.submit("Stat", { path: "/a" }, { definition: false }).id);
    expect(harness.executor.submit("Stat", {}, { definition: false }).definitionPath).toBeUndefined();
    expect(definitions(harness.channel.events)).toHaveLength(0);
    expect(harness.executor.definitions()).toEqual([]);
  });

  test("błąd zapisu w katalogu sesji nie przerywa wywołania", async () => {
    const harness = session(fixture.plugins);
    put(join(harness.sessionDir, "native", CATALOG_AREA, "Stat.md", "blokada"), "");
    const receipt = harness.executor.submit("Stat", { path: "/a" });
    expect(receipt.definitionPath).toBe("");
    expect((await harness.channel.result(receipt.id)).text).toBe("stat /a");
    rmSync(join(harness.sessionDir, "native", CATALOG_AREA), { recursive: true });
    writeFileSync(join(harness.sessionDir, "native", CATALOG_AREA), "plik zamiast katalogu");
    expect(harness.executor.describe("SearchFile").definitionPath).toBe("");
    expect(readFileSync(harness.executor.auditPath, "utf8")).toContain("definition_state_failed");
  });
});

describe("generator pluginów", () => {
  test("tworzy szkielety wszystkich pluginów i narzędzi, a powtórzenie niczego nie zmienia", () => {
    const { root, plugins, located } = tree();
    for (const file of ["plugin.json", "plugin.source.json", "LICENSE", "README.md", "tools/Stat/tool.json", "tools/Stat/schema.json", "tools/Stat/SKILL.md", "tools/Work/SKILL.md"]) expect(existsSync(join(plugins, "files", file))).toBe(true);
    expect(existsSync(join(plugins, "search", "tools", "SearchFile", "schema.json"))).toBe(true);
    expect(generatePlugins(root, located).written).toEqual([]);
    const manifest = JSON.parse(readFileSync(join(plugins, "files", "plugin.json"), "utf8")) as Record<string, unknown>;
    expect(manifest).toMatchObject({ name: "files", title: "Pliki", version: "1.1.0", kind: "program", family: null, programs: ["files"], license: "LICENSE" });
    expect((manifest["tools"] as Array<Record<string, unknown>>).map((tool) => [tool["name"], tool["short"], tool["commands"], tool["operator"]])).toEqual([
      ["Stat", "", [], false],
      ["Work", "", ["list", "stop"], false],
    ]);
    expect((manifest["skills"] as Array<Record<string, unknown>>)[0]).toMatchObject({ name: "stat", tool: "Stat", path: "tools/Stat/SKILL.md" });
    const tool = JSON.parse(readFileSync(join(plugins, "files", "tools", "Work", "tool.json"), "utf8")) as Record<string, unknown>;
    expect(tool).toMatchObject({ name: "Work", plugin: "files", short: "", program: { key: "files", directory: "files/work" }, side_effects: "exec", operator: false, related: [] });
    expect(tool["commands"]).toEqual([
      { name: "list", description: "wykaz zadań", side_effects: "read", operator: false },
      { name: "stop", description: "zatrzymuje zadanie", side_effects: "exec", operator: true },
    ]);
    expect(readFileSync(join(plugins, "files", "LICENSE"), "utf8")).toBe(licenseText(BASE_LICENSE, ["Stat", "Work"]));
    const skeleton = readFileSync(join(plugins, "files", "tools", "Work", "SKILL.md"), "utf8");
    expect(skeleton).toContain("name: work\n");
    expect(skeleton).toContain("### `stop`\n\nzatrzymuje zadanie\n\n| Parametr | Typ | Wymagany | Opis i wartość domyślna |");
    expect(skeleton).toContain("### `list`\n\nwykaz zadań\n\nBez parametrów.");
    expect(skeleton).toContain("Polecenie wybiera parametr `action` (domyślnie `list`).");
    expect(readFileSync(join(plugins, "files", "README.md"), "utf8")).toContain("| `Work` | `files` | `list`, `stop` | — |");
  });

  test("zachowuje treść pisaną ręcznie i odświeża pliki generowane po zmianie kodu", () => {
    const { root, plugins } = tree();
    const { skillFile, toolFile } = complete(root);
    const changed = defineTool({ ...stat, inputSchema: { type: "object", properties: { file_path: { type: ["string", "null"], description: "Ścieżka. Domyślnie brak." }, kind: { type: "string", enum: ["a", "b"], description: "Rodzaj. Domyślnie a." }, items: { type: "array", items: { type: "integer" }, description: "Lista. Domyślnie brak." }, any: { description: "Dowolna wartość. Domyślnie brak." } }, additionalProperties: false }, run: async () => ({ text: "" }) });
    const written = generatePlugins(root, locate(root, [changed, searchFile, work])).written.map((path) => path.slice(plugins.length + 1));
    expect(written).toEqual(["files/tools/Stat/schema.json"]);
    expect(readFileSync(skillFile, "utf8")).toBe(skillText());
    expect(JSON.parse(readFileSync(toolFile, "utf8"))).toMatchObject({ short: SHORT, related: ["SearchFile"] });
    expect(readFileSync(join(plugins, "files", "README.md"), "utf8")).toContain(SHORT);
    rmSync(skillFile);
    generatePlugins(root, locate(root, [changed, searchFile, work]));
    const skeleton = readFileSync(skillFile, "utf8");
    expect(skeleton).toContain("| `file_path` | string albo null | nie |");
    expect(skeleton).toContain("| `kind` | `a`, `b` | nie |");
    expect(skeleton).toContain("| `items` | array<integer> | nie |");
    expect(skeleton).toContain("| `any` | dowolny | nie |");
  });

  test("wykaz zmiennych powstaje z tabel README programów pluginu", () => {
    const { root, plugins } = tree();
    const manifest = JSON.parse(readFileSync(join(plugins, "files", "plugin.json"), "utf8")) as { variables: Array<Record<string, string>> };
    expect(manifest.variables.map((item) => [item["name"], item["default"]])).toEqual([
      ["DANACO_SESSION", "brak"],
      ["DANACO_TOOLS_FILES_A_S", "30"],
      ["DANACO_TOOLS_FILES_B_S", "60"],
      ["DANACO_TOOLS_FILES_C_S", "wyłączone"],
      ["DANACO_TOOLS_FILES_D_S", "wyłączone"],
      ["DANACO_TOOLS_FILES_READ_MAX_BYTES", "10000000"],
      ["DANACO_TOOLS_FILES_WORK_MAX", "4"],
    ]);
    expect(manifest.variables.find((item) => item["name"] === "DANACO_TOOLS_FILES_READ_MAX_BYTES")).toMatchObject({ description: "największy plik | odczyt", source: "files/README.md" });
    expect(readmeVariables(root, join(root, "brak"))).toEqual([]);
    expect(readFileSync(join(plugins, "files", "README.md"), "utf8")).toContain("| `DANACO_TOOLS_FILES_WORK_MAX` | 4 |");
    expect(readFileSync(join(plugins, "search", "README.md"), "utf8")).toContain("| **Zakres** | rodzina `Search` |");
  });

  test("plugin bez wpisu wzorcowego i bez README dostaje puste pola opisowe", () => {
    const root = temporarySession("danaco-native-tree-");
    roots.push(root);
    const located: LocatedTool[] = [{ program: "verify", directory: join(root, "verify"), tool: defineTool({ ...stat, name: "Report" }) }];
    generatePlugins(root, located);
    const readme = readFileSync(join(root, "plugins", "verify", "README.md"), "utf8");
    expect(readme).toContain("# Plugin verify\n");
    expect(readme).toContain("Opis pluginu nie został jeszcze uzupełniony");
    expect(readme).toContain("Programy pluginu nie deklarują zmiennych w tabelach README.");
    const report = checkPlugins(root, located);
    expect(report.structure).toContain("LICENSE: brak pliku licencji katalogu głównego");
    expect(report.content).toContain("verify/plugin.source.json: pusty tytuł pluginu");
    expect(report.content).toContain("verify/plugin.source.json: pusty opis pluginu");
  });
});

describe("kontrola pluginów", () => {
  test("świeżo wygenerowane szkielety nie mają rozjazdu, a braki treści są policzone", () => {
    const { root, located } = tree();
    const report = checkPlugins(root, located);
    expect(report.structure).toEqual([]);
    expect(report.plugins).toEqual([
      { name: "files", tools: 2 },
      { name: "search", tools: 1 },
    ]);
    expect(report.content).toHaveLength(10);
    expect(report.content).toContain("files/plugin.source.json: brak tabeli doboru narzędzia (pole selection)");
    expect(report.content).toContain("files/tools/Stat/tool.json: pusty opis krótki (pole short)");
    expect(report.content).toContain("files/tools/Stat/tool.json: puste pole related (narzędzia powiązane)");
    expect(report.content).toContain("files/tools/Stat/SKILL.md: skill zawiera znacznik szkieletu SZKIELET");
  });

  test("tabela doboru i zasady wspólne z plugin.source.json trafiają do README pluginu i są sprawdzane", () => {
    const { root, plugins } = tree();
    const source = join(plugins, "files", "plugin.source.json");
    const gaps = (): string[] => checkPlugins(root, locate(root)).content.filter((problem) => problem.startsWith("files/plugin.source.json"));
    expect(gaps()).toEqual(["files/plugin.source.json: brak tabeli doboru narzędzia (pole selection)"]);
    editJson(source, (value) => Object.assign(value, { selection: [{ task: "metadane ścieżki", tool: "Stat" }, { task: "zadania | w tle", tool: "Work, Brak3d" }, { task: "", tool: "Stat" }], rules: ["Każde wywołanie działa w tle.", " "] }));
    expect(gaps()).toEqual(["files/plugin.source.json: wiersz pola selection wymaga niepustych pól task i tool", "files/plugin.source.json: pusta pozycja pola rules", "files/plugin.source.json: pole selection wskazuje Brak3d, którego nie ma w rejestrze"]);
    editJson(source, (value) => Object.assign(value, { selection: [{ task: "metadane ścieżki", tool: "Stat" }, { task: "zadania | w tle", tool: "Work, Vm<Pula>Info" }], rules: ["Każde wywołanie działa w tle.", "Zakazane słowo silnik."] }));
    expect(gaps()).toEqual(["files/plugin.source.json: tekst zawiera zakazane słowo (silnik)"]);
    editJson(source, (value) => Object.assign(value, { rules: ["Każde wywołanie działa w tle."] }));
    expect(gaps()).toEqual([]);
    generatePlugins(root, locate(root));
    const readme = readFileSync(join(plugins, "files", "README.md"), "utf8");
    expect(readme).toContain("## Dobór narzędzia\n\n| Zadanie | Narzędzie |\n|---|---|\n| metadane ścieżki | Stat |\n| zadania \\| w tle | Work, Vm<Pula>Info |\n\n## Zasady wspólne\n\n1. Każde wywołanie działa w tle.\n\n## Narzędzia");
    expect(checkPlugins(root, locate(root)).structure).toEqual([]);
  });

  test("zmienne programu pochodzą także z tabel PROGRAM.md, a zapis power-shell nie jest słowem zakazanym", () => {
    const { root } = tree();
    put(join(root, "files", "PROGRAM.md"), "| Zmienna | Znaczenie | Domyślnie |\n|---|---|---|\n| `DANACO_TOOLS_FILES_FROM_PROGRAM` | zmienna z opisu programu | `7` |\n");
    const variables = planPlugins(locate(root)).flatMap((plan) => (plan.name === "files" ? pluginVariables(root, plan) : []));
    expect(variables.find((item) => item.name === "DANACO_TOOLS_FILES_FROM_PROGRAM")).toMatchObject({ default: "7", source: "files/PROGRAM.md" });
    complete(root, { sections: { "Do czego służy": "Zwraca metadane ścieżki; zapis power-shell jest nazwą skilla narzędzia PowerShell." } });
    expect(statGaps(root)).toEqual([]);
    complete(root, { sections: { "Do czego służy": "Zwraca metadane ścieżki przez shell." } });
    expect(statGaps(root)).toEqual(["files/tools/Stat/SKILL.md: opis zawiera zakazane słowo (Shell albo Job)"]);
  });

  test("uzupełnione narzędzie nie ma braków treści", () => {
    const { root } = tree();
    complete(root);
    expect(statGaps(root)).toEqual([]);
    expect(checkPlugins(root, locate(root)).structure).toEqual([]);
  });

  test("pole spoza standardu w plugin.source.json jest brakiem treści", () => {
    const { root, plugins } = tree();
    complete(root);
    const added = "files/plugin.source.json: pole _danaco spoza standardu";
    expect(checkPlugins(root, locate(root)).content).not.toContain(added);
    editJson(join(plugins, "files", "plugin.source.json"), (value) => Object.assign(value, { _danaco: { agent: "dopisek hooka" } }));
    expect(checkPlugins(root, locate(root)).content).toContain(added);
  });

  test("wykrywa każdy rodzaj rozjazdu z kodem i układem", () => {
    const { root, plugins, located } = tree();
    const structure = (): string[] => checkPlugins(root, located).structure;
    rmSync(join(plugins, "files", "tools", "Stat", "schema.json"));
    expect(structure()).toEqual(["files/tools/Stat/schema.json: brak pliku generowanego"]);
    writeFileSync(join(plugins, "files", "tools", "Stat", "schema.json"), "{}\n");
    expect(structure()).toEqual(["files/tools/Stat/schema.json: plik niezgodny z kodem albo z polami spoza standardu; uruchom generator"]);
    generatePlugins(root, located);
    editJson(join(plugins, "files", "plugin.json"), (value) => Object.assign(value, { title: "Inny" }));
    expect(structure()).toEqual(["files/plugin.json: plik niezgodny z kodem albo z polami spoza standardu; uruchom generator"]);
    generatePlugins(root, located);
    rmSync(join(plugins, "files", "LICENSE"));
    rmSync(join(plugins, "files", "tools", "Work", "SKILL.md"));
    expect(structure()).toEqual(["files/LICENSE: brak pliku generowanego", "files/tools/Work/SKILL.md: brak pliku"]);
    generatePlugins(root, located);
    editJson(join(plugins, "files", "tools", "Stat", "tool.json"), (value) => Object.assign(value, { _danaco: "dopisek" }));
    expect(structure()).toEqual(["files/tools/Stat/tool.json: plik niezgodny z kodem albo z polami spoza standardu; uruchom generator"]);
    expect(statGaps(root)).toContain("files/tools/Stat/tool.json: pole _danaco spoza standardu");
    generatePlugins(root, located);
    editJson(join(plugins, "files", "plugin.source.json"), (value) => Object.assign(value, { version: "1.1" }));
    expect(structure().filter((problem) => problem.includes("Semantic"))).toEqual(["files/plugin.source.json: wersja 1.1 nie jest zgodna z Semantic Versioning"]);
    editJson(join(plugins, "files", "plugin.source.json"), (value) => Object.assign(value, { version: "1.1.0" }));
    generatePlugins(root, located);
    mkdirSync(join(plugins, "obcy", "tools", "Report"), { recursive: true });
    mkdirSync(join(plugins, "files", "tools", "Usuniete"));
    cpSync(join(plugins, "files", "tools", "Stat"), join(plugins, "search", "tools", "Stat"), { recursive: true });
    expect(structure()).toEqual([
      "files/tools/Usuniete: narzędzie spoza rejestru albo spoza tego pluginu",
      "search/tools/Stat: narzędzie spoza rejestru albo spoza tego pluginu",
      "obcy: plugin bez narzędzi rejestru",
      "Stat: narzędzie należy do 2 pluginów (files, search), wymagany dokładnie jeden",
    ]);
    const reserved = defineTool({ ...stat, name: "Read", inputSchema: { type: "object", properties: { definition: { type: "boolean", description: "Pole zastrzeżone. Domyślnie false." } } } });
    const problems = checkPlugins(root, [...located, { program: "files", directory: join(root, "files"), tool: reserved }]).structure;
    expect(problems).toContain("Read: narzędzie należy do 0 pluginów (brak), wymagany dokładnie jeden");
    expect(problems).toContain("Read: parametr definition jest zastrzeżony dla prośby o definicję narzędzia");
  });

  test("wykrywa każdy rodzaj braku opisu krótkiego i pól narzędzia", () => {
    const subject = "x";
    expect(shortProblems(subject, "  ")).toEqual(["x: pusty opis krótki (pole short)"]);
    expect(shortProblems(subject, SHORT)).toEqual([]);
    expect(shortProblems(subject, "Za krótki.")).toEqual(["x: opis krótki krótszy niż 40 znaków nie mówi, co narzędzie robi i kiedy go użyć"]);
    expect(shortProblems(subject, "Opis " + "a".repeat(500) + ".")).toEqual([]);
    expect(shortProblems(subject, "Pierwsze zdanie opisu. Drugie zdanie opisu. Trzecie zdanie opisu. Czwarte zdanie opisu.")).toEqual(["x: opis krótki musi mieć jedno–trzy zdania zakończone kropką (jest 4)"]);
    expect(shortProblems(subject, "Opis bez kropki na końcu, lecz dostatecznie długi")[0]).toContain("zakończone kropką (jest 1)");
    expect(shortProblems(subject, "Pierwszy wiersz opisu narzędzia.\nDrugi wiersz opisu narzędzia.")).toContain("x: opis krótki musi być jednym wierszem");
    expect(shortProblems(subject, "SZKIELET: opis do uzupełnienia przez autora narzędzia.")).toContain("x: opis krótki zawiera znacznik szkieletu");
    expect(shortProblems(subject, "Uruchamia Job w tle i zwraca wynik polecenia Shell do kontekstu.")).toContain("x: opis zawiera zakazane słowo (Shell albo Job)");
    expect(shortProblems(subject, "Narzędzie Danaco zwraca stan, a silnik wykonuje resztę pracy.")).toEqual(["x: opis zawiera zakazane słowo (Danaco)", "x: tekst zawiera zakazane słowo (silnik)"]);
    const { root } = tree();
    const { toolFile } = complete(root);
    editJson(toolFile, (value) => Object.assign(value, { related: ["Stat", "Nieznane"] }));
    generatePlugins(root, locate(root));
    expect(statGaps(root)).toEqual([
      "files/tools/Stat/tool.json: related wskazuje Stat, które nie jest innym narzędziem rejestru",
      "files/tools/Stat/tool.json: related wskazuje Nieznane, które nie jest innym narzędziem rejestru",
      "files/tools/Stat/SKILL.md: sekcja „Narzędzia powiązane” nie opisuje narzędzia `Stat`",
      "files/tools/Stat/SKILL.md: sekcja „Narzędzia powiązane” nie opisuje narzędzia `Nieznane`",
    ]);
  });

  test("opis krótki dłuższy niż cel 350 znaków trafia do naruszenia limits, a nie do braków treści", () => {
    expect(SHORT_TARGET).toBe(350);
    expect(shortLengthProblems("x", "  " + "a".repeat(350) + "  ")).toEqual([]);
    expect(shortLengthProblems("x", "a".repeat(351))).toEqual(["x: opis krótki ma 351 znaków, cel 350, limit twardy 500"]);
    const { root } = tree();
    const { toolFile } = complete(root);
    expect(checkPlugins(root, locate(root)).limits).toEqual([]);
    const long = SHORT.slice(0, -1) + " " + "a".repeat(351 - SHORT.length - 1) + ".";
    editJson(toolFile, (value) => Object.assign(value, { short: long }));
    generatePlugins(root, locate(root));
    const report = checkPlugins(root, locate(root));
    expect(long).toHaveLength(351);
    expect(report.limits).toEqual(["files/tools/Stat/tool.json: opis krótki ma 351 znaków, cel 350, limit twardy 500"]);
    expect(report.content.filter((problem) => problem.startsWith("files/tools/Stat/tool.json"))).toEqual([]);
  });

  test("wykrywa każdy rodzaj braku skilla", () => {
    const { root } = tree();
    const gaps = (parts: SkillParts): string[] => {
      complete(root, parts);
      return statGaps(root).map((problem) => problem.replace("files/tools/Stat/SKILL.md: ", ""));
    };
    const front = (lines: string[]): string => lines.join("\n");
    expect(gaps({ front: front(["name: inny", "description: \"Bez fraz.\"", "license: \"Inna\"", "metadata:", "  tool: Read", "  plugin: files", '  version: "2.0.0"']), title: "Inny tytuł" })).toEqual([
      "pole name nagłówka musi mieć wartość stat",
      "pole description wymaga co najmniej dwóch fraz wyzwalających w cudzysłowach „…”",
      "pole license musi mieć wartość „Plik LICENSE pluginu files”",
      "metadata.tool i metadata.plugin muszą wskazywać Stat i files",
      "metadata.version musi być wersją pluginu 1.1.0",
      "tytuł pierwszego poziomu musi zaczynać się nazwą Stat",
    ]);
    expect(gaps({ front: "name: stat" })).toContain("pole description nagłówka puste albo dłuższe niż 1024 znaków");
    expect(gaps({ order: Object.keys(SECTIONS).filter((heading) => heading !== "Przykłady") })).toEqual(["brak sekcji „Przykłady”", "sekcja „Przykłady” wymaga co najmniej dwóch bloków json z wejściem wywołania (jest 0)", "sekcja „Przykłady” wymaga co najmniej dwóch bloków wyniku (jest 0)"]);
    expect(gaps({ sections: { "Do czego służy": "<!-- tylko komentarz -->" } })).toEqual(["pusta sekcja „Do czego służy”"]);
    expect(gaps({ order: ["Zasady działania", ...Object.keys(SECTIONS).filter((heading) => heading !== "Zasady działania")] })).toEqual(["sekcja „Zasady działania” poza wymaganą kolejnością"]);
    expect(gaps({ sections: { "Kiedy używać, a kiedy innego narzędzia": "Bez tabeli." } })).toEqual(["sekcja „Kiedy używać, a kiedy innego narzędzia” wymaga tabeli"]);
    expect(gaps({ sections: { "Polecenia i parametry": "Opis bez nazw." } })).toEqual(["sekcja „Polecenia i parametry” nie opisuje parametru wymaganego `path`"]);
    expect(gaps({ sections: { Przykłady: '```json\n{ "path": 5 }\n```\n\n```text\nwynik\n```\n\n```json\nnie json\n```' } })).toEqual([
      "sekcja „Przykłady” wymaga co najmniej dwóch bloków wyniku (jest 1)",
      "przykład 1 nie jest poprawnym wywołaniem: path: oczekiwano string, otrzymano number",
      expect.stringContaining("przykład 2 nie jest poprawnym wywołaniem: "),
    ]);
    expect(gaps({ sections: { "Zasady działania": "Zasady bez wymaganych pojęć." } })).toEqual(["sekcja „Zasady działania” musi opisać pracę w tle i limit 1000 znaków wyniku z plikiem pełnego wyniku"]);
    expect(gaps({ sections: { "Pułapki i typowe błędy": "Błędy bez kodów." } })).toEqual(["sekcja „Pułapki i typowe błędy” wymaga co najmniej jednego kodu błędu w odwrotnych apostrofach"]);
    expect(gaps({ sections: { "Narzędzia powiązane": "Brak nazw." } })).toEqual(["sekcja „Narzędzia powiązane” nie opisuje narzędzia `SearchFile`"]);
    expect(gaps({ sections: { "Do czego służy": "Zwraca metadane, a silnik robi resztę przez Shell." } })).toEqual(["opis zawiera zakazane słowo (Shell albo Job)", "tekst zawiera zakazane słowo (silnik)"]);
    expect(gaps({ sections: { "Zasady działania": "Praca w tle, limit 1000 znaków. " + "x".repeat(3000) } })[0]).toContain("część zasadnicza (Do czego służy, Zasady działania, Pułapki i typowe błędy) ma ");
    expect(gaps({ sections: { "Do czego służy": "Treść.\n\n<!-- Danaco Agent [x] -->" } })).toEqual(["plik zawiera dopisek hooka zapisu (komentarz HTML); usuń cały wiersz"]);
  });

  test("skill narzędzia z poleceniami wymaga opisu każdego polecenia", () => {
    const { root, plugins } = tree();
    const directory = join(plugins, "files", "tools", "Work");
    const front = ["name: work", 'description: "Zadania w tle. Używaj, gdy pada „co działa” albo „zatrzymaj zadanie”."', 'license: "' + licenseReference("files") + '"', "metadata:", "  tool: Work", "  plugin: files", '  version: "1.1.0"'].join("\n");
    const examples = '```json\n{}\n```\n\n```text\nbrak zadań\n```\n\n```json\n{ "action": "stop", "work_id": "work-1" }\n```\n\n```text\nzatrzymano\n```';
    writeFileSync(join(directory, "SKILL.md"), skillText({ front, title: "Work", sections: { "Polecenia i parametry": "Polecenie `list` zwraca wykaz.", Przykłady: examples, "Narzędzia powiązane": "Brak." } }));
    const gaps = checkPlugins(root, locate(root)).content.filter((problem) => problem.startsWith("files/tools/Work/SKILL.md"));
    expect(gaps).toEqual(["files/tools/Work/SKILL.md: sekcja „Polecenia i parametry” nie opisuje polecenia `stop`"]);
  });
});

describe("skrypty generatora i kontroli", () => {
  function scriptTree(): string {
    const root = temporarySession("danaco-native-tree-");
    roots.push(root);
    const module = (name: string): string => HEADER + 'export const tools = [{ name: "' + name + '", description: "Opis narzędzia.", sideEffects: "read", inputSchema: { type: "object", properties: {} }, run: async () => ({ text: "" }) }];\n';
    put(join(root, "LICENSE"), BASE_LICENSE);
    for (const [directory, name] of [["files", "Read"], ["files/edit", "Edit"]] as const) {
      put(join(root, directory, "index.ts"), module(name));
      put(join(root, directory, "PROGRAM.md"), "| `" + name + "` | `LICENSE` |\n");
      put(join(root, directory, "LICENSE"), licenseText(BASE_LICENSE, [name]));
    }
    return root;
  }

  test("generator, kontrola, pomiar i wykaz z wiersza poleceń", async () => {
    const root = scriptTree();
    const errors = spyOn(console, "error").mockImplementation(() => undefined);
    const output = spyOn(console, "log").mockImplementation(() => undefined);
    try {
      expect(await pluginsMain(["check", "--root", root])).toBe(1);
      expect(await pluginsMain(["--root", root])).toBe(0);
      expect(output.mock.calls.map((call) => String(call[0]))).toContain("plugins/files/tools/Read/schema.json");
      expect(errors.mock.calls.at(-1)?.[0]).toBe("OK: 1 pluginów, 2 narzędzi, zapisano 10 plików (files 2)");
      expect(await pluginsMain(["generate", "--json", "--root", root])).toBe(0);
      expect(JSON.parse(String(output.mock.calls.at(-1)?.[0]))).toEqual({ written: [], plugins: [{ name: "files", tools: 2 }] });
      expect(await pluginsMain(["--check", "--root", root])).toBe(0);
      expect(errors.mock.calls.at(-1)?.[0]).toBe("OK (plugins): 1 pluginów, rozjazd z kodem: 0, opisy krótkie ponad 350 znaków: 0, braki treści: 7");
      expect(await pluginsMain(["check", "--strict", "--json", "--root", root])).toBe(1);
      expect(errors.mock.calls.at(-1)?.[0]).toBe("NARUSZENIA (plugins): 1 pluginów, rozjazd z kodem: 0, opisy krótkie ponad 350 znaków: 0, braki treści: 7 (tryb ścisły)");
      expect(await pluginsMain(["measure", "--root", root])).toBe(0);
      expect(output.mock.calls.map((call) => String(call[0]))).toContain("narzędzia: 2 w 1 pluginach");
      expect(await pluginsMain(["measure", "--json", "--root", root])).toBe(0);
      expect(JSON.parse(String(output.mock.calls.at(-1)?.[0]))).toMatchObject({ tools: 2, plugins: 1, skillChars: 0 });
      expect(await pluginsMain(["catalog", "--root", root])).toBe(0);
      expect(String(output.mock.calls.at(-1)?.[0])).toContain("- Read: Opis narzędzia.");
      expect(await pluginsMain(["--nieznane"])).toBe(2);
      expect(await checkMain(["all", "--root", root])).toBe(1);
      expect(String(errors.mock.calls.at(-1)?.[0])).toContain("plugins (treść): files/tools/Edit/tool.json: pusty opis krótki (pole short)");
      expect(await checkMain(["plugins", "--root", root])).toBe(1);
      expect(String(errors.mock.calls.at(-1)?.[0])).toContain("plugins (treść): files/tools/Edit/tool.json: pusty opis krótki (pole short)");
      expect(await checkMain(["all", "--strict", "--root", root])).toBe(1);
      expect(await checkMain(["names", "--strict", "--root", root])).toBe(0);
      rmSync(join(root, "plugins", "files", "tools", "Read", "schema.json"));
      expect(await checkMain(["plugins", "--root", root])).toBe(1);
      expect(String(errors.mock.calls.at(-1)?.[0])).toContain("plugins: files/tools/Read/schema.json: brak pliku generowanego");
      put(join(root, "web", "index.ts"), HEADER + "export const tools = 5;\n");
      expect(await pluginsMain(["check", "--root", root])).toBe(1);
      expect(String(errors.mock.calls.at(-1)?.[0])).toContain("eksport tools nie jest tablicą definicji");
    } finally {
      errors.mockRestore();
      output.mockRestore();
    }
  });

  test("opis krótki ponad cel długości kończy kontrolę kodem 1 także bez trybu ścisłego", async () => {
    const root = scriptTree();
    const errors = spyOn(console, "error").mockImplementation(() => undefined);
    const output = spyOn(console, "log").mockImplementation(() => undefined);
    try {
      expect(await pluginsMain(["--root", root])).toBe(0);
      expect(await pluginsMain(["--check", "--root", root])).toBe(0);
      const long = ("Czyta plik tekstowy i zwraca jego treść " + "a".repeat(400)).slice(0, SHORT_TARGET) + ".";
      editJson(join(root, "plugins", "files", "tools", "Read", "tool.json"), (value) => Object.assign(value, { short: long }));
      expect(await pluginsMain(["--root", root])).toBe(0);
      expect(await pluginsMain(["--check", "--root", root])).toBe(1);
      expect(String(errors.mock.calls.at(-2)?.[0])).toContain("plugins (długość): files/tools/Read/tool.json: opis krótki ma 351 znaków, cel 350, limit twardy 500");
      expect(String(errors.mock.calls.at(-1)?.[0])).toStartWith("NARUSZENIA (plugins): 1 pluginów, rozjazd z kodem: 0, opisy krótkie ponad 350 znaków: 1, braki treści: ");
      expect(await checkMain(["plugins", "--root", root])).toBe(1);
      expect(String(errors.mock.calls.at(-1)?.[0])).toContain("plugins (długość): files/tools/Read/tool.json: opis krótki ma 351 znaków");
    } finally {
      errors.mockRestore();
      output.mockRestore();
    }
  });
});
