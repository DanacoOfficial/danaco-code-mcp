// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import type { BenchReport, ScenarioOutcome, SideOutcome, SideStatus, ToolOutcome } from "./types.ts";

const REPORT_NAME = "benchmark";
const EMPTY = "—";
const TARGET_SPEEDUP = 2;
const NO_REMARK = "przyczyna nieopisana w pliku scenariuszy";
/** Poniżej tej mediany czasu obu stron iloraz jest oznaczany jako orientacyjny (rozrzut porównywalny z różnicą). */
const NOISE_MS = 1;
const NOISE_MARK = " ~";
const FIXTURE_MARK = "{tmp}";

interface ReportOptions {
  /** Katalog danych próbnych pomiaru; w plikach raportu zastępowany symbolem `{tmp}`. */
  fixtureDir?: string;
  /** Zachowuje w pliku JSON pojedyncze pomiary; domyślnie zostają mediany, minima i maksima. */
  samples?: boolean;
}

function cell(value: number | null | undefined, digits = 2): string {
  return value === null || value === undefined ? EMPTY : value.toFixed(digits);
}

function escapeCell(text: string): string {
  return text.replace(/\|/g, "\\|");
}

function sideCells(side: SideOutcome): string[] {
  return [cell(side.returnMs?.median), cell(side.deliveryMs?.median), cell(side.chars, 0)];
}

function speedupCell(value: number | null, mcpMs: number | null | undefined, nativeMs: number | null | undefined): string {
  const noisy = value !== null && typeof mcpMs === "number" && typeof nativeMs === "number" && mcpMs < NOISE_MS && nativeMs < NOISE_MS;
  return cell(value) + (noisy ? NOISE_MARK : "");
}

function scenarioRow(outcome: ScenarioOutcome): string {
  const speedup = speedupCell(outcome.deliverySpeedup, outcome.mcp.deliveryMs?.median, outcome.native.deliveryMs?.median);
  const cells = [outcome.id, ...sideCells(outcome.mcp), ...sideCells(outcome.native), speedup, cell(outcome.charsRatio)];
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
    const cells = [outcome.id, label, side.tool === "" ? EMPTY : side.tool, state, String(side.errors), String(side.extraCalls), cell(side.clientCalls, 0), cell(side.fullChars, 0), escapeCell(side.reason === "" ? EMPTY : side.reason)];
    return "| " + cells.join(" | ") + " |";
  });
}

function toolRow(tool: ToolOutcome): string {
  const name = tool.mcpTool === tool.tool ? tool.tool : tool.tool + " (MCP " + tool.mcpTool + ")";
  const cells = [name, String(tool.scenarios.length), cell(tool.mcpReturnMs), cell(tool.mcpDeliveryMs), cell(tool.mcpChars, 0), cell(tool.nativeReturnMs), cell(tool.nativeDeliveryMs), cell(tool.nativeChars, 0), speedupCell(tool.deliverySpeedup, tool.mcpDeliveryMs, tool.nativeDeliveryMs), cell(tool.charsRatio), String(tool.errors)];
  return "| " + cells.join(" | ") + " |";
}

/** Sekcja narzędzi poniżej orientacyjnego dwukrotnego przyspieszenia wraz z przyczyną z pliku scenariuszy. */
function belowTarget(report: BenchReport): string[] {
  const slow = report.tools.filter((tool) => tool.deliverySpeedup !== null && tool.deliverySpeedup < TARGET_SPEEDUP);
  const rows = slow.map((tool) => "| " + [tool.tool, cell(tool.deliverySpeedup), cell(tool.charsRatio), escapeCell(report.remarks[tool.tool] ?? NO_REMARK)].join(" | ") + " |");
  const slower = slow.filter((tool) => (tool.deliverySpeedup ?? 1) < 1).map((tool) => tool.tool);
  const head = "Poniżej progu " + String(TARGET_SPEEDUP) + "×: " + String(slow.length) + " z " + String(report.tools.length) + " zmierzonych narzędzi. Próg jest wyznacznikiem orientacyjnym, nie warunkiem odbioru.";
  const below = "Wolniejsze od MCP (iloraz poniżej 1): " + (slower.length === 0 ? "brak" : slower.join(", ")) + ".";
  return ["## Narzędzia poniżej dwukrotnego przyspieszenia", "", head, "", below, "", "| Narzędzie | Przyspieszenie | Oszczędność znaków | Przyczyna |", "|---|---|---|---|", ...rows, ""];
}

