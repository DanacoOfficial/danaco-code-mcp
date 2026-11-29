// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, describe, expect, test } from "bun:test";
import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync, readdirSync, rmSync, statSync, writeFileSync } from "node:fs";
import { join, relative } from "node:path";
import { createRepository, readBase, scripted } from "../agents/debug/tests/helpers.ts";
import type { Clock, Receipt, ResultEvent } from "../core/index.ts";
import { ManualClock, MemoryChannel, temporarySession } from "../core/testing.ts";
import { createNative } from "../index.ts";
import type { Native, NativeOptions } from "../index.ts";
import { MainSessionSimulator } from "../sub-assist/index.ts";
import { MODELS, RoutedModel, VERDICT_OK, tick } from "../sub-assist/tests/guard-helpers.ts";

const PNG = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==";
const MINUTE = 60_000;

interface Bench {
  native: Native;
  channel: MemoryChannel;
  sessionDir: string;
  agent(tool: string, input: Record<string, unknown>): Promise<ResultEvent>;
  operator(tool: string, input: Record<string, unknown>): Promise<ResultEvent>;
}

const cleanups: Array<() => void | Promise<void>> = [];

function open(extra: Partial<NativeOptions> & { variables?: Record<string, string>; clock?: Clock } = {}): Bench {
  const sessionDir = temporarySession("danaco-native-extra-");
  const channel = new MemoryChannel();
  const { variables, ...options } = extra;
  const native = createNative({ env: { PATH: process.env["PATH"], HOME: process.env["HOME"], TMPDIR: sessionDir, DANACO_SESSION: sessionDir, ...variables }, cwd: sessionDir, channel, ...options });
  const settle = (receipt: Receipt): Promise<ResultEvent> => {
    if (!receipt.accepted) throw new Error(receipt.text);
    return channel.result(receipt.id);
  };
  cleanups.push(async () => {
    await native.shutdown();
    rmSync(sessionDir, { recursive: true, force: true });
  });
  return { native, channel, sessionDir, agent: (tool, input) => settle(native.submit(tool, input)), operator: (tool, input) => settle(native.operator(tool, input)) };
}

/** Katalog poza katalogiem sesji i poza katalogiem tymczasowym sesji próbnej. */
function directory(files: Record<string, string>): string {
  const root = temporarySession("korzen-roboczy-");
  for (const [name, content] of Object.entries(files)) writeFileSync(join(root, name), content);
  cleanups.push(() => rmSync(root, { recursive: true, force: true }));
  return root;
}

afterEach(async () => {
  for (const cleanup of cleanups.splice(0).reverse()) await cleanup();
});

async function workspace(bench: Bench): Promise<{ main: string; lib: string }> {
  const main = directory({ "a.txt": "alfa\nszukana fraza\n" });
  const lib = directory({ "b.txt": "beta\n" });
  expect((await bench.operator("SessionWorkspace", { action: "add", path: main, alias: "main", mode: "write" })).isError).toBe(false);
  expect((await bench.operator("SessionWorkspace", { action: "add", path: lib, alias: "lib", mode: "read" })).isError).toBe(false);
  return { main, lib };
}

