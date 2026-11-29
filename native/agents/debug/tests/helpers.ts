// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { execFileSync } from "node:child_process";
import { mkdirSync, readFileSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import type { Clock, PermissionDecision, PermissionRequest, ResultEvent } from "../../../core/index.ts";
import { createHarness, temporarySession } from "../../../core/testing.ts";
import type { TestHarness } from "../../../core/testing.ts";
import { MODEL_SERVICE, tools } from "../index.ts";
import type { DebugMessage, DebugModel, ModelReply, ModelRequest, RunRecord } from "../index.ts";

const GIT_IDENTITY = { GIT_AUTHOR_NAME: "Test", GIT_AUTHOR_EMAIL: "test@example.com", GIT_COMMITTER_NAME: "Test", GIT_COMMITTER_EMAIL: "test@example.com", LC_ALL: "C" };

const FINDINGS_NONE = '```json\n{"findings":[]}\n```';

function gitRun(directory: string, ...args: string[]): string {
  return execFileSync("git", ["-C", directory, ...args], { env: { ...process.env, ...GIT_IDENTITY }, encoding: "utf8", stdio: ["ignore", "pipe", "pipe"] });
}

function numbered(count: number, label: string): string {
  return Array.from({ length: count }, (_, index) => label + " " + (index + 1)).join("\n") + "\n";
}

const BASE_FILES: Readonly<Record<string, string>> = {
  "src/alpha.ts": "export function alpha(): number {\n  return 1;\n}\n",
  "src/beta.ts": numbered(5, "const beta"),
  "docs/guide.md": "# Guide\n\nText.\n",
  ".gitignore": "build/\n",
};

interface Repository {
  base: string;
  root: string;
  outside: string;
  write(relative: string, content: string | Uint8Array): string;
  read(relative: string): string;
  commit(): void;
  cleanup(): void;
}

/** Repozytorium próbne w `$TMPDIR` z plikiem poza nim; pliki dodatkowe trafiają do rewizji bazowej. */
function createRepository(extra: Readonly<Record<string, string | Uint8Array>> = {}): Repository {
  const base = realpathSync(temporarySession("danaco-debug-repo-"));
  const root = join(base, "repo");
  const outside = join(base, "outside.txt");
  const write = (relative: string, content: string | Uint8Array): string => {
    const path = join(root, relative);
    mkdirSync(dirname(path), { recursive: true });
    writeFileSync(path, content);
    return path;
  };
  const commit = (): void => {
    gitRun(root, "add", "-A");
    gitRun(root, "commit", "-q", "-m", "base");
  };
  mkdirSync(root);
  writeFileSync(outside, "secret outside\n");
  gitRun(root, "init", "-q", "-b", "main");
  for (const [relative, content] of Object.entries({ ...BASE_FILES, ...extra })) write(relative, content);
  commit();
  return { base, root, outside, write, commit, read: (relative) => readFileSync(join(root, relative), "utf8"), cleanup: () => rmSync(base, { recursive: true, force: true }) };
}

type Step = (request: ModelRequest) => ModelReply | Promise<ModelReply>;

interface ScriptedModel extends DebugModel {
  /** Liczba wykonanych kroków. */
  steps: number;
  /** Ostatnia wiadomość użytkownika z każdego kroku. */
  prompts: string[];
  /** Wyniki narzędzi w kolejności doręczenia modelowi. */
  results: { name: string; text: string; isError: boolean }[];
  toolNames: string[][];
}

function lastUser(messages: readonly DebugMessage[]): string {
  return messages.findLast((message) => message.role === "user")?.text ?? "";
}

function call(name: string, input: unknown): ModelReply {
  return { text: "", calls: [{ id: name + "-" + Math.random().toString(36).slice(2, 8), name, input }], inputTokens: 10, outputTokens: 5 };
}

function read(path: string, extra: Record<string, unknown> = {}): ModelReply {
  return call("Read", { file_path: path, ...extra });
}

function end(text = "Koniec pracy.\n" + FINDINGS_NONE): ModelReply {
  return { text, calls: [], inputTokens: 10, outputTokens: 5 };
}

/** Symulowany agent: kolejne kroki ze skryptu, po jego wyczerpaniu krok domyślny. */
function scripted(steps: readonly Step[], fallback: Step = () => end()): ScriptedModel {
  const model: ScriptedModel = {
    steps: 0,
    prompts: [],
    results: [],
    toolNames: [],
    async step(request) {
      const index = model.steps;
      model.steps += 1;
      model.prompts.push(lastUser(request.messages));
      model.toolNames.push(request.tools.map((tool) => tool.name));
      const seen = model.results.length;
      const delivered = request.messages.filter((message) => message.role === "tool");
      for (const message of delivered.slice(Math.min(seen, delivered.length))) if (message.role === "tool") model.results.push({ name: message.name, text: message.text, isError: message.isError });
      return (steps[index] ?? fallback)(request);
    },
  };
  return model;
}

/** Kroki odczytu wszystkich plików bazowych w całości. */
function readBase(): Step[] {
  return Object.keys(BASE_FILES).map((path) => () => read(path));
}

interface Fixture {
  harness: TestHarness;
  repository: Repository;
  model: ScriptedModel;
  start(input?: Record<string, unknown>, role?: "operator"): string;
  result(id: string): Promise<ResultEvent>;
  record(id?: string): RunRecord;
  dispose(): Promise<void>;
}

interface FixtureOptions {
  env?: Record<string, string>;
  clock?: Clock;
  files?: Readonly<Record<string, string | Uint8Array>>;
  withoutModel?: boolean;
  permission?: (request: PermissionRequest) => Promise<PermissionDecision>;
}

function createFixture(model: ScriptedModel, options: FixtureOptions = {}): Fixture {
  const repository = createRepository(options.files);
  const harness = createHarness(tools, { program: "agents", env: options.env ?? {}, services: options.withoutModel === true ? {} : { [MODEL_SERVICE]: model }, ...(options.clock === undefined ? {} : { clock: options.clock }), ...(options.permission === undefined ? {} : { overrides: { permission: options.permission } }) });
  const start = (input: Record<string, unknown> = {}, role?: "operator"): string => {
    const receipt = harness.executor.submit("AgentDebug", { action: "start", repository: repository.root, goal: "Znajdź przyczynę błędu obliczeń.", ...input }, role === undefined ? {} : { role });
    if (!receipt.accepted || receipt.id === null) throw new Error(receipt.text);
    return receipt.id;
  };
  return {
    harness,
    repository,
    model,
    start,
    result: (id) => harness.channel.result(id),
    record: (id = "run-1") => JSON.parse(readFileSync(join(harness.sessionDir, "native", "agents", "debug", id, "record.json"), "utf8")) as RunRecord,
    async dispose() {
      await harness.executor.shutdown();
      harness.cleanup();
      repository.cleanup();
    },
  };
}

/** Wywołuje polecenie sterujące i zwraca jego zdarzenie wyniku. */
async function command(fixture: Fixture, input: Record<string, unknown>, role?: "operator"): Promise<ResultEvent> {
  const receipt = fixture.harness.executor.submit("AgentDebug", input, role === undefined ? {} : { role });
  if (!receipt.accepted || receipt.id === null) throw new Error(receipt.text);
  return fixture.harness.channel.result(receipt.id);
}

export { BASE_FILES, FINDINGS_NONE, createRepository, createFixture, scripted, readBase, call, read, end, command, numbered, lastUser, gitRun };
export type { Fixture, Repository, ScriptedModel, Step };
