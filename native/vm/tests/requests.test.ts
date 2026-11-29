// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { mkdirSync, realpathSync, symlinkSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { FORMS, otherForm } from "../backend.ts";
import type { VmForm } from "../backend.ts";
import { POOLS } from "../names.ts";
import type { Pool } from "../names.ts";
import type { VmRequest } from "../requests.ts";
import { createVmHarness, hostPath, samplePng, temporaryDirectory, writeTree } from "./helpers.ts";
import type { StubBackend, VmHarness } from "./helpers.ts";

let harness: VmHarness;
afterEach(async () => {
  await harness?.executor.shutdown();
  harness?.cleanup();
});

type Input = Record<string, unknown>;

interface Step {
  tool: string;
  input: Input | ((previous: string) => Input);
  expected: object[];
}

interface Places {
  area: string;
  source: string;
  target: string;
  project: string;
}

const QUIET = { DANACO_TOOLS_VM_SKILL_GUARD: "0" };
const SESSION = "abcd1234";
const UNIX_LISTING = "find . -type f -printf '%P\\t%s\\t%T@\\n' | head -n 5000";
const WINDOWS_LISTING = 'Get-ChildItem -Recurse -File | Select-Object -First 5000 | ForEach-Object { (Resolve-Path -Relative $_.FullName) + "`t" + $_.Length + "`t" + $_.LastWriteTimeUtc.Ticks }';
const RENDER_DEFAULTS = { samples: null, resolution: "", frames: "", format: "", quality: "", fps: null, crf: null };

function request(environment: Pool, timeoutS: number, operation: object, profile = ""): object {
  return { environment, vmSession: SESSION, profile, timeoutS, operation };
}

function listing(environment: Pool, profile = ""): object {
  const command = environment === "windows" ? WINDOWS_LISTING : UNIX_LISTING;
  return request(environment, 120, { op: "exec", command, commandTimeoutS: 60, desktop: false }, profile);
}

/** Plik albo katalog bezpośrednio w `directory`; nazwa zależy od numeru wywołania albo licznika zrzutów. */
function inside(directory: string): unknown {
  return expect.stringMatching(new RegExp("^" + (directory + "/").replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "[^/]+$"));
}

function planOf(text: string): Input {
  return { plan_id: /plan-\d+/.exec(text)?.[0] ?? "" };
}

function prepare(): Places {
  const source = realpathSync(temporaryDirectory("danaco-vm-source-"));
  writeTree(source, { "a.txt": "alfa", "src/b.ts": "const b = 1;\n" });
  const project = realpathSync(temporaryDirectory("danaco-vm-project-"));
  writeTree(project, { "index.html": "<p>projekt</p>" });
  return { area: join(harness.sessionDir, "native", "vm"), source, target: realpathSync(temporaryDirectory("danaco-vm-target-")), project };
}

/** Odpowiedzi backendu, które zapisują obrazy w plikach hosta wskazanych w żądaniu. */
function answerImages(backend: StubBackend): void {
  backend.on("screenshot", (request) => {
    writeFileSync(hostPath(request), samplePng(200, 100));
    return {};
  });
  backend.on("sheet", (request) => {
    if (hostPath(request) !== "") writeFileSync(hostPath(request), samplePng(40, 20));
    return { stdout: JSON.stringify({ arkusz_id: "20261120-080000-abcdef", ocena: 1 }) };
  });
}

function linuxSteps({ area, source, target }: Places): Step[] {
  return [
    { tool: "VmLinuxStatus", input: {}, expected: [request("linux", 60, { op: "status" })] },
    { tool: "VmLinuxStart", input: {}, expected: [request("linux", 21900, { op: "start", queueS: 21600, device: "", project: "" })] },
    { tool: "VmLinuxExec", input: { command: "make test", timeout_s: 30 }, expected: [request("linux", 90, { op: "exec", command: "make test", commandTimeoutS: 30, desktop: false })] },
    { tool: "VmLinuxUpload", input: { source_dir: source }, expected: [request("linux", 1800, { op: "upload", sourceDir: source, replace: false })] },
    { tool: "VmLinuxGet", input: { paths: ["wyniki/*.txt"], target_dir: target }, expected: [request("linux", 1800, { op: "download", paths: ["wyniki/*.txt"], targetDir: inside(join(area, "incoming")) })] },
    { tool: "VmLinuxStop", input: {}, expected: [listing("linux")] },
    { tool: "VmLinuxStop", input: planOf, expected: [listing("linux"), request("linux", 120, { op: "stop" })] },
  ];
}

