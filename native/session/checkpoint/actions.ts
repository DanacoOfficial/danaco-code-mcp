// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import type { ToolContext } from "../../core/index.ts";
import { ALARM_MARK, openSafety } from "../../safety/index.ts";
import { LETTERS, countsText } from "./compare.ts";
import { applyRestore, countSteps, externalPaths, restoreSteps } from "./restore.ts";
import type { RestoreOutcome, RestorePlan } from "./restore.ts";
import { workspaceRoots } from "./settings.ts";
import { CheckpointStore } from "./store.ts";
import type { CaptureOutcome, Point, PointKind } from "./store.ts";

/** Podgląd przywrócenia: kroki, pliki nieodtwarzalne i pliki zmienione poza narzędziami sesji. */
interface RestorePreview {
  point: Point;
  plan: RestorePlan;
  external: string[];
}

interface RestoreResult {
  outcome: RestoreOutcome;
  /** Punkt stanu sprzed przywrócenia; przywrócenie do niego cofa operację. */
  guard: Point;
  /** Liczba plików niezgodnych z punktem po wykonaniu. */
  remaining: number;
  blocked: number;
}

const KIND_LABELS: Record<PointKind, string> = { base: "początkowy", auto: "auto", manual: "ręczny", safety: "bezpieczeństwa", attempt: "próba" };

function formatSize(bytes: number): string {
  if (bytes < 1024) return String(bytes) + " B";
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + " kB";
  return (bytes / (1024 * 1024)).toFixed(1) + " MB";
}

function formatTime(at: number): string {
  return new Date(at).toISOString().slice(0, 16).replace("T", " ");
}

function pointLine(point: Point): string {
  const files = Object.keys(point.changes).length;
  const head = point.id + " tura " + String(point.turn) + " " + KIND_LABELS[point.kind] + " " + formatTime(point.at);
  return head + " plików " + String(files) + " " + formatSize(point.bytes) + " „" + point.label + "”" + (point.pinned ? " [przypięty]" : "");
}

/** Numer tury w toku: następny po ostatnim punkcie automatycznym. */
function currentTurn(store: CheckpointStore): number {
  return store.points().reduce((highest, point) => (point.kind === "auto" ? Math.max(highest, point.turn) : highest), 0) + 1;
}

/** Tworzy punkt ze stanu korzeni przestrzeni roboczej i oznacza zmiany wykonane poza narzędziami sesji. */
function capturePoint(context: ToolContext, store: CheckpointStore, meta: { kind: Exclude<PointKind, "base">; label: string; turn: number; pinned?: boolean; protect?: readonly string[] }): CaptureOutcome {
  const changes = openSafety(context).changes;
  const outcome = store.capture({ ...meta, roots: workspaceRoots(context), external: (paths, since) => externalPaths(changes, paths, since) });
  context.audit({ event: "checkpoint_create", point: outcome.point.id, kind: meta.kind, turn: meta.turn, files: Object.keys(outcome.point.changes).length });
  return outcome;
}

function previewRestore(context: ToolContext, store: CheckpointStore, point: Point, filter: readonly string[]): RestorePreview {
  const plan = restoreSteps(store, point, filter);
  const external = externalPaths(openSafety(context).changes, plan.steps.map((step) => step.path), point.at);
  return { point, plan, external };
}

function alarmLine(preview: RestorePreview): string[] {
  if (preview.external.length === 0) return [];
  return [ALARM_MARK + ": plików zmienionych po punkcie poza narzędziami sesji: " + String(preview.external.length) + " — cofnięcie nadpisze te zmiany; wykonanie wymaga confirm_external=true !!!"];
}

/** Wiersze podglądu po wierszu planu: pliki nieodtwarzalne i kroki; znak „!” oznacza plik zmieniony poza sesją. */
function previewLines(preview: RestorePreview): string[] {
  const blocked = preview.plan.blocked.map((item) => "? " + item.path + " — " + item.reason);
  const external = new Set(preview.external);
  const steps = preview.plan.steps.map((step) => (external.has(step.path) ? "! " : "") + LETTERS[step.kind] + " " + step.path);
  return [...blocked, ...steps];
}

function previewSummary(preview: RestorePreview): string {
  const blocked = preview.plan.blocked.length;
  return countsText(countSteps(preview.plan.steps)) + (blocked > 0 ? ", nieodtwarzalne " + String(blocked) : "");
}

/**
 * Przywraca pliki do stanu punktu. Przed zmianą zapisuje stan bieżący jako punkt `guard`, a po zmianie
 * porównuje stan plików z punktem.
 */
function executeRestore(context: ToolContext, store: CheckpointStore, point: Point, filter: readonly string[], guard: { kind: "safety" | "attempt"; label: string; turn?: number }): RestoreResult {
  const saved = capturePoint(context, store, { kind: guard.kind, label: guard.label, turn: guard.turn ?? currentTurn(store), protect: [point.id] }).point;
  const plan = restoreSteps(store, point, filter);
  const outcome = applyRestore(context, store, plan.steps, point.roots, "przywrócenie " + point.id);
  const remaining = restoreSteps(store, point, filter).steps.length;
  context.audit({ event: "checkpoint_restore", point: point.id, guard: saved.id, files: plan.steps.length, remaining });
  return { outcome, guard: saved, remaining, blocked: plan.blocked.length };
}

function restoredText(result: RestoreResult): string {
  const blocked = result.blocked > 0 ? ", nieodtwarzalne " + String(result.blocked) : "";
  return countsText(result.outcome.counts) + blocked + " | " + (result.remaining === 0 ? "zgodność pełna" : "niezgodne " + String(result.remaining));
}

export { KIND_LABELS, formatSize, formatTime, pointLine, currentTurn, capturePoint, previewRestore, alarmLine, previewLines, previewSummary, executeRestore, restoredText };
export type { RestorePreview, RestoreResult };
