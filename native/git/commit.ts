// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { existsSync, readFileSync, rmSync } from "node:fs";
import { join } from "node:path";
import { ToolError, defineTool } from "../core/index.ts";
import type { ToolContext, ToolResult } from "../core/index.ts";
import { openSafety } from "../safety/index.ts";
import { COMMON, INTENDED, PLAN, REPO, alarm, capped, finish, flag, list, signed, text } from "./common.ts";
import type { Input } from "./common.ts";
import { collectPatch, saveDiff } from "./diff.ts";
import { totals } from "./patch.ts";
import { checkBranch, checkMessage, ensureFooter } from "./policy.ts";
import { findingKey, findingLine, gatherChanges, resolveScope, review } from "./review.ts";
import type { Check, Finding } from "./review.ts";
import { DIFF_FLAGS, Git } from "./runner.ts";
import { changedPaths } from "./status.ts";

interface CommitSpec {
  root: string;
  message: string;
  /** Ścieżki względne rewizji; pusta lista przy rewizji wszystkich zmian. */
  paths: string[];
  all: boolean;
  amend: boolean;
  signoff: boolean;
  intended: string[];
}

interface CommitPlan extends CommitSpec {
  head: string;
  names: string[];
}

interface SessionCommit {
  root: string;
  hash: string;
  branch: string;
  at: number;
}

const TOOL = "GitCommit";
const COMMITS_FILE = "git/commits.jsonl";
const GATE_CHECKS: readonly Check[] = ["secrets", "scope", "style", "message", "tests"];
const SHOWN_FILES = 30;

/** Odrzuca rewizję w trakcie operacji git, przy odłączonym HEAD, na gałęzi chronionej i przy niescalonych konfliktach; zwraca gałąź bieżącą. */
async function checkState(git: Git, root: string): Promise<string> {
  const operation = await git.operation(root);
  if (operation !== "") throw new ToolError("permission", "Operacja " + operation + " jest w toku: zapis jest niedostępny.", "Dokończ albo przerwij operację poza narzędziem.");
  const branch = await git.headBranch(root);
  if (branch === "") throw new ToolError("permission", "HEAD jest odłączony: gałąź docelowa jest nieznana.", "Utwórz gałąź roboczą: GitBranch action=create switch=true.");
  checkBranch(branch, git.settings);
  if ((await git.run(root, ["ls-files", "--unmerged", "-z"])).replace(/\0+$/, "") !== "")
    throw new ToolError("permission", "Repozytorium zawiera niescalone konflikty.", "Rozwiąż konflikty przed rewizją.");
  return branch;
}

function checkFiles(git: Git, root: string, paths: readonly string[]): void {
  const blocked = paths.filter((path) => git.isHidden(root, path));
  if (blocked.length > 0)
    throw new ToolError("permission", "Polityka zabrania rewizji plików z poświadczeniami i ścieżek chronionych: " + capped(blocked, 5).join(", ") + ".", "Usuń plik z listy albo dodaj go do .gitignore.");
}

function sessionCommits(context: ToolContext): SessionCommit[] {
  const path = context.session.path(COMMITS_FILE);
  if (!existsSync(path)) return [];
  return readFileSync(path, "utf8").split("\n").filter((line) => line !== "").map((line) => JSON.parse(line) as SessionCommit);
}

function recordCommit(context: ToolContext, entry: SessionCommit): void {
  context.session.write(COMMITS_FILE, [...sessionCommits(context), entry].map((item) => JSON.stringify(item)).join("\n") + "\n");
}

/** Poprawienie rewizji jest dozwolone wyłącznie dla rewizji utworzonej w tej sesji i nieobecnej w repozytorium zdalnym. */
async function checkAmend(git: Git, root: string): Promise<void> {
  const head = await git.head(root);
  if (!sessionCommits(git.context).some((entry) => entry.root === root && entry.hash === head))
    throw new ToolError("permission", "Pole amend dotyczy wyłącznie rewizji utworzonej w tej sesji.", "Utwórz nową rewizję.");
  if ((await git.run(root, ["branch", "-r", "--contains", head], { allowFailure: true })).trim() !== "")
    throw new ToolError("permission", "Rewizja jest już w repozytorium zdalnym; pole amend jest niedostępne.", "Utwórz nową rewizję.");
}

/** Czy wywołanie poprawia sam komunikat ostatniej rewizji, bez zmian plików. */
function messageOnly(spec: CommitSpec): boolean {
  return spec.amend && !spec.all && spec.paths.length === 0;
}

