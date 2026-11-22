// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { chmodSync, copyFileSync, existsSync, lstatSync, readdirSync, readFileSync, readlinkSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import type { ToolContext } from "../../core/index.ts";
import type { HarnessOptions } from "../../core/testing.ts";
import type { BackendCall, VmBackend } from "../backend.ts";
import { ANDROID_STACK } from "../local/android.ts";
import { slotContainerName } from "../local/android-device.ts";
import { readLocalSettings } from "../local/settings.ts";
import type { ContainerRuntime, HostResources } from "../local/stack.ts";
import { createVmHarness, FIXTURES, StubBackend, temporaryDirectory, writeTree } from "./helpers.ts";
import type { VmHarness } from "./helpers.ts";

const HOST: HostResources = { cpus: 16, memoryMb: 32768, diskFreeGb: 120.46, kvm: true, programs: { docker: "docker" } };
const IMAGE = "danaco/vm-local-android:2";
const ADB = ["/sdk/platform-tools/adb", "-P", "5037", "-s", "emulator-5554"];

interface Fake {
  bin: string;
  state: string;
  stateDir: string;
  tools: string;
}

let harness: VmHarness | undefined;

afterEach(async () => {
  await harness?.executor.shutdown();
  harness?.cleanup();
  harness = undefined;
});

/** Mock dockera skopiowany do katalogu w $TMPDIR, który staje na początku PATH. */
function fakeDocker(): Fake {
  const bin = temporaryDirectory("danaco-vm-android-bin-");
  copyFileSync(join(FIXTURES, "android-docker"), join(bin, "docker"));
  chmodSync(join(bin, "docker"), 0o755);
  const root = temporaryDirectory("danaco-vm-android-");
  const tools = join(root, "device-tools");
  writeTree(tools, { "bin/curl": "curl" });
  return { bin, state: join(root, "docker.json"), stateDir: join(root, "state"), tools };
}

/** Nazwa kontenera stosu dla katalogu stanu mocka. */
function container(fake: Fake, suffix = "1"): string {
  return slotContainerName(readLocalSettings({}), fake.stateDir, suffix);
}

function runtimeOf(context: ToolContext): ContainerRuntime {
  return { kind: "docker", program: "docker", run: (args, options = {}) => context.spawn({ argv: ["docker", ...args], ...options }) };
}

/** Backend formy lokalnej obejmujący sam stos android, jak wywołuje go backend formy lokalnej. */
function androidBackend(stateDir: string): VmBackend {
  return {
    form: "local",
    capability: async (environment) => ({ form: "local", environment, available: true, reasons: [], details: { host: "test" } }),
    execute: (call: BackendCall) => ANDROID_STACK.execute({ call, runtime: runtimeOf(call.context), host: HOST, stateDir }),
  };
}

function androidHarness(fake: Fake, env: Record<string, string> = {}, overrides: HarnessOptions["overrides"] = {}): VmHarness {
  harness = createVmHarness({
    overrides,
    env: {
      PATH: fake.bin + ":" + (process.env["PATH"] ?? ""),
      DANACO_TEST_DOCKER_STATE: fake.state,
      DANACO_VM_LOCAL_ANDROID_POLL_MS: "1",
      DANACO_VM_LOCAL_ANDROID_SETTLE_S: "0",
      DANACO_VM_LOCAL_ANDROID_DEVICE_TOOLS_DIR: fake.tools,
      ...env,
    },
    services: { vm_backends: { local: androidBackend(fake.stateDir), cloud: new StubBackend("cloud") } },
  });
  return harness;
}

function dockerCalls(fake: Fake): string[][] {
  if (!existsSync(fake.state + ".log")) return [];
  return readFileSync(fake.state + ".log", "utf8").trim().split("\n").map((line) => JSON.parse(line) as string[]);
}

