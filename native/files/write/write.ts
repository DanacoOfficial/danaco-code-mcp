// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { chmodSync, existsSync, readFileSync } from "node:fs";
import { ToolError, defineCommandTool } from "../../core/index.ts";
import type { JsonSchemaProperty, ToolContext, ToolResult } from "../../core/index.ts";
import { OUTSIDE_ELEMENTS, analyzeImpact, checkSyntax, decodeText, describeProblem, diffStat, newProblems, openSafety, sha256, toEol, unifiedDiff } from "../../safety/index.ts";
import type { FileEdit, OperationRecord } from "../../safety/index.ts";
import { DIFF, EXPECT_SHA, INTENDED, PLAN_ID, VALIDATE, VERBOSITY, checkFresh, commit, commonRoot, loadFile, okLine, outcomeResult, readWriteSettings, requireParent, requireUnraced, requireWrite, serialized, stringList, validateMode, contentFor } from "./common.ts";
import type { CommitResult, LoadedFile, ValidateMode, WriteSettings } from "./common.ts";
import { leftoverReferences, removedNames } from "./compute.ts";
import { FILES_SHOWN, plannedProblems, sampleRows, totals } from "./plan.ts";
import { parseSpec, runStep } from "./steps.ts";
import { TARGET } from "./target.ts";
import { syntaxRunner } from "./pycheck.ts";

type WriteMode = "create" | "overwrite" | "append" | "prepend";

/** Zapis jednego pliku wyliczony przed transakcją. */
interface PreparedWrite {
  file: LoadedFile;
  /** Treść pozycji z `content` albo wczytana z `content_from`. */
  content: string;
  after: string;
  target: string[] | null;
  permissions: number | null;
  /** Czy zapis zastępuje całą treść istniejącego pliku: analiza wpływu ocenia wtedy także utratę treści elementów pozostających z nazwy. */
  whole: boolean;
  /** Zapis strukturalny: elementy znikające z wnętrza celu wymagają potwierdzenia. */
  nested?: boolean;
}

/** Plan wsadu zapisany w sesji: pozycje z treścią ustaloną w podglądzie oraz skrót nowej treści każdego pliku. */
interface WritePlan {
  items: Record<string, unknown>[];
  intended: string[];
  validate: ValidateMode;
  expected: Record<string, string>;
}

const TARGET_LABEL = "zapis treści; elementy znikające z pliku wymagają potwierdzenia";

const ITEM_PROPERTIES: Record<string, JsonSchemaProperty> = {
  file_path: { type: "string", minLength: 1, description: "Ścieżka pliku do zapisu. Domyślnie brak (wymagany, gdy files jest pominięty)." },
  content: { type: "string", description: "Treść do zapisania; wyklucza content_from. Domyślnie brak." },
  content_from: { type: "string", minLength: 1, description: "Ścieżka pliku z treścią do zapisania; wyklucza content. Domyślnie brak." },
  mode: { type: "string", enum: ["create", "overwrite", "append", "prepend"], description: "Tryb zapisu: create, overwrite, append albo prepend. Domyślnie overwrite." },
  expect_sha256: EXPECT_SHA,
  mkdir_parents: { type: "boolean", description: "Tworzy brakujące katalogi nadrzędne. Domyślnie false." },
  mode_octal: { type: "string", pattern: "^[0-7]{3,4}$", description: "Prawa pliku w zapisie ósemkowym (0644). Domyślnie prawa istniejącego pliku; nowy plik 0644." },
  eol: { type: "string", enum: ["keep", "lf", "crlf"], description: "Końce wierszy treści: keep, lf albo crlf. Domyślnie keep (CRLF tylko, gdy istniejący plik używa CRLF)." },
  target: { ...TARGET, description: "Zapis strukturalny: content zastępuje wartość klucza {key}, sekcję {section} albo symbol {symbol} istniejącego pliku, bez podawania całej treści. Domyślnie brak." },
};

const FILES: JsonSchemaProperty = {
  type: "array",
  minItems: 1,
  maxItems: 100,
  items: { type: "object", properties: ITEM_PROPERTIES, required: ["file_path"], additionalProperties: false },
  description: "Wsad plików zapisywanych jedną transakcją (wszystkie albo żaden); pozycja ma pola jak pojedynczy zapis. Same nowe pliki są zapisywane od razu, a wsad zmieniający istniejący plik zwraca podgląd z planem. Domyślnie brak.",
};