function windowsSteps({ area, source, target }: Places): Step[] {
  const actions = [
    { action: "move", x: 10, y: 20 },
    { action: "click" },
    { action: "click", x: 30, y: 40, button: 3 },
    { action: "type", text: "abc" },
    { action: "paste", text: "wiersz 1\nwiersz 2" },
    { action: "key", key: "Enter" },
    { action: "key_combo", keys: ["Ctrl", "S"] },
    { action: "pause", seconds: 0.5 },
  ];
  const pointer = [
    { action: "move", x: 10, y: 20 },
    { action: "click", x: 10, y: 20, button: 1 },
    { action: "move", x: 30, y: 40 },
    { action: "click", x: 30, y: 40, button: 3 },
    { action: "type", text: "abc" },
    { action: "paste", text: "wiersz 1\nwiersz 2" },
    { action: "key", key: "enter" },
    { action: "key", key: "ctrl-s" },
    { action: "pause", seconds: 0.5 },
  ];
  return [
    { tool: "VmWindowsStart", input: {}, expected: [request("windows", 21900, { op: "start", queueS: 21600, device: "", project: "" })] },
    { tool: "VmWindowsStatus", input: {}, expected: [request("windows", 60, { op: "status" })] },
    { tool: "VmWindowsExec", input: { command: "Get-Process", desktop: true }, expected: [request("windows", 1860, { op: "exec", command: "Get-Process", commandTimeoutS: 1800, desktop: true })] },
    { tool: "VmWindowsUpload", input: { source_dir: source, replace: true }, expected: [request("windows", 1800, { op: "upload", sourceDir: source, replace: true })] },
    { tool: "VmWindowsGet", input: { paths: ["wynik.txt"], target_dir: target }, expected: [request("windows", 1800, { op: "download", paths: ["wynik.txt"], targetDir: inside(join(area, "incoming")) })] },
    { tool: "VmWindowsScreenshot", input: { path: join(target, "ekran.png") }, expected: [request("windows", 120, { op: "screenshot", targetFile: join(target, "ekran.png") })] },
    { tool: "VmWindowsInput", input: { actions }, expected: [request("windows", 300, { op: "pointer", actions: pointer })] },
    { tool: "VmWindowsStop", input: {}, expected: [listing("windows")] },
  ];
}

function androidSteps({ area, source, target }: Places): Step[] {
  const gestures = [
    { action: "tap", x: 50, y: 60 },
    { action: "swipe", x: 1, y: 2, x2: 3, y2: 4 },
    { action: "drag", x: 5, y: 6, x2: 7, y2: 8 },
    { action: "scroll", x: 50, y: 80, direction: "up", amount: 10 },
    { action: "type", text: "tekst" },
    { action: "key", key: "KEYCODE_BACK" },
  ];
  const touches = [
    { action: "tap", x: 50, y: 60 },
    { action: "swipe", x: 1, y: 2, x2: 3, y2: 4 },
    { action: "swipe", x: 5, y: 6, x2: 7, y2: 8 },
    { action: "swipe", x: 50, y: 80, x2: 50, y2: 90 },
    { action: "type", text: "tekst" },
    { action: "key", key: "KEYCODE_BACK" },
  ];
  return [
    { tool: "VmAndroidStart", input: { profile: "tablet" }, expected: [request("android", 21900, { op: "start", queueS: 21600, device: "tablet", project: "" })] },
    { tool: "VmAndroidStatus", input: {}, expected: [request("android", 60, { op: "status" })] },
    { tool: "VmAndroidExec", input: { command: "getprop ro.product.model" }, expected: [request("android", 1860, { op: "exec", command: "getprop ro.product.model", commandTimeoutS: 1800, desktop: false })] },
    { tool: "VmAndroidUpload", input: { source_dir: source, include: ["*.txt"] }, expected: [request("android", 1800, { op: "upload", sourceDir: inside(join(area, "staging")), replace: false })] },
    { tool: "VmAndroidGet", input: { paths: ["/sdcard/Download/raport.txt"], target_dir: target }, expected: [request("android", 1800, { op: "download", paths: ["/sdcard/Download/raport.txt"], targetDir: inside(join(area, "incoming")) })] },
    { tool: "VmAndroidScreenshot", input: {}, expected: [request("android", 120, { op: "screenshot", targetFile: inside(join(area, "screens")) })] },
    { tool: "VmAndroidInput", input: { actions: gestures }, expected: touches.map((action) => request("android", 60, { op: "touch", action })) },
    { tool: "VmAndroidInstall", input: { file: "build/app.apk" }, expected: [request("android", 900, { op: "install", file: "build/app.apk" })] },
    {
      tool: "VmAndroidRun",
      input: { package: "pl.danaco.app", activity: ".Main" },
      expected: [request("android", 90, { op: "exec", command: "date '+%m-%d %H:%M:%S'", commandTimeoutS: 30, desktop: false }), request("android", 300, { op: "launch", packageName: "pl.danaco.app", activity: ".Main" })],
    },
    { tool: "VmAndroidUi", input: {}, expected: [request("android", 120, { op: "ui" })] },
    { tool: "VmAndroidLogcat", input: { package: "pl.danaco.app", lines: 50, level: "E" }, expected: [request("android", 300, { op: "logcat", packageName: "pl.danaco.app", lines: 50, filter: "*:E" })] },
    { tool: "VmAndroidStop", input: {}, expected: [] },
    { tool: "VmAndroidStop", input: planOf, expected: [request("android", 120, { op: "stop" })] },
  ];
}