describe("przestrzeń robocza w strażnicy rdzenia i programach", () => {
  test("adres alias:ścieżka działa w narzędziach plików, a zapis do korzenia tylko do odczytu i poza korzenie jest odrzucany", async () => {
    const bench = open();
    const roots = await workspace(bench);
    const outside = directory({});
    expect(bench.native.submit("SessionWorkspace", { action: "add", path: outside }).error?.code).toBe("operator_required");
    expect((await bench.agent("Read", { file_path: "lib:b.txt" })).text).toContain("beta");
    expect((await bench.agent("Write", { file_path: "lib:nowy.txt", content: "x\n" })).text).toStartWith("ERR workspace_read_only");
    expect((await bench.agent("Write", { file_path: join(outside, "nowy.txt"), content: "x\n" })).text).toStartWith("ERR workspace_outside");
    expect((await bench.agent("Read", { file_path: "lib:../poza.txt" })).text).toStartWith("ERR workspace_outside");
    const written = await bench.agent("Write", { file_path: "main:nowy.txt", content: "x\n" });
    expect([written.text, written.text.startsWith("ERR workspace")]).toEqual([written.text, false]);
    expect((await bench.agent("Write", { file_path: join(bench.sessionDir, "native", "session", "workspace", "state.json"), content: "{}" })).text).toStartWith("ERR protected_path");
    expect(existsSync(join(roots.lib, "nowy.txt"))).toBe(false);
  });

  test("terminal dostaje zmienne korzeni i katalog z adresu, a nadpisanie w korzeniu tylko do odczytu jest odrzucane", async () => {
    const bench = open();
    const roots = await workspace(bench);
    const printed = await bench.agent("Bash", { command: 'pwd; echo "$DANACO_WORKSPACE_MAIN"', cwd: "lib:" });
    expect(printed.text).toContain(roots.lib);
    expect(printed.text).toContain(roots.main);
    const copied = await bench.agent("Bash", { command: "cp a.txt " + join(roots.lib, "b.txt"), cwd: "main:" });
    expect(copied.text).toStartWith("ERR workspace_read_only");
    expect(await Bun.file(join(roots.lib, "b.txt")).text()).toBe("beta\n");
  });

  test("terminal odrzuca każde polecenie zapisu w korzeniu tylko do odczytu, a polecenia odczytu wykonuje", async () => {
    const bench = open();
    const roots = await workspace(bench);
    const git = (...args: string[]): string => execFileSync("git", ["-C", roots.lib, "-c", "user.name=t", "-c", "user.email=t@e.invalid", ...args], { encoding: "utf8", stdio: ["ignore", "pipe", "pipe"] });
    git("init", "-q", "-b", "main");
    git("add", "-A");
    git("commit", "-q", "-m", "base");
    const before = readdirSync(roots.lib).sort();
    const inLib = (name: string): string => join(roots.lib, name);
    const denied: Record<string, unknown>[] = [
      { command: "touch " + inLib("r2.txt") },
      { command: "cd " + roots.lib + " && touch r4.txt" },
      { command: "mkdir " + inLib("r9") },
      { command: "git -C " + roots.lib + " commit -q --allow-empty -m x" },
      { command: "touch r15.txt", cwd: "lib:" },
      { command: "ln -s /etc/hostname " + inLib("lnk") },
      { command: "chmod 777 " + inLib("b.txt") },
      { command: "git -C " + roots.lib + " checkout -q -b nowa" },
      { command: "echo " + inLib("xa.txt") + " | xargs touch" },
      { command: "echo x > $DANACO_WORKSPACE_LIB/r8.txt", intended: ["$DANACO_WORKSPACE_LIB/r8.txt"] },
      { command: "mv " + inLib("b.txt") + " przeniesiony.txt", cwd: "main:" },
      { command: "python3 -c \"open('" + inLib("py.txt") + "','w')\"" },
      { command: "touch " + relative(roots.main, inLib("rel.txt")), cwd: "main:" },
    ];
    for (const input of denied) {
      const result = await bench.agent("Bash", input);
      expect(String(input["command"]) + " → " + result.text).toStartWith(String(input["command"]) + " → ERR workspace_read_only");
    }
    expect(readdirSync(roots.lib).sort()).toEqual(before);
    expect(statSync(inLib("b.txt")).mode & 0o777).not.toBe(0o777);
    expect(git("rev-list", "--count", "HEAD").trim()).toBe("1");
    expect(git("branch", "--show-current").trim()).toBe("main");
    const allowed: Record<string, unknown>[] = [
      { command: "cat " + inLib("b.txt") },
      { command: "ls && git status --short && git log --oneline", cwd: "lib:" },
      { command: "echo " + inLib("b.txt") + " | xargs grep -l beta", cwd: "main:" },
      { command: "cp " + inLib("b.txt") + " kopia.txt", cwd: "main:" },
      { command: "touch nowy-w-main.txt", cwd: "main:" },
    ];
    for (const input of allowed) {
      const result = await bench.agent("Bash", input);
      expect(String(input["command"]) + " → " + String(result.isError) + " " + result.text).toStartWith(String(input["command"]) + " → false OK");
    }
    expect(await Bun.file(join(roots.main, "kopia.txt")).text()).toBe("beta\n");
    expect(readdirSync(roots.lib).sort()).toEqual(before);
  });

  test("wyszukiwanie i punkt wspólny korzeni działają na interfejsach rejestru zbiorczego", async () => {
    const bench = open();
    await workspace(bench);
    const named = await bench.agent("SessionWorkspace", { action: "search", name: "*.txt" });
    expect(named.text).toContain("main:a.txt");
    expect(named.text).toContain("lib:b.txt");
    const found = await bench.agent("SessionWorkspace", { action: "search", pattern: "szukana" });
    expect(found.text).toContain("main:a.txt:2 szukana fraza");
    expect(found.text).toContain("lib: brak trafień");
    const point = await bench.agent("SessionWorkspace", { action: "checkpoint", label: "przed zmianą" });
    expect([point.text, point.isError]).toEqual([point.text, false]);
    expect(point.text).toContain("wcp-1");
    expect(point.text).toMatch(/main: cp-[0-9]+/);
  });

  test("punkt kontrolny sesji obejmuje korzenie do zapisu, a sygnał końca tury tworzy punkt automatyczny", async () => {
    const listeners: Array<(turn: { number: number }) => void> = [];
    const bench = open({ turnSignal: { onTurnEnd: (listener) => (listeners.push(listener), () => undefined) } });
    const roots = await workspace(bench);
    writeFileSync(join(roots.main, "a.txt"), "zmiana\n");
    listeners.forEach((listener) => listener({ number: 1 }));
    const points = join(bench.sessionDir, "native", "session", "checkpoint", "points");
    for (let round = 0; round < 200 && (!existsSync(points) || readdirSync(points).length === 0); round += 1) await new Promise((resolve) => setTimeout(resolve, 10));
    const listed = await bench.agent("SessionCheckpoint", { action: "list" });
    expect(listed.text).toContain("auto");
    const made = await bench.agent("SessionCheckpoint", { action: "create", label: "ręczny" });
    expect([made.text, made.isError]).toEqual([made.text, false]);
    expect((await bench.agent("Read", { file_path: join(points, readdirSync(points)[0] ?? "") })).text).toStartWith("ERR protected_path");
  });
});

