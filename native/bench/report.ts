// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import type { BenchReport, ScenarioOutcome, SideOutcome, SideStatus } from "./types.ts";

const REPORT_NAME = "benchmark";
const EMPTY = "—";

function cell(value: number | null | undefined, digits = 2): string {
  return value === null || value === undefined ? EMPTY : value.toFixed(digits);
}

function escapeCell(text: string): string {
  return text.replace(/\|/g, "\\|");
}

function sideCells(side: SideOutcome): string[] {
  return [cell(side.returnMs?.median), cell(side.deliveryMs?.median), cell(side.chars, 0)];
}

function scenarioRow(outcome: ScenarioOutcome): string {
  const cells = [outcome.id, ...sideCells(outcome.mcp), ...sideCells(outcome.native), cell(outcome.deliverySpeedup), cell(outcome.charsRatio)];
  return "| " + cells.join(" | ") + " |";
}

function statusRow(label: string, status: SideStatus): string {
  const state = status.available ? "dostępna" : "niedostępna";
  return "| " + [label, state, String(status.tools), cell(status.startupMs, 0), escapeCell(status.source), escapeCell(status.reason === "" ? EMPTY : status.reason)].join(" | ") + " |";
}

function detailRows(outcome: ScenarioOutcome): string[] {
  const sides: Array<[string, SideOutcome]> = [["MCP", outcome.mcp], ["natywne", outcome.native]];
  return sides.map(([label, side]) => {
    const state = side.available ? "zmierzono " + String(side.samples.length) + "×" : "pominięto";
    const cells = [outcome.id, label, side.tool === "" ? EMPTY : side.tool, state, String(side.errors), String(side.extraCalls), cell(side.fullChars, 0), escapeCell(side.reason === "" ? EMPTY : side.reason)];
    return "| " + cells.join(" | ") + " |";
  });
}

/** Składa raport Markdown: stan stron, tabelę porównania median oraz szczegóły pomiaru każdej strony. */
function toMarkdown(report: BenchReport): string {
  const lines = [
    "# Pomiar narzędzi: MCP a natywne",
    "",
    "Wygenerowano: " + report.generatedAt + "; środowisko: " + report.runtime + "; scenariusze: `" + report.scenarioFile + "`.",
    "",
    "## Strony pomiaru",
    "",
    "| Strona | Stan | Narzędzia | Start (ms) | Źródło | Uwagi |",
    "|---|---|---|---|---|---|",
    statusRow("MCP", report.mcp),
    statusRow("natywne", report.native),
    "",
    "## Porównanie (mediany)",
    "",
    "Czasy w milisekundach, rozmiary w znakach trafiających do kontekstu. Przyspieszenie to iloraz czasu doręczenia MCP do natywnego, oszczędność znaków to iloraz znaków MCP do natywnych; wartość powyżej 1 oznacza przewagę narzędzia natywnego.",
    "",
    "| Scenariusz | MCP zwrot | MCP doręczenie | MCP znaki | Natywne zwrot | Natywne doręczenie | Natywne znaki | Przyspieszenie | Oszczędność znaków |",
    "|---|---|---|---|---|---|---|---|---|",
    ...report.scenarios.map(scenarioRow),
    "",
    "## Szczegóły",
    "",
    "| Scenariusz | Strona | Narzędzie | Pomiar | Błędy | Wywołania dodatkowe | Pełny wynik (zn.) | Uwagi |",
    "|---|---|---|---|---|---|---|---|",
    ...report.scenarios.flatMap(detailRows),
    "",
  ];
  return lines.join("\n");
}

/** Zapisuje raport jako `benchmark.json` i `benchmark.md` w katalogu wyjściowym; zwraca ścieżki obu plików. */
function writeReport(report: BenchReport, directory: string): { json: string; markdown: string } {
  mkdirSync(directory, { recursive: true });
  const json = join(directory, REPORT_NAME + ".json");
  const markdown = join(directory, REPORT_NAME + ".md");
  writeFileSync(json, JSON.stringify(report, null, 2) + "\n");
  writeFileSync(markdown, toMarkdown(report));
  return { json, markdown };
}

export { toMarkdown, writeReport, REPORT_NAME };