function dockerState(fake: Fake): { images: string[]; containers: Record<string, { running: boolean }>; dockerfile: string } {
  return JSON.parse(readFileSync(fake.state, "utf8")) as { images: string[]; containers: Record<string, { running: boolean }>; dockerfile: string };
}

async function started(fake: Fake, env: Record<string, string> = {}, input: Record<string, unknown> = {}): Promise<VmHarness> {
  const vm = androidHarness(fake, env);
  await vm.call("VmAndroidInfo");
  const start = await vm.call("VmAndroidStart", { form: "local", ...input });
  expect(start.isError).toBe(false);
  return vm;
}

test("wymagania stosu android pochodzą z ustawień DANACO_VM_LOCAL_ANDROID_*", () => {
  expect(ANDROID_STACK.environment).toBe("android");
  expect(ANDROID_STACK.requirements({})).toEqual({ kvm: true, cpus: 4, memoryMb: 4096, diskGb: 24, programs: [] });
  expect(ANDROID_STACK.requirements({ DANACO_VM_LOCAL_ANDROID_CPUS: "8", DANACO_VM_LOCAL_ANDROID_MEMORY_MB: "8192", DANACO_VM_LOCAL_ANDROID_DISK_GB: "40" })).toEqual({ kvm: true, cpus: 8, memoryMb: 8192, diskGb: 40, programs: [] });
});