function studioSteps({ area, source, target, project }: Places): Step[] {
  const web = (timeoutS: number, operation: object): object => request("design-studio", timeoutS, operation, "web");
  const render = (input: Input, mode: object): Step => ({ tool: "VmDesignStudioRender", input: { profile: "web", ...input }, expected: [web(600, { op: "render", render: mode })] });
  return [
    { tool: "VmDesignStudioStart", input: { profile: "web", project }, expected: [web(21900, { op: "start", queueS: 21600, device: "", project })] },
    { tool: "VmDesignStudioStatus", input: { profile: "web" }, expected: [web(60, { op: "status" })] },
    { tool: "VmDesignStudioExec", input: { profile: "web", command: "ls" }, expected: [web(1860, { op: "exec", command: "ls", commandTimeoutS: 1800, desktop: false })] },
    { tool: "VmDesignStudioUpload", input: { profile: "web", source_dir: source }, expected: [web(1800, { op: "upload", sourceDir: source, replace: false })] },
    { tool: "VmDesignStudioGet", input: { profile: "web", paths: ["out/*.png"], target_dir: target }, expected: [web(1800, { op: "download", paths: ["out/*.png"], targetDir: inside(join(area, "incoming")) })] },
    { tool: "VmDesignStudioScreenshot", input: { profile: "web", path: join(target, "studio.png") }, expected: [web(120, { op: "screenshot", targetFile: join(target, "studio.png") })] },
    { tool: "VmDesignStudioInput", input: { profile: "web", actions: [{ action: "click", x: 1, y: 2 }] }, expected: [web(300, { op: "pointer", actions: [{ action: "move", x: 1, y: 2 }, { action: "click", x: 1, y: 2, button: 1 }] })] },
    { tool: "VmDesignStudioSheet", input: { profile: "web" }, expected: [web(210, { op: "sheet", targetFile: "", file: "" })] },
    { tool: "VmDesignStudioSheet", input: { profile: "web", target: join(target, "arkusz.png"), file: "index.html" }, expected: [web(210, { op: "sheet", targetFile: join(target, "arkusz.png"), file: "index.html" })] },
    render({ path: "scena.blend" }, { mode: "order", path: "scena.blend", options: RENDER_DEFAULTS }),
    render({ path: "film.kdenlive", fps: 30, crf: 18, format: "mp4" }, { mode: "order", path: "film.kdenlive", options: { ...RENDER_DEFAULTS, format: "mp4", fps: 30, crf: 18 } }),
    render({ list: true }, { mode: "list", all: false }),
    render({ cancel_id: "0123456789ab" }, { mode: "cancel", id: "0123456789ab" }),
    render({ fetch_id: "0123456789ab", target_dir: target }, { mode: "fetch", id: "0123456789ab", targetDir: expect.stringMatching(/^\/.+\/native\/vm\/incoming\/work-\d+$/) }),
    { tool: "VmDesignStudioPreview", input: { profile: "web" }, expected: [web(120, { op: "preview" })] },
    { tool: "VmDesignStudioProfile", input: { profile: "web", new_profile: "video" }, expected: [web(300, { op: "profile", next: "video" }), request("design-studio", 60, { op: "status" }, "video")] },
    { tool: "VmDesignStudioStop", input: { profile: "video" }, expected: [listing("design-studio", "video")] },
    { tool: "VmDesignStudioStop", input: (previous) => ({ profile: "video", ...planOf(previous) }), expected: [listing("design-studio", "video"), request("design-studio", 120, { op: "stop" }, "video")] },
  ];
}

