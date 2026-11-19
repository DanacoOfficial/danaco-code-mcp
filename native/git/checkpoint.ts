// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { copyFileSync, existsSync, mkdirSync, renameSync, rmSync, statSync, utimesSync } from "node:fs";
import { dirname, join } from "node:path";
import { ToolError, defineCommandTool } from "../core/index.ts";
import type { ToolContext, ToolResult } from "../core/index.ts";
import { openSafety } from "../safety/index.ts";
import { COMMON, PATHS, PLAN, REPO, capped, finish, flag, integer, isQuiet, list, signed, text } from "./common.ts";
import type { Input } from "./common.ts";
import { collectPatch } from "./diff.ts";
import { fileData, renderFiles, splitPatch, totals } from "./patch.ts";
import type { PatchFile } from "./patch.ts";
import { DIFF_FLAGS, Git } from "./runner.ts";
import { changedPaths } from "./status.ts";

interface Checkpoint {
  id: string;
  commit: string;
  date: string;
  label: string;
}

interface Snapshot {
  tree: string;
  /** Zmienione pliki z poświadczeniami i ścieżki chronione, których treść nie trafia do punktu kontrolnego. */
  skipped: string[];
}

interface RestorePlan {
  root: string;
  id: string;
  commit: string;
  tree: string;
  paths: string[];
  overwrite: string[];
  create: string[];
  remove: string[];
}

const TOOL = "GitCheckpoint";
const REF_PREFIX = "refs/danaco/checkpoints/";
const IDENTITY = { GIT_AUTHOR_NAME: "Danaco Agent", GIT_AUTHOR_EMAIL: "support@danaco-group.pl", GIT_COMMITTER_NAME: "Danaco Agent", GIT_COMMITTER_EMAIL: "support@danaco-group.pl" };
const LIST_FORMAT = ["%(refname:lstrip=3)", "%(objectname:short)", "%(creatordate:iso-strict)", "%(contents:subject)"].join("\x1f");
const CREATE_ATTEMPTS = 5;
const SHOWN_FILES = 20;
let indexCounter = 0;

/** Kopiuje indeks z czasem modyfikacji oryginału: git porównuje z nim czas pliku, aby wykryć zmianę z tej samej sekundy. */
function copyIndex(source: string, target: string): void {
  if (!existsSync(source)) return;
  copyFileSync(source, target);
  const stat = statSync(source);
  utimesSync(target, stat.atime, stat.mtime);
}

/** Zapisuje stan drzewa roboczego jako obiekt drzewa git przez indeks tymczasowy w katalogu sesji; indeks repozytorium i gałęzie pozostają nietknięte. */
async function snapshotTree(git: Git, root: string): Promise<Snapshot> {
  const directory = await git.gitDirectory(root);
  indexCounter += 1;
  const indexPath = join(git.context.session.area("git"), "index-" + git.context.call.id + "-" + String(indexCounter));
  copyIndex(join(directory, "index"), indexPath);
  const { paths } = await changedPaths(git, root);
  const skipped = paths.filter((path) => git.isHidden(root, path));
  const env = { GIT_INDEX_FILE: indexPath };
  try {
    await git.run(root, ["add", "-A", "--", ":(top)", ...git.excludeSpecs(skipped)], { mode: "plumbing", env });
    return { tree: (await git.run(root, ["write-tree"], { mode: "plumbing", env })).trim(), skipped };
  } finally {
    rmSync(indexPath, { force: true });
    rmSync(indexPath + ".lock", { force: true });
  }
}

function numberOf(id: string): number {
  return Number(/^cp-(\d+)$/.exec(id)?.[1] ?? 0);
}

async function listCheckpoints(git: Git, root: string): Promise<Checkpoint[]> {
  const output = await git.run(root, ["for-each-ref", "--format=" + LIST_FORMAT, REF_PREFIX]);
  const entries = output.split("\n").filter((line) => line !== "").map((line) => {
    const [id = "", commit = "", date = "", label = ""] = line.split("\x1f");
    return { id, commit, date, label };
  });
  return entries.sort((left, right) => numberOf(right.id) - numberOf(left.id));
}