/** Sekcja narzędzi, których wynik w kontekście jest dłuższy niż w MCP, z przyczyną z pola `output_remarks` pliku scenariuszy. */
function longerOutput(report: BenchReport): string[] {
  const longer = report.tools.filter((tool) => tool.charsRatio !== null && tool.charsRatio < 1);
  if (longer.length === 0) return [];
  const remarks = report.outputRemarks ?? {};
  const rows = longer.map((tool) => "| " + [tool.tool, cell(tool.mcpChars, 0), cell(tool.nativeChars, 0), cell(tool.charsRatio), escapeCell(remarks[tool.tool] ?? NO_REMARK)].join(" | ") + " |");
  const head = "Wynik dłuższy niż w MCP: " + String(longer.length) + " z " + String(report.tools.length) + " zmierzonych narzędzi.";
  return ["## Narzędzia z wynikiem dłuższym niż MCP", "", head, "", "| Narzędzie | MCP znaki | Natywne znaki | Oszczędność znaków | Przyczyna |", "|---|---|---|---|---|", ...rows, ""];
}

function middle(values: number[]): number | null {
  if (values.length === 0) return null;
  const sorted = [...values].sort((left, right) => left - right);
  const half = Math.floor(sorted.length / 2);
  return sorted.length % 2 === 1 ? (sorted[half] ?? null) : ((sorted[half - 1] ?? 0) + (sorted[half] ?? 0)) / 2;
}

/** Liczby zbiorcze pomiaru i uwagi z pliku scenariuszy. */
function summarySection(report: BenchReport): string[] {
  const speedups = report.tools.flatMap((tool) => (tool.deliverySpeedup === null ? [] : [tool.deliverySpeedup]));
  const savings = report.tools.flatMap((tool) => (tool.charsRatio === null ? [] : [tool.charsRatio]));
  const returns = report.tools.flatMap((tool) => (tool.nativeReturnMs === null ? [] : [tool.nativeReturnMs]));
  const measured = report.scenarios.filter((outcome) => outcome.mcp.samples.length > 0 && outcome.native.samples.length > 0).length;
  const unmeasured = report.unmeasured.reduce((sum, entry) => sum + entry.tools.length, 0);
  const lines = [
    "- narzędzia zmierzone po obu stronach: " + String(report.tools.length) + " (scenariusze: " + String(measured) + " z " + String(report.scenarios.length) + "); niezmierzone z podaną przyczyną: " + String(unmeasured),
    "- przyspieszenie co najmniej " + String(TARGET_SPEEDUP) + "×: " + String(speedups.filter((value) => value >= TARGET_SPEEDUP).length) + " narzędzi; poniżej: " + String(speedups.filter((value) => value < TARGET_SPEEDUP).length) + "; wolniejsze od MCP: " + String(speedups.filter((value) => value < 1).length),
    "- mediana przyspieszenia narzędzi: " + cell(middle(speedups)) + "×; mediana oszczędności znaków: " + cell(middle(savings)) + "×; narzędzia z wynikiem dłuższym niż MCP: " + String(savings.filter((value) => value < 1).length),
    "- mediana czasu do zwrotu sterowania po stronie natywnej: " + cell(middle(returns), 3) + " ms",
  ];
  return ["## Podsumowanie", "", ...lines, ...report.notes.map((note) => "- " + note), ""];
}

