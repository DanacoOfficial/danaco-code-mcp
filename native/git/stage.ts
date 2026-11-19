// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { join } from "node:path";
import { ToolError, defineCommandTool } from "../core/index.ts";
import type { ToolContext, ToolResult } from "../core/index.ts";
import { openSafety } from "../safety/index.ts";
import { COMMON, PATHS, PLAN, REPO, capped, finish, flag, isVerbose, list, signed, text } from "./common.ts";
import type { Input } from "./common.ts";
import { createCheckpoint } from "./checkpoint.ts";
import { checkFiles } from "./commit.ts";
import { buildPatch, fileData, fileLabel, hunkHash, hunkId, parseNumstat, renderFiles, splitPatch, totals } from "./patch.ts";
import type { Hunk, PatchFile } from "./patch.ts";
import { checkBranch } from "./policy.ts";
import { DIFF_FLAGS, Git } from "./runner.ts";
import { changedPaths } from "./status.ts";

interface Selection {
  file: PatchFile;
  hunks: Hunk[];
}

interface RestorePlan {
  root: string;
  patch: string;
  files: string[];
}

const TOOL = "GitStage";
const HUNK_ID = /^(.+)#(\d+)(?::([0-9a-f]{6}))?$/;
const STASH_REF = "^stash@\\{[0-9]+\\}$";
const STASH_FORMAT = "%gd%x1f%h%x1f%cI%x1f%gs";

const HUNKS = {
  hunks: { type: "array" as const, items: { type: "string" as const, minLength: 3 }, maxItems: 200, description: "Fragmenty zmian w postaci plik#numer albo plik#numer:odcisk z polecenia list. Domyślnie brak." },
};

/** Zmiany plików z fragmentami: indeks względem HEAD (`cached`) albo drzewo robocze względem indeksu. */
async function fileHunks(git: Git, root: string, cached: boolean, paths: readonly string[], binary = false): Promise<PatchFile[]> {
  const args = ["diff", ...DIFF_FLAGS, "--no-renames", "-U3", ...(binary ? ["--binary"] : []), ...(cached ? ["--cached"] : []), "--", ...git.specs(paths)];
  return splitPatch(await git.run(root, args));
}

function parseHunkId(id: string): { path: string; number: number; hash: string } {
  const match = HUNK_ID.exec(id);
  if (match === null) throw new ToolError("invalid_argument", "Niepoprawny identyfikator fragmentu: " + id + ".", "Postać: plik#numer; wykaz: GitStage action=list.");
  return { path: match[1] ?? "", number: Number(match[2]), hash: match[3] ?? "" };
}

/** Wybiera fragmenty po identyfikatorach; odcisk niezgodny z bieżącą treścią oznacza nieaktualny wykaz. */
async function selectHunks(git: Git, root: string, cached: boolean, ids: readonly string[]): Promise<Selection[]> {
  const wanted = ids.map(parseHunkId);
  const paths = [...new Set(wanted.map((item) => item.path))];
  const files = await fileHunks(git, root, cached, git.relativePaths(root, paths, "write"));
  const selections = new Map<string, Selection>();
  for (const item of wanted) {
    const file = files.find((candidate) => candidate.path === item.path);
    const hunk = file?.hunks[item.number - 1];
    if (file === undefined || hunk === undefined) throw new ToolError("not_found", "Nie ma fragmentu " + item.path + "#" + String(item.number) + ".", "Odśwież wykaz: GitStage action=list.");
    if (item.hash !== "" && item.hash !== hunkHash(hunk)) throw new ToolError("stale_hunk", "Fragment " + item.path + "#" + String(item.number) + " zmienił się od wykazu.", "Odśwież wykaz: GitStage action=list.");
    const selection = selections.get(file.path) ?? { file, hunks: [] };
    if (!selection.hunks.includes(hunk)) selection.hunks.push(hunk);
    selections.set(file.path, selection);
  }
  for (const selection of selections.values()) selection.hunks.sort((left, right) => left.oldStart - right.oldStart);
  return [...selections.values()];
}

function patchOf(selections: readonly Selection[]): string {
  return selections.map((selection) => buildPatch(selection.file, selection.hunks)).join("");
}

async function applyPatch(git: Git, root: string, patch: string, flags: string[]): Promise<void> {
  const done = await git.exec(root, ["apply", "--whitespace=nowarn", ...flags, "-"], { mode: "plumbing", stdin: patch });
  if (done.code !== 0) throw new ToolError("git_failed", "Nie udało się zastosować fragmentów: " + done.stderr.trim().slice(0, 300), "Odśwież wykaz: GitStage action=list.");
}