/** Tworzy punkt kontrolny: rewizję poza gałęziami wskazywaną przez `refs/danaco/checkpoints/cp-N`. */
async function createCheckpoint(git: Git, root: string, label: string, known?: Snapshot): Promise<Checkpoint & Snapshot> {
  const snapshot = known ?? (await snapshotTree(git, root));
  const head = await git.head(root);
  const branch = await git.headBranch(root);
  const subject = label === "" ? "punkt kontrolny" : label.split("\n")[0] ?? "";
  const message = subject + "\n\nbranch: " + (branch === "" ? "(HEAD odłączony)" : branch) + "\nhead: " + head + "\n";
  const commit = (await git.run(root, ["commit-tree", snapshot.tree, ...(head === "" ? [] : ["-p", head]), "-F", "-"], { mode: "plumbing", stdin: message, env: IDENTITY })).trim();
  const highest = (await listCheckpoints(git, root)).reduce((top, entry) => Math.max(top, numberOf(entry.id)), 0);
  for (let attempt = 1; attempt <= CREATE_ATTEMPTS; attempt += 1) {
    const id = "cp-" + String(highest + attempt);
    const created = await git.exec(root, ["update-ref", REF_PREFIX + id, commit, ""], { mode: "plumbing" });
    if (created.code === 0) return { id, commit, date: new Date(git.context.clock.now()).toISOString(), label: subject, ...snapshot };
  }
  throw new ToolError("git_failed", "Nie udało się zapisać odwołania punktu kontrolnego.");
}

async function resolveCheckpoint(git: Git, root: string, id: string, field = "checkpoint_id"): Promise<string> {
  if (!/^cp-\d+$/.test(id)) throw new ToolError("invalid_argument", "Pole " + field + " wymaga identyfikatora cp-N.");
  const commit = (await git.run(root, ["rev-parse", "--verify", "--quiet", REF_PREFIX + id + "^{commit}"], { allowFailure: true })).trim();
  if (commit === "") throw new ToolError("not_found", "Nie ma punktu kontrolnego " + id + ".", "Wykaz: GitCheckpoint action=list.");
  return commit;
}

async function runCreate(input: Input, context: ToolContext): Promise<ToolResult> {
  const git = new Git(context);
  const root = await git.resolve(input["repo"], "write");
  const created = await createCheckpoint(git, root, text(input, "label"));
  const head = await git.head(root);
  const changed = head === "" ? [] : splitPatch(await git.run(root, ["diff", ...DIFF_FLAGS, "-U0", head, created.commit]));
  const sum = totals(changed);
  context.audit({ event: "checkpoint_create", id: created.id, commit: created.commit });
  const skipped = created.skipped.length > 0 ? " | pominięte polityką " + String(created.skipped.length) : "";
  const body = created.id + " " + created.commit.slice(0, 7) + " " + created.label + " | względem HEAD: pliki " + String(changed.length) + " " + signed(sum.added, sum.removed) + skipped;
  return finish(input, body, { root, id: created.id, commit: created.commit, label: created.label, files: changed.length, added: sum.added, removed: sum.removed, skipped: created.skipped });
}

async function runList(input: Input, context: ToolContext): Promise<ToolResult> {
  const git = new Git(context);
  const root = await git.resolve(input["repo"]);
  const all = await listCheckpoints(git, root);
  const shown = all.slice(0, integer(input, "limit", 20));
  const lines = shown.map((entry) => entry.id + " " + entry.date.slice(0, 16) + " " + entry.commit + " " + entry.label);
  if (all.length > shown.length) lines.push("… +" + String(all.length - shown.length));
  return finish(input, all.length === 0 ? "brak punktów kontrolnych" : lines.join("\n"), { root, count: all.length, checkpoints: shown });
}

async function runCompare(input: Input, context: ToolContext): Promise<ToolResult> {
  const git = new Git(context);
  const root = await git.resolve(input["repo"]);
  const from = await resolveCheckpoint(git, root, text(input, "checkpoint_id"));
  const against = text(input, "against");
  const to = against === "" ? (await snapshotTree(git, root)).tree : await resolveCheckpoint(git, root, against, "against");
  const paths = git.relativePaths(root, list(input, "paths"));
  const statOnly = flag(input, "stat");
  const collected = await collectPatch(git, root, ["diff", ...DIFF_FLAGS, "-M", "-U" + String(statOnly ? 0 : integer(input, "context", 3)), from, to, "--", ...git.specs(paths)]);
  const sum = totals(collected.files);
  const head = text(input, "checkpoint_id") + " → " + (against === "" ? "stan roboczy" : against);
  const body = head + "\n" + renderFiles(collected.files, { statOnly, hidden: collected.hidden, quiet: isQuiet(input) });
  return finish(input, body, { root, from: text(input, "checkpoint_id"), to: against === "" ? "working" : against, files: collected.files.map(fileData), added: sum.added, removed: sum.removed, hidden_by_policy: collected.hidden });
}

