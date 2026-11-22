// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { execFileSync } from "node:child_process";
import { mkdirSync, readFileSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import type { PermissionDecision, PermissionRequest, ResultEvent, ToolDefinition } from "../../../core/index.ts";
import { createHarness, temporarySession } from "../../../core/testing.ts";
import type { TestHarness } from "../../../core/testing.ts";
import { tools } from "../index.ts";
import type { AgentRecord, AgentsService, PanelOutcome, PanelRequest } from "../index.ts";

const GIT_IDENTITY = { GIT_AUTHOR_NAME: "Test", GIT_AUTHOR_EMAIL: "test@example.com", GIT_COMMITTER_NAME: "Test", GIT_COMMITTER_EMAIL: "test@example.com", LC_ALL: "C" };

/** Uruchamia git w katalogu danych próbnych; służy wyłącznie przygotowaniu repozytorium testu. */
function gitRun(directory: string, ...args: string[]): string {
  return execFileSync("git", ["-C", directory, ...args], { env: { ...process.env, ...GIT_IDENTITY }, encoding: "utf8", stdio: ["ignore", "pipe", "pipe"] });
}

interface Repository {
  main: string;
  worktree: string;
  write(root: string, relative: string, content: string): string;
  read(root: string, relative: string): string;
  commit(root: string, message: string): void;
  cleanup(): void;
}

const BASE_FILES: Readonly<Record<string, string>> = {
  "src/alpha.ts": "export function alpha(): number {\n  return 1;\n}\n",
  "src/beta.ts": "export function beta(): number {\n  return 2;\n}\n\nexport function gamma(): number {\n  return 3;\n}\n",
  "src/legacy_helper.ts": "export const legacy = true;\n",
  "src/uses.ts": "import { legacy } from \"./legacy_helper\";\nexport const flag = legacy;\n",
  "docs/guide.md": "# Guide\n\nText.\n",
  "config/settings.json": "{\n  \"mode\": \"a\"\n}\n",
};

/** Tworzy repozytorium z rewizją bazową oraz worktree na gałęzi `agent`; oba katalogi leżą w `$TMPDIR`. */
function createRepository(): Repository {
  const root = realpathSync(temporarySession("danaco-review-repo-"));
  const main = join(root, "main");
  const worktree = join(root, "agent");
  const write = (base: string, relative: string, content: string): string => {
    const path = join(base, relative);
    mkdirSync(dirname(path), { recursive: true });
    writeFileSync(path, content);
    return path;
  };
  const commit = (base: string, message: string): void => {
    gitRun(base, "add", "-A");
    gitRun(base, "commit", "-q", "-m", message);
  };
  mkdirSync(main);
  gitRun(main, "init", "-q", "-b", "main");
  for (const [relative, content] of Object.entries(BASE_FILES)) write(main, relative, content);
  commit(main, "base");
  gitRun(main, "worktree", "add", "-q", "-b", "agent", worktree);
  return { main, worktree, write, commit, read: (base, relative) => readFileSync(join(base, relative), "utf8"), cleanup: () => rmSync(root, { recursive: true, force: true }) };
}

interface AgentsStub extends AgentsService {
  records: Map<number, AgentRecord>;
  requests: PanelRequest[];
  handbacks: number[];
  /** Odpowiedź recenzenta wyznaczana z treści zadania. */
  respond: (request: PanelRequest, number: number) => Partial<PanelOutcome> | Promise<Partial<PanelOutcome>>;
}

function createAgentsStub(): AgentsStub {
  const stub: AgentsStub = {
    records: new Map(),
    requests: [],
    handbacks: [],
    respond: () => ({ result: { verdict: "pass", findings: [] } }),
    describe: (number) => stub.records.get(number),
    handback: (number) => void stub.handbacks.push(number),
    async run(request) {
      stub.requests.push(request);
      const number = 100 + stub.requests.length;
      const answer = await stub.respond(request, number);
      return { number, state: "done", text: "", result: null, costUsd: 0.1, ...answer };
    },
  };
  return stub;
}

interface Fixture {
  harness: TestHarness;
  agents: AgentsStub;
  call(tool: string, input: Record<string, unknown>): Promise<ResultEvent>;
  close(): Promise<void>;
}

interface FixtureOptions {
  cwd?: string;
  env?: Record<string, string>;
  withoutAgents?: boolean;
  extraTools?: readonly ToolDefinition[];
  permission?: (request: PermissionRequest) => Promise<PermissionDecision>;
}

/** Składa wykonawcę z narzędziami katalogu, zaślepką interfejsu `agents` i katalogiem roboczym testu. */
function createFixture(options: FixtureOptions = {}): Fixture {
  const agents = createAgentsStub();
  const overrides = { ...(options.cwd === undefined ? {} : { cwd: options.cwd }), ...(options.permission === undefined ? {} : { permission: options.permission }) };
  const harness = createHarness([...tools, ...(options.extraTools ?? [])], {
    program: "agents",
    ...(options.env === undefined ? {} : { env: options.env }),
    ...(options.withoutAgents === true ? {} : { services: { agents } }),
    overrides,
  });
  return {
    harness,
    agents,
    async call(tool, input) {
      const receipt = harness.executor.submit(tool, input);
      if (!receipt.accepted) throw new Error(receipt.text);
      return harness.channel.result(receipt.id);
    },
    async close() {
      await harness.executor.shutdown();
      harness.cleanup();
    },
  };
}

/** Wyszukuje punkt listy kontrolnej w treści zadania recenzenta. */
function itemOfTask(task: string): string {
  const labels: Record<string, string> = { "POPRAWNOŚĆ": "correctness", "BEZPIECZEŃSTWO": "security", "POKRYCIE": "coverage", "NAZEWNICTWO": "naming", "DOKUMENTACJA": "documentation" };
  return Object.entries(labels).find(([label]) => task.includes(label + ":"))?.[1] ?? "";
}

export { gitRun, createRepository, createAgentsStub, createFixture, itemOfTask };
export type { Repository, AgentsStub, Fixture };
