// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { chmodSync, existsSync, mkdirSync, readdirSync, readFileSync, statSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import type { HarnessOptions } from "../../core/testing.ts";
import type { VmBackend, VmResult } from "../backend.ts";
import { createLocalBackend } from "../local/backend.ts";
import { LOCAL_STACKS } from "../local/stacks.ts";
import { STUDIO_STACK, createStudioStack } from "../local/studio.ts";
import type { StudioScreen } from "../local/studio.ts";
import { dockerfile, imageTag } from "../local/studio-image.ts";
import { STUDIO_PROGRAM } from "../local/studio-program.ts";
import { checkSettings, recognizeInput, renderCommand, renderOrder } from "../local/studio-render.ts";
import type { StudioRun } from "../local/studio-host.ts";
import { readStudioSettings, studioKinds, toolCommand } from "../local/studio-settings.ts";
import { encodePng, isPng } from "../png.ts";
import type { PointerAction } from "../requests.ts";
import { createVmHarness, FIXTURES, removeTemporary, StubBackend, temporaryDirectory, writeTree } from "./helpers.ts";
import type { VmHarness } from "./helpers.ts";

interface Runtime {
  images: string[];
  dockerfile: string;
  containers: Record<string, { name: string; args: string[]; labels: Record<string, string>; state: string; env: Record<string, string> }>;
  calls: string[][];
  options: Record<string, boolean | string>;
}

interface Studio {
  harness: VmHarness;
  results: VmResult[];
  stateDir: string;
  project: string;
  runtimePath: string;
  screen: { actions: PointerAction[][]; targets: { host: string; port: number; password: string }[] };
  read(): Runtime;
  write(runtime: Runtime): void;
  options(values: Record<string, boolean | string>): void;
  call(tool: string, input?: Record<string, unknown>): ReturnType<VmHarness["call"]>;
}

/** System bazowy obrazu studia przypięty skrótem indeksu z pełną nazwą rejestru. */
const PINNED_BASE = "docker.io/library/debian:13@sha256:9c6e381421d0f48d1b8133e573f33c185ee16cbf505eda9c4a8a4791b25ea8a6";

const opened: VmHarness[] = [];

afterEach(() => {
  for (const harness of opened.splice(0)) harness.cleanup();
  removeTemporary();
});

/** Zastępcze środowisko kontenerów w `$TMPDIR/…/bin/docker` na początku PATH (skrypt startowy wywołujący skrypt próbny testu). */
function fakeRuntime(): { bin: string; program: string; statePath: string } {
  const bin = temporaryDirectory("danaco-studio-bin-");
  const program = join(bin, "docker");
  writeFileSync(program, "#!/bin/sh\nexec " + JSON.stringify(join(FIXTURES, "studio-runtime")) + ' "$@"\n');
  chmodSync(program, 0o755);
  expect(Bun.which("docker", { PATH: bin + ":" + (process.env["PATH"] ?? "") })).toBe(program);
  return { bin, program, statePath: join(temporaryDirectory("danaco-studio-runtime-"), "state.json") };
}

/**
 * Prawdziwy backend formy lokalnej (`createLocalBackend`: wykrycie środowiska kontenerów `docker info`, wymagania hosta,
 * katalog stanu i limit operacji) ze stosem studia o zastępczym kliencie ekranu; wyniki środowiska design-studio trafiają do `results`.
 */
function recordedBackend(screen: StudioScreen, results: VmResult[]): VmBackend {
  const backend = createLocalBackend({ ...LOCAL_STACKS, "design-studio": createStudioStack(screen) });
  return {
    ...backend,
    async execute(call) {
      const result = await backend.execute(call);
      if (call.request.environment === "design-studio") results.push(result);
      return result;
    },
  };
}

function openStudio(env: Record<string, string> = {}, overrides: HarnessOptions["overrides"] = {}, runtime = fakeRuntime()): Studio {
  const results: VmResult[] = [];
  const storage = temporaryDirectory("danaco-studio-storage-");
  const stateDir = join(storage, "design-studio");
  const project = temporaryDirectory("danaco-studio-project-");
  writeTree(project, { "scena.blend": "BLENDER", "README.md": "projekt" });
  const screen: Studio["screen"] = { actions: [], targets: [] };
  const fakeScreen: StudioScreen = {
    async screenshot(target) {
      screen.targets.push({ host: target.host, port: target.port, password: target.password });
      return { ok: true, png: pngSample(), width: 64, height: 48 };
    },
    async input(target, actions) {
      screen.targets.push({ host: target.host, port: target.port, password: target.password });
      screen.actions.push([...actions]);
      return actions.length > 2 ? { ok: false, done: 2, reason: "sterowanie nie powiodło się: połączenie VNC zamknięte" } : { ok: true, done: actions.length };
    },
  };
  const harness = createVmHarness({
    overrides,
    env: {
      PATH: runtime.bin + ":" + (process.env["PATH"] ?? ""),
      DANACO_TEST_RUNTIME_STATE: runtime.statePath,
      DANACO_TOOLS_VM_SKILL_GUARD: "0",
      DANACO_VM_LOCAL_STORAGE_DIR: storage,
      DANACO_VM_LOCAL_RUNTIME: "docker",
      DANACO_VM_LOCAL_KVM_DEVICE: join(storage, "brak-kvm"),
      DANACO_VM_LOCAL_STUDIO_MIN_CPUS: "1",
      DANACO_VM_LOCAL_STUDIO_MIN_MEMORY_MB: "1",
      DANACO_VM_LOCAL_STUDIO_MIN_DISK_GB: "0",
      ...env,
    },
    services: { vm_backends: { local: recordedBackend(fakeScreen, results), cloud: new StubBackend("cloud") } },
  });
  opened.push(harness);
  const read = (): Runtime => JSON.parse(readFileSync(runtime.statePath, "utf8")) as Runtime;
  return {
    harness,
    results,
    stateDir,
    project,
    runtimePath: runtime.program,
    screen,
    read,
    write: (value) => writeFileSync(runtime.statePath, JSON.stringify(value)),
    options(values) {
      const current = existsSync(runtime.statePath) ? read() : { images: [], dockerfile: "", containers: {}, calls: [], options: {} };
      writeFileSync(runtime.statePath, JSON.stringify({ ...current, options: { ...current.options, ...values } }));
    },
    call: (tool, input = {}) => harness.call(tool, { form: "local", ...input }),
  };
}