function restoreLists(git: Git, root: string, files: PatchFile[]): Pick<RestorePlan, "overwrite" | "create" | "remove"> & { skipped: string[] } {
  const skipped = files.filter((file) => git.isHidden(root, file.path)).map((file) => file.path);
  const usable = files.filter((file) => !skipped.includes(file.path));
  const of = (status: string[]): string[] => usable.filter((file) => status.includes(file.status)).map((file) => file.path);
  return { overwrite: of(["M", "R"]), create: of(["A"]), remove: of(["D"]), skipped };
}

function restoreCounts(plan: Pick<RestorePlan, "overwrite" | "create" | "remove">, done: boolean): string {
  const words = done ? ["nadpisano", "utworzono", "do kosza"] : ["nadpisanie", "utworzenie", "usunięcie do kosza"];
  return words[0] + " " + String(plan.overwrite.length) + ", " + words[1] + " " + String(plan.create.length) + ", " + words[2] + " " + String(plan.remove.length);
}

async function previewRestore(input: Input, context: ToolContext, git: Git, root: string): Promise<ToolResult> {
  const id = text(input, "checkpoint_id");
  const commit = await resolveCheckpoint(git, root, id);
  const paths = git.relativePaths(root, list(input, "paths"), "write");
  const now = await snapshotTree(git, root);
  const files = splitPatch(await git.run(root, ["diff", ...DIFF_FLAGS, "--no-renames", "-U1", now.tree, commit, "--", ...git.specs(paths)]));
  const lists = restoreLists(git, root, files);
  const affected = [...lists.overwrite, ...lists.create, ...lists.remove];
  if (affected.length === 0) return finish(input, "bez zmian: stan roboczy jest zgodny z " + id, { root, id, changed: 0 });
  const payload: RestorePlan = { root, id, commit, tree: now.tree, paths, overwrite: lists.overwrite, create: lists.create, remove: lists.remove };
  const summary = "przywrócenie " + id + ": " + restoreCounts(payload, false);
  const plan = openSafety(context).plans.create({ tool: TOOL, kind: "checkpoint_restore", summary, files: affected.map((path) => join(root, path)), payload });
  const visible = files.filter((file) => affected.includes(file.path));
  const lines = [plan.id + " " + summary + (lists.skipped.length > 0 ? " | pominięte polityką " + String(lists.skipped.length) : ""), "wykonanie: GitCheckpoint action=restore plan_id=" + plan.id, renderFiles(visible)];
  return finish(input, lines.join("\n"), { root, plan_id: plan.id, id, ...lists, files: visible.map(fileData) });
}

/** Przenosi plik do kosza sesji; między systemami plików kopiuje i usuwa źródło. */
function moveToTrash(root: string, path: string, trash: string): void {
  const source = join(root, path);
  if (!existsSync(source)) return;
  const target = join(trash, path);
  mkdirSync(dirname(target), { recursive: true, mode: 0o700 });
  try {
    renameSync(source, target);
  } catch {
    copyFileSync(source, target);
    rmSync(source, { force: true });
  }
}