function contentOf(item: Record<string, unknown>, context: ToolContext, label: string): string {
  const direct = item["content"];
  const from = item["content_from"];
  if ((typeof direct === "string") === (typeof from === "string")) throw new ToolError("invalid_argument", label + "Podaj dokładnie jedno z pól content i content_from.");
  if (typeof direct === "string") return direct;
  const source = context.guard.check("read", from, context.cwd);
  if (!existsSync(source)) throw new ToolError("not_found", label + "Plik źródłowy nie istnieje: " + source + ".");
  const text = decodeText(readFileSync(source));
  if (text === null) throw new ToolError("binary", label + "Plik źródłowy nie jest tekstem UTF-8: " + source + ".");
  return text;
}

function shapeEol(file: LoadedFile, text: string, eol: unknown): string {
  if (eol === "lf") return toEol(text, "\n");
  if (eol === "crlf" || (file.exists && file.eol === "\r\n")) return toEol(text, "\r\n");
  return text;
}

/** Łączy dwie części treści na granicy wierszy: część pierwsza bez końcowego znaku nowego wiersza dostaje go, aby wiersze się nie skleiły. */
function joinLines(first: string, second: string, eol: string): string {
  return first === "" || second === "" || /[\r\n]$/.test(first) ? first + second : first + (eol === "" ? "\n" : eol) + second;
}

/** Treść po zapisie całego pliku: tryb zapisu, końce wierszy pliku i zachowany końcowy znak nowego wiersza. */
function wholeContent(file: LoadedFile, content: string, mode: WriteMode, eol: unknown): string {
  const joined = mode === "append" ? joinLines(file.text, content, file.eol) : mode === "prepend" ? joinLines(content, file.text, file.eol) : content;
  const shaped = shapeEol(file, joined, eol);
  const ending = file.eol;
  return file.exists && file.text.endsWith("\n") && shaped !== "" && !shaped.endsWith("\n") ? shaped + ending : shaped;
}

/** Cel zapisu całego pliku: elementy zmienione są celem, elementy znikające wymagają potwierdzenia. */
function wholeTarget(file: LoadedFile, after: string): string[] | null {
  if (!file.exists) return null;
  const report = analyzeImpact({ path: file.path, before: file.text, after });
  return [OUTSIDE_ELEMENTS, ...report.touched.filter((item) => item.effect === "changed").map((item) => item.path)];
}

function prepareWrite(item: Record<string, unknown>, context: ToolContext, settings: WriteSettings, label: string): PreparedWrite {
  const file = loadFile(context, item["file_path"], settings);
  const content = contentOf(item, context, label);
  const mode = (item["mode"] as WriteMode | undefined) ?? "overwrite";
  if (mode === "create" && file.exists) throw new ToolError("exists", label + "Plik już istnieje: " + file.path + ".", "Użyj mode=overwrite albo narzędzia Edit.");
  requireParent(file.path, item["mkdir_parents"] === true);
  const permissions = typeof item["mode_octal"] === "string" ? Number.parseInt(item["mode_octal"], 8) : null;
  if (item["target"] !== undefined) {
    if (!file.exists) throw new ToolError("not_found", label + "Zapis strukturalny wymaga istniejącego pliku: " + file.path + ".");
    checkFresh(context, file, item["expect_sha256"], settings);
    const step = runStep(file.path, file.text, parseSpec({ new_string: content, target: item["target"] }, label), { allowRemoval: false });
    return { file, content, after: step.text, target: step.targets, permissions, whole: false, nested: true };
  }
  if (mode === "overwrite") checkFresh(context, file, item["expect_sha256"], settings);
  if (mode === "overwrite" && typeof item["expect_sha256"] !== "string") requireUnraced(context, file.path);
  const after = wholeContent(file, content, mode, item["eol"]);
  return { file, content, after, target: wholeTarget(file, after), permissions, whole: mode === "overwrite" && file.exists };
}