/** Samokontrola przed rewizją: zwraca alarm dla znalezisk blokujących niepotwierdzonych polem `intended` oraz uwagi. */
async function gate(git: Git, spec: CommitSpec): Promise<{ alarmText: string; warnings: Finding[] }> {
  const changes = messageOnly(spec) ? { files: [], hidden: [] } : await gatherChanges(git, spec.root, "all", [], spec.paths);
  const findings = await review(git, spec.root, { changes, checks: new Set(GATE_CHECKS), message: spec.message, scope: resolveScope(spec.root, git.settings.writeScope) });
  const strict = git.settings.reviewStrict;
  const open = findings.filter((finding) => finding.severity === "block" && (!spec.intended.includes(findingKey(finding)) || (strict && finding.type === "sekret")));
  const warnings = findings.filter((finding) => finding.severity === "warn");
  if (open.length === 0) return { alarmText: "", warnings };
  const confirmable = open.filter((finding) => !(strict && finding.type === "sekret")).map(findingKey);
  const instruction = strict && confirmable.length < open.length
    ? "Tryb ścisły: znalezisk sekretów nie można potwierdzić; usuń sekret z plików."
    : "Jeżeli te elementy są zamierzone, powtórz wywołanie z intended=" + JSON.stringify([...new Set(confirmable)]);
  return { alarmText: alarm("SAMOKONTROLA BLOKUJE REWIZJĘ — NIC NIE ZAPISANO", ["Znaleziska blokujące: " + String(open.length), ...open.map(findingLine)], instruction), warnings };
}

async function rollback(git: Git, root: string, snapshot: string, headBefore: string, lockPath: string, lockExisted: boolean, failure: unknown): Promise<void> {
  try {
    if ((await git.head(root)) !== headBefore) return;
    if (failure instanceof ToolError && failure.code === "timeout" && !lockExisted) rmSync(lockPath, { force: true });
    await git.run(root, ["read-tree", snapshot], { mode: "plumbing" });
  } catch {
    return;
  }
}

async function stageAndCommit(git: Git, spec: CommitSpec): Promise<void> {
  const root = spec.root;
  const specs = git.specs(spec.paths);
  if (spec.all) await git.run(root, ["add", "--all"], { mode: "write" });
  else if (specs.length > 0) await git.run(root, ["add", "--", ...specs], { mode: "write" });
  const staged = (await git.run(root, ["diff", "--cached", "--name-only", "-z", "--no-renames", "--", ...specs])).split("\0").filter((name) => name !== "");
  checkFiles(git, root, staged);
  if (staged.length === 0 && !spec.amend) throw new ToolError("no_match", "Brak zmian do rewizji we wskazanym zakresie.");
  const args = ["commit", "--file=-", ...(spec.signoff ? ["--signoff"] : []), ...(spec.amend ? ["--amend"] : [])];
  if (!spec.all) args.push("--only", ...(specs.length > 0 ? ["--", ...specs] : []));
  await git.run(root, args, { mode: "write", stdin: spec.message, timeoutMs: git.settings.commitTimeoutMs });
}

async function performCommit(git: Git, spec: CommitSpec, input: Input, branch: string): Promise<ToolResult> {
  const context = git.context;
  const root = spec.root;
  const names = messageOnly(spec) ? [] : (await changedPaths(git, root, git.specs(spec.paths))).paths;
  if (names.length === 0 && !spec.amend) throw new ToolError("no_match", "Brak zmian do rewizji we wskazanym zakresie.");
  checkFiles(git, root, names);
  const checked = await gate(git, spec);
  if (checked.alarmText !== "") return finish(input, checked.alarmText, { root, blocked: true }, true);
  if (spec.amend) await checkAmend(git, root);
  const decision = await context.permission({ tool: TOOL, sideEffects: "write", input, target: root });
  if (decision.behavior !== "allow") throw new ToolError("permission_denied", "Brak zgody na rewizję.");
  const headBefore = await git.head(root);
  const snapshot = (await git.run(root, ["write-tree"], { mode: "plumbing" })).trim();
  const lockPath = join(await git.gitDirectory(root), "index.lock");
  const lockExisted = existsSync(lockPath);
  try {
    await stageAndCommit(git, spec);
  } catch (failure) {
    await rollback(git, root, snapshot, headBefore, lockPath, lockExisted, failure);
    throw failure;
  }
  const hash = await git.head(root);
  recordCommit(context, { root, hash, branch, at: context.clock.now() });
  const shown = await collectPatch(git, root, ["show", ...DIFF_FLAGS, "--no-renames", "--format=", "-U3", hash]);
  const sum = totals(shown.files);
  const subject = spec.message.split("\n")[0] ?? "";
  const diffPath = saveDiff(context, shown.raw);
  context.audit({ event: spec.amend ? "commit_amend" : "commit", hash, branch, files: shown.files.length + shown.hidden });
  const notes = checked.warnings.length > 0 ? " | uwagi " + String(checked.warnings.length) + " (GitReview)" : "";
  const body = hash.slice(0, 7) + " " + subject + " | pliki " + String(shown.files.length + shown.hidden) + " " + signed(sum.added, sum.removed) + " | " + branch + notes;
  return finish(input, body, { root, hash, short: hash.slice(0, 7), branch, subject, file_count: shown.files.length + shown.hidden, added: sum.added, removed: sum.removed, warnings: checked.warnings, diff_path: diffPath });
}