async function applyRestore(input: Input, context: ToolContext, git: Git): Promise<ToolResult> {
  const plan = openSafety(context).plans.redeem<RestorePlan>(text(input, "plan_id"), TOOL).payload;
  const root = await git.resolve(plan.root, "write");
  const now = await snapshotTree(git, root);
  if (now.tree !== plan.tree) throw new ToolError("plan_stale", "Drzewo robocze zmieniło się po podglądzie; plan utracił ważność.", "Powtórz podgląd: GitCheckpoint action=restore checkpoint_id=" + plan.id + ".");
  const decision = await context.permission({ tool: TOOL, sideEffects: "write", input, target: root });
  if (decision.behavior !== "allow") throw new ToolError("permission_denied", "Brak zgody na przywrócenie punktu kontrolnego.");
  const before = await createCheckpoint(git, root, "przed przywróceniem " + plan.id, now);
  const trash = join(context.session.area("git"), "trash", context.call.id);
  for (const path of plan.remove) moveToTrash(root, path, trash);
  const restored = [...plan.overwrite, ...plan.create];
  if (restored.length > 0)
    await git.run(root, ["restore", "--source=" + plan.commit, "--worktree", "--pathspec-from-file=-", "--pathspec-file-nul"], { mode: "plumbing", stdin: restored.join("\0"), env: { GIT_LITERAL_PATHSPECS: "1" } });
  const after = await snapshotTree(git, root);
  const left = (await git.run(root, ["diff", "--name-only", "-z", "--no-renames", after.tree, plan.commit, "--", ...git.specs(plan.paths)])).split("\0").filter((path) => path !== "" && !git.isHidden(root, path));
  context.audit({ event: "checkpoint_restore", id: plan.id, before: before.id, files: restored.length + plan.remove.length });
  const tail = " | stan sprzed: " + before.id + (plan.remove.length > 0 ? " | kosz: " + trash : "");
  const data = { root, id: plan.id, before: before.id, trash: plan.remove.length > 0 ? trash : "", overwritten: plan.overwrite, created: plan.create, removed: plan.remove, mismatched: left };
  if (left.length > 0) return finish(input, "WERYFIKACJA NIEUDANA: po przywróceniu " + plan.id + " różni się plików " + String(left.length) + ": " + capped(left, SHOWN_FILES).join(", ") + tail, data, true);
  return finish(input, "przywrócono " + plan.id + ": " + restoreCounts(plan, true) + tail, data);
}

async function runRestore(input: Input, context: ToolContext): Promise<ToolResult> {
  const git = new Git(context);
  if (text(input, "plan_id") !== "") return applyRestore(input, context, git);
  if (text(input, "checkpoint_id") === "") throw new ToolError("invalid_argument", "Polecenie restore wymaga pola checkpoint_id (podgląd) albo plan_id (wykonanie).");
  return previewRestore(input, context, git, await git.resolve(input["repo"], "write"));
}

const CHECKPOINT_ID = { type: "string" as const, pattern: "^cp-[0-9]+$", description: "Identyfikator punktu kontrolnego (cp-N). Domyślnie brak." };

const gitCheckpoint = defineCommandTool({
  name: TOOL,
  description:
    "Punkty kontrolne drzewa roboczego: migawka wszystkich zmian (także plików nieśledzonych) zapisana jako obiekt git poza gałęziami, bez zmiany historii, indeksu i plików. Służy jako punkt powrotu przed ryzykowną zmianą. Przywrócenie przebiega w dwóch krokach: podgląd z planem, potem wykonanie z plan_id; stan sprzed przywrócenia zapisuje kolejny punkt kontrolny, a pliki usuwane trafiają do kosza sesji. Pliki z poświadczeniami są pomijane.",
  sideEffects: "write",
  defaultCommand: "list",
  shared: { ...REPO, ...COMMON },
  commands: {
    create: {
      description: "tworzy punkt kontrolny stanu roboczego",
      properties: { label: { type: "string", maxLength: 200, description: "Etykieta punktu kontrolnego. Domyślnie „punkt kontrolny”." } },
      run: runCreate,
    },
    list: {
      description: "wykaz punktów kontrolnych od najnowszego",
      sideEffects: "read",
      properties: { limit: { type: "integer", minimum: 1, maximum: 500, description: "Najwyżej tyle punktów kontrolnych. Domyślnie 20." } },
      run: runList,
    },
    compare: {
      description: "różnica od punktu kontrolnego do stanu roboczego albo innego punktu",
      sideEffects: "read",
      properties: {
        checkpoint_id: CHECKPOINT_ID,
        against: { type: "string", pattern: "^cp-[0-9]+$", description: "Drugi punkt kontrolny porównania. Domyślnie bieżący stan roboczy." },
        stat: { type: "boolean", description: "Tylko zestawienie zmian zamiast fragmentów. Domyślnie false." },
        context: { type: "integer", minimum: 0, maximum: 100, description: "Liczba wierszy kontekstu. Domyślnie 3." },
        ...PATHS,
      },
      required: ["checkpoint_id"],
      run: runCompare,
    },
    restore: {
      description: "przywraca pliki do stanu punktu kontrolnego: bez plan_id podgląd, z plan_id wykonanie",
      properties: { checkpoint_id: CHECKPOINT_ID, ...PATHS, ...PLAN },
      run: runRestore,
    },
  },
});

export { gitCheckpoint, snapshotTree, createCheckpoint, listCheckpoints, resolveCheckpoint, moveToTrash };
export type { Checkpoint, Snapshot };