function pngSample(): Uint8Array {
  return encodePng({ width: 64, height: 48, pixels: new Uint8Array(64 * 48 * 4).fill(180) });
}

function lastJson(studio: Studio): Record<string, unknown> {
  return JSON.parse(studio.results[studio.results.length - 1]?.stdout ?? "{}") as Record<string, unknown>;
}

async function started(studio: Studio, profile = "graphics"): Promise<void> {
  const result = await studio.call("VmDesignStudioStart", { profile, project: studio.project });
  expect(result.isError ? result.text : "").toBe("");
}

function sessionDirectory(studio: Studio): string {
  const sessions = join(studio.stateDir, "design-studio", "sessions");
  return join(sessions, readdirSync(sessions)[0] ?? "");
}

test("budowa obrazu sandboxa z sieci wymaga zgody bramki uprawnień; odmowa kończy start bez budowy", async () => {
  const asked: string[] = [];
  const studio = openStudio({}, {
    permission: async (request) => {
      if (request.sideEffects !== "network") return { behavior: "allow" };
      asked.push(String(request.target ?? ""));
      return { behavior: "deny", reason: "bez sieci" };
    },
  });
  const refused = await studio.call("VmDesignStudioStart", { profile: "graphics", project: studio.project });
  expect(refused.text).toContain("z sieci (obraz bazowy, pakiety systemu i npm) odrzucone przez bramkę uprawnień: bez sieci");
  expect(asked).toEqual([readStudioSettings({}).BASE_IMAGE]);
  expect(existsSync(join(studio.stateDir, "design-studio", "sessions")) ? readdirSync(join(studio.stateDir, "design-studio", "sessions")) : []).toEqual([]);
  expect(studio.read().calls.some((args) => args[0] === "build")).toBe(false);
});

test("wymagania stosu i ustawienia gałęzi DANACO_VM_LOCAL_STUDIO_*", () => {
  expect(STUDIO_STACK.environment).toBe("design-studio");
  expect(STUDIO_STACK.requirements({})).toEqual({ kvm: false, cpus: 2, memoryMb: 4096, diskGb: 20, programs: [] });
  expect(STUDIO_STACK.requirements({ DANACO_VM_LOCAL_STUDIO_MIN_CPUS: "6", DANACO_VM_LOCAL_STUDIO_HOST_PROGRAMS: "ffmpeg  convert" })).toMatchObject({ cpus: 6, programs: ["ffmpeg", "convert"] });
  const settings = readStudioSettings({ DANACO_VM_LOCAL_STUDIO_KINDS: "graphics=graphics,web,nieznany;3d=3d;zly rodzaj=video", DANACO_VM_LOCAL_STUDIO_TOOL_WEB: "firefox about:blank" });
  expect(studioKinds(settings)).toEqual([{ name: "graphics", profiles: ["graphics", "web"] }, { name: "3d", profiles: ["3d"] }]);
  expect(toolCommand(settings, "web")).toEqual(["firefox", "about:blank"]);
  expect(toolCommand(readStudioSettings({}), "3d")).toEqual(["blender"]);
});

test("plik budowy obrazu: system bazowy, pakiety z konfiguracji, konto sesji i programy studia; znacznik zależy od treści", () => {
  const settings = readStudioSettings({ DANACO_VM_LOCAL_STUDIO_PACKAGES: "xvfb blender", DANACO_VM_LOCAL_STUDIO_NPM_PACKAGES: "-" });
  const text = dockerfile(settings, 1000, 1000);
  expect(text.split("\n")[0]).toBe("FROM " + PINNED_BASE);
  expect(imageTag(readStudioSettings({}))).not.toBe(imageTag(readStudioSettings({ DANACO_VM_LOCAL_STUDIO_BASE_IMAGE: "debian:13" })));
  expect(text).toContain("apt-get install -y --no-install-recommends xvfb blender");
  expect(text).not.toContain("npm install");
  expect(text).toContain("useradd -M -N -u 1000 -g 1000 -d /home/studio studio");
  expect(text).toContain("base64 -d > /usr/local/bin/studio-sesja");
  expect(dockerfile(settings, 0, 0)).not.toContain("useradd");
  expect(dockerfile(readStudioSettings({}), 1000, 1000)).toContain("npm install -g hyperframes");
  expect(imageTag(settings)).toMatch(/^danaco-vm-studio:[0-9a-f]{12}$/);
  expect(imageTag(settings)).not.toBe(imageTag(readStudioSettings({ DANACO_VM_LOCAL_STUDIO_PACKAGES: "xvfb" })));
});