test("pierwszy start buduje obraz z wejścia, wzorzec AVD i sesję z czystego wzorca; drugi start wznawia sesję", async () => {
  const fake = fakeDocker();
  const vm = androidHarness(fake);
  await vm.call("VmAndroidInfo");
  const start = await vm.call("VmAndroidStart", { form: "local", profile: "tablet" });
  expect(start.isError).toBe(false);
  expect(start.text).toStartWith("gotowa: android/abcd1234 (local) po ");
  expect(start.text).toContain("gniazdo 1");
  expect(start.data).toMatchObject({ pool: "android", form: "local", state: "running", slot: 1 });

  const docker = dockerState(fake);
  expect(docker.images).toEqual([IMAGE]);
  expect(docker.dockerfile).toStartWith("FROM docker.io/library/debian:bookworm-slim@sha256:3783cc01769c7b2b1b83a5c5ad96c815348e28ed7da68e2e3687004faa906251\n");
  expect(docker.dockerfile).toContain(
    [
      "RUN mkdir -p /opt/urzadzenie/bin /tmp/curl \\",
      " && curl -fsSL -o /tmp/curl.tar.xz 'https://github.com/stunnel/static-curl/releases/download/8.23.0/curl-linux-x86_64-musl-8.23.0.tar.xz' \\",
      " && echo '049f982cb7db34e745cc0be0bdce2246b51fbf7ef17fc95ce37980f711ca91bb  /tmp/curl.tar.xz' | sha256sum -c - \\",
      " && tar -xJf /tmp/curl.tar.xz -C /tmp/curl \\",
      ' && install -m 755 "$(find /tmp/curl -type f -name curl | head -n 1)" /opt/urzadzenie/bin/curl-statyczny \\',
      " && printf '%s\\n' '#!/system/bin/sh' 'exec /data/local/tmp/bin/curl-statyczny --doh-url https://1.1.1.1/dns-query \"$@\"' > /opt/urzadzenie/bin/curl \\",
    ].join("\n"),
  );
  expect(docker.dockerfile).toContain("xz-utils");
  expect(docker.dockerfile).toContain("openjdk-17-jre-headless");
  expect(docker.dockerfile).toContain("sdkmanager --sdk_root=/sdk 'platform-tools' 'emulator' 'system-images;android-35;google_apis;x86_64'");
  expect(docker.dockerfile).toContain("curl -fsSL -o /opt/bundletool/bundletool.jar 'https://github.com/google/bundletool/releases/download/1.18.3/bundletool-all-1.18.3.jar'");
  const calls = dockerCalls(fake);
  expect(calls).toContainEqual(["build", "-t", IMAGE, "-f", "-", join(fake.stateDir, "image-context")]);

  const avd = join(fake.stateDir, "template", "avd", "danaco.avd");
  expect(readdirSync(avd).sort()).toEqual(["cache.img", "config.ini", "encryptionkey.img", "userdata-qemu.img"]);
  expect(readFileSync(join(avd, "userdata-qemu.img"), "utf8")).toBe("obraz płaski");
  expect(readFileSync(join(avd, "config.ini"), "utf8")).toContain("image.sysdir.1=system-images/android-35/google_apis/x86_64/\n");
  const meta = JSON.parse(readFileSync(join(fake.stateDir, "template", "WZORZEC.json"), "utf8")) as Record<string, unknown>;
  expect(meta).toMatchObject({ android: "15", api: "35", jezyk: "pl-PL", emulator: "35.2.10", obraz_systemu: "system-images/android-35/google_apis/x86_64 r7" });
  expect(calls.find((args) => args[0] === "run" && args.includes(container(fake, "template")))).toContain(join(fake.stateDir, "template.new") + ":/wzorzec");
  expect(calls.filter((args) => args[0] === "run" && args.includes("--rm") && args.some((item) => item.endsWith("/qemu-img")))).toHaveLength(3);

  const session = join(fake.stateDir, "slots", "1", "sesja", "avd", "danaco.avd");
  expect(lstatSync(join(session, "userdata-qemu.img")).isSymbolicLink()).toBe(true);
  expect(readlinkSync(join(session, "userdata-qemu.img"))).toBe("/wzorzec/avd/danaco.avd/userdata-qemu.img");
  const config = readFileSync(join(session, "config.ini"), "utf8");
  expect(config).toContain("hw.lcd.width=1600\n");
  expect(config).toContain("hw.lcd.density=320\n");
  expect(container(fake)).toMatch(/^danaco-vm-android-[0-9a-f]{8}-1$/);
  const run = calls.find((args) => args[0] === "run" && args.includes(container(fake))) ?? [];
  expect(run).toEqual(expect.arrayContaining(["--device", "/dev/kvm", "--cap-drop", "ALL", "--label", "pl.danaco.vm.session=abcd1234", "--label", "pl.danaco.vm.form=local", "--label", "pl.danaco.vm.kind=session", "--label", "pl.danaco.vm.profile=tablet", "--user", IMAGE, "/sdk/emulator/emulator", "-no-window", "-no-snapshot"]));
  expect(run).toContain(join(fake.stateDir, "template") + ":/wzorzec:ro");
  expect(run).toContain(fake.tools + ":/urzadzenie:ro");
  expect(run).not.toContain("-p");
  expect(calls).toContainEqual(["exec", "-e", "HOME=/sesja/dom", container(fake), ...ADB, "shell", "mkdir -p /data/local/tmp/bin"]);
  expect(calls).toContainEqual(["exec", "-e", "HOME=/sesja/dom", container(fake), ...ADB, "push", "/opt/urzadzenie/bin/curl", "/opt/urzadzenie/bin/curl-statyczny", "/data/local/tmp/bin/"]);
  expect(calls).toContainEqual(["exec", "-e", "HOME=/sesja/dom", container(fake), ...ADB, "push", "/urzadzenie/bin/curl", "/data/local/tmp/bin/"]);
  expect(calls).toContainEqual(["exec", "-e", "HOME=/sesja/dom", container(fake), "/sdk/platform-tools/adb", "-P", "5037", "-s", "emulator-5554", "root"]);

  const again = await vm.call("VmAndroidStart", { form: "local" });
  expect(again.text).toContain("sesja już działała — bez ponownego startu z wzorca");
  expect(dockerCalls(fake).filter((args) => args[0] === "build")).toHaveLength(1);
  const status = await vm.call("VmAndroidStatus", { form: "local" });
  expect(status.text).toMatch(/^gniazda: wolne 1\/2, wolne miejsce 120\.5 GB \[etag [0-9a-f]{8}\]\nkolejka: 0\nsesja abcd1234: gotowa, gniazdo 1, trwa /);
});