describe("załączniki, multimedia i agent debugowania w rejestrze zbiorczym", () => {
  test("załącznik obrazu dostaje wskazanie MediaRead, a eksport sprawdza przestrzeń roboczą", async () => {
    const bench = open();
    await workspace(bench);
    expect(bench.native.submit("SessionAttach", { action: "add", content_base64: PNG, name: "obraz.png" }).error?.code).toBe("operator_required");
    const added = await bench.operator("SessionAttach", { action: "add", content_base64: PNG, name: "obraz.png" });
    expect([added.text, added.isError]).toEqual([added.text, false]);
    const shown = await bench.agent("SessionAttach", { action: "show", attachment_id: "att-1", max_chars: 4000 });
    expect(shown.text).toContain("MediaRead action=image file_path=");
    expect((await bench.agent("SessionAttach", { action: "export", attachment_id: "att-1", target: "lib:" })).text).toStartWith("ERR workspace_read_only");
    const preview = await bench.agent("SessionAttach", { action: "export", attachment_id: "att-1", target: "main:" });
    expect(preview.text).toContain("plan-");
  });

  test("MediaRead i MediaVoice są przyjmowane w tle, a polecenia Operatora MediaVoice wymagają roli", async () => {
    const bench = open();
    const missing = await bench.agent("MediaRead", { action: "info", file_path: join(bench.sessionDir, "brak.png") });
    expect(missing.isError).toBe(true);
    const refused = bench.native.submit("MediaVoice", { action: "stop" });
    expect([refused.accepted, refused.error?.code]).toEqual([false, "operator_required"]);
  });

  test("AgentDebug: bez usługi modelu start jest błędem, z usługą Code CLI przebieg kończy się pełnym pokryciem", async () => {
    const repository = createRepository();
    cleanups.push(() => repository.cleanup());
    const bare = open();
    expect((await bare.agent("AgentDebug", { action: "start", repository: repository.root, goal: "Znajdź przyczynę błędu obliczeń." })).text).toStartWith("ERR service_missing");
    const bench = open({ services: { agent_debug_model: scripted(readBase()) } });
    const done = await bench.agent("AgentDebug", { action: "start", repository: repository.root, goal: "Znajdź przyczynę błędu obliczeń." });
    expect([done.text, done.isError]).toEqual([done.text, false]);
    expect((await bench.agent("AgentDebug", { action: "coverage" })).text).toContain("100");
  });
});