/** Wywołuje kroki w formie `form` i porównuje żądania każdego kroku; druga forma nie dostaje żadnego żądania. */
async function replay(form: VmForm, steps: readonly Step[]): Promise<void> {
  const backend = harness[form];
  let previous = "";
  for (const step of steps) {
    const before = backend.requests.length;
    const input = typeof step.input === "function" ? step.input(previous) : step.input;
    const result = await harness.call(step.tool, { ...input, form });
    previous = result.text;
    const observed: unknown = { tool: step.tool, isError: result.isError, requests: backend.requests.slice(before) };
    expect(observed).toEqual({ tool: step.tool, isError: false, requests: step.expected });
  }
  expect(harness[otherForm(form)].requests).toEqual([]);
}

for (const form of FORMS) {
  test("forma " + form + ": żądania wszystkich operacji czterech środowisk mają ten sam kształt w obu formach", async () => {
    harness = createVmHarness({ env: QUIET });
    const places = prepare();
    answerImages(harness[form]);
    await replay(form, [...linuxSteps(places), ...windowsSteps(places), ...androidSteps(places), ...studioSteps(places)]);
  });
}

test("wykaz z zajętością pyta każdą dostępną formę o pule każdego środowiska tym samym żądaniem", async () => {
  harness = createVmHarness();
  await harness.call("VmCatalog", { occupancy: true });
  const expected = POOLS.map((environment): VmRequest => ({ environment, vmSession: "", profile: "", timeoutS: 60, operation: { op: "pools" } }));
  expect(harness.local.requests).toEqual(expected);
  expect(harness.cloud.requests).toEqual(expected);
});

test("ścieżki hosta w żądaniu są bezwzględne i rozwiązane: ścieżka względna od katalogu roboczego, dowiązanie do celu", async () => {
  harness = createVmHarness({ env: QUIET });
  const places = prepare();
  const link = join(temporaryDirectory("danaco-vm-link-"), "zrodlo");
  symlinkSync(places.source, link);
  writeTree(harness.sessionDir, { "wejscie/a.txt": "alfa" });
  await harness.call("VmLinuxUpload", { source_dir: link });
  await harness.call("VmWindowsUpload", { source_dir: "wejscie" });
  await harness.call("VmDesignStudioRender", { fetch_id: "r1", target_dir: "odbior" });
  expect(harness.local.of("upload").map((request) => request.operation.sourceDir)).toEqual([places.source, join(realpathSync(harness.sessionDir), "wejscie")]);
  expect(harness.local.of("render")[0]?.operation.render).toEqual({ mode: "fetch", id: "r1", targetDir: join(realpathSync(harness.sessionDir), "native", "vm", "incoming", "work-3") });
});