test("bez katalogu narzędzi hosta urządzenie dostaje curl z wrapperem DNS over HTTPS z obrazu stosu", async () => {
  const fake = fakeDocker();
  await started(fake, { DANACO_VM_LOCAL_ANDROID_DEVICE_TOOLS_DIR: "" });
  const calls = dockerCalls(fake);
  expect((calls.find((args) => args[0] === "run" && args.includes(container(fake))) ?? []).some((item) => item.endsWith(":/urzadzenie:ro"))).toBe(false);
  expect(calls).toContainEqual(["exec", "-e", "HOME=/sesja/dom", container(fake), ...ADB, "push", "/opt/urzadzenie/bin/curl", "/opt/urzadzenie/bin/curl-statyczny", "/data/local/tmp/bin/"]);
  expect(calls.filter((args) => args.includes("push"))).toHaveLength(1);
});

test("obraz bez katalogu narzędzi urządzenia: programy hosta trafiają do urządzenia, a brak curl w obrazie daje uwagę w wyniku startu", async () => {
  const fake = fakeDocker();
  const vm = androidHarness(fake, { DANACO_TEST_DOCKER_MODE: "no-device-tools" });
  await vm.call("VmAndroidInfo");
  const start = await vm.call("VmAndroidStart", { form: "local" });
  expect(start.isError).toBe(false);
  expect(start.text).toContain("curl z wrapperem DNS over HTTPS niedostępny: obraz " + IMAGE + " nie ma /opt/urzadzenie/bin (adb: error: cannot stat '/opt/urzadzenie/bin/curl': No such file or directory)");
  const calls = dockerCalls(fake);
  expect(calls).toContainEqual(["exec", "-e", "HOME=/sesja/dom", container(fake), ...ADB, "push", "/urzadzenie/bin/curl", "/data/local/tmp/bin/"]);
  expect(calls).toContainEqual(["exec", "-e", "HOME=/sesja/dom", container(fake), ...ADB, "shell", "chmod 755 /data/local/tmp/bin/*"]);
  expect(calls).toContainEqual(["exec", "-e", "HOME=/sesja/dom", container(fake), ...ADB, "shell", "ls /data/local/tmp/bin"]);
});

test("polecenia urządzenia: wyjście, kod wyjścia i limit czasu z zabiciem grupy procesów w kontenerze", async () => {
  const fake = fakeDocker();
  const vm = await started(fake);
  const done = await vm.call("VmAndroidExec", { command: "echo hej" });
  expect(done.text).toMatch(/^OK 0 .+\nwynik: echo hej\ndrugi wiersz$/);
  const exec = dockerCalls(fake).find((args) => args.includes("setsid")) ?? [];
  expect(exec.slice(0, 7)).toEqual(["exec", "-e", "HOME=/sesja/dom", container(fake), "setsid", "sh", "-c"]);
  expect(exec[7]).toMatch(/^echo \$\$ > \/sesja\/tmp\/polecenie-[0-9a-f]{8}\.pid; exec timeout -s KILL 1805 \/sdk\/platform-tools\/adb -P 5037 -s emulator-5554 shell "\$1"$/);
  expect(exec[9]).toBe('export PATH="$PATH:/data/local/tmp/bin"; echo hej');
  const failed = await vm.call("VmAndroidExec", { command: "exit 3" });
  expect(failed.isError).toBe(true);
  expect(failed.text).toMatch(/^EXIT 3 .+\nwyjście przed błędem\nbłąd polecenia$/);
  const slow = await vm.call("VmAndroidExec", { command: "dlugo", timeout_s: 1 });
  expect(slow.text).toStartWith("TIMEOUT 124 ");
  expect(dockerCalls(fake).at(-1)).toEqual(["exec", container(fake), "sh", "-c", expect.stringMatching(/^kill -KILL -"\$\(cat \/sesja\/tmp\/polecenie-[0-9a-f]{8}\.pid\)" 2>\/dev\/null; true$/)]);
  expect(readdirSync(join(fake.stateDir, "slots", "1", "sesja", "tmp"))).toEqual([]);
});