test("program studio-sesja jest poprawnym kodem Pythona bez wywołań zakazanych w programie natywnym", () => {
  expect(STUDIO_PROGRAM.startsWith("#!/usr/bin/env python3\n")).toBe(true);
  expect(STUDIO_PROGRAM).not.toMatch(/wait_s|wait_for|wait_any|setTimeout\(|unlink\(/);
  const python = Bun.which("python3");
  if (python === null) return;
  const parsed = Bun.spawnSync([python, "-I", "-c", "import ast, sys; ast.parse(sys.stdin.read())"], { stdin: new TextEncoder().encode(STUDIO_PROGRAM) });
  expect(parsed.exitCode).toBe(0);
});

test("program studio-sesja: przesłanie i pobranie plików katalogu pracy bez dowiązań i pamięci podręcznej Pythona", () => {
  const python = Bun.which("python3");
  if (python === null) return;
  const root = temporaryDirectory("danaco-studio-program-");
  const program = join(root, "studio-sesja");
  writeFileSync(program, STUDIO_PROGRAM);
  writeTree(root, { "zrodlo/a.txt": "a", "zrodlo/sub/b.txt": "bb", "praca/stary.txt": "x", "praca/.podglad/biezacy.json": "{}" });
  mkdirSync(join(root, "wymiana"));
  const env = { STUDIO_PRACA: join(root, "praca"), STUDIO_STAN: join(root, "stan"), STUDIO_USTAWIENIA: join(root, "ust"), STUDIO_PROJEKT: join(root, "zrodlo"), PATH: process.env["PATH"] ?? "" };
  const archive = join(root, "wymiana", "wejscie.tar.gz");
  Bun.spawnSync(["tar", "-czf", archive, "-C", join(root, "zrodlo"), "a.txt", "sub"]);
  const upload = Bun.spawnSync([python, "-I", program, "przeslij", archive, "1"], { env });
  expect(upload.exitCode).toBe(0);
  expect(JSON.parse(upload.stdout.toString())).toMatchObject({ plikow: 2 });
  expect(existsSync(archive)).toBe(false);
  expect(readdirSync(join(root, "praca")).sort()).toEqual([".podglad", "a.txt", "sub"]);
  writeTree(root, { "praca/__pycache__/m.pyc": "pyc" });
  Bun.spawnSync(["ln", "-s", "/etc/hostname", join(root, "praca", "lacze")]);
  const output = join(root, "wymiana", "wyjscie.tar.gz");
  const download = Bun.spawnSync([python, "-I", program, "pobierz", output, "a.txt", "sub", "lacze", "__pycache__"], { env });
  expect(download.exitCode).toBe(0);
  expect(JSON.parse(download.stdout.toString())).toEqual({ pominiete: ["lacze"], pamiec_podreczna: 1 });
  const listing = Bun.spawnSync(["tar", "-tzf", output]).stdout.toString().split("\n").filter((line) => line !== "").sort();
  expect(listing).toEqual(["a.txt", "sub/", "sub/b.txt"]);
  const refused = Bun.spawnSync([python, "-I", program, "pobierz", output, "../poza"], { env });
  expect(refused.exitCode).toBe(1);
  expect(refused.stderr.toString()).toContain("niedozwolona ścieżka");
});

test("start buduje obraz ze strumienia wejścia i uruchamia kontener sandboxa z projektem tylko do odczytu", async () => {
  const studio = openStudio();
  const result = await studio.call("VmDesignStudioStart", { profile: "graphics", project: studio.project });
  expect(result.isError).toBe(false);
  expect(result.text).toContain("gotowa: design-studio/abcd1234 (local)");
  expect(result.text).toContain("gniazdo 1, katalog pracy /praca");
  const runtime = studio.read();
  expect(runtime.calls.some((call) => call.join(" ") === "info")).toBe(true);
  expect(statSync(studio.stateDir).mode & 0o777).toBe(0o700);
  expect(runtime.dockerfile.split("\n")[0]).toBe("FROM " + PINNED_BASE);
  expect(runtime.calls.find((call) => call[0] === "build")).toEqual(["build", "-t", runtime.images[0] ?? "", "-f", "-", join(studio.stateDir, "design-studio", "build")]);
  const container = Object.values(runtime.containers)[0];
  expect(container?.labels["danaco.vm.studio.rola"]).toBe("sesja");
  const args = container?.args ?? [];
  expect(args).toContain("--read-only");
  expect(args).toContain("--init");
  expect(args).not.toContain("--network");
  expect(args).toContain("127.0.0.1::5900");
  expect(args).toContain("type=bind,source=" + studio.project + ",target=/projekt,readonly");
  expect(args.slice(-3)).toEqual([runtime.images[0] ?? "", "/usr/local/bin/studio-sesja", "start"]);
  expect(container?.env["DANACO_STUDIO_PROFIL"]).toBe("grafika");
  const directory = sessionDirectory(studio);
  expect(statSync(join(directory, "studio", "haslo-vnc")).mode & 0o777).toBe(0o600);
  expect(readFileSync(join(directory, "studio", "haslo-vnc"), "utf8")).toMatch(/^[A-Za-z0-9_-]{8}$/);
  const settings = JSON.parse(readFileSync(join(directory, "studio", "ustawienia.json"), "utf8")) as Record<string, unknown>;
  expect(settings).toMatchObject({ rodzaj: "graphics", profil: "grafika", narzedzia: { grafika: ["inkscape"] }, port_vnc: 5900 });
  const json = lastJson(studio);
  expect(json).toMatchObject({ gniazdo: 1, profil: "grafika", profile: ["grafika", "strony"], katalog_pracy: "/praca", projekt_w_piaskownicy: "/projekt" });
  expect(String((json["podglad"] as Record<string, unknown>)["adres"])).toMatch(/^http:\/\/127\.0\.0\.1:46080\/vnc\.html\?autoconnect=1&resize=scale&password=/);
  const again = await studio.call("VmDesignStudioStart", { profile: "web", project: studio.project });
  expect(again.text).toContain("sesja już działała");
  expect(studio.read().calls.filter((call) => call[0] === "build")).toHaveLength(1);
  const other = temporaryDirectory("danaco-studio-other-");
  const conflict = await studio.call("VmDesignStudioStart", { profile: "graphics", project: other });
  expect(conflict.isError).toBe(true);
  expect(conflict.text).toContain("trwa dla projektu " + studio.project);
});

test("start: nieudany rozruch usuwa kontener i pliki sesji, a brak gniazda daje jednoznaczny powód", async () => {
  const studio = openStudio({ DANACO_VM_LOCAL_STUDIO_SLOTS: "1" });
  studio.options({ notReady: true });
  const failed = await studio.call("VmDesignStudioStart", { profile: "3d", project: studio.project });
  expect(failed.isError).toBe(true);
  expect(failed.text).toContain("sandbox nie wystartował: Xvfb");
  expect(failed.text).toContain("dziennik kontenera: sesja uruchomiona");
  expect(studio.read().containers).toEqual({});
  expect(readdirSync(join(studio.stateDir, "design-studio", "sessions"))).toEqual([]);
  studio.options({ notReady: false });
  await started(studio, "3d");
  const full = await studio.call("VmDesignStudioStart", { profile: "animation", project: studio.project, vm_session: "druga" });
  expect(full.isError).toBe(true);
  expect(full.text).toContain("brak wolnego gniazda rodzaju 3d: zajęte 1/1 (sesje: abcd1234)");
  const graphics = await studio.call("VmDesignStudioStart", { profile: "graphics", project: studio.project, vm_session: "druga" });
  expect(graphics.isError).toBe(false);
});

test("stan i wykaz pul w kształcie odpowiedzi maszyn Danaco", async () => {
  const studio = openStudio();
  await started(studio);
  const status = await studio.call("VmDesignStudioStatus", { profile: "web" });
  expect(status.text).toMatch(/^gniazda: wolne 1\/2, wolne miejsce \d+(\.\d)? GB /);
  expect(status.text).toContain("sesja abcd1234: gotowa, gniazdo 1");
  expect(lastJson(studio)).toMatchObject({ strefa: "design-studio-graphics", gniazda: 2, kolejka: [], profile: ["grafika", "strony"], rendery: [] });
  const catalog = await studio.harness.call("VmCatalog", { occupancy: true });
  expect(catalog.isError ? catalog.text : "").toBe("");
  expect(Object.keys(lastJson(studio))).toEqual(["design-studio-graphics", "design-studio-3d", "design-studio-video"]);
  const all = await studio.call("VmDesignStudioStatus", { vm_session: "inna" });
  expect(all.text).toContain("sesja inna: brak");
  expect(lastJson(studio)).toMatchObject({ strefa: "design-studio", gniazda: 6 });
});

/** Zmienia stan kontenera sesji w zastępczym środowisku kontenerów: `exited` zatrzymuje, `null` usuwa kontener. */
function setContainer(studio: Studio, part: string, state: string | null): void {
  const runtime = studio.read();
  const name = Object.keys(runtime.containers).find((item) => item.includes(part)) ?? "";
  const current = runtime.containers[name];
  if (state === null) delete runtime.containers[name];
  else if (current !== undefined) current.state = state;
  studio.write(runtime);
}

test("gniazdo gotowego sandboxa z martwym kontenerem jest zwalniane z komunikatem w stanie puli i przy starcie, a katalog sesji czeka na Stop albo Start", async () => {
  const studio = openStudio({ DANACO_VM_LOCAL_STUDIO_SLOTS: "1" });
  await started(studio);
  setContainer(studio, "abcd1234", "exited");
  const status = await studio.call("VmDesignStudioStatus", { profile: "graphics" });
  expect(status.text).toMatch(/^gniazda: wolne 1\/1, wolne miejsce [^\n]+\nkolejka: 0\nsesja abcd1234: brak\ngniazdo 1 puli design-studio-graphics zwolnione: maszyna sesji abcd1234 nie działa \(kontener zatrzymany\); katalog sesji zostaje do Stop albo ponownego Start tej sesji$/);
  expect(JSON.parse(readFileSync(join(sessionDirectory(studio), "sesja.json"), "utf8"))).toMatchObject({ zadanie: "abcd1234", gotowa: true, utrata: "kontener zatrzymany" });
  expect((await studio.call("VmDesignStudioStatus", { profile: "graphics" })).text).not.toContain("zwolnione");
  const exec = await studio.call("VmDesignStudioExec", { command: "true" });
  expect(exec.isError).toBe(true);
  expect(exec.text).toContain("maszyna sesji abcd1234 nie działa (kontener zatrzymany), gniazdo zwolnione — zakończ sesję (Stop) albo zacznij od nowa (Start)");

  const other = await studio.call("VmDesignStudioStart", { profile: "graphics", project: studio.project, vm_session: "druga" });
  expect(other.isError ? other.text : "").toBe("");
  setContainer(studio, "druga", null);
  const restarted = await studio.call("VmDesignStudioStart", { profile: "graphics", project: studio.project });
  expect(restarted.isError ? restarted.text : "").toBe("");
  expect(restarted.text).toContain("gniazdo 1 puli design-studio-graphics zwolnione: maszyna sesji druga nie działa (kontener usunięty); katalog sesji zostaje do Stop albo ponownego Start tej sesji");
  const plan = await studio.call("VmDesignStudioStop", { vm_session: "druga" });
  const stopped = await studio.call("VmDesignStudioStop", { vm_session: "druga", plan_id: /PLAN (\S+):/.exec(plan.text)?.[1] ?? "" });
  expect(stopped.isError ? stopped.text : "").toBe("");
  expect(readdirSync(join(studio.stateDir, "design-studio", "sessions"))).toHaveLength(1);
  expect((await studio.call("VmDesignStudioStatus", { profile: "graphics" })).text).toContain("sesja abcd1234: gotowa, gniazdo 1");
});

test("polecenie: bash w katalogu pracy z limitem programu timeout, wyjście i kod polecenia", async () => {
  const studio = openStudio();
  await started(studio);
  const result = await studio.call("VmDesignStudioExec", { command: "echo witaj; echo \"$DANACO_STUDIO_PROFIL\"; echo uwaga >&2; exit 3", timeout_s: 30 });
  expect(result.text).toContain("EXIT 3");
  expect(result.text).toContain("witaj");
  expect(result.text).toContain("grafika");
  const call = studio.read().calls.find((item) => item[0] === "exec" && item.includes("timeout")) ?? [];
  expect(call.slice(0, 6)).toEqual(["exec", "-w", "/praca", "-e", "DANACO_STUDIO_PROFIL=grafika", call[5] ?? ""]);
  expect(call.slice(6, 11)).toEqual(["timeout", "--kill-after=10", "30", "bash", "-lc"]);
  const timeout = await studio.call("VmDesignStudioExec", { command: "exit 124", timeout_s: 1 });
  expect(timeout.text).toContain("TIMEOUT");
  expect(studio.results[studio.results.length - 1]).toMatchObject({ code: 124, timedOut: true });
});

test("przesył: wysyłka przez katalog wymiany i pobranie z bezpiecznym odczytem pliku kontenera", async () => {
  const studio = openStudio();
  await started(studio);
  const source = temporaryDirectory("danaco-studio-source-");
  writeTree(source, { "logo.svg": "<svg/>", "strony/index.html": "<html></html>" });
  const sent = await studio.call("VmDesignStudioUpload", { source_dir: source });
  expect(sent.isError).toBe(false);
  expect(readFileSync(join(sessionDirectory(studio), "praca", "strony", "index.html"), "utf8")).toBe("<html></html>");
  expect(readdirSync(join(sessionDirectory(studio), "wymiana"))).toEqual([]);
  const target = temporaryDirectory("danaco-studio-target-");
  const fetched = await studio.call("VmDesignStudioGet", { paths: ["logo.svg", "strony"], target_dir: target });
  expect(fetched.isError).toBe(false);
  expect(readFileSync(join(target, "strony", "index.html"), "utf8")).toBe("<html></html>");
  expect(lastJson(studio)).toEqual({ plikow: 2, bajtow: 19, pominiete: ["dowiazanie"], pominieta_pamiec_podreczna: 2 });
  studio.options({ exchangeLink: true });
  const refused = await studio.call("VmDesignStudioGet", { paths: ["logo.svg"], target_dir: temporaryDirectory("danaco-studio-target-") });
  expect(refused.isError).toBe(true);
  expect(refused.text).toContain("plik wymiany niedostępny");
});

test("ekran, sterowanie i podgląd przez klienta VNC z hasłem sesji i portem hosta", async () => {
  const studio = openStudio();
  await started(studio);
  const password = readFileSync(join(sessionDirectory(studio), "studio", "haslo-vnc"), "utf8");
  const shot = await studio.call("VmDesignStudioScreenshot", {});
  expect(shot.isError).toBe(false);
  expect(studio.screen.targets[0]).toEqual({ host: "127.0.0.1", port: 45900, password });
  const file = String(lastJson(studio)["plik"]);
  expect(isPng(readFileSync(file))).toBe(true);
  const input = await studio.call("VmDesignStudioInput", { actions: [{ action: "move", x: 10, y: 20 }, { action: "key", key: "ctrl-s" }] });
  expect(input.text).toBe("2/2 akcji");
  expect(studio.screen.actions[0]).toEqual([{ action: "move", x: 10, y: 20 }, { action: "key", key: "ctrl-s" }]);
  const broken = await studio.call("VmDesignStudioInput", { actions: [{ action: "move", x: 1, y: 1 }, { action: "type", text: "abc" }, { action: "key", key: "Return" }] });
  expect(broken.isError).toBe(true);
  expect(broken.text).toContain("sterowanie nie powiodło się: połączenie VNC zamknięte (wykonano 2 z 3 akcji)");
  const preview = await studio.call("VmDesignStudioPreview", {});
  expect(preview.text).toBe("adres: http://127.0.0.1:46080/vnc.html?autoconnect=1&resize=scale&password=" + encodeURIComponent(password));
});

test("sieć none: sandbox bez portów, a ekran i podgląd zgłaszają powód", async () => {
  const studio = openStudio({ DANACO_VM_LOCAL_STUDIO_NETWORK: "none" });
  await started(studio);
  const args = Object.values(studio.read().containers)[0]?.args ?? [];
  expect(args).toContain("none");
  expect(args).not.toContain("-p");
  const shot = await studio.call("VmDesignStudioScreenshot", {});
  expect(shot.isError).toBe(true);
  expect(shot.text).toContain("DANACO_VM_LOCAL_STUDIO_NETWORK=none");
  const preview = await studio.call("VmDesignStudioPreview", {});
  expect(preview.text).toContain("podgląd wymaga sieci kontenera");
});

test("profil: zmiana narzędzia w obrębie rodzaju, inny rodzaj daje odmowę", async () => {
  const studio = openStudio();
  await started(studio);
  const changed = await studio.call("VmDesignStudioProfile", { profile: "graphics", new_profile: "web" });
  expect(changed.isError).toBe(false);
  expect(changed.text).toBe("profil zmieniony na web; sesja gotowa");
  const call = studio.read().calls.find((item) => item.includes("narzedzie")) ?? [];
  expect(call.slice(0, 3)).toEqual(["exec", "-e", "DANACO_STUDIO_PROFIL=strony"]);
  const exec = await studio.call("VmDesignStudioExec", { profile: "web", command: "echo \"$DANACO_STUDIO_PROFIL\"" });
  expect(exec.text).toContain("strony");
  const refused = await studio.call("VmDesignStudioProfile", { profile: "web", new_profile: "video" });
  expect(refused.isError).toBe(true);
  expect(refused.text).toContain("nie należy do sandboxa graphics (graphics, web)");
});

test("arkusz: obraz PNG do pliku albo katalogu, sam stan bez obrazu", async () => {
  const studio = openStudio();
  await started(studio, "3d");
  const target = temporaryDirectory("danaco-studio-sheet-");
  const sheet = await studio.call("VmDesignStudioSheet", { profile: "3d", target, file: "scena.blend" });
  expect(sheet.isError).toBe(false);
  expect(sheet.text).toContain("arkusz 20261120-101010-abcdef");
  expect(isPng(readFileSync(join(target, "studio-arkusz-20261120-101010-abcdef.png")))).toBe(true);
  const order = JSON.parse(studio.read().calls.find((item) => item.includes("arkusz"))?.at(-1) ?? "{}") as Record<string, unknown>;
  expect(order).toMatchObject({ plik: "scena.blend", tylko_stan: false, profil: "3d", stabilizacja_s: 0.7 });
  const state = await studio.call("VmDesignStudioSheet", { profile: "3d", state: true });
  expect(state.isError).toBe(false);
  expect(lastJson(studio)).not.toHaveProperty("plik");
});

test("render: zlecenie w osobnym kontenerze bez sieci, dostarczenie do projektu i wykaz", async () => {
  const studio = openStudio();
  await started(studio, "3d");
  await studio.call("VmDesignStudioExec", { profile: "3d", command: "printf BLENDER > scena.blend" });
  const ordered = await studio.call("VmDesignStudioRender", { profile: "3d", path: "/praca/scena.blend", frames: "1-2", samples: 16 });
  expect(ordered.isError).toBe(false);
  const response = lastJson(studio);
  expect(response).toMatchObject({ rodzaj: "blend", plik: "scena.blend", stan: "w kolejce", ustawienia: { klatki: [1, 2], probki: 16 }, dostarczenie: "projekt" });
  const id = String(response["id"]);
  const container = Object.values(studio.read().containers).find((item) => item.labels["danaco.vm.studio.rola"] === "render");
  expect(container?.args).toEqual(expect.arrayContaining(["--network", "none", "--cpu-shares", "2", "render", "/zlecenie.json"]));
  const order = JSON.parse(readFileSync(join(studio.stateDir, "design-studio", "renders", id, "zlecenie.json"), "utf8")) as Record<string, unknown>;
  expect(order["priorytet"]).toEqual(["nice", "-n", "19", "ionice", "-c", "3"]);
  expect((order["polecenie"] as string[]).slice(0, 3)).toEqual(["blender", "-b", "/wejscie/scena.blend"]);
  const listed = await studio.call("VmDesignStudioRender", { list: true });
  expect(listed.isError).toBe(false);
  const entry = (lastJson(studio)["rendery"] as Record<string, unknown>[])[0] ?? {};
  expect(entry).toMatchObject({ id, stan: "gotowe", postep: { procent: 100 } });
  const delivered = join(studio.project, "renders", "render-" + id);
  expect(readdirSync(delivered).sort()).toEqual(["scena", "scena.mp4"]);
  expect(readdirSync(join(delivered, "scena")).sort()).toEqual(["klatka_0001.png", "klatka_0002.png"]);
  expect(studio.read().containers[container?.name ?? ""]).toBeUndefined();
  const fetch = await studio.call("VmDesignStudioRender", { fetch_id: id, target_dir: temporaryDirectory("danaco-studio-fetch-") });
  expect(fetch.isError).toBe(true);
  expect(fetch.text).toContain("są już w projekcie");
});

test("render: wynik bez zapisu w projekcie czeka na odbiór, trwający render daje postęp i można go anulować", async () => {
  const studio = openStudio();
  await started(studio, "3d");
  await studio.call("VmDesignStudioExec", { profile: "3d", command: "printf BLENDER > scena.blend; printf opis > README.md" });
  chmodSync(studio.project, 0o555);
  try {
    const ordered = await studio.call("VmDesignStudioRender", { profile: "3d", path: "scena.blend" });
    expect(ordered.isError ? ordered.text : "").toBe("");
    const id = String(lastJson(studio)["id"]);
    await studio.call("VmDesignStudioRender", { list: true });
    expect((lastJson(studio)["rendery"] as Record<string, unknown>[])[0]).toMatchObject({ id, stan: "gotowe", do_pobrania: true, wyniki: ["scena.mp4", "scena/klatka_0001.png", "scena/klatka_0002.png"] });
    const target = temporaryDirectory("danaco-studio-fetch-");
    const fetched = await studio.call("VmDesignStudioRender", { fetch_id: id, target_dir: target });
    expect(fetched.isError).toBe(false);
    expect(readFileSync(join(target, "render-" + id, "scena.mp4"), "utf8")).toBe("mp4");
  } finally {
    chmodSync(studio.project, 0o755);
  }
  studio.options({ renderStays: true });
  await studio.call("VmDesignStudioRender", { profile: "3d", path: "scena.blend", frames: "1-4" });
  const id = String(lastJson(studio)["id"]);
  await studio.call("VmDesignStudioRender", { list: true });
  const running = (lastJson(studio)["rendery"] as Record<string, unknown>[]).find((item) => item["id"] === id);
  expect(running).toMatchObject({ stan: "trwa", postep: { klatka: 2, z_klatek: 4, zrobione_klatki: 0, procent: 0 } });
  const cancelled = await studio.call("VmDesignStudioRender", { cancel_id: id });
  expect(cancelled.isError).toBe(false);
  expect(lastJson(studio)).toMatchObject({ id, stan: "anulowane", komunikat: "anulowane podczas renderu" });
  const wrong = await studio.call("VmDesignStudioRender", { profile: "3d", path: "README.md" });
  expect(wrong.isError).toBe(true);
  expect(wrong.text).toContain("renderować można");
});

test("zatrzymanie usuwa kontener i przenosi pliki sesji do kosza opróżnianego kontenerem porządkowym", async () => {
  const studio = openStudio();
  await started(studio);
  const plan = await studio.call("VmDesignStudioStop", {});
  const planId = /PLAN (\S+):/.exec(plan.text)?.[1] ?? "";
  expect(planId).not.toBe("");
  const stopped = await studio.call("VmDesignStudioStop", { plan_id: planId });
  expect(stopped.isError).toBe(false);
  expect(studio.read().containers).toEqual({});
  expect(readdirSync(join(studio.stateDir, "design-studio", "sessions"))).toEqual([]);
  expect(readdirSync(join(studio.stateDir, "design-studio", "trash"))).toEqual([]);
  const purge = studio.read().calls.find((call) => call[0] === "run" && call.includes("--rm")) ?? [];
  expect(purge).toEqual(expect.arrayContaining(["--network", "none", "rm", "-rf", "--"]));
  const missing = await studio.call("VmDesignStudioExec", { command: "true" });
  expect(missing.isError).toBe(true);
  expect(missing.text).toContain("brak sandboxa sesji abcd1234 w formie lokalnej");
});

test("dwa konta na jednym demonie środowiska kontenerów: ta sama sesja i profil bez kolizji nazw, wykazów i zatrzymania", async () => {
  const runtime = fakeRuntime();
  const accounts = [openStudio({}, {}, runtime), openStudio({}, {}, runtime)];
  const names: string[] = [];
  for (const studio of accounts) {
    await started(studio);
    const status = await studio.call("VmDesignStudioStatus", { profile: "graphics" });
    expect(status.text).toContain("gniazda: wolne 1/2");
    expect(status.text).toContain("sesja abcd1234: gotowa, gniazdo 1");
    names.push(String((lastJson(studio)["sesja"] as Record<string, unknown>)["id"]));
  }
  const [first, second] = accounts as [Studio, Studio];
  expect(names[0]).not.toBe(names[1]);
  const sessions = Object.values(second.read().containers).filter((item) => item.labels["danaco.vm.studio.rola"] === "sesja");
  expect(sessions.map((item) => item.name).sort()).toEqual([...names].sort());
  expect(new Set(sessions.map((item) => item.labels["danaco.vm.studio.stan"])).size).toBe(2);
  expect(sessions.every((item) => item.state === "running")).toBe(true);
  await first.call("VmDesignStudioExec", { command: "printf pierwsze > konto.txt" });
  await second.call("VmDesignStudioExec", { command: "printf drugie > konto.txt" });
  expect(readFileSync(join(sessionDirectory(first), "praca", "konto.txt"), "utf8")).toBe("pierwsze");
  expect(readFileSync(join(sessionDirectory(second), "praca", "konto.txt"), "utf8")).toBe("drugie");
  const plan = await first.call("VmDesignStudioStop", {});
  expect((await first.call("VmDesignStudioStop", { plan_id: /PLAN (\S+):/.exec(plan.text)?.[1] ?? "" })).isError).toBe(false);
  expect(Object.keys(second.read().containers)).toEqual([names[1] ?? ""]);
  expect((await second.call("VmDesignStudioExec", { command: "cat konto.txt" })).text).toContain("drugie");
  expect((await second.call("VmDesignStudioStatus", { profile: "graphics" })).text).toContain("sesja abcd1234: gotowa, gniazdo 1");
});

test("Docker bez uprawnień administratora: procesy kontenera jako root kontenera", async () => {
  const studio = openStudio();
  studio.options({ rootless: true });
  await started(studio);
  const args = Object.values(studio.read().containers)[0]?.args ?? [];
  expect(args[args.indexOf("--user") + 1]).toBe("0:0");
});

test("rozpoznanie wejścia, ustawienia i polecenia renderu jak w maszynach Danaco", () => {
  const root = temporaryDirectory("danaco-studio-input-");
  writeTree(root, { "a.blend": "x", "film/projekt.kdenlive": "<mlt/>", "kompozycja/index.html": "<div data-composition-id=\"k\"></div>", "inne/a.txt": "t" });
  expect(recognizeInput(root, "a.blend")).toEqual(["blend", "a.blend"]);
  expect(recognizeInput(root, "film")).toEqual(["melt", "film/projekt.kdenlive"]);
  expect(recognizeInput(root, "kompozycja/index.html")).toEqual(["hyperframes", "kompozycja"]);
  expect(() => recognizeInput(root, "inne")).toThrow("jednoznacznego wejścia");
  const run = { settings: readStudioSettings({}) } as StudioRun;
  const options = { samples: null, resolution: "", frames: "", format: "", quality: "", fps: null, crf: null };
  expect(checkSettings(run, "blend", { ...options, frames: "5", resolution: "640x360", format: "EXR" })).toEqual({ klatki: [5, 5], rozdzielczosc: [640, 360], format: "exr" });
  expect(() => checkSettings(run, "melt", { ...options, samples: 4 })).toThrow("nieznane: probki");
  expect(() => checkSettings(run, "hyperframes", { ...options, format: "png" })).toThrow("format dla hyperframes: mp4, webm, mov");
  expect(() => checkSettings(run, "blend", { ...options, crf: 60 })).toThrow("crf poza zakresem 0-51");
  expect(renderCommand(run, "melt", "film/projekt.kdenlive", { crf: 20 }, "projekt")).toEqual(["melt", "-progress", "/wejscie/film/projekt.kdenlive", "-consumer", "avformat:/wyniki/projekt.mp4", "vcodec=libx264", "crf=20", "preset=medium", "acodec=aac", "threads=8"]);
  expect(renderCommand(run, "hyperframes", "kompozycja", { fps: 30 }, "kompozycja")).toEqual(["hyperframes", "render", "/wejscie/kompozycja", "-o", "/wyniki/kompozycja.mp4", "-q", "delivery", "-w", "4", "--quiet", "-f", "30"]);
  expect(renderOrder(run, "blend", "a.blend", { format: "exr" }, "a")).toMatchObject({ katalog: "/wyniki/a", skladanie: null, maks_s: 28800 });
  expect(renderOrder(run, "blend", "a.blend", {}, "a")["skladanie"]).toMatchObject({ plik: "/wyniki/a.mp4", crf: 16, fps_domyslne: 24 });
});