async function indexSummary(git: Git, root: string): Promise<{ note: string; files: number; added: number; removed: number }> {
  const files = parseNumstat(await git.run(root, ["diff", ...DIFF_FLAGS, "--cached", "--numstat", "-z"], { allowFailure: true }));
  const sum = totals(files);
  return { note: "indeks: pliki " + String(files.length) + " " + signed(sum.added, sum.removed), files: files.length, added: sum.added, removed: sum.removed };
}

/** Otwiera repozytorium do zmiany indeksu albo plików; gałąź chroniona jest odrzucana. */
async function openForWrite(input: Input, context: ToolContext): Promise<{ git: Git; root: string }> {
  const git = new Git(context);
  const root = await git.resolve(input["repo"], "write");
  checkBranch(await git.headBranch(root), git.settings);
  return { git, root };
}

function requireSelection(input: Input): { paths: string[]; hunks: string[] } {
  const paths = list(input, "paths");
  const hunks = list(input, "hunks");
  if (paths.length === 0 && hunks.length === 0) throw new ToolError("invalid_argument", "Wymagane jest pole paths albo hunks.");
  return { paths, hunks };
}

function hunkLines(file: PatchFile, verbose: boolean): string[] {
  return file.hunks.flatMap((hunk, index) => {
    const head = "  " + hunkId(file, index) + " " + hunk.header + " " + signed(hunk.added, hunk.removed);
    return verbose ? [head, ...hunk.lines] : [head];
  });
}

async function runList(input: Input, context: ToolContext): Promise<ToolResult> {
  const git = new Git(context);
  const root = await git.resolve(input["repo"]);
  const cached = flag(input, "staged");
  const paths = git.relativePaths(root, list(input, "paths"));
  const all = await fileHunks(git, root, cached, paths);
  const files = all.filter((file) => !git.isHidden(root, file.path));
  const untracked = cached ? [] : (await changedPaths(git, root, git.specs(paths))).status.untracked.filter((path) => !git.isHidden(root, path));
  const sum = totals(files);
  const lines = [(cached ? "indeks" : "robocze") + ": pliki " + String(files.length) + " " + signed(sum.added, sum.removed) + (all.length > files.length ? " | ukryte polityką " + String(all.length - files.length) : "")];
  for (const file of files) lines.push(fileLabel(file), ...hunkLines(file, isVerbose(input)));
  if (untracked.length > 0) lines.push("nieśledzone (dodanie przez paths): " + capped(untracked, 20).join(", "));
  const data = { root, staged: cached, files: files.map((file) => ({ ...fileData(file), hunk_ids: file.hunks.map((_hunk, index) => hunkId(file, index)) })), untracked };
  return finish(input, lines.join("\n"), data);
}

async function runAdd(input: Input, context: ToolContext): Promise<ToolResult> {
  const { git, root } = await openForWrite(input, context);
  const { paths, hunks } = requireSelection(input);
  const relative = git.relativePaths(root, paths, "write");
  if (relative.length > 0) {
    const changed = (await changedPaths(git, root, git.specs(relative))).paths;
    if (changed.length === 0 && hunks.length === 0) throw new ToolError("no_match", "Brak zmian we wskazanych ścieżkach.");
    checkFiles(git, root, changed);
    await git.run(root, ["add", "--", ...git.specs(relative)], { mode: "write" });
  }
  const selections = hunks.length > 0 ? await selectHunks(git, root, false, hunks) : [];
  checkFiles(git, root, selections.map((selection) => selection.file.path));
  if (selections.length > 0) await applyPatch(git, root, patchOf(selections), ["--cached"]);
  const count = selections.reduce((sum, selection) => sum + selection.hunks.length, 0);
  const summary = await indexSummary(git, root);
  context.audit({ event: "stage_add", paths: relative.length, hunks: count });
  return finish(input, "dodano do indeksu: ścieżki " + String(relative.length) + ", fragmenty " + String(count) + " | " + summary.note, { root, action: "add", paths: relative, hunks: count, index: summary });
}

async function runUnstage(input: Input, context: ToolContext): Promise<ToolResult> {
  const { git, root } = await openForWrite(input, context);
  const { paths, hunks } = requireSelection(input);
  const relative = git.relativePaths(root, paths, "write");
  if (relative.length > 0) {
    const args = (await git.head(root)) === "" ? ["rm", "--cached", "-r", "-q", "--"] : ["restore", "--staged", "--"];
    await git.run(root, [...args, ...git.specs(relative)], { mode: "plumbing" });
  }
  const selections = hunks.length > 0 ? await selectHunks(git, root, true, hunks) : [];
  if (selections.length > 0) await applyPatch(git, root, patchOf(selections), ["--cached", "-R"]);
  const count = selections.reduce((sum, selection) => sum + selection.hunks.length, 0);
  const summary = await indexSummary(git, root);
  context.audit({ event: "stage_unstage", paths: relative.length, hunks: count });
  return finish(input, "zdjęto z indeksu: ścieżki " + String(relative.length) + ", fragmenty " + String(count) + " | " + summary.note, { root, action: "unstage", paths: relative, hunks: count, index: summary });
}