test("wysyłka, instalacja APK i AAB, uruchomienie, drzewo interfejsu i dziennik z buforem awarii", async () => {
  const fake = fakeDocker();
  const vm = await started(fake);
  const project = temporaryDirectory("danaco-vm-android-project-");
  writeTree(project, { "app.apk": "apk", "bundle.aab": "aab", "notatki.txt": "x" });
  const sent = await vm.call("VmAndroidUpload", { source_dir: project });
  expect(sent.text).toStartWith("wysłano 3 plików");
  expect(readFileSync(join(fake.stateDir, "slots", "1", "wymiana", "wejscie", "bundle.aab"), "utf8")).toBe("aab");

  const apk = await vm.call("VmAndroidInstall", { file: "app.apk" });
  expect(apk.text).toBe("zainstalowano: app.apk\npakiet: pl.danaco.demo\nplikow_apk: 1");
  expect(dockerCalls(fake)).toContainEqual(["exec", "-e", "HOME=/sesja/dom", "-e", "JAVA_TOOL_OPTIONS=-Djava.io.tmpdir=/sesja/tmp", container(fake), "/sdk/cmdline-tools/latest/bin/apkanalyzer", "manifest", "application-id", "/wymiana/wejscie/app.apk"]);
  const bundle = await vm.call("VmAndroidInstall", { file: "bundle.aab", run: true });
  expect(bundle.text).toContain("zainstalowano: bundle.aab\npakiet: pl.danaco.demo\nplikow_apk: 2\napk: base-master.apk, base-xxhdpi.apk");
  expect(bundle.text).toContain("uruchomiono: pl.danaco.demo/.MainActivity\nczas_startu_ms: 412");
  const builds = dockerCalls(fake).find((args) => args.includes("build-apks")) ?? [];
  expect(builds).toEqual(expect.arrayContaining(["java", "-jar", "/opt/bundletool/bundletool.jar", "--bundle=/wymiana/wejscie/bundle.aab", "--ks=/sesja/klucz/debug.keystore", "--device-spec=/wymiana/apks/urzadzenie.json"]));
  expect(dockerCalls(fake)).toContainEqual(["exec", "-e", "HOME=/sesja/dom", container(fake), "/sdk/platform-tools/adb", "-P", "5037", "-s", "emulator-5554", "install-multiple", "-r", "-t", "-g", "/wymiana/apks/apk/base-master.apk", "/wymiana/apks/apk/base-xxhdpi.apk"]);
  expect(existsSync(join(fake.stateDir, "slots", "1", "wymiana", "apks"))).toBe(false);
  expect((await vm.call("VmAndroidInstall", { file: "notatki.txt" })).text).toContain("instaluj przyjmuje plik .apk albo .aab z przesłanych");
  expect((await vm.call("VmAndroidInstall", { file: "brak.apk" })).text).toContain("nie ma pliku brak.apk w przesłanych");

  const launched = await vm.call("VmAndroidRun", { package: "pl.danaco.demo", activity: ".MainActivity" });
  expect(launched.text).toContain("uruchomiono: pl.danaco.demo/.MainActivity");
  const ui = await vm.call("VmAndroidUi");
  expect(ui.text).toMatch(/^elementy: 2 z 2; pełne drzewo: .+\nZaloguj & dalej\|pl\.danaco\.demo:id\/login 200,230\nMenu\| 25,25$/);
  const log = await vm.call("VmAndroidLogcat", { package: "pl.danaco.demo", lines: 50 });
  expect(log.text).toContain("E Demo: błąd aplikacji");
  expect(log.text).toContain("--- bufor awarii ---");
  expect(log.text).toContain("FATAL EXCEPTION: main");
  expect(dockerCalls(fake)).toContainEqual(["exec", "-e", "HOME=/sesja/dom", container(fake), "/sdk/platform-tools/adb", "-P", "5037", "-s", "emulator-5554", "shell", "logcat -d -v threadtime -t 50 --pid=4321 *:W"]);
});