function writeItems(input: Record<string, unknown>): Record<string, unknown>[] {
  const files = input["files"];
  if (Array.isArray(files)) {
    if (input["file_path"] !== undefined || input["content"] !== undefined) throw new ToolError("invalid_argument", "Lista files wyklucza pola file_path i content.");
    return files as Record<string, unknown>[];
  }
  if (typeof input["file_path"] !== "string") throw new ToolError("invalid_argument", "Podaj file_path albo listę files.");
  return [input];
}

function prepareAll(input: Record<string, unknown>, context: ToolContext, settings: WriteSettings, items: readonly Record<string, unknown>[]): PreparedWrite[] {
  const prepared = items.map((item, index) => prepareWrite(item, context, settings, Array.isArray(input["files"]) ? "files[" + String(index) + "]: " : ""));
  const paths = prepared.map((item) => item.file.path);
  if (new Set(paths).size !== paths.length) throw new ToolError("invalid_argument", "Lista files wymienia ten sam plik więcej niż raz.");
  return prepared;
}

/** Czy pozycja zmienia treść istniejącego pliku; wsad z taką pozycją przechodzi przez plan. */
function changesExisting(item: PreparedWrite): boolean {
  return item.file.exists && item.after !== item.file.text;
}

function editsOf(prepared: readonly PreparedWrite[]): FileEdit[] {
  return prepared.map((item) => ({ path: item.file.path, content: contentFor(item.file, item.after), target: item.target, ...(item.whole ? { whole: true } : {}), ...(item.nested === true ? { nested: true } : {}), ...(item.permissions === null || item.file.exists ? {} : { mode: item.permissions }) }));
}

function beforeOf(prepared: readonly PreparedWrite[]): Map<string, string | null> {
  return new Map(prepared.map((item) => [item.file.path, item.file.exists ? item.file.text : null]));
}

async function previewRows(input: Record<string, unknown>, context: ToolContext, prepared: readonly PreparedWrite[]): Promise<string[]> {
  const runner = syntaxRunner(context);
  const rows: string[] = [];
  for (const item of prepared) {
    const stat = diffStat(item.file.text, item.after);
    const fresh = newProblems(item.file.exists ? await checkSyntax(item.file.path, item.file.text, runner) : [], await checkSyntax(item.file.path, item.after, runner));
    const syntax = fresh.length === 0 ? "składnia OK" : "BŁĄD SKŁADNI " + fresh.map((problem) => describeProblem(item.file.path, problem)).join("; ");
    rows.push("PODGLĄD " + item.file.path + " +" + String(stat.added) + " -" + String(stat.removed) + " " + String(Buffer.byteLength(item.after)) + " B, " + syntax + " (nic nie zapisano)");
    if (input["diff"] !== "none" && input["diff"] !== "stat") rows.push(unifiedDiff(item.file.text, item.after, item.file.path).trimEnd());
  }
  return rows.filter((row) => row !== "");
}

function appliedRows(input: Record<string, unknown>, prepared: readonly PreparedWrite[], operation: OperationRecord | null): string[] {
  const rows: string[] = [];
  for (const item of prepared) {
    const record = operation?.files.find((file) => file.path === item.file.path);
    if (record === undefined || operation === null) {
      rows.push("OK " + item.file.path + " bez zmian");
      continue;
    }
    if (item.permissions !== null && item.file.exists) chmodSync(item.file.path, item.permissions);
    rows.push(okLine(record, operation));
    if (input["diff"] === "unified") rows.push(unifiedDiff(item.file.text, item.after, item.file.path).trimEnd());
  }
  return rows;
}

async function appliedResult(input: Record<string, unknown>, context: ToolContext, prepared: readonly PreparedWrite[], result: CommitResult): Promise<ToolResult> {
  const paths = prepared.map((item) => item.file.path);
  const rows = appliedRows(input, prepared, result.outcome.operation);
  rows.push(...(await leftoverReferences(context, prepared.flatMap((item) => (item.file.exists ? removedNames(item.file.path, item.file.text, item.after) : [])), paths)));
  if (result.warnings.length > 0) rows.push("UWAGA składnia: " + result.warnings.join("; "));
  const operation = result.outcome.operation;
  return { text: rows.join("\n"), data: { status: result.outcome.status, operation: operation?.id ?? null, files: operation?.files.map((file) => ({ path: file.path, sha256: file.afterHash, added: file.added, removed: file.removed })) ?? [] } };
}