async function runStashPush(input: Input, context: ToolContext): Promise<ToolResult> {
  const { git, root } = await openForWrite(input, context);
  const relative = git.relativePaths(root, list(input, "paths"), "write");
  const specs = git.specs(relative);
  const withUntracked = flag(input, "include_untracked", true);
  const { status, paths } = await changedPaths(git, root, specs);
  const candidates = withUntracked ? paths : paths.filter((path) => !status.untracked.includes(path));
  const skipped = candidates.filter((path) => git.isHidden(root, path));
  const count = candidates.length - skipped.length;
  if (count === 0) throw new ToolError("no_match", "Brak zmian do odłożenia.");
  const message = text(input, "message") || "schowek Danaco";
  const scope = [...(specs.length > 0 ? specs : [":(top)"]), ...git.excludeSpecs(skipped)];
  await git.run(root, ["stash", "push", ...(withUntracked ? ["--include-untracked"] : []), "-m", message, "--", ...scope], { mode: "write" });
  const short = (await git.run(root, ["rev-parse", "--short", "--verify", "--quiet", "refs/stash"], { allowFailure: true })).trim();
  context.audit({ event: "stash_push", files: count });
  const note = skipped.length > 0 ? " | pominięte polityką " + String(skipped.length) : "";
  return finish(input, "stash@{0} " + short + " " + message + " | pliki " + String(count) + note + " | powrót: GitStage action=stash_apply", { root, action: "stash_push", stash: "stash@{0}", hash: short, files: count, skipped });
}

async function runStashList(input: Input, context: ToolContext): Promise<ToolResult> {
  const git = new Git(context);
  const root = await git.resolve(input["repo"]);
  const output = await git.run(root, ["stash", "list", "--format=" + STASH_FORMAT]);
  const entries = output.split("\n").filter((line) => line !== "").map((line) => {
    const [stash = "", hash = "", date = "", label = ""] = line.split("\x1f");
    return { stash, hash, date, label };
  });
  const lines = entries.map((entry) => entry.stash + " " + entry.hash + " " + entry.date.slice(0, 16) + " " + entry.label);
  return finish(input, entries.length === 0 ? "schowek pusty" : lines.join("\n"), { root, count: entries.length, entries });
}

async function runStashApply(input: Input, context: ToolContext): Promise<ToolResult> {
  const { git, root } = await openForWrite(input, context);
  const stash = text(input, "stash") || "stash@{0}";
  const hash = (await git.run(root, ["rev-parse", "--verify", "--quiet", stash], { allowFailure: true })).trim();
  if (hash === "") throw new ToolError("not_found", "Nie ma wpisu schowka " + stash + ".", "Wykaz: GitStage action=stash_list.");
  const label = (await git.run(root, ["log", "-1", "--format=%s", hash, "--"])).trim();
  await git.run(root, ["stash", "apply", stash], { mode: "write" });
  context.audit({ event: "stash_apply", stash });
  return finish(input, "zastosowano " + stash + ": " + label + " | wpis schowka pozostaje", { root, action: "stash_apply", stash, label });
}

async function previewRestore(input: Input, context: ToolContext): Promise<ToolResult> {
  const { git, root } = await openForWrite(input, context);
  const { paths, hunks } = requireSelection(input);
  const relative = git.relativePaths(root, paths, "write");
  const whole: Selection[] = relative.length > 0 ? (await fileHunks(git, root, false, relative, true)).map((file) => ({ file, hunks: file.hunks })) : [];
  const partial = hunks.length > 0 ? (await selectHunks(git, root, false, hunks)).filter((selection) => !whole.some((item) => item.file.path === selection.file.path)) : [];
  const selections = [...whole, ...partial].filter((selection) => !git.isHidden(root, selection.file.path));
  if (selections.length === 0) throw new ToolError("no_match", "Brak zmian roboczych do odrzucenia we wskazanym zakresie.");
  const shown = selections.map((selection) => ({ ...selection.file, hunks: selection.hunks, added: selection.hunks.reduce((sum, hunk) => sum + hunk.added, 0), removed: selection.hunks.reduce((sum, hunk) => sum + hunk.removed, 0) }));
  const names = shown.map((file) => file.path);
  const sum = totals(shown);
  const summary = "odrzucenie zmian roboczych: pliki " + String(names.length) + " " + signed(sum.added, sum.removed);
  const payload: RestorePlan = { root, patch: patchOf(selections), files: names };
  const plan = openSafety(context).plans.create({ tool: TOOL, kind: "stage_restore", summary, files: names.map((name) => join(root, name)), payload });
  const lines = [plan.id + " " + summary + " (zmiany poniżej zostaną utracone z plików; przed wykonaniem powstaje punkt kontrolny)", "wykonanie: GitStage action=restore plan_id=" + plan.id, renderFiles(shown)];
  return finish(input, lines.join("\n"), { root, plan_id: plan.id, files: shown.map(fileData), added: sum.added, removed: sum.removed });
}