test("pobranie z urządzenia, gesty dotyku z przerwaniem na błędzie i zrzut ekranu", async () => {
  const fake = fakeDocker();
  const vm = await started(fake);
  const target = temporaryDirectory("danaco-vm-android-target-");
  const got = await vm.call("VmAndroidGet", { paths: ["Download/raport.txt"], target_dir: target });
  expect(got.text).toStartWith("pobrano 1 plików");
  expect(readFileSync(join(target, "sdcard", "Download", "raport.txt"), "utf8")).toBe("zawartość /sdcard/Download/raport.txt");
  expect((await vm.call("VmAndroidGet", { paths: ["/etc/passwd"], target_dir: target })).text).toContain("niedozwolona ścieżka: \"/etc/passwd\"");
  expect((await vm.call("VmAndroidGet", { paths: ["brak.txt"], target_dir: target })).text).toContain("nie znaleziono żadnej ze wskazanych ścieżek w urządzeniu");

  const touched = await vm.call("VmAndroidInput", { actions: [{ action: "tap", x: 10, y: 20 }, { action: "swipe", x: 1, y: 2, x2: 3, y2: 4 }, { action: "type", text: "a b" }, { action: "key", key: "wstecz" }] });
  expect(touched.text).toBe("4/4 akcji");
  const commands = dockerCalls(fake).filter((args) => (args[10] ?? "").startsWith("input ")).map((args) => args[10]);
  expect(commands).toEqual(["input tap 10 20", "input swipe 1 2 3 4 300", "input text 'a%sb'", "input keyevent KEYCODE_BACK"]);
  const broken = await vm.call("VmAndroidInput", { actions: [{ action: "tap", x: 1, y: 1 }, { action: "tap", x: 8000, y: 1 }, { action: "tap", x: 2, y: 2 }] });
  expect(broken.text).toStartWith("1/3 akcji; błąd w akcji 2 (tap)");
  expect(broken.text).toContain("sterowanie nie powiodło się");
  expect((await vm.call("VmAndroidInput", { actions: [{ action: "type", text: "zażółć" }] })).text).toContain("pisz: od 1 do 500 znaków ASCII");
  expect((await vm.call("VmAndroidInput", { actions: [{ action: "key", key: "fn" }] })).text).toContain('nieznany klawisz "fn"');

  const shot = await vm.call("VmAndroidScreenshot");
  expect(shot.text).toMatch(/^zrzut: .+\.png 1x1 [0-9a-f]{12}$/);
  expect(readdirSync(join(fake.stateDir, "slots", "1", "sesja", "tmp"))).toEqual([]);
});

test("zatrzymanie zwalnia gniazdo i usuwa kontener; operacja bez sesji kończy się błędem", async () => {
  const fake = fakeDocker();
  const vm = await started(fake);
  const plan = await vm.call("VmAndroidStop");
  const stopped = await vm.call("VmAndroidStop", { plan_id: /plan-\d+/.exec(plan.text)?.[0] ?? "" });
  expect(stopped.text).toStartWith("zatrzymano android/abcd1234");
  expect(existsSync(join(fake.stateDir, "slots", "1"))).toBe(false);
  expect(dockerState(fake).containers[container(fake)]).toBeUndefined();
  const missing = await vm.call("VmAndroidExec", { command: "ls", form: "local" });
  expect(missing.text).toMatch(/^EXIT 1 .+\nbrak Twojej sesji w puli android formy lokalnej — zacznij od operacji start$/);
});