const REFUSED: ReadonlyArray<[string, (base: string) => Input, string]> = [
  ["VmLinuxStart", () => ({ vm_session: "-x" }), "ERR invalid_argument: Pole vm_session: wartość nie może zaczynać się od „-”."],
  ["VmLinuxStart", (base) => ({ upload_dir: join(base, "brak") }), "ERR invalid_argument: Katalog do wysłania nie istnieje albo nie jest katalogiem: "],
  ["VmLinuxStart", (base) => ({ upload_dir: join(base, "dowiazanie") }), "ERR protected_path"],
  ["VmLinuxStart", () => ({ ttl_min: 5, get_on_stop: ["a"] }), "ERR invalid_argument: Pole get_on_stop wymaga pól ttl_min i target_dir."],
  ["VmDesignStudioStart", (base) => ({ profile: "web", project: join(base, ".ssh") }), "ERR protected_path"],
  ["VmDesignStudioStart", () => ({ profile: "web", project: "-p" }), "ERR invalid_argument: Pole project: wartość nie może zaczynać się od „-”."],
  ["VmLinuxExec", () => ({ command: "ls", cwd: "/etc" }), "ERR invalid_argument: Pole cwd musi być ścieżką względną"],
  ["VmLinuxExec", () => ({ command: "ls", cwd: "a/../.." }), "ERR invalid_argument: Pole cwd musi być ścieżką względną"],
  ["VmLinuxExec", () => ({ command: "ls", cwd: "-x" }), "ERR invalid_argument: Pole cwd musi być ścieżką względną"],
  ["VmWindowsExec", () => ({ command: "dir", cwd: "C:\\Windows" }), "ERR invalid_argument: Pole cwd musi być ścieżką względną"],
  ["VmLinuxExec", () => ({ command: "ls", env: { "1X": "a" } }), "ERR invalid_argument: Pole env: nazwa „1X” albo jej wartość jest niepoprawna."],
  ["VmLinuxExec", () => ({ command: "ls", env: { X: 1 } }), "ERR invalid_argument: Pole env: nazwa „X” albo jej wartość jest niepoprawna."],
  ["VmLinuxExec", () => ({ command: "ls", commands: ["pwd"] }), "ERR invalid_argument: Podaj dokładnie jedno z pól: command albo commands."],
  ["VmLinuxExec", () => ({}), "ERR invalid_argument: Podaj dokładnie jedno z pól: command albo commands."],
  ["VmLinuxExec", () => ({ command: "cat", stdin: "a\nDANACO_STDIN_END\nb" }), "ERR invalid_argument: Pole stdin nie może zawierać wiersza DANACO_STDIN_END."],
  ["VmLinuxExec", () => ({ command: "ls", output_filter: "(" }), "ERR invalid_argument: Pole output_filter nie jest poprawnym wyrażeniem regularnym"],
  ["VmLinuxExec", () => ({ command: "ls", progress_regex: "(" }), "ERR invalid_argument: Pole progress_regex nie jest poprawnym wyrażeniem regularnym"],
  ["VmLinuxExec", () => ({ command: "sleep 30" }), "ERR waiting_command"],
  ["VmLinuxUpload", (base) => ({ source_dir: join(base, "brak") }), "ERR invalid_argument: Katalog do wysłania nie istnieje albo nie jest katalogiem: "],
  ["VmLinuxUpload", (base) => ({ source_dir: join(base, "plik.txt") }), "ERR invalid_argument: Katalog do wysłania nie istnieje albo nie jest katalogiem: "],
  ["VmLinuxUpload", () => ({ source_dir: "-zrodlo" }), "ERR invalid_argument: Pole source_dir: wartość nie może zaczynać się od „-”."],
  ["VmLinuxUpload", (base) => ({ source_dir: join(base, ".ssh") }), "ERR protected_path"],
  ["VmLinuxUpload", (base) => ({ source_dir: join(base, "dowiazanie") }), "ERR protected_path"],
  ["VmLinuxGet", (base) => ({ paths: ["-r"], target_dir: base }), "ERR invalid_argument: Pole paths: wartość nie może zaczynać się od „-”."],
  ["VmLinuxGet", (base) => ({ paths: [" "], target_dir: base }), "ERR invalid_argument: Pole paths nie może być puste."],
  ["VmLinuxGet", (base) => ({ paths: ["a"], target_dir: join(base, ".ssh", "wyniki") }), "ERR protected_path"],
  ["VmLinuxGet", (base) => ({ paths: ["a"], target_dir: join(base, "dowiazanie", "wyniki") }), "ERR protected_path"],
  ["VmLinuxGet", (base) => ({ paths: ["a"], target_dir: join(base, ".git", "wyniki") }), "ERR protected_path"],
  ["VmLinuxGet", () => ({ paths: ["a"], target_dir: "/root/wyniki" }), "ERR protected_path"],
  ["VmLinuxStop", () => ({ get_paths: ["a"] }), "ERR invalid_argument: Pole get_paths działa razem z plan_id."],
  ["VmWindowsScreenshot", (base) => ({ path: join(base, ".ssh", "ekran.png") }), "ERR protected_path"],
  ["VmWindowsScreenshot", () => ({ path: "-ekran.png" }), "ERR invalid_argument: Pole path: wartość nie może zaczynać się od „-”."],
  ["VmWindowsScreenshot", (base) => ({ diff_since: join(base, ".env") }), "ERR protected_path"],
  ["VmAndroidScreenshot", (base) => ({ diff_since: join(base, "dowiazanie", "a.png") }), "ERR protected_path"],
  ["VmWindowsInput", () => ({ actions: [{ action: "click", x: 5 }] }), "ERR invalid_argument: Akcja click wymaga obu pól x i y albo żadnego z nich."],
  ["VmWindowsInput", () => ({ actions: [{ action: "click" }] }), "ERR invalid_argument: Akcja click wymaga pól x i y albo wcześniejszej akcji move w tej samej serii."],
  ["VmWindowsInput", () => ({ actions: [{ action: "type", text: "a\tb" }] }), "ERR invalid_argument: Akcja type przyjmuje do 500 znaków bez znaków sterujących."],
  ["VmWindowsInput", () => ({ actions: [{ action: "paste", text: "a" }, { action: "paste", text: "b" }] }), "ERR invalid_argument: Seria akcji może zawierać jedną akcję paste."],
  ["VmWindowsInput", () => ({ actions: [{ action: "pause", seconds: 5 }] }), "ERR waiting_command: Akcja pause może trwać najwyżej 1 s."],
  ["VmWindowsInput", () => ({ actions: [{ action: "key" }] }), "ERR invalid_argument: Akcja key wymaga pola key."],
  ["VmWindowsInput", (base) => ({ actions: [{ action: "move", x: 1, y: 1 }], screenshot_after: true, diff_since: join(base, ".env") }), "ERR protected_path"],
  ["VmAndroidInput", () => ({ actions: [{ action: "tap", x: 1 }] }), "ERR invalid_argument: Akcja tap wymaga pola y (liczba całkowita od 0)."],
  ["VmAndroidInput", () => ({ actions: [{ action: "tap", x: 1, y: 1 }, { action: "swipe", x: 1, y: 1, x2: 2 }] }), "ERR invalid_argument: Akcja swipe wymaga pola y2 (liczba całkowita od 0)."],
  ["VmAndroidInput", () => ({ actions: [{ action: "type" }] }), "ERR invalid_argument: Akcja type wymaga pola text."],
  ["VmAndroidInstall", () => ({ file: "-x.apk" }), "ERR invalid_argument: Pole file: wartość nie może zaczynać się od „-”."],
  ["VmAndroidInstall", () => ({ file: " " }), "ERR invalid_argument: Pole file nie może być puste."],
  ["VmAndroidInstall", () => ({ file: "a.apk", run: true, package: "-p" }), "ERR invalid_argument: Pole package: wartość nie może zaczynać się od „-”."],
  ["VmAndroidInstall", () => ({ file: "a.apk", run: true, activity: "-a" }), "ERR invalid_argument: Pole activity: wartość nie może zaczynać się od „-”."],
  ["VmAndroidRun", () => ({ package: "-p" }), "ERR invalid_argument: Pole package: wartość nie może zaczynać się od „-”."],
  ["VmAndroidRun", () => ({ package: "pl.x", activity: "-a" }), "ERR invalid_argument: Pole activity: wartość nie może zaczynać się od „-”."],
  ["VmAndroidLogcat", () => ({ package: "-p" }), "ERR invalid_argument: Pole package: wartość nie może zaczynać się od „-”."],
  ["VmAndroidUi", () => ({ find: "(" }), "ERR invalid_argument: Pole find nie jest poprawnym wyrażeniem regularnym."],
  ["VmDesignStudioRender", () => ({}), "ERR invalid_argument: Podaj dokładnie jedno z pól: path (zlecenie renderu), list, cancel_id, fetch_id."],
  ["VmDesignStudioRender", () => ({ path: "a.blend", list: true }), "ERR invalid_argument: Podaj dokładnie jedno z pól"],
  ["VmDesignStudioRender", () => ({ fetch_id: "r1" }), "ERR invalid_argument: Pole target_dir nie może być puste."],
  ["VmDesignStudioRender", (base) => ({ fetch_id: "r1", target_dir: join(base, ".ssh") }), "ERR protected_path"],
  ["VmDesignStudioRender", () => ({ cancel_id: "-r" }), "ERR invalid_argument: Pole cancel_id: wartość nie może zaczynać się od „-”."],
  ["VmDesignStudioRender", () => ({ path: "-scena.blend" }), "ERR invalid_argument: Pole path: wartość nie może zaczynać się od „-”."],
  ["VmDesignStudioSheet", () => ({ state: true, attach: true }), "ERR invalid_argument: Pole state=true wyklucza pola target, attach i diff_since."],
  ["VmDesignStudioSheet", (base) => ({ target: join(base, ".ssh", "arkusz.png") }), "ERR protected_path"],
  ["VmDesignStudioSheet", () => ({ file: "-x" }), "ERR invalid_argument: Pole file: wartość nie może zaczynać się od „-”."],
  ["VmDesignStudioSheet", (base) => ({ target: join(base, "arkusz.png"), diff_since: join(base, ".env") }), "ERR protected_path"],
];