async function applyRestore(input: Input, context: ToolContext): Promise<ToolResult> {
  const plan = openSafety(context).plans.redeem<RestorePlan>(text(input, "plan_id"), TOOL).payload;
  const git = new Git(context);
  const root = await git.resolve(plan.root, "write");
  checkBranch(await git.headBranch(root), git.settings);
  const decision = await context.permission({ tool: TOOL, sideEffects: "write", input, target: plan.files.join(", ") });
  if (decision.behavior !== "allow") throw new ToolError("permission_denied", "Brak zgody na odrzucenie zmian roboczych.");
  const checkpoint = await createCheckpoint(git, root, "przed odrzuceniem zmian roboczych");
  await applyPatch(git, root, plan.patch, ["-R"]);
  context.audit({ event: "stage_restore", files: plan.files.length, checkpoint: checkpoint.id });
  const body = "odrzucono zmiany robocze: pliki " + String(plan.files.length) + " | punkt kontrolny " + checkpoint.id + " | cofnięcie: GitCheckpoint action=restore checkpoint_id=" + checkpoint.id;
  return finish(input, body, { root, action: "restore", files: plan.files, checkpoint: checkpoint.id });
}

async function runRestore(input: Input, context: ToolContext): Promise<ToolResult> {
  return text(input, "plan_id") !== "" ? applyRestore(input, context) : previewRestore(input, context);
}

const gitStage = defineCommandTool({
  name: TOOL,
  description:
    "Selektywna praca z indeksem i zmianami roboczymi: wykaz fragmentów zmian z identyfikatorami, dodanie do indeksu i zdjęcie z indeksu całych ścieżek albo pojedynczych fragmentów, odłożenie zmian do schowka (stash) i ich ponowne zastosowanie oraz odrzucenie zmian roboczych w dwóch krokach z punktem kontrolnym przed wykonaniem. Odmawia na gałęziach chronionych i dla plików z poświadczeniami. Rewizję tworzy GitCommit, punkt powrotu GitCheckpoint.",
  sideEffects: "write",
  defaultCommand: "list",
  shared: { ...REPO, ...COMMON },
  commands: {
    list: {
      description: "wykaz zmian z identyfikatorami fragmentów",
      sideEffects: "read",
      properties: { ...PATHS, staged: { type: "boolean", description: "Wykaz fragmentów indeksu (do polecenia unstage) zamiast zmian roboczych. Domyślnie false." } },
      run: runList,
    },
    add: { description: "dodaje do indeksu ścieżki albo fragmenty", properties: { ...PATHS, ...HUNKS }, run: runAdd },
    unstage: { description: "zdejmuje z indeksu ścieżki albo fragmenty; pliki robocze bez zmian", properties: { ...PATHS, ...HUNKS }, run: runUnstage },
    stash_push: {
      description: "odkłada zmiany robocze do schowka",
      properties: {
        ...PATHS,
        message: { type: "string", maxLength: 200, description: "Opis wpisu schowka. Domyślnie „schowek Danaco”." },
        include_untracked: { type: "boolean", description: "Odkłada także pliki nieśledzone. Domyślnie true." },
      },
      run: runStashPush,
    },
    stash_list: { description: "wykaz wpisów schowka", sideEffects: "read", run: runStashList },
    stash_apply: {
      description: "stosuje wpis schowka; wpis pozostaje",
      properties: { stash: { type: "string", pattern: STASH_REF, description: "Wpis schowka w postaci stash@{N}. Domyślnie stash@{0}." } },
      run: runStashApply,
    },
    restore: {
      description: "odrzuca zmiany robocze ścieżek albo fragmentów: bez plan_id podgląd, z plan_id wykonanie",
      properties: { ...PATHS, ...HUNKS, ...PLAN },
      run: runRestore,
    },
  },
});

export { gitStage, fileHunks, selectHunks };