describe("asystenci boczni w rejestrze zbiorczym", () => {
  test("ocena okresowa działa na sygnale okresowym rdzenia, a wpis znika przy zamknięciu sesji", async () => {
    const clock = new ManualClock();
    const sim = new MainSessionSimulator(clock);
    const model = new RoutedModel().script(MODELS.subcor, VERDICT_OK);
    const bench = open({
      clock,
      variables: { DANACO_TOOLS_SUB_ASSIST_SUBVER_MODE: "on_demand", DANACO_TOOLS_SUB_ASSIST_SUBCOR_TRIGGER: "periodic", DANACO_TOOLS_SUB_ASSIST_SUBCOR_EVERY_MIN: "5" },
      services: { sub_assist_main_stream: sim, sub_assist_main_control: sim, sub_assist_model: model },
    });
    for (let round = 0; round < 8; round += 1) await tick();
    const record = bench.native.executor.deferred().find((item) => item.name === "sub-assist-subcor");
    expect([record?.signal, record?.everyMs]).toEqual([true, 5 * MINUTE]);
    const file = join(bench.sessionDir, "native", "deferred", "sub-assist-subcor.json");
    expect(existsSync(file)).toBe(true);
    sim.startTurn("zadanie");
    sim.toolCall("Edit", { target: "a" }, { side_effects: "write", paths: ["/repo/a.ts"] });
    for (let round = 0; round < 8; round += 1) await tick();
    expect(model.requests).toEqual([]);
    clock.advance(5 * MINUTE);
    for (let round = 0; round < 200 && model.requests.length === 0; round += 1) await tick();
    expect(model.of(MODELS.subcor)).toHaveLength(1);
    expect(bench.channel.events.filter((event) => event.tool === "SubcorAssist")).toEqual([]);
    const window = bench.native.assistants.submit(bench.native.operator, { action: "status" }, "subcor");
    const status = await bench.channel.result(window.id);
    expect([status.tool, status.isError, bench.native.assistants.owns(status.id), bench.native.isOperatorWork(status.id)]).toEqual(["SubcorAssist", false, true, true]);
    await bench.native.shutdown();
    expect(existsSync(file)).toBe(false);
  });

  test("agent nie steruje asystentami, nie zapisuje ich stanu i nie uruchamia poleceń konsolowych Operatora", async () => {
    const bench = open();
    for (const tool of ["SubpromAssist", "SubcorAssist", "SubverAssist"]) expect((await bench.agent(tool, { action: "status" })).text).toStartWith("ERR operator_required");
    mkdirSync(join(bench.sessionDir, "native", "sub-assist", "ledger"), { recursive: true });
    for (const path of ["subcor/state.json", "ledger/ledger.json"]) {
      expect((await bench.agent("Write", { file_path: join(bench.sessionDir, "native", "sub-assist", path), content: "{}" })).text).toStartWith("ERR protected_path");
    }
    for (const command of ["bun /repo/native/sub-assist/cli.ts subcor mode off", "cd /repo/native/sub-assist && bun cli.ts subver tell x", "bun native/sub*/cli.ts all status", "bun /repo/native/prompt-query/cli.ts list"]) {
      expect((await bench.agent("Bash", { command })).text).toStartWith("ERR operator_required: Polecenie konsolowe Operatora");
    }
  });
});