/** Zmienia stan kontenera w mocku dockera: `false` zatrzymuje, `null` usuwa kontener. */
function setContainer(fake: Fake, name: string, running: boolean | null): void {
  const state = dockerState(fake);
  const current = state.containers[name];
  if (running === null) delete state.containers[name];
  else if (current !== undefined) current.running = running;
  writeFileSync(fake.state, JSON.stringify(state));
}

test("gniazdo gotowej sesji z martwym kontenerem jest zwalniane z komunikatem w stanie puli i przy starcie, a katalog sesji czeka na Stop albo Start", async () => {
  const fake = fakeDocker();
  const vm = await started(fake, { DANACO_VM_LOCAL_ANDROID_SLOTS: "1", DANACO_TOOLS_VM_START_QUEUE_S: "0" });
  setContainer(fake, container(fake), false);
  const status = await vm.call("VmAndroidStatus", { form: "local" });
  expect(status.text).toMatch(/^gniazda: wolne 1\/1, wolne miejsce 120\.5 GB \[etag [0-9a-f]{8}\]\nkolejka: 0\nsesja abcd1234: brak\ngniazdo 1 zwolnione: maszyna sesji abcd1234 nie działa \(kontener zatrzymany\); katalog sesji zostaje do Stop albo ponownego Start tej sesji$/);
  const lost = readdirSync(join(fake.stateDir, "lost"));
  expect(lost).toHaveLength(1);
  expect(JSON.parse(readFileSync(join(fake.stateDir, "lost", lost[0] ?? "", "session.json"), "utf8"))).toMatchObject({ zadanie: "abcd1234", gniazdo: 1, gotowa: false, utrata: "kontener zatrzymany" });
  expect(existsSync(join(fake.stateDir, "lost", lost[0] ?? "", "sesja", "avd"))).toBe(true);
  expect((await vm.call("VmAndroidStatus", { form: "local" })).text).not.toContain("zwolnione");
  const exec = await vm.call("VmAndroidExec", { command: "ls", form: "local" });
  expect(exec.text).toMatch(/^EXIT 1 .+\nmaszyna sesji abcd1234 nie działa \(kontener zatrzymany\), gniazdo zwolnione — zakończ sesję \(Stop\) albo zacznij od nowa \(Start\)$/);

  const other = await vm.call("VmAndroidStart", { form: "local", vm_session: "druga" });
  expect(other.isError).toBe(false);
  expect(other.text).toContain("gniazdo 1");
  setContainer(fake, container(fake), null);
  const taken = await vm.call("VmAndroidStart", { form: "local" });
  expect(taken.isError).toBe(false);
  expect(taken.text).toContain("gniazdo 1 zwolnione: maszyna sesji druga nie działa (kontener usunięty); katalog sesji zostaje do Stop albo ponownego Start tej sesji");
  expect(readdirSync(join(fake.stateDir, "lost")).map((name) => (JSON.parse(readFileSync(join(fake.stateDir, "lost", name, "session.json"), "utf8")) as { zadanie: string }).zadanie)).toEqual(["druga"]);
  const plan = await vm.call("VmAndroidStop", { form: "local", vm_session: "druga" });
  const stopped = await vm.call("VmAndroidStop", { form: "local", vm_session: "druga", plan_id: /plan-\d+/.exec(plan.text)?.[0] ?? "" });
  expect(stopped.text).toStartWith("zatrzymano android/druga");
  expect(readdirSync(join(fake.stateDir, "lost"))).toEqual([]);
  expect(dockerState(fake).containers[container(fake)]?.running).toBe(true);
});

