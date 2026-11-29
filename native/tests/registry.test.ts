// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterAll, describe, expect, test } from "bun:test";
import { existsSync, mkdirSync, readFileSync, rmSync } from "node:fs";
import { join, resolve } from "node:path";
import { BARE, FAMILIES, PROGRAMS, ToolError, checkAll, family, toolProblems } from "../core/index.ts";
import type { ResultEvent } from "../core/index.ts";
import { MemoryChannel, temporarySession } from "../core/testing.ts";
import { createNative, createRegistry, programs, tools } from "../index.ts";
import type { Native } from "../index.ts";

const NATIVE_ROOT = resolve(import.meta.dir, "..");
const NEW_TOOLS = [
  "TestRun",
  "TestGate",
  "EvidenceRecord",
  "EvidenceVerify",
  "CodeAnalyze",
  "CodeRename",
  "CodeProfile",
  "Delete",
  "GitCheckpoint",
  "GitStage",
  "GitReview",
  "AgentWorkflow",
  "AgentHandback",
  "AgentWait",
  "AgentReview",
  "AgentMerge",
  "TaskDispatch",
  "SessionCost",
  "SessionAudit",
  "SessionPolicy",
];
const POLISH_LETTERS = /[ąćęłńóśźżĄĆĘŁŃÓŚŹŻ]/;
const PROGRAM_COUNT = 16;
const TOOL_COUNT = 130;
const RESULT_LIMIT = 1000;
const MARKER_ROOM = 400;
const CALL_TIMEOUT_MS = 8000;
const sessions: string[] = [];

afterAll(() => {
  for (const directory of sessions) rmSync(directory, { recursive: true, force: true });
});

interface Opened {
  native: Native;
  channel: MemoryChannel;
  sessionDir: string;
}

/** Backend formy maszyn wyłączony w teście: forma niedostępna, wykonanie odrzucone; test nie dotyka maszyn wirtualnych. */
function closedVmBackend(form: "local" | "cloud"): Record<string, unknown> {
  return {
    form,
    capability: (environment: string) => Promise.resolve({ form, environment, available: false, reasons: ["backend maszyn wyłączony w teście"], details: {} }),
    execute: (): Promise<never> => Promise.reject(new ToolError("unavailable", "Backend maszyn jest wyłączony w teście.")),
  };
}

/** Sesja odcięta od programów zewnętrznych: pusty PATH, odmowa bramki uprawnień, backendy maszyn wyłączone. */
function openIsolated(): Opened {
  const sessionDir = temporarySession("danaco-native-registry-");
  sessions.push(sessionDir);
  const emptyBin = join(sessionDir, "bin");
  mkdirSync(emptyBin);
  const channel = new MemoryChannel();
  const native = createNative({
    env: { PATH: emptyBin, HOME: sessionDir, TMPDIR: sessionDir, DANACO_SESSION: sessionDir },
    cwd: sessionDir,
    channel,
    permission: () => Promise.resolve({ behavior: "deny", reason: "test rejestru" }),
    services: { vm_backends: { local: closedVmBackend("local"), cloud: closedVmBackend("cloud") } },
  });
  return { native, channel, sessionDir };
}

function settled(opened: Opened, id: string): Promise<ResultEvent> {
  let timer: ReturnType<typeof setTimeout> | undefined;
  const expiry = new Promise<void>((done) => {
    timer = setTimeout(done, CALL_TIMEOUT_MS);
  }).then(() => {
    opened.native.executor.stop(id, "limit czasu testu rejestru");
  });
  void expiry;
  return opened.channel.result(id).finally(() => clearTimeout(timer));
}

