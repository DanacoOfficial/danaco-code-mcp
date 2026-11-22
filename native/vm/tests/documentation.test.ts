// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { expect, test } from "bun:test";
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { DEFAULTS, ESSENTIAL_SECTIONS, SHORT_LIMIT, essentialSkill, parseSkill, validateCall } from "../../core/index.ts";
import { FORMS } from "../backend.ts";
import type { VmForm } from "../backend.ts";
import { CLOUD, ENVIRONMENT, environmentPrefix } from "../cloud/settings.ts";
import { tools } from "../index.ts";
import { ANDROID } from "../local/android-settings.ts";
import { LINUX } from "../local/linux-settings.ts";
import { CATALOG, LOCAL } from "../local/settings.ts";
import { STUDIO } from "../local/studio-settings.ts";
import { VNC } from "../local/vnc.ts";
import { WINDOWS } from "../local/windows-settings.ts";
import { OPERATIONS, POOLS, toolName } from "../names.ts";
import type { Pool } from "../names.ts";
import { COMMON, NUMBERS } from "../settings.ts";

const GUIDES = join(import.meta.dir, "..", "guides");
const PLUGIN_TOOLS = join(import.meta.dir, "..", "..", "plugins", "vm", "tools");
const CHAPTERS = ["## 1. Przeznaczenie", "## 2. Parametry", "## 3. Zachowanie", "## 4. Pliki i formaty", "## 5. Polecenia", "## 6. Kryteria odbioru"];
/** Słowa zakazane w tekstach Code CLI i zwroty spoza standardu dokumentacji technicznej. */
const BANNED = /wtyczk|piaskownic|atrap|ponieważ|gdyż|dzięki temu|w celu|z uwagi na|z powodu|dlatego|dawniej|wcześniej|dotychczas|zmieniono|docelowo|planowan|w razie potrzeby|zazwyczaj|\[NIEZNANE\]|\[DO DECYZJI\]|\]\(/i;

type Defaults = Readonly<Record<string, unknown>>;

const STACK_DEFAULTS: Readonly<Record<Pool, Array<[string, Defaults]>>> = {
  linux: [["DANACO_VM_LOCAL_LINUX_", LINUX]],
  windows: [["DANACO_VM_LOCAL_WINDOWS_", WINDOWS], ["DANACO_VM_LOCAL_VNC_", VNC]],
  android: [["DANACO_VM_LOCAL_ANDROID_", ANDROID]],
  "design-studio": [["DANACO_VM_LOCAL_STUDIO_", STUDIO], ["DANACO_VM_LOCAL_VNC_", VNC]],
};

/** Zmienne z wartościami domyślnymi, które dokument trybu musi wymienić. */
function expectedVariables(environment: Pool, form: VmForm): Array<[string, unknown]> {
  const groups: Array<[string, Defaults]> = [["DANACO_TOOLS_VM_", { ...COMMON, ...NUMBERS }], ["DANACO_VM_LOCAL_", CATALOG]];
  if (form === "local") groups.push(["DANACO_VM_LOCAL_", LOCAL], ...STACK_DEFAULTS[environment]);
  else groups.push([environmentPrefix(environment), ENVIRONMENT], ["DANACO_VM_CLOUD_", CLOUD]);
  return groups.flatMap(([prefix, defaults]) => Object.entries(defaults).map(([name, value]): [string, unknown] => [prefix + name, value]));
}

function guide(environment: Pool, form: VmForm): string {
  return readFileSync(join(GUIDES, environment + "-" + form + ".md"), "utf8");
}

function chapterBodies(text: string): string[] {
  return text.split(/\n(?=## )/).slice(1);
}

test("dokumentacja 4 środowisk × 2 formy: szkielet, narzędzia środowiska i brak zakazanych zwrotów", () => {
  expect(readdirSync(GUIDES).sort()).toEqual(POOLS.flatMap((environment) => FORMS.map((form) => environment + "-" + form + ".md")).sort());
  for (const environment of POOLS) {
    for (const form of FORMS) {
      const text = guide(environment, form);
      const positions = CHAPTERS.map((chapter) => text.indexOf("\n" + chapter + "\n"));
      expect(positions.every((position) => position > 0)).toBe(true);
      expect([...positions].sort((left, right) => left - right)).toEqual(positions);
      for (const body of chapterBodies(text)) expect(body.split("\n").slice(1).join("\n").trim()).not.toBe("");
      expect(text).toContain("| Ścieżka dokumentu | `/danaco-nexus/danaco-projects/danaco-code-mcp/native/vm/guides/" + environment + "-" + form + ".md`");
      expect(text).toContain("| Status | Obowiązujący |");
      for (const operation of OPERATIONS[environment]) expect(text).toContain("`" + toolName(environment, operation) + "`");
      expect(text.match(BANNED)).toBeNull();
      expect(text).not.toContain("\r");
    }
  }
});

test("dokumentacja trybu wymienia każdą zmienną swoich gałęzi z wartością domyślną z kodu", () => {
  for (const environment of POOLS) {
    for (const form of FORMS) {
      const rows = guide(environment, form)
        .split("\n")
        .filter((line) => line.startsWith("| `DANACO_"))
        .map((line) => line.replace(/\\\|/g, "|"));
      for (const [name, value] of expectedVariables(environment, form)) {
        const row = rows.find((line) => line.startsWith("| `" + name + "` |"));
        expect(row === undefined ? environment + "-" + form + ": brak " + name : "").toBe("");
        if (String(value) !== "") expect(row).toContain("`" + String(value) + "`");
      }
    }
  }
});

test("dokumentacja formy lokalnej opisuje stos hosta, a formy chmury adres, protokół i rozliczenie", () => {
  for (const environment of POOLS) {
    const local = guide(environment, "local");
    for (const part of ["Zdolność hosta", "DANACO_VM_LOCAL_STORAGE_DIR", "Porty:", "Stos " + environment, "Kody wyjścia", "katalog stanu"]) expect(local).toContain(part);
    expect(local.includes("wirtualizacja KVM")).toBe(true);
    const cloud = guide(environment, "cloud");
    const key = environmentPrefix(environment) + "ENDPOINT";
    for (const part of [key, "unix:///run/danaco-vm-broker/api.sock", '{"typ":"uwierzytelnienie"', '{"typ":"uwierzytelniono"}', "projekt_archiwum", "cloud-billing.jsonl", "`wyjscie`", "`postep`", "`dane`", "`koniec`", "Kody wyjścia"]) expect(cloud).toContain(part);
  }
});

function skillOf(name: string): string {
  return readFileSync(join(PLUGIN_TOOLS, name, "SKILL.md"), "utf8");
}

function sectionText(text: string, heading: string): string {
  return parseSkill(text).sections.find((section) => section.heading === heading)?.body ?? "";
}

function examples(body: string): unknown[] {
  return [...body.matchAll(/```json\n([\s\S]*?)\n```/g)].map((match) => JSON.parse(match[1] ?? "null") as unknown);
}

test("skill każdego z 43 narzędzi opisuje obie formy pracy, a przykłady obu form są poprawnymi wywołaniami", () => {
  const names = tools.map((tool) => tool.name).sort();
  expect(names).toHaveLength(43);
  expect(readdirSync(PLUGIN_TOOLS).sort()).toEqual(names);
  for (const tool of tools) {
    const text = skillOf(tool.name);
    const headings = parseSkill(text).sections.map((section) => section.heading);
    expect(headings.indexOf("Formy pracy")).toBe(headings.indexOf("Polecenia i parametry") + 1);
    expect(headings.indexOf("Przykłady")).toBe(headings.indexOf("Formy pracy") + 1);
    const forms = sectionText(text, "Formy pracy");
    for (const subsection of ["### Forma lokalna (`local`)", "### Forma chmury (`cloud`)"]) {
      const body = forms.split(subsection)[1]?.split("\n### ")[0]?.trim() ?? "";
      expect(body.length > 100 ? "" : tool.name + ": " + subsection).toBe("");
    }
    expect(essentialSkill(parseSkill(text)).length <= DEFAULTS.definitionSkillLimit ? "" : tool.name + ": " + ESSENTIAL_SECTIONS.join(", ")).toBe("");
    const calls = examples(sectionText(text, "Przykłady"));
    for (const call of calls) validateCall(tool, call, DEFAULTS.resultLimit);
    if (tool.name === "VmCatalog") continue;
    expect(sectionText(text, "Polecenia i parametry")).toContain("| `form` |");
    for (const form of FORMS) expect(calls.some((call) => (call as Record<string, unknown>)["form"] === form) ? "" : tool.name + ": brak przykładu " + form).toBe("");
  }
});

test("opisy krótkie narzędzi mieszczą się w limicie, a opis i pole form narzędzi Info wskazują dokumentację środowiska", () => {
  for (const tool of tools) {
    const manifest = JSON.parse(readFileSync(join(PLUGIN_TOOLS, tool.name, "tool.json"), "utf8")) as { short: string };
    expect(manifest.short.length).toBeLessThanOrEqual(SHORT_LIMIT);
  }
  for (const environment of POOLS) {
    const info = tools.find((tool) => tool.name === toolName(environment, "info"));
    expect(info?.description).toContain("dokumentację środowiska dla formy z pola form");
    expect(info?.inputSchema.properties["form"]?.description).toContain("dokumentację środowiska tej formy");
    expect(skillOf(toolName(environment, "info"))).toContain("$DANACO_SESSION/native/vm/guides/" + environment);
  }
});