test("niedostępny demon przy sprawdzaniu kontenera nie zwalnia gniazda działającej sesji", async () => {
  const fake = fakeDocker();
  const vm = await started(fake, { DANACO_VM_LOCAL_ANDROID_SLOTS: "1" });
  writeFileSync(fake.state + ".mode", "daemon-down");
  const status = await vm.call("VmAndroidStatus", { form: "local" });
  expect(status.text).toContain("stan kontenera " + container(fake) + " nieznany: Cannot connect to the Docker daemon");
  expect(existsSync(join(fake.stateDir, "lost"))).toBe(false);
  expect(JSON.parse(readFileSync(join(fake.stateDir, "slots", "1", "session.json"), "utf8"))).toMatchObject({ zadanie: "abcd1234", gotowa: true });
  writeFileSync(fake.state + ".mode", "");
  expect((await vm.call("VmAndroidStatus", { form: "local" })).text).toContain("sesja abcd1234: gotowa, gniazdo 1");
  expect(dockerState(fake).containers[container(fake)]?.running).toBe(true);
});

test("pula zajęta po czasie kolejki, SDK hosta tylko do odczytu i port adb na pętli zwrotnej", async () => {
  const fake = fakeDocker();
  const vm = await started(fake, { DANACO_VM_LOCAL_ANDROID_SLOTS: "1", DANACO_TOOLS_VM_START_QUEUE_S: "0", DANACO_VM_LOCAL_ANDROID_SDK_DIR: "/opt/android-sdk", DANACO_VM_LOCAL_ANDROID_ADB_PUBLISH_PORT: "15137" });
  const run = dockerCalls(fake).find((args) => args[0] === "run" && args.includes(container(fake))) ?? [];
  expect(run).toEqual(expect.arrayContaining(["-v", "/opt/android-sdk:/sdk:ro", "-p", "127.0.0.1:15137:5037"]));
  const busy = await vm.call("VmAndroidStart", { form: "local", vm_session: "inna" });
  expect(busy.isError).toBe(true);
  expect(busy.text).toContain("pula android formy lokalnej jest zajęta (gniazda: 1)");
  expect(readdirSync(join(fake.stateDir, "queue"))).toEqual([]);
});

test("budowa obrazu android z sieci wymaga zgody bramki uprawnień; odmowa kończy start bez budowy i zostawia wolne gniazdo", async () => {
  const fake = fakeDocker();
  const asked: string[] = [];
  const vm = androidHarness(fake, {}, {
    permission: async (request) => {
      if (request.sideEffects !== "network") return { behavior: "allow" };
      asked.push(String(request.target ?? ""));
      return { behavior: "deny", reason: "bez sieci" };
    },
  });
  await vm.call("VmAndroidInfo");
  const refused = await vm.call("VmAndroidStart", { form: "local" });
  expect(refused.text).toContain("budowa obrazu " + IMAGE + " z sieci odrzucone przez bramkę uprawnień: bez sieci");
  expect(asked).toHaveLength(1);
  expect(asked[0]).toContain("https://dl.google.com/android/repository/");
  expect(dockerCalls(fake).some((args) => args[0] === "build")).toBe(false);
  expect(readdirSync(join(fake.stateDir, "slots"))).toEqual([]);
});

test("nieudany start: odrzucona budowa obrazu i emulator kończący pracę zostawiają wolne gniazdo", async () => {
  const fake = fakeDocker();
  const vm = androidHarness(fake, { DANACO_TEST_DOCKER_MODE: "build-fail" });
  await vm.call("VmAndroidInfo");
  const build = await vm.call("VmAndroidStart", { form: "local" });
  expect(build.text).toContain("budowa obrazu " + IMAGE + " nie powiodła się");
  expect(readdirSync(join(fake.stateDir, "slots"))).toEqual([]);
  await vm.executor.shutdown();
  vm.cleanup();

  const crash = androidHarness(fakeDocker(), { DANACO_TEST_DOCKER_MODE: "crash" });
  await crash.call("VmAndroidInfo");
  const failed = await crash.call("VmAndroidStart", { form: "local" });
  expect(failed.text).toContain("emulator zakończył pracę przy starcie: emulator: ERROR: x86_64 emulation currently requires hardware acceleration!");
  expect((await crash.call("VmAndroidStatus", { form: "local" })).text).toContain("gniazda: wolne 2/2");
});