describe("rejestr zbiorczy", () => {
  const registry = createRegistry();

  test("zawiera 16 programów, komplet 20 nowych narzędzi, PromptQuery, trzech asystentów bocznych i narzędzia dołączone po przebiegu poprawek", () => {
    expect(Object.keys(programs).sort()).toEqual(PROGRAMS.filter((program) => program !== "core").sort());
    expect(Object.keys(programs)).toHaveLength(PROGRAM_COUNT);
    for (const name of NEW_TOOLS) expect(registry.get(name)?.name).toBe(name);
    expect(NEW_TOOLS.length).toBe(20);
    expect(programs["prompt-query"]?.map((tool) => tool.name)).toEqual(["PromptQuery"]);
    expect(programs["sub-assist"]?.map((tool) => tool.name)).toEqual(["SubpromAssist", "SubcorAssist", "SubverAssist"]);
    expect(programs["prompt-assist"]).toBeUndefined();
    expect(programs["media"]?.map((tool) => tool.name)).toEqual(["MediaRead", "MediaVoice"]);
    for (const name of ["SessionAttach", "SessionWorkspace", "SessionCheckpoint", "SessionRewind"]) expect(registry.program(name)).toBe("session");
    expect(registry.program("AgentDebug")).toBe("agents");
    expect(registry.byProgram()["prompt-query"]?.map((tool) => tool.name)).toEqual(["PromptQuery"]);
    expect(tools.length).toBe(TOOL_COUNT);
    expect(registry.names().length).toBe(tools.length);
    expect(new Set(tools.map((tool) => tool.name)).size).toBe(tools.length);
  });

  test("nazwy należą do rodzin albo listy nazw bez rodziny i nie zawierają słów zakazanych", () => {
    for (const tool of tools) {
      expect(toolProblems(tool)).toEqual([]);
      expect(/Danaco|Shell|Job/.test(tool.name.replace(/^PowerShell$/, ""))).toBe(false);
      const known = (BARE as readonly string[]).includes(tool.name) || (FAMILIES as readonly string[]).includes(family(tool.name));
      expect([tool.name, known]).toEqual([tool.name, true]);
    }
  });

  test("każde narzędzie ma schemat obiektu i opisy po polsku", () => {
    const wired = new Map(registry.wire(RESULT_LIMIT).map((tool) => [tool.name, tool]));
    for (const tool of tools) {
      expect(tool.inputSchema.type).toBe("object");
      expect([tool.name, tool.description.length >= 30 && POLISH_LETTERS.test(tool.description)]).toEqual([tool.name, true]);
      for (const [parameter, schema] of Object.entries(tool.inputSchema.properties)) {
        expect([tool.name, parameter, (schema.description ?? "").length > 0]).toEqual([tool.name, parameter, true]);
      }
      expect(wired.get(tool.name)?.input_schema.properties[tool.limitParameter ?? "max_chars"]).toBeDefined();
    }
  });

  test("kontrola nazw, nagłówków i licencji rdzenia przechodzi dla całego drzewa", async () => {
    const report = await checkAll(NATIVE_ROOT);
    expect(report.names).toEqual([]);
    expect(report.headers).toEqual([]);
    expect(report.licenses).toEqual([]);
    expect(report.discovery.located.map((item) => item.tool.name).sort()).toEqual(tools.map((tool) => tool.name).sort());
    for (const item of report.discovery.located) expect(existsSync(join(item.directory, "LICENSE"))).toBe(true);
  });
});

describe("wykonawca w tle dla każdego narzędzia", () => {
  test("wywołanie wraca natychmiast, wynik mieści się w limicie i leży w katalogu sesji", async () => {
    const opened = openIsolated();
    const outcomes: string[] = [];
    let truncated = 0;
    try {
      for (const tool of tools) {
        const receipt = opened.native.submit(tool.name, {});
        expect(receipt.text.length).toBeLessThanOrEqual(RESULT_LIMIT);
        if (!receipt.accepted || receipt.id === null) {
          expect([tool.name, ["invalid_argument", "operator_required"].includes(receipt.error?.code ?? "")]).toEqual([tool.name, true]);
          outcomes.push(tool.name + " rejected");
          continue;
        }
        expect(receipt.id).toMatch(/^work-[0-9]+$/);
        expect(opened.channel.events.some((event) => event.type === "result" && event.id === receipt.id)).toBe(false);
        const event = await settled(opened, receipt.id);
        outcomes.push(tool.name + " " + event.state);
        expect([tool.name, event.text.length <= RESULT_LIMIT + MARKER_ROOM]).toEqual([tool.name, true]);
        expect([tool.name, event.resultPath.startsWith(join(opened.sessionDir, "native", "results") + "/")]).toEqual([tool.name, true]);
        expect(readFileSync(event.resultPath, "utf8").length).toBe(event.chars);
        if (event.omitted === 0) continue;
        truncated += 1;
        expect(event.chars).toBeGreaterThan(RESULT_LIMIT);
        expect(event.text).toContain("[pominięto " + String(event.omitted) + " zn.; pełny wynik: " + event.resultPath + "]");
      }
    } finally {
      await opened.native.shutdown();
    }
    expect(outcomes.length).toBe(tools.length);
    expect(outcomes.filter((line) => line.endsWith(" stopped"))).toEqual([]);
    expect(outcomes.filter((line) => !line.endsWith(" rejected")).length).toBeGreaterThanOrEqual(60);
    expect(truncated).toBeGreaterThan(0);
  }, 180_000);
});
