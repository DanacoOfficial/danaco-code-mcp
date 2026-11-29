// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterAll, beforeAll, expect, test } from "bun:test";
import { mkdirSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { MemoryChannel, temporarySession } from "../core/testing.ts";
import { createNative } from "../index.ts";
import type { Native } from "../index.ts";

let sessionDir = "";
let project = "";
let native: Native;
const channel = new MemoryChannel();

/** Wynik wywołania: tekst odrzucenia albo tekst zdarzenia `result`. */
async function call(name: string, input: Record<string, unknown>): Promise<string> {
  const receipt = native.submit(name, input);
  return receipt.accepted ? (await channel.result(receipt.id)).text : receipt.text;
}

function description(tool: string, parameter: string): string {
  return native.registry.get(tool)?.inputSchema.properties[parameter]?.description ?? "";
}

beforeAll(async () => {
  sessionDir = temporarySession();
  project = join(sessionDir, "projekt");
  mkdirSync(join(project, "src"), { recursive: true });
  writeFileSync(join(project, "src", "calc.ts"), "export const one = 1;\nexport const two = 2;\n");
  const env = { PATH: process.env["PATH"], HOME: sessionDir, TMPDIR: sessionDir, DANACO_SESSION: sessionDir, GIT_CONFIG_GLOBAL: join(sessionDir, "gitconfig"), GIT_CONFIG_NOSYSTEM: "1" };
  writeFileSync(join(sessionDir, "gitconfig"), "[user]\n\tname = Test\n\temail = test@example.invalid\n[init]\n\tdefaultBranch = praca\n");
  for (const args of [["init", "-q"], ["add", "."], ["commit", "-q", "-m", "feat: start"]]) Bun.spawnSync(["git", ...args], { cwd: project, env: env as Record<string, string> });
  native = createNative({ env, cwd: project, channel });
});

afterAll(async () => {
  await native.shutdown();
  rmSync(sessionDir, { recursive: true, force: true });
});

test("git: nieznana rewizja, offset poza plikiem, usunięcie bez nazwy i błędny odcisk fragmentu dają invalid_argument z opisem pola", async () => {
  expect(await call("GitLog", { range: "nieznana" })).toBe("ERR invalid_argument: Pole range nie wskazuje rewizji: nieznana. Rewizje podaje GitLog bez pola range.");
  expect(await call("GitShow", { rev: "HEAD", file: "src/calc.ts", offset: 100 })).toBe("ERR invalid_argument: Pole offset=100 wykracza poza plik src/calc.ts (wierszy: 2).");
  expect(await call("GitShow", { rev: "HEAD", file: "src/calc.ts", offset: 2 })).toContain("wiersze 2–2 z 2");
  expect(await call("GitBranch", { action: "delete" })).toStartWith("ERR invalid_argument: Polecenie delete wymaga pola name (podgląd) albo plan_id (wykonanie).");
  expect(await call("GitStage", { action: "add", hunks: ["src/calc.ts#1:deadbeef"] })).toContain("plik#numer:odcisk (odcisk dokładnie z wykazu)");
});

test("programs: podkategoria wymaga kategorii, a kategoria bez podziału podaje to w podpowiedzi", async () => {
  expect(await call("ProgramsCatalog", { subcategory: "x" })).toStartWith("ERR invalid_argument: Pole subcategory wymaga pola category.");
  expect(await call("ProgramsMobile", { subcategory: "mobile-android" })).toBe("ERR not_found: Podkategoria „mobile-android” nie istnieje w kategorii mobile. Kategoria mobile nie ma podkategorii; wywołaj bez pola subcategory.");
  expect(description("ProgramsCatalog", "subcategory")).toContain("wymaga pola category");
  expect(description("ProgramsMobile", "subcategory")).toContain("pomijany, gdy podano query");
  expect(description("ProgramsDescribe", "section")).toContain("ma pierwszeństwo");
  expect(description("ProgramsDescribe", "unchanged_since")).toContain("zapisuje kartę jako odczytaną");
});

test("cron: nieznane pole wyniku jest odrzucane z wykazem dostępnych pól", async () => {
  expect(await call("CronCreate", { at: "45m", message: "Sprawdzić wynik wdrożenia", name: "kontrola" })).not.toStartWith("ERR");
  const rejected = await call("CronList", { fields: ["id", "next"] });
  expect(rejected).toStartWith("ERR invalid_argument: fields: nieznane pola next. Dostępne pola: ");
  expect(rejected).toContain("next_run");
  expect(await call("CronList", { fields: ["id", "state"] })).toMatch(/^id=\S+ state=\S+$/m);
});

test("pliki i terminal: glob bez plików, podpowiedzi zmiennej środowiska i wejścia PowerShell", async () => {
  expect(await call("Edit", { action: "plan", glob: "brak/**/*.zzz", old_string: "a", new_string: "b" })).toStartWith("ERR no_match: Wzorzec glob brak/**/*.zzz nie obejmuje żadnego pliku.");
  expect(await call("Bash", { command: "true", env: { NIEDOZWOLONA: "1" } })).toEndWith("w bash NIEDOZWOLONA=wartość polecenie, w PowerShell $env:NIEDOZWOLONA = 'wartość'.");
  expect(await call("PowerShell", { command: "Read-Host 'x'" })).toBe("ERR interactive_command: Polecenie interaktywne jest odrzucane. Wartość przekaż w poleceniu (zmienna albo argument); parametr stdin trafia wyłącznie do programów zewnętrznych.");
  expect(description("PowerShell", "stdin")).toContain("kod PowerShell jej nie widzi");
  expect(description("Bash", "stdin")).not.toContain("PowerShell");
});

test("media: nieznany głos jest błędem argumentu, a nie brakiem zasobów", async () => {
  expect(await call("MediaVoice", { action: "speak", text: "Dzień dobry.", voice: "ania" })).toBe("ERR invalid_argument: Synteza mowy: nieznany głos ania; dostępne: gosia, darkman, mc_speech.");
});

test("opisy parametrów podają granice i zależności zgodne z kodem", () => {
  expect(description("AgentStart", "task")).toContain("DANACO_TOOLS_AGENTS_TASK_MIN_CHARS");
  expect(description("AgentDebug", "run_id")).toContain("polecenie stop wymaga go zawsze");
  expect(description("Lsp", "timeout_s")).toContain("DANACO_TOOLS_LSP_TIMEOUT_MAX_S");
  expect(description("Report", "statuses")).toContain("unchanged");
  expect(description("CronList", "fields")).toContain("next_run");
  expect(description("SubcorAssist", "agreement_id")).toContain("w poleceniu tell opcjonalny");
  expect(native.registry.get("TaskDispatch")?.inputSchema.properties["tasks"]?.items?.type).toEqual(["string", "integer"]);
  expect(native.registry.get("SubverAssist")?.commands?.entries["assess"]?.description).toStartWith("ocena pracy agenta głównego (wynik:");
});

test("TaskDispatch przyjmuje numery zadań jako liczby", async () => {
  const text = await call("TaskDispatch", { action: "plan", tasks: [7] });
  expect(text).not.toContain("oczekiwano string");
});

test("EvidenceVerify opisuje parametr name jako filtr, a EvidenceRecord jako nazwę nadawaną dowodowi", () => {
  expect(description("EvidenceVerify", "name")).toBe("Zawęża dowody do nazwy nadanej przy zapisie. Domyślnie wszystkie dowody.");
  expect(description("EvidenceRecord", "name")).toContain("nowszy dowód tej nazwy zastępuje starszy");
});

test("opisy narzędzi mówią o punkcie kontrolnym i przywróceniu (rollback), bez frazy zakazanej słownikiem i bez mieszanki z „rollback”", () => {
  const texts = JSON.stringify(native.registry.list().map((tool) => [tool.description, tool.inputSchema, tool.commands ?? null]));
  expect(texts).not.toMatch(/punkt\S* powrotu|punkt\S* rollback/i);
  expect(native.registry.get("GitCheckpoint")?.description).toContain("Służy do przywrócenia (rollback) stanu sprzed ryzykownej zmiany.");
  expect(native.registry.get("GitStage")?.description).toContain("punkt kontrolny do przywrócenia (rollback) GitCheckpoint");
  expect(native.registry.get("SessionWorkspace")?.commands?.entries["checkpoint"]?.description).toBe("tworzy wspólny punkt kontrolny wszystkich korzeni");
});
