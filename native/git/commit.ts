// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { existsSync, readFileSync, rmSync } from "node:fs";
import { join } from "node:path";
import { ToolError, defineTool } from "../core/index.ts";
import type { ToolContext, ToolResult } from "../core/index.ts";
import { openSafety } from "../safety/index.ts";
import { COMMON, INTENDED, PLAN, REPO, alarm, capped, finish, flag, isQuiet, isVerbose, list, signed, text } from "./common.ts";
import type { Input } from "./common.ts";
import { copyIndex } from "./checkpoint.ts";
import { collectFromPatch, saveDiff } from "./diff.ts";
import { totals } from "./patch.ts";
import type { PatchFile } from "./patch.ts";
import { checkBranch, checkMessage, ensureFooter } from "./policy.ts";
import { findingKey, findingLine, gatherChanges, resolveScope, review } from "./review.ts";
import type { Check, Finding, KnownState } from "./review.ts";
import { DIFF_FLAGS, Git } from "./runner.ts";
import { changedPaths } from "./status.ts";
import type { ParsedStatus } from "./status.ts";

interface CommitSpec {
  root: string;
  message: string;
  /** Ścieżki względne rewizji; pusta lista przy rewizji wszystkich zmian. */
  paths: string[];
  all: boolean;
  amend: boolean;
  signoff: boolean;
  intended: string[];
  /** Rewizja dokładnie z indeksu, bez dodawania plików. */
  staged: boolean;
  /** Rewizja dokańcza scalenie w toku (MERGE_HEAD). */
  merging: boolean;
  /** Drzewo indeksu sprawdzone samokontrolą; inny indeks w chwili rewizji przerywa ją bez zmian. */
  tree?: string;
}

interface CommitPlan extends CommitSpec {
  head: string;
  names: string[];
  /** Rewizja MERGE_HEAD scalenia z chwili podglądu; pusty napis poza scaleniem. */
  merge?: string;
}

interface SessionCommit {
  root: string;
  hash: string;
  branch: string;
  at: number;
  /** Nagłówek komunikatu i liczba plików rewizji; brak w zapisach starszych wersji. */
  subject?: string;
  files?: number;
}

const TOOL = "GitCommit";
const COMMITS_FILE = "git/commits.jsonl";
const GATE_CHECKS: readonly Check[] = ["secrets", "scope", "style", "message", "tests"];
const SHOWN_FILES = 30;

interface RepoState {
  branch: string;
  /** Skrót rewizji HEAD albo pusty napis w repozytorium bez rewizji. */
  head: string;
  /** Rewizja MERGE_HEAD scalenia w toku albo pusty napis. */
  merge: string;
}

const MERGE_HINT = "Scalenie dokańcza GitCommit staged=true w dwóch krokach (konflikty rozwiązane, pliki w indeksie przez GitStage action=add); przerwanie scalenia odbywa się poza narzędziem.";

/** Odrzuca rewizję w trakcie operacji git (poza scaleniem dokańczanym z indeksu), przy odłączonym HEAD, na gałęzi chronionej i przy niescalonych konfliktach; zwraca gałąź bieżącą, rewizję HEAD i MERGE_HEAD. */
async function checkState(git: Git, root: string, allowMerge = false): Promise<RepoState> {
  const operation = await git.operation(root);
  if (operation !== "" && !(allowMerge && operation === "merge"))
    throw new ToolError("permission", "Operacja " + operation + " jest w toku: zapis jest niedostępny.", operation === "merge" ? MERGE_HINT : "Dokończ albo przerwij operację poza narzędziem.");
  const merge = operation === "merge" ? git.run(root, ["rev-parse", "--verify", "--quiet", "MERGE_HEAD"], { allowFailure: true }) : Promise.resolve("");
  const [branch, unmerged, head, merging] = await Promise.all([git.headBranch(root), git.run(root, ["ls-files", "--unmerged", "-z"]), git.head(root), merge]);
  if (branch === "") throw new ToolError("permission", "HEAD jest odłączony: gałąź docelowa jest nieznana.", "Utwórz gałąź roboczą: GitBranch action=create switch=true.");
  checkBranch(branch, git.settings);
  if (unmerged.replace(/\0+$/, "") !== "") throw new ToolError("permission", "Repozytorium zawiera niescalone konflikty.", "Rozwiąż konflikty przed rewizją i dodaj pliki do indeksu: GitStage action=add.");
  return { branch, head, merge: merging.trim() };
}