/** Pierwszy krok rewizji wszystkich zmian: wykaz plików, samokontrola i plan do wykonania. */
async function previewAll(git: Git, spec: CommitSpec, input: Input): Promise<ToolResult> {
  const root = spec.root;
  const { status, paths } = await changedPaths(git, root);
  if (paths.length === 0 && !spec.amend) throw new ToolError("no_match", "Brak zmian do rewizji.");
  checkFiles(git, root, paths);
  const checked = await gate(git, spec);
  if (checked.alarmText !== "") return finish(input, checked.alarmText, { root, blocked: true }, true);
  const names = [...paths].sort();
  const payload: CommitPlan = { ...spec, head: await git.head(root), names };
  const summary = "rewizja wszystkich zmian: pliki " + String(names.length) + " (nieśledzone " + String(status.untracked.length) + ")";
  const plan = openSafety(git.context).plans.create({ tool: TOOL, kind: "commit_all", summary, files: names.map((name) => join(root, name)), payload });
  const lines = [plan.id + " " + summary + (checked.warnings.length > 0 ? " | uwagi " + String(checked.warnings.length) : ""), "wykonanie: GitCommit plan_id=" + plan.id, ...capped(names, SHOWN_FILES).map((name) => "  " + name), ...checked.warnings.map(findingLine)];
  return finish(input, lines.join("\n"), { root, plan_id: plan.id, files: names, untracked: status.untracked, warnings: checked.warnings });
}

async function commitPlanned(git: Git, input: Input): Promise<ToolResult> {
  const plan = openSafety(git.context).plans.redeem<CommitPlan>(text(input, "plan_id"), TOOL).payload;
  const root = await git.resolve(plan.root, "write");
  const branch = await checkState(git, root);
  const names = [...(await changedPaths(git, root)).paths].sort();
  if ((await git.head(root)) !== plan.head || names.join("\0") !== plan.names.join("\0"))
    throw new ToolError("plan_stale", "Stan repozytorium zmienił się po podglądzie; plan utracił ważność.", "Powtórz podgląd: GitCommit all=true.");
  return performCommit(git, plan, input, branch);
}

async function runCommit(input: Input, context: ToolContext): Promise<ToolResult> {
  const git = new Git(context);
  if (text(input, "plan_id") !== "") return commitPlanned(git, input);
  const files = list(input, "files");
  const all = flag(input, "all");
  const amend = flag(input, "amend");
  if (files.length > 0 === all && !(amend && !all)) throw new ToolError("invalid_argument", "Wymagane jest dokładnie jedno z pól: files (jawna lista plików) albo all=true.");
  const root = await git.resolve(input["repo"], "write");
  const message = ensureFooter(checkMessage(text(input, "message"), git.settings));
  const branch = await checkState(git, root);
  const spec: CommitSpec = { root, message, paths: git.relativePaths(root, files, "write"), all, amend, signoff: flag(input, "signoff", true), intended: list(input, "intended") };
  return all ? previewAll(git, spec, input) : performCommit(git, spec, input, branch);
}

const gitCommit = defineTool<Input>({
  name: TOOL,
  description:
    "Tworzy rewizję z jawnej listy plików (files) albo ze wszystkich zmian (all=true), z komunikatem Conventional Commits, podpisem Signed-off-by i stopką autorstwa Danaco Agent. Rewizja wszystkich zmian przebiega w dwóch krokach: podgląd z wykazem plików i planem, potem wykonanie z plan_id. Przed zapisem działa samokontrola: sekret, plik poza zakresem zapisu albo znacznik konfliktu wstrzymuje rewizję alarmem z plikiem i wierszem. Odmawia na gałęziach chronionych, dla plików z poświadczeniami, przy odłączonym HEAD, w trakcie operacji git i przy konfliktach; błąd przywraca indeks. Haki repozytorium są wykonywane; wysyłanie do repozytorium zdalnego i przepisywanie historii nie są dostępne.",
  sideEffects: "write",
  inputSchema: {
    type: "object",
    properties: {
      ...REPO,
      message: { type: "string", maxLength: 10000, description: "Komunikat rewizji (Conventional Commits: typ(zakres): temat). Domyślnie brak (wymagany poza wykonaniem planu)." },
      files: { type: "array", items: { type: "string", minLength: 1 }, maxItems: 500, description: "Jawna lista plików i katalogów rewizji; wyklucza all. Domyślnie brak." },
      all: { type: "boolean", description: "Rewizja wszystkich zmian (także plików nieśledzonych) w dwóch krokach; wyklucza files. Domyślnie false." },
      amend: { type: "boolean", description: "Poprawia ostatnią rewizję; wyłącznie utworzoną w tej sesji i nieobecną w repozytorium zdalnym. Domyślnie false." },
      signoff: { type: "boolean", description: "Dopisuje stopkę Signed-off-by. Domyślnie true." },
      ...PLAN,
      ...INTENDED,
      ...COMMON,
    },
    additionalProperties: false,
  },
  run: runCommit,
});

export { gitCommit, checkState, checkFiles, sessionCommits };
export type { SessionCommit };