/** Wiersze plików wsadu względem wspólnego katalogu: liczniki różnicy i rodzaj zmiany. */
function batchRows(prepared: readonly PreparedWrite[]): string[] {
  const root = commonRoot(prepared.map((item) => item.file.path));
  const rows = prepared.slice(0, FILES_SHOWN).map((item) => {
    const stat = diffStat(item.file.text, item.after);
    const kind = !item.file.exists ? "nowy" : changesExisting(item) ? "zmiana" : "bez zmian";
    return "  " + item.file.path.slice(root.length) + " +" + String(stat.added) + " -" + String(stat.removed) + " " + kind;
  });
  if (prepared.length > FILES_SHOWN) rows.push("  … i " + String(prepared.length - FILES_SHOWN) + " kolejnych plików");
  return [root, ...rows];
}

/** Podgląd wsadu z planem: alarm i nowy błąd składni są zgłaszane przed utworzeniem planu, a plan zapisuje treść każdej pozycji. */
async function planBatch(input: Record<string, unknown>, context: ToolContext, settings: WriteSettings, items: readonly Record<string, unknown>[], prepared: readonly PreparedWrite[]): Promise<ToolResult> {
  const paths = prepared.map((item) => item.file.path);
  const intended = stringList(input["intended"]) ?? [];
  const validate = validateMode(input, settings);
  const checked = await commit(context, { summary: "podgląd wsadu", edits: editsOf(prepared), before: beforeOf(prepared), intended, validate, preview: true, targetLabel: TARGET_LABEL });
  if (checked.outcome.status === "blocked") return outcomeResult(checked, paths.join(", "));
  const problems = validate === "reject" ? await plannedProblems(context, prepared) : [];
  if (problems.length > 0) return { text: "PLAN ODRZUCONY: wsad wprowadza nowy błąd składni, plan nie powstał.\n" + problems.map((row) => "  " + row).join("\n"), isError: true, data: { status: "rejected", problems } };
  const frozen = items.map((item, index) => {
    const { content_from: _source, ...rest } = item;
    return { ...rest, content: prepared[index]?.content ?? "" };
  });
  const existing = prepared.filter(changesExisting);
  const count = totals(prepared);
  const summary = "plików " + String(paths.length) + ", w tym zmienianych istniejących " + String(existing.length) + " (+" + String(count.added) + " -" + String(count.removed) + ")";
  const expected = Object.fromEntries(prepared.map((item) => [item.file.path, sha256(item.after)]));
  const plan = openSafety(context).plans.create<WritePlan>({ tool: context.call.tool, kind: "write_batch", summary, files: paths, payload: { items: frozen, intended, validate, expected } });
  const lines = [plan.id + ": " + summary + "; nic nie zapisano — wykonanie: action=apply plan_id=" + plan.id, ...batchRows(prepared), ...sampleRows(existing, settings.diffLines * 2)];
  return { text: lines.join("\n"), data: { status: "planned", plan_id: plan.id, files: paths, existing: existing.map((item) => item.file.path), added: count.added, removed: count.removed } };
}

/** Zapis jednego albo wielu plików jedną transakcją: alarm przy znikających elementach, kontrola składni z wycofaniem. */
async function runWrite(input: Record<string, unknown>, context: ToolContext): Promise<ToolResult> {
  const settings = readWriteSettings(context.env);
  const items = writeItems(input);
  return serialized(context, items.map((item) => item["file_path"]), () => writeFiles(input, context, settings, items));
}

async function writeFiles(input: Record<string, unknown>, context: ToolContext, settings: WriteSettings, items: Record<string, unknown>[]): Promise<ToolResult> {
  const prepared = prepareAll(input, context, settings, items);
  const preview = input["dry_run"] === true;
  if (!preview && Array.isArray(input["files"]) && prepared.some(changesExisting)) return planBatch(input, context, settings, items, prepared);
  const paths = prepared.map((item) => item.file.path);
  if (!preview) await requireWrite(context, paths, settings);
  const result = await commit(context, { summary: "zapis plików: " + String(paths.length), edits: editsOf(prepared), before: beforeOf(prepared), intended: stringList(input["intended"]), validate: validateMode(input, settings), preview, targetLabel: TARGET_LABEL });
  const status = result.outcome.status;
  if (status === "blocked" || status === "rolled_back") return outcomeResult(result, paths.join(", "));
  if (status === "preview") return { text: (await previewRows(input, context, prepared)).join("\n"), data: { status } };
  return appliedResult(input, context, prepared, result);
}