const SCHEMA_REFUSED: ReadonlyArray<[string, Input]> = [
  ["VmLinuxExec", { command: "ls", form: "lokalna" }],
  ["VmLinuxExec", { command: "ls", vm_session: "zła sesja" }],
  ["VmLinuxGet", { paths: [], target_dir: "wyniki" }],
  ["VmWindowsInput", { actions: [{ action: "drag", x: 1, y: 1 }] }],
  ["VmWindowsInput", { actions: [{ action: "key_combo", keys: ["ctrl"] }] }],
  ["VmAndroidStart", { profile: "watch" }],
  ["VmDesignStudioRender", { path: "a.blend", resolution: "duża" }],
  ["VmDesignStudioProfile", { new_profile: "cad" }],
];

test("kontrola pól i ścieżek odrzuca wywołanie, zanim żądanie trafi do backendu którejkolwiek formy", async () => {
  harness = createVmHarness({ env: QUIET });
  const base = realpathSync(temporaryDirectory("danaco-vm-checks-"));
  mkdirSync(join(base, ".ssh"));
  symlinkSync(join(base, ".ssh"), join(base, "dowiazanie"));
  writeFileSync(join(base, "plik.txt"), "x");
  for (const [tool, input, expected] of REFUSED) {
    const result = await harness.call(tool, input(base));
    expect({ tool, input: input(base), text: result.text.slice(0, expected.length) }).toEqual({ tool, input: input(base), text: expected });
  }
  for (const [tool, input] of SCHEMA_REFUSED) expect({ tool, input, state: (await harness.call(tool, input)).state }).toEqual({ tool, input, state: "rejected" });
  expect(harness.local.requests).toEqual([]);
  expect(harness.cloud.requests).toEqual([]);
});