/** Drzewo bieżącego indeksu; ten sam skrót oznacza tę samą treść indeksu. */
async function indexTree(git: Git, root: string): Promise<string> {
  return (await git.run(root, ["write-tree"], { mode: "plumbing" })).trim();
}

async function stagedNames(git: Git, root: string): Promise<string[]> {
  return (await git.run(root, ["diff", "--cached", "--name-only", "-z", "--no-renames"])).split("\0").filter((name) => name !== "");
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
async function checkAmend(git: Git, root: string, head: string): Promise<void> {
  if (!sessionCommits(git.context).some((entry) => entry.root === root && entry.hash === head))
    throw new ToolError("permission", "Pole amend dotyczy wyłącznie rewizji utworzonej w tej sesji.", "Utwórz nową rewizję.");
  if ((await git.run(root, ["branch", "-r", "--contains", head], { allowFailure: true })).trim() !== "")
    throw new ToolError("permission", "Rewizja jest już w repozytorium zdalnym; pole amend jest niedostępne.", "Utwórz nową rewizję.");
}

/** Czy wywołanie poprawia sam komunikat ostatniej rewizji, bez zmian plików. */
function messageOnly(spec: CommitSpec): boolean {
  return spec.amend && !spec.all && !spec.staged && spec.paths.length === 0;
}

interface Gate {
  alarmText: string;
  warnings: Finding[];
}

/** Samokontrola przed rewizją: zwraca alarm dla znalezisk blokujących niepotwierdzonych polem `intended` oraz uwagi. */
async function gate(git: Git, spec: CommitSpec, known: KnownState): Promise<Gate> {
  const changes = messageOnly(spec) ? { files: [], hidden: [] } : await gatherChanges(git, spec.root, spec.staged ? "staged" : "all", [], spec.paths, known);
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

/** Kopia indeksu sprzed rewizji w katalogu sesji; brak pliku oznacza indeks pusty. */
function saveIndex(git: Git, directory: string): string {
  const saved = join(git.context.session.area("git"), "index-" + git.context.call.id + "-commit");
  copyIndex(join(directory, "index"), saved);
  return saved;
}

interface Undo {
  head: string;
  savedIndex: string;
  lockPath: string;
  lockExisted: boolean;
}

/** Przywraca indeks sprzed nieudanej rewizji; po udanej zmianie HEAD niczego nie cofa. */
async function rollback(git: Git, root: string, undo: Undo, failure: unknown): Promise<void> {
  try {
    if ((await git.head(root)) !== undo.head) return;
    if (failure instanceof ToolError && failure.code === "timeout" && !undo.lockExisted) rmSync(undo.lockPath, { force: true });
    if (!existsSync(undo.savedIndex)) {
      await git.run(root, ["read-tree", "--empty"], { mode: "plumbing" });
      return;
    }
    const tree = (await git.run(root, ["write-tree"], { mode: "plumbing", env: { GIT_INDEX_FILE: undo.savedIndex } })).trim();
    await git.run(root, ["read-tree", tree], { mode: "plumbing" });
  } catch {
    return;
  }
}

async function stageAndCommit(git: Git, spec: CommitSpec): Promise<void> {
  const root = spec.root;
  const specs = git.specs(spec.paths);
  if (spec.all) await git.run(root, ["add", "--all"], { mode: "write" });
  else if (specs.length > 0) await git.run(root, ["add", "--", ...specs], { mode: "write" });
  if (spec.tree !== undefined && (await indexTree(git, root)) !== spec.tree) throw new ToolError("stale", "Indeks zmienił się po samokontroli; rewizja nie powstała.", "Powtórz wywołanie GitCommit staged=true.");
  const staged = (await git.run(root, ["diff", "--cached", "--name-only", "-z", "--no-renames", "--", ...specs])).split("\0").filter((name) => name !== "");
  checkFiles(git, root, staged);
  if (staged.length === 0 && !spec.amend && !spec.merging) throw new ToolError("no_match", "Brak zmian do rewizji we wskazanym zakresie.");
  const args = ["commit", "--file=-", ...(spec.signoff ? ["--signoff"] : []), ...(spec.amend ? ["--amend"] : [])];
  if (!spec.all && !spec.staged) args.push("--only", ...(specs.length > 0 ? ["--", ...specs] : []));
  await git.run(root, args, { mode: "write", stdin: spec.message, timeoutMs: git.settings.commitTimeoutMs });
}

function settled<T>(result: PromiseSettledResult<T>): T {
  if (result.status === "rejected") throw result.reason;
  return result.value;
}

/** Odczytuje równolegle zmienione ścieżki zakresu i wynik samokontroli; błąd wykazu ścieżek i polityki plików ma pierwszeństwo przed samokontrolą. */
async function inspect(git: Git, spec: CommitSpec, head: string, specs: readonly string[]): Promise<{ status: ParsedStatus | null; names: string[]; checked: Gate }> {
  if (spec.staged) return inspectIndex(git, spec, head);
  const pending = messageOnly(spec) ? null : changedPaths(git, spec.root, specs);
  const known: KnownState = pending === null ? { head } : { head, status: pending.then((found) => found.status) };
  const [found, checked] = await Promise.allSettled([pending, gate(git, spec, known)]);
  const changed = settled(found);
  const names = changed?.paths ?? [];
  if (names.length === 0 && !spec.amend) throw new ToolError("no_match", spec.all ? "Brak zmian do rewizji." : "Brak zmian do rewizji we wskazanym zakresie.");
  checkFiles(git, spec.root, names);
  return { status: changed?.status ?? null, names, checked: settled(checked) };
}

/** Pliki indeksu i samokontrola różnicy indeksu względem HEAD; scalenie może mieć indeks równy HEAD. */
async function inspectIndex(git: Git, spec: CommitSpec, head: string): Promise<{ status: null; names: string[]; checked: Gate }> {
  const [found, checked] = await Promise.allSettled([stagedNames(git, spec.root), gate(git, spec, { head })]);
  const names = settled(found);
  if (names.length === 0 && !spec.amend && !spec.merging) throw new ToolError("no_match", "Indeks nie zawiera zmian do rewizji.", "Dodaj zmiany do indeksu: GitStage action=add.");
  checkFiles(git, spec.root, names);
  return { status: null, names, checked: settled(checked) };
}

/** Wykonuje rewizję z kopią indeksu do wycofania i zwraca tekst `skrót␞różnica` utworzonej rewizji. */
async function commitWithUndo(git: Git, spec: CommitSpec, head: string): Promise<string> {
  const root = spec.root;
  const directory = await git.gitDirectory(root);
  const lockPath = join(directory, "index.lock");
  const undo: Undo = { head, savedIndex: saveIndex(git, directory), lockPath, lockExisted: existsSync(lockPath) };
  try {
    await stageAndCommit(git, spec);
  } catch (failure) {
    await rollback(git, root, undo, failure);
    throw failure;
  } finally {
    rmSync(undo.savedIndex, { force: true });
  }
  return git.run(root, ["show", ...DIFF_FLAGS, "--no-renames", "--diff-merges=first-parent", "--format=%H%x1e", "-U3", "HEAD", "--"]);
}

/** Wiersze dopisywane przy `verbosity=verbose`: pliki rewizji z licznikami, uwagi samokontroli i ścieżka pełnej różnicy. */
function verboseLines(files: readonly PatchFile[], warnings: readonly Finding[], diffPath: string): string[] {
  const listed = capped(
    files.map((file) => "  " + file.path + " " + signed(file.added, file.removed)),
    SHOWN_FILES,
  );
  return [...listed, ...warnings.map(findingLine), ...(diffPath === "" ? [] : ["pełna różnica: " + diffPath])];
}

async function performCommit(git: Git, planned: CommitSpec, input: Input, state: RepoState): Promise<ToolResult> {
  const context = git.context;
  const root = planned.root;
  const spec = planned.staged && planned.tree === undefined ? { ...planned, tree: await indexTree(git, root) } : planned;
  const { checked } = await inspect(git, spec, state.head, git.specs(spec.paths));
  if (checked.alarmText !== "") return finish(input, checked.alarmText, { root, blocked: true }, true);
  if (spec.amend) await checkAmend(git, root, state.head);
  const decision = await context.permission({ tool: TOOL, sideEffects: "write", input, target: root });
  if (decision.behavior !== "allow") throw new ToolError("permission_denied", "Brak zgody na rewizję.");
  const output = await commitWithUndo(git, spec, state.head);
  const cut = output.indexOf("\x1e");
  const hash = output.slice(0, Math.max(cut, 0)).trim();
  const shown = collectFromPatch(git, root, output.slice(cut + 1));
  const sum = totals(shown.files);
  const subject = spec.message.split("\n")[0] ?? "";
  const fileCount = shown.files.length + shown.hidden;
  recordCommit(context, { root, hash, branch: state.branch, at: context.clock.now(), subject, files: fileCount });
  const diffPath = saveDiff(context, shown.raw);
  context.audit({ event: spec.amend ? "commit_amend" : spec.merging ? "commit_merge" : "commit", hash, branch: state.branch, files: fileCount });
  const notes = checked.warnings.length > 0 ? " | uwagi " + String(checked.warnings.length) + " (GitReview)" : "";
  const head = hash.slice(0, 7) + " " + subject;
  const merged = spec.merging ? " | scalono " + state.merge.slice(0, 7) : "";
  const summary = head + " | pliki " + String(fileCount) + " " + signed(sum.added, sum.removed) + " | " + state.branch + merged + notes;
  const body = isQuiet(input) ? head : [summary, ...(isVerbose(input) ? verboseLines(shown.files, checked.warnings, diffPath) : [])].join("\n");
  return finish(input, body, { root, hash, short: hash.slice(0, 7), branch: state.branch, subject, file_count: fileCount, added: sum.added, removed: sum.removed, warnings: checked.warnings, diff_path: diffPath });
}

/** Pierwszy krok rewizji wszystkich zmian: wykaz plików, samokontrola i plan do wykonania. */
async function previewAll(git: Git, spec: CommitSpec, input: Input, head: string): Promise<ToolResult> {
  const root = spec.root;
  const { status, names: paths, checked } = await inspect(git, spec, head, []);
  if (checked.alarmText !== "") return finish(input, checked.alarmText, { root, blocked: true }, true);
  const names = [...paths].sort();
  const untracked = status?.untracked ?? [];
  const payload: CommitPlan = { ...spec, head, names };
  const summary = "rewizja wszystkich zmian: pliki " + String(names.length) + " (nieśledzone " + String(untracked.length) + ")";
  const plan = openSafety(git.context).plans.create({ tool: TOOL, kind: "commit_all", summary, files: names.map((name) => join(root, name)), payload });
  const listed = isQuiet(input) ? [] : [...capped(names, isVerbose(input) ? names.length : SHOWN_FILES).map((name) => "  " + name), ...checked.warnings.map(findingLine)];
  const lines = [plan.id + " " + summary + (checked.warnings.length > 0 ? " | uwagi " + String(checked.warnings.length) : ""), "wykonanie: GitCommit plan_id=" + plan.id, ...listed];
  return finish(input, lines.join("\n"), { root, plan_id: plan.id, files: names, untracked, warnings: checked.warnings });
}

/** Pierwszy krok dokończenia scalenia: wykaz plików indeksu, samokontrola różnicy względem HEAD i plan wiązany z HEAD, MERGE_HEAD i drzewem indeksu. */
async function previewMerge(git: Git, spec: CommitSpec, input: Input, state: RepoState): Promise<ToolResult> {
  const root = spec.root;
  const tree = await indexTree(git, root);
  const { names: paths, checked } = await inspect(git, { ...spec, tree }, state.head, []);
  if (checked.alarmText !== "") return finish(input, checked.alarmText, { root, blocked: true }, true);
  const names = [...paths].sort();
  const payload: CommitPlan = { ...spec, tree, head: state.head, names, merge: state.merge };
  const summary = "dokończenie scalenia " + state.merge.slice(0, 7) + " do " + state.branch + ": pliki " + String(names.length);
  const plan = openSafety(git.context).plans.create({ tool: TOOL, kind: "commit_merge", summary, files: [], payload });
  const listed = isQuiet(input) ? [] : [...capped(names, isVerbose(input) ? names.length : SHOWN_FILES).map((name) => "  " + name), ...checked.warnings.map(findingLine)];
  const lines = [plan.id + " " + summary + (checked.warnings.length > 0 ? " | uwagi " + String(checked.warnings.length) : ""), "wykonanie: GitCommit plan_id=" + plan.id, ...listed];
  return finish(input, lines.join("\n"), { root, plan_id: plan.id, files: names, merge: state.merge, warnings: checked.warnings });
}

async function commitPlanned(git: Git, input: Input): Promise<ToolResult> {
  const plan = openSafety(git.context).plans.redeem<CommitPlan>(text(input, "plan_id"), TOOL).payload;
  const root = await git.resolve(plan.root, "write");
  if (plan.staged) {
    const [state, tree] = await Promise.all([checkState(git, root, true), indexTree(git, root)]);
    if (state.head !== plan.head || state.merge !== (plan.merge ?? "") || tree !== plan.tree)
      throw new ToolError("plan_stale", "HEAD, MERGE_HEAD albo indeks zmieniły się po podglądzie; plan utracił ważność.", "Powtórz podgląd: GitCommit staged=true.");
    return performCommit(git, plan, input, state);
  }
  const [state, changed] = await Promise.all([checkState(git, root), changedPaths(git, root)]);
  const names = [...changed.paths].sort();
  if (state.head !== plan.head || names.join("\0") !== plan.names.join("\0"))
    throw new ToolError("plan_stale", "Stan repozytorium zmienił się po podglądzie; plan utracił ważność.", "Powtórz podgląd: GitCommit all=true.");
  return performCommit(git, plan, input, state);
}

async function runCommit(input: Input, context: ToolContext): Promise<ToolResult> {
  const git = new Git(context);
  if (text(input, "plan_id") !== "") return commitPlanned(git, input);
  const files = list(input, "files");
  const all = flag(input, "all");
  const staged = flag(input, "staged");
  const amend = flag(input, "amend");
  const modes = [files.length > 0, all, staged].filter(Boolean).length;
  if (modes > 1 || (modes === 0 && !amend)) throw new ToolError("invalid_argument", "Wymagane jest dokładnie jedno z pól: files (jawna lista plików), all=true albo staged=true (rewizja z indeksu).");
  const root = await git.resolve(input["repo"], "write");
  const message = ensureFooter(checkMessage(text(input, "message"), git.settings));
  const state = await checkState(git, root, staged);
  const merging = state.merge !== "";
  if (merging && amend) throw new ToolError("invalid_argument", "Pole amend jest niedostępne w trakcie scalenia.", "Dokończ scalenie: GitCommit staged=true bez amend.");
  const spec: CommitSpec = { root, message, paths: git.relativePaths(root, files, "write"), all, amend, signoff: flag(input, "signoff", true), intended: list(input, "intended"), staged, merging };
  if (merging) return previewMerge(git, spec, input, state);
  return all ? previewAll(git, spec, input, state.head) : performCommit(git, spec, input, state);
}

const gitCommit = defineTool<Input>({
  name: TOOL,
  description:
    "Tworzy rewizję z jawnej listy plików (files), ze wszystkich zmian (all=true) albo dokładnie z indeksu przygotowanego przez GitStage (staged=true), z komunikatem Conventional Commits, podpisem Signed-off-by i stopką autorstwa agenta (Co-Authored-By). Rewizja wszystkich zmian oraz dokończenie scalenia w toku (staged=true przy MERGE_HEAD) przebiegają w dwóch krokach: podgląd z wykazem plików i planem, potem wykonanie z plan_id. Przed zapisem działa samokontrola: sekret, plik poza zakresem zapisu albo znacznik konfliktu wstrzymuje rewizję alarmem z plikiem i wierszem. Odmawia na gałęziach chronionych, dla plików z poświadczeniami, przy odłączonym HEAD, w trakcie operacji git innej niż scalenie i przy konfliktach; błąd przywraca indeks. Haki repozytorium są wykonywane; wysyłanie do repozytorium zdalnego i przepisywanie historii nie są dostępne.",
  sideEffects: "write",
  inputSchema: {
    type: "object",
    properties: {
      ...REPO,
      message: { type: "string", maxLength: 10000, description: "Komunikat rewizji (Conventional Commits: typ(zakres): temat). Domyślnie brak (wymagany poza wykonaniem planu)." },
      files: { type: "array", items: { type: "string", minLength: 1 }, maxItems: 500, description: "Jawna lista plików i katalogów rewizji; zatwierdza pełną treść roboczą plików; wyklucza all i staged. Domyślnie brak." },
      all: { type: "boolean", description: "Rewizja wszystkich zmian (także plików nieśledzonych) w dwóch krokach; wyklucza files i staged. Domyślnie false." },
      staged: { type: "boolean", description: "Rewizja dokładnie z indeksu (także fragmentów dodanych przez GitStage), bez dodawania plików; przy scaleniu w toku dokańcza je w dwóch krokach; wyklucza files i all. Domyślnie false." },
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
