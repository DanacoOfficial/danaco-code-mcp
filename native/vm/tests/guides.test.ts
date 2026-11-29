// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { FORMS } from "../backend.ts";
import { guideHeadings, guideSection } from "../guides.ts";
import { POOLS, toolName } from "../names.ts";
import { createVmHarness, temporaryDirectory, writeTree } from "./helpers.ts";
import type { VmHarness } from "./helpers.ts";

const GUIDES = join(import.meta.dir, "..", "guides");

let harness: VmHarness;
afterEach(async () => {
  await harness?.executor.shutdown();
  harness?.cleanup();
});

function source(environment: string, form: string): string {
  return readFileSync(join(GUIDES, environment + "-" + form + ".md"), "utf8");
}

interface GuideData {
  path: string;
  forms: string[];
  chars: number;
}

function guideOf(data: unknown): GuideData {
  return (data as { guide: GuideData }).guide;
}

test("Info z polem form zapisuje dokumentację środowiska tej formy w pliku sesji dla 4 środowisk × 2 formy", async () => {
  harness = createVmHarness();
  for (const environment of POOLS) {
    for (const form of FORMS) {
      const result = await harness.call(toolName(environment, "info"), { form, include_skill: false });
      const guide = guideOf(result.data);
      expect(guide.forms).toEqual([form]);
      expect(guide.path).toBe(join(harness.sessionDir, "native", "vm", "guides", environment + "-" + form + ".md"));
      expect(readFileSync(guide.path, "utf8")).toBe(source(environment, form));
      expect(result.text).toContain("dokumentacja środowiska " + environment + " (" + form + "): " + guide.path + " (" + guide.chars + " zn.)");
      expect(result.text.split("\n").at(-1)).toBe("forma wywołania: " + form + " (pole form)");
    }
  }
});

test("Info bez pola form zapisuje dokumentację obu form, a wiersz dokumentacji stoi przed stanem form", async () => {
  harness = createVmHarness();
  const result = await harness.call("VmAndroidInfo");
  const guide = guideOf(result.data);
  expect(guide.forms).toEqual(["local", "cloud"]);
  expect(readFileSync(guide.path, "utf8")).toBe(source("android", "local") + "\n\n" + source("android", "cloud"));
  const lines = result.text.split("\n");
  expect(lines.at(-3)).toBe("dokumentacja środowiska android (local, cloud): " + guide.path + " (" + guide.chars + " zn.)");
  expect(lines.at(-2)).toStartWith("formy pracy: local dostępna");
  expect(result.data).toMatchObject({ pools: ["android"], form: "local", form_source: "default" });
});

test("section: sekcja skilla ma pierwszeństwo, rozdział dokumentacji formy wywołania uzupełnia skill, brak w obu podaje nagłówki", async () => {
  harness = createVmHarness();
  expect((await harness.call("VmLinuxInfo", { section: "pułapki" })).text).toBe("## Pułapki\n\nUwaga na dane.");
  const local = await harness.call("VmLinuxInfo", { form: "local", section: "kody wyjścia" });
  expect(local.text).toStartWith("### 3.5 Kody wyjścia\n");
  expect(local.text).toContain("`DANACO_VM_LOCAL_ERROR_CODE`");
  const cloud = await harness.call("VmLinuxInfo", { form: "cloud", section: "Protokół" });
  expect(cloud.text).toStartWith("### 3.2 Protokół\n");
  expect(cloud.text).not.toContain("### 3.3");
  const missing = await harness.call("VmWindowsInfo", { form: "cloud", section: "nie ma takiego" });
  expect(missing.text).toStartWith("ERR not_found: Skill maszyna-windows nie ma sekcji „nie ma takiego”. Sekcje: Start i praca; Pułapki.");
  expect(missing.text).toContain("Rozdziały dokumentacji środowiska: 1. Przeznaczenie; 1.1 Definicje;");
  expect(missing.text).not.toContain("Spis treści");
});

test("katalog wzorców nieczytelny: Info podaje dokumentację środowiska zamiast skilla, a section czyta jej rozdział", async () => {
  harness = createVmHarness({ env: { DANACO_VM_LOCAL_CATALOG_DIR: "/nie/ma" } });
  const described = await harness.call("VmDesignStudioInfo", { form: "local" });
  expect(described.isError).toBe(false);
  expect(described.text).toStartWith("katalog wzorców niedostępny: Wykaz maszyn ");
  expect(described.text).toContain("dokumentacja środowiska design-studio (local): " + join(harness.sessionDir, "native", "vm", "guides", "design-studio-local.md"));
  expect(described.data).toMatchObject({ catalog: "unavailable", form: "local" });
  const section = await harness.call("VmDesignStudioInfo", { form: "cloud", section: "Rejestr sesji" });
  expect(section.text).toStartWith("### 1.3 Rejestr sesji i nakładanie się form\n");
  expect((await harness.call("VmDesignStudioInfo", { section: "nie ma" })).text).toStartWith("ERR catalog_unavailable");
});

test("DANACO_TOOLS_VM_GUIDES_DIR wskazuje katalog dokumentacji, a brak pliku daje guide_unavailable bez stanu form", async () => {
  const directory = temporaryDirectory("danaco-vm-guides-");
  writeTree(directory, { "linux-local.md": "# Linux lokalnie\n\n## 1. Przeznaczenie\n\nTreść.\n" });
  harness = createVmHarness({ env: { DANACO_TOOLS_VM_GUIDES_DIR: directory } });
  const result = await harness.call("VmLinuxInfo", { form: "local", include_skill: false });
  expect(readFileSync(guideOf(result.data).path, "utf8")).toBe("# Linux lokalnie\n\n## 1. Przeznaczenie\n\nTreść.\n");
  const missing = await harness.call("VmLinuxInfo", { form: "cloud" });
  expect(missing.text).toBe("ERR guide_unavailable: Dokumentacja środowiska linux w formie cloud jest nieczytelna (" + join(directory, "linux-cloud.md") + "). Sprawdź DANACO_TOOLS_VM_GUIDES_DIR.");
  expect(harness.cloud.requests).toHaveLength(0);
});

test("rozdziały dokumentacji: nagłówki bez spisu treści i granica rozdziału na nagłówku tego samego poziomu", () => {
  const text = "# T\n\n## Spis treści\n\n- 1\n\n## 1. Wstęp\n\nA\n\n### 1.1 Szczegół\n\nB\n\n## 2. Dalej\n\nC\n";
  expect(guideHeadings(text)).toEqual(["1. Wstęp", "1.1 Szczegół", "2. Dalej"]);
  expect(guideSection(text, "wstęp")).toBe("## 1. Wstęp\n\nA\n\n### 1.1 Szczegół\n\nB");
  expect(guideSection(text, "szczegół")).toBe("### 1.1 Szczegół\n\nB");
  expect(guideSection(text, "spis")).toBeUndefined();
});