function unmeasuredSection(report: BenchReport): string[] {
  if (report.unmeasured.length === 0) return [];
  const rows = report.unmeasured.map((entry) => "| " + [String(entry.tools.length), entry.tools.join(", "), escapeCell(entry.reason)].join(" | ") + " |");
  return ["## Narzędzia niezmierzone", "", "| Liczba | Narzędzia | Przyczyna |", "|---|---|---|", ...rows, ""];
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
    ...summarySection(report),
    "## Porównanie według narzędzia",
    "",
    "Wiersz zestawia scenariusze narzędzia zmierzone po obu stronach: czasy i znaki to średnie median scenariuszy, ilorazy to średnie geometryczne ilorazów scenariuszy. Zwrot to czas do zwrotu sterowania, doręczenie to czas do pojawienia się wyniku w kontekście.",
    "",
    "| Narzędzie | Scenariusze | MCP zwrot | MCP doręczenie | MCP znaki | Natywne zwrot | Natywne doręczenie | Natywne znaki | Przyspieszenie | Oszczędność znaków | Błędy |",
    "|---|---|---|---|---|---|---|---|---|---|---|",
    ...report.tools.map(toolRow),
    "",
    ...belowTarget(report),
    ...longerOutput(report),
    ...unmeasuredSection(report),
    "## Porównanie według scenariusza (mediany)",
    "",
    "Czasy w milisekundach, rozmiary w znakach trafiających do kontekstu. Przyspieszenie to iloraz czasu doręczenia MCP do natywnego, oszczędność znaków to iloraz znaków MCP do natywnych; wartość powyżej 1 oznacza przewagę narzędzia natywnego. Znak `~` przy przyspieszeniu oznacza iloraz orientacyjny: obie strony poniżej " + String(NOISE_MS) + " ms.",
    "",
    "| Scenariusz | MCP zwrot | MCP doręczenie | MCP znaki | Natywne zwrot | Natywne doręczenie | Natywne znaki | Przyspieszenie | Oszczędność znaków |",
    "|---|---|---|---|---|---|---|---|---|",
    ...report.scenarios.map(scenarioRow),
    "",
    "## Szczegóły",
    "",
    "Wywołania klienta maszyn to mediana uruchomień zamiennika klienta na pomiar; z rzeczywistym klientem każde trwa od ok. 0,1 s (stan puli) do minut (start, przesył).",
    "",
    "| Scenariusz | Strona | Narzędzie | Pomiar | Błędy | Wywołania dodatkowe | Wywołania klienta maszyn | Pełny wynik (zn.) | Uwagi |",
    "|---|---|---|---|---|---|---|---|---|",
    ...report.scenarios.flatMap(detailRows),
    "",
  ];
  return lines.join("\n");
}

/** Postać raportu do zapisu: bez ścieżek katalogu tymczasowego i domyślnie bez pojedynczych pomiarów. */
function portableReport(report: BenchReport, options: ReportOptions = {}): BenchReport {
  const text = JSON.stringify(report, (key, value: unknown) => (key === "samples" && options.samples !== true ? [] : value));
  const fixture = options.fixtureDir ?? "";
  return JSON.parse(fixture === "" ? text : text.replaceAll(JSON.stringify(fixture).slice(1, -1), FIXTURE_MARK)) as BenchReport;
}

/** Zapisuje raport jako `benchmark.json` i `benchmark.md` w katalogu wyjściowym; zwraca ścieżki obu plików. */
function writeReport(report: BenchReport, directory: string, options: ReportOptions = {}): { json: string; markdown: string } {
  mkdirSync(directory, { recursive: true });
  const json = join(directory, REPORT_NAME + ".json");
  const markdown = join(directory, REPORT_NAME + ".md");
  writeFileSync(json, JSON.stringify(portableReport(report, options), null, 2) + "\n");
  writeFileSync(markdown, toMarkdown(portableReport(report, { ...options, samples: true })));
  return { json, markdown };
}

export { toMarkdown, writeReport, portableReport, REPORT_NAME, NOISE_MARK, FIXTURE_MARK };
export type { ReportOptions };