async function runPlan(input: Record<string, unknown>, context: ToolContext): Promise<ToolResult> {
  const settings = readWriteSettings(context.env);
  const items = writeItems(input);
  return serialized(context, items.map((item) => item["file_path"]), async () => planBatch(input, context, settings, items, prepareAll(input, context, settings, items)));
}

/** Wykonanie planu wsadu: plan sprawdza niezmienność plików, a treść wyliczona ponownie musi być zgodna z podglądem. */
async function runApply(input: Record<string, unknown>, context: ToolContext): Promise<ToolResult> {
  const settings = readWriteSettings(context.env);
  const plans = openSafety(context).plans;
  const id = String(input["plan_id"]);
  const files = Object.keys(plans.peek<Partial<WritePlan>>(id).payload.expected ?? {});
  return serialized(context, files, async () => {
    const plan = plans.redeem<WritePlan>(id, context.call.tool);
    const prepared = plan.payload.items.map((item, index) => prepareWrite(item, context, settings, "files[" + String(index) + "]: "));
    const drifted = prepared.filter((item) => plan.payload.expected[item.file.path] !== sha256(item.after)).map((item) => item.file.path);
    if (drifted.length > 0) throw new ToolError("plan_stale", "Wynik planu " + plan.id + " różni się od podglądu: " + drifted.join(", ") + ".", "Wykonaj podgląd ponownie.");
    await requireWrite(context, prepared.map((item) => item.file.path), settings);
    const result = await commit(context, { summary: "wykonanie " + plan.id + ": " + plan.summary, edits: editsOf(prepared), before: beforeOf(prepared), intended: plan.payload.intended, validate: plan.payload.validate, preview: false, targetLabel: TARGET_LABEL });
    if (result.outcome.status !== "applied") return outcomeResult(result, plan.id);
    return appliedResult(input, context, prepared, result);
  });
}

const write = defineCommandTool({
  name: "Write",
  description:
    "Zapisuje plik atomowo: tworzy, nadpisuje albo dopisuje treść; zapis strukturalny (target) zastępuje wartość klucza, sekcję albo symbol. Wsad files to jedna transakcja: same nowe pliki zapisuje od razu, a wsad zmieniający istniejące pliki zwraca podgląd z planem, który wykonuje action=apply. Nadpisanie, po którym z pliku znikają funkcje, klucze albo sekcje, wstrzymuje zapis alarmem; nowy błąd składni wycofuje zapis. Wynik: OK ścieżka +N -M sha=… op=op-N.",
  sideEffects: "write",
  annotations: { destructiveHint: true },
  defaultCommand: "write",
  shared: { verbosity: VERBOSITY },
  commands: {
    write: {
      description: "zapis pliku albo wsadu files; wsad zmieniający istniejące pliki daje podgląd z planem",
      properties: {
        ...ITEM_PROPERTIES,
        files: FILES,
        skip_if_identical: { type: "boolean", description: "Treść identyczna z plikiem nie tworzy operacji; wartość false jest przyjmowana dla zgodności i nie wymusza zapisu. Domyślnie true." },
        diff: DIFF,
        validate: VALIDATE,
        dry_run: { type: "boolean", description: "Zwraca różnicę, wynik kontroli składni i rozmiar bez zapisu. Domyślnie false." },
        intended: INTENDED,
      },
      run: runWrite,
    },
    plan: {
      description: "podgląd wsadu files z planem, także samych nowych plików; nic nie zapisuje",
      sideEffects: "read",
      properties: { files: FILES, validate: VALIDATE, intended: INTENDED },
      required: ["files"],
      run: runPlan,
    },
    apply: {
      description: "wykonanie planu wsadu jedną transakcją",
      properties: { plan_id: PLAN_ID },
      required: ["plan_id"],
      run: runApply,
    },
  },
});

export { write };