test("wykonanie planu zatrzymania sprawdza pola pobrania przed wykazem plików maszyny, a plan pozostaje ważny", async () => {
  harness = createVmHarness({ env: QUIET });
  const places = prepare();
  const plan = planOf((await harness.call("VmLinuxStop", { form: "cloud" })).text);
  expect(harness.cloud.requests).toHaveLength(1);
  const missing = await harness.call("VmLinuxStop", { ...plan, form: "cloud", get_paths: ["wyniki"] });
  expect(missing.text).toBe("ERR invalid_argument: Pole get_paths wymaga pola target_dir. Plan " + String(plan["plan_id"]) + " pozostaje ważny.");
  expect((await harness.call("VmLinuxStop", { ...plan, form: "cloud", get_paths: ["-r"], target_dir: places.target })).text).toStartWith("ERR invalid_argument: Pole get_paths: wartość nie może");
  expect((await harness.call("VmLinuxStop", { ...plan, form: "cloud", get_paths: ["wyniki"], target_dir: join(places.target, ".ssh") })).text).toStartWith("ERR protected_path");
  expect(harness.cloud.requests).toHaveLength(1);
  const stopped = await harness.call("VmLinuxStop", { ...plan, form: "cloud", get_paths: ["wyniki"], target_dir: places.target });
  expect(stopped.text).toStartWith("zatrzymano linux/abcd1234");
  expect(harness.cloud.requests.slice(1).map((request) => request.operation.op)).toEqual(["exec", "download", "stop"]);
  expect(harness.local.requests).toEqual([]);
});

test("zrzut po serii akcji z obrazem odniesienia sprawdza je przed akcjami, a last wskazuje zrzut sprzed serii", async () => {
  harness = createVmHarness({ env: QUIET });
  answerImages(harness.local);
  const first = await harness.call("VmWindowsScreenshot");
  expect(first.isError).toBe(false);
  const after = await harness.call("VmWindowsInput", { actions: [{ action: "move", x: 5, y: 5 }], screenshot_after: true, diff_since: "last" });
  expect(after.text.split("\n")[0]).toBe("1/1 akcji");
  expect(after.text).toEndWith("; zmiana 0%");
  expect(harness.local.requests.map((request) => request.operation.op)).toEqual(["screenshot", "pointer", "screenshot"]);
});
