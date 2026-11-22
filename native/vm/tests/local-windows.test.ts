// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { existsSync, mkdirSync, readFileSync, statSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { LOCAL_STACKS } from "../local/stacks.ts";
import type { VncTarget } from "../local/vnc.ts";
import { createWindowsStack } from "../local/windows.ts";
import type { VncClient } from "../local/windows.ts";
import type { PointerAction } from "../requests.ts";
import { samplePng } from "./helpers.ts";
import { localHarness, responseOf } from "./local-helpers.ts";
import type { LocalHarness } from "./local-helpers.ts";

let current: LocalHarness | null = null;

afterEach(async () => {
  await current?.close();
  current = null;
});

/** Klient VNC zastępczy: zapisuje cele i akcje, zwraca obraz PNG albo powód błędu z przedrostkiem jak klient VNC formy lokalnej. */
function fakeVnc(): VncClient & { targets: VncTarget[]; replays: PointerAction[][]; failure: string } {
  const client = {
    targets: [] as VncTarget[],
    replays: [] as PointerAction[][],
    failure: "",
    async screenshot(target: VncTarget) {
      client.targets.push(target);
      return client.failure === "" ? { ok: true as const, png: samplePng(4, 3), width: 4, height: 3 } : { ok: false as const, reason: "zrzut ekranu nie powiódł się: " + client.failure };
    },
    async input(target: VncTarget, actions: readonly PointerAction[]) {
      client.targets.push(target);
      client.replays.push([...actions]);
      return client.failure === "" ? { ok: true as const, done: actions.length } : { ok: false as const, done: 1, reason: "sterowanie nie powiodło się: " + client.failure };
    },
  };
  return client;
}

function windowsHarness(vnc: VncClient, env: Record<string, string> = {}): LocalHarness {
  current = localHarness({ env, stacks: { ...LOCAL_STACKS, windows: createWindowsStack(vnc) } });
  return current;
}

const START = { op: "start", queueS: 60, device: "", project: "" } as const;
const VNC_PASSWORD = { DANACO_VM_LOCAL_WINDOWS_VNC_PASSWORD_CHARS: "8" };

test("windows: pierwszy start instaluje wzorzec dockur z OEM i kluczem hosta, hasło konta w pliku 0600, a sesja startuje na warstwie różnicowej", async () => {
  const local = windowsHarness(fakeVnc(), VNC_PASSWORD);
  const started = await local.run("windows", START);
  expect(started.stderr).toBe("");
  const response = responseOf(started);
  expect(response).toMatchObject({ katalog_pracy: "C:\\praca", tryb: "praca", gniazdo: 1, sesja: { zadanie: "s1", gotowa: true, id: local.name("windows", "s1") } });
  const secret = join(local.storage, "windows", "sessions", local.name("windows", "s1"), "storage", "vnc.secret");
  const password = readFileSync(secret, "utf8");
  expect(password).toMatch(/^[A-Za-z0-9_-]{8}$/);
  expect(statSync(secret).mode & 0o777).toBe(0o600);
  expect(String(response["podglad"])).toMatch(new RegExp("^http://127\\.0\\.0\\.1:\\d+/\\?autoconnect=1&resize=scale&password=" + encodeURIComponent(password) + "$"));
  expect(response["haslo_vnc"]).toBe(password);
  expect(started.progress.some((note) => note.startsWith("Instalacja Windows 11 do wzorca trwa"))).toBe(true);
  expect(started.progress).toContain("Zamykanie Windows (ACPI) przed zapisem wzorca");
  const stateDir = join(local.storage, "windows");
  const account = join(stateDir, "account.env");
  expect(statSync(account).mode & 0o777).toBe(0o600);
  expect(readFileSync(account, "utf8")).toMatch(/^USERNAME=danaco\nPASSWORD=[A-Za-z0-9_-]{24}\n$/);
  const oem = readFileSync(join(stateDir, "oem", "install.bat"), "utf8");
  expect(oem).toContain("echo ssh-ed25519 AAAAC3NzaC1lZDI1NTE5TEST danaco-code@");
  expect(oem).toContain("\r\n");
  expect(JSON.parse(readFileSync(join(stateDir, "template", "WZORZEC.json"), "utf8"))).toMatchObject({ system: "Windows 11", zrodlo: "docker.io/dockurr/windows@sha256:0cff9eb0e7aee9953e55bc682852ca4fdca233145a58ae1ec94f0b0c01a2ed30" });
  expect(readFileSync(join(stateDir, "sessions", local.name("windows", "s1"), "storage", "windows.vars"), "utf8")).toBe("zainstalowany windows.vars");
  const runs = local.calls().filter((call) => call.args[0] === "run" && call.args.includes("-d"));
  expect(runs.map((call) => call.args[call.args.indexOf("--name") + 1])).toEqual([local.name("windows", "template"), local.name("windows", "s1")]);
  const session = runs[1]?.args ?? [];
  expect(session).toContain("--env-file");
  expect(session.join(" ")).not.toContain("PASSWORD");
  expect(session.join(" ")).toContain("-e VERSION=11e");
  expect(session.join(" ")).toMatch(/-e RAM_SIZE=\d+G -e CPU_CORES=\d+ -e BALLOONING_MIN_MEM=\d+G/);
  expect(session).toEqual(expect.arrayContaining(["-e", "DISPLAY=vnc=:0,websocket=unix:/run/shm/vnc-ws.sock,password-secret=danaco-vnc", "ARGUMENTS=-object secret,id=danaco-vnc,file=/storage/vnc.secret"]));
  expect(session.join(" ")).not.toContain(password);
  for (const port of ["127.0.0.1::22", "127.0.0.1::5900", "127.0.0.1::8006", "127.0.0.1::3389/tcp", "127.0.0.1::3389/udp"]) expect(session).toContain(port);
  expect(local.calls().some((call) => call.args.includes("chown"))).toBe(true);
  const scripts = local.scripts().map((entry) => entry.script);
  expect(scripts.some((script) => script.includes("Get-Process explorer"))).toBe(true);
  expect(local.scripts().every((entry) => entry.user === "danaco@127.0.0.1")).toBe(true);

  const status = responseOf(await local.run("windows", { op: "status" }));
  expect(status).toMatchObject({ strefa: "windows", wzorzec: { jest: true, system: "Windows 11" }, sesje: [{ zadanie: "s1", gotowa: true }] });
  expect(responseOf(await local.run("windows", { op: "stop" }))).toEqual({ zakonczono: true, gniazdo: 1 });
  expect(existsSync(join(stateDir, "sessions", local.name("windows", "s1")))).toBe(false);
});

test("windows: hasło VNC domyślnie wyłączone do próby na żywo (VNC_PASSWORD_CHARS 0): bez zmiennych ekranu dockur, pliku sekretu i hasła w podglądzie", async () => {
  const vnc = fakeVnc();
  const local = windowsHarness(vnc);
  const response = responseOf(await local.run("windows", START));
  expect(String(response["podglad"])).toMatch(/^http:\/\/127\.0\.0\.1:\d+$/);
  expect(response["haslo_vnc"]).toBeUndefined();
  expect(existsSync(join(local.storage, "windows", "sessions", local.name("windows", "s1"), "storage", "vnc.secret"))).toBe(false);
  const session = local.calls().filter((call) => call.args[0] === "run" && call.args.includes("-d")).at(-1)?.args ?? [];
  expect(session.some((item) => item.startsWith("DISPLAY=") || item.startsWith("ARGUMENTS="))).toBe(false);
  await local.run("windows", { op: "screenshot", targetFile: join(local.directory("screen"), "ekran.png") });
  expect(vnc.targets[0]?.password).toBe("");
});

test("windows: PowerShell z kodem wyjścia, program na pulpicie, limit czasu z zakończeniem procesów i przesył przez katalog wymiany", async () => {
  const local = windowsHarness(fakeVnc());
  expect((await local.run("windows", START)).code).toBe(0);
  const listed = await local.run("windows", { op: "exec", command: "Get-ChildItem", commandTimeoutS: 30, desktop: false });
  expect(listed).toMatchObject({ code: 0, output: ["PS> Get-ChildItem"] });
  expect(local.scripts().at(-1)?.script).toContain("Set-Location -LiteralPath 'C:\\praca'");
  expect((await local.run("windows", { op: "exec", command: "exit 5", commandTimeoutS: 30, desktop: false })).code).toBe(5);
  const desktop = await local.run("windows", { op: "exec", command: "notepad.exe", commandTimeoutS: 30, desktop: true });
  expect(desktop.stdout).toMatch(/^uruchomiono na pulpicie; dziennik \.srodowisko\\okno-[0-9a-f]{8}\.log$/);
  expect(local.scripts().at(-1)?.script).toContain("New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Highest");
  const slow = await local.run("windows", { op: "exec", command: "DANACO_TEST_HANG", commandTimeoutS: 1, desktop: false });
  expect(slow).toMatchObject({ code: 124, timedOut: true });
  expect(local.scripts().at(-1)?.script).toContain("Get-CimInstance Win32_Process");
  expect((await local.run("windows", { op: "exec", command: "x".repeat(16001), commandTimeoutS: 5, desktop: false })).stderr).toBe("polecenie musi mieć od 1 do 16000 znaków");

  const source = local.directory("source");
  mkdirSync(join(source, "app"), { recursive: true });
  writeFileSync(join(source, "app", "Program.cs"), "class P {}\n");
  const uploaded = await local.run("windows", { op: "upload", sourceDir: source, replace: false });
  expect(responseOf(uploaded)).toEqual({ plikow: 1, bajtow: 11, katalog_pracy: "C:\\praca", zastapiono: false, pominiete: [] });
  const machine = join(local.root, "vm", local.name("windows", "s1"), "praca");
  expect(readFileSync(join(machine, "app", "Program.cs"), "utf8")).toBe("class P {}\n");
  expect(local.scripts().at(-1)?.script).toContain(" /E /XD .srodowisko");
  const exchange = join(local.storage, "windows", "sessions", local.name("windows", "s1"), "shared");
  expect(statSync(join(exchange, "wejscie")).mode & 0o777).toBe(0o777);

  writeFileSync(join(machine, "wynik.txt"), "zbudowano\n");
  const target = local.directory("target");
  expect(responseOf(await local.run("windows", { op: "download", paths: ["wynik.txt", "app"], targetDir: target }))).toEqual({ plikow: 2, bajtow: 21, pominiete: [] });
  expect(readFileSync(join(target, "app", "Program.cs"), "utf8")).toBe("class P {}\n");
  expect(existsSync(join(exchange, "wyjscie", "wynik.txt"))).toBe(false);
  expect((await local.run("windows", { op: "download", paths: ["brak.txt"], targetDir: target })).stderr).toBe("nie znaleziono żadnej ze wskazanych ścieżek w katalogu pracy (C:\\praca)");
  expect((await local.run("windows", { op: "download", paths: ["C:/Windows"], targetDir: target })).stderr).toBe('niedozwolona ścieżka wyników: "C:/Windows"');
  expect((await local.run("windows", { op: "download", paths: ["a|b"], targetDir: target })).stderr).toBe('niedozwolona ścieżka wyników: "a|b"');
  expect((await local.run("windows", { op: "ui" })).stderr).toBe("pula windows nie ma operacji ui");
});

test("windows: zrzut ekranu i akcje przez klienta VNC na porcie 5900, wklejanie przez schowek pulpitu i kontrola akcji", async () => {
  const vnc = fakeVnc();
  const local = windowsHarness(vnc, VNC_PASSWORD);
  expect((await local.run("windows", START)).code).toBe(0);
  const image = join(local.directory("screen"), "ekrany", "ekran.png");
  expect(responseOf(await local.run("windows", { op: "screenshot", targetFile: image }))).toEqual({ bajtow: samplePng(4, 3).byteLength, szerokosc: 4, wysokosc: 3 });
  expect(readFileSync(image)).toEqual(Buffer.from(samplePng(4, 3)));
  const vncPort = local.calls().find((call) => call.args[0] === "port" && call.args[2] === "5900/tcp");
  expect(vncPort).toBeDefined();
  const password = readFileSync(join(local.storage, "windows", "sessions", local.name("windows", "s1"), "storage", "vnc.secret"), "utf8");
  expect(password).toHaveLength(8);
  expect(vnc.targets[0]).toMatchObject({ host: "127.0.0.1", password, timeoutMs: 60_000, settings: { MAX_ACTIONS: 100, SHARED: true } });

  const actions: PointerAction[] = [{ action: "click", x: 10, y: 20, button: 1 }, { action: "paste", text: "zażółć" }, { action: "key", key: "Enter" }, { action: "pause", seconds: 0.5 }];
  expect(responseOf(await local.run("windows", { op: "pointer", actions }))).toEqual({ akcji: 4 });
  expect(vnc.replays[0]).toEqual([{ action: "click", x: 10, y: 20, button: 1 }, { action: "key", key: "ctrl-v" }, { action: "key", key: "Enter" }, { action: "pause", seconds: 0.5 }]);
  const clipboard = local.scripts().filter((entry) => entry.script.includes("srodowisko-schowek"));
  expect(clipboard).toHaveLength(2);
  expect(clipboard[0]?.script).toContain(Buffer.from("zażółć").toString("base64"));

  const invalid: [PointerAction[], string][] = [
    [[], "podaj od 1 do 100 akcji"],
    [[{ action: "move", x: 9000, y: 1 }], "współrzędne podaje się jako [x, y] w pikselach ekranu"],
    [[{ action: "type", text: "a\tb" }], "pisz: tekst od 1 do 500 znaków, bez znaków sterujących"],
    [[{ action: "paste", text: "" }], "wklej: tekst od 1 do 20000 znaków"],
    [[{ action: "key", key: "ctrl-nieznany" }], "niedozwolony klawisz: 'ctrl-nieznany' (np. enter, tab, esc, ctrl-a, alt-f4)"],
    [[{ action: "pause", seconds: 31 }], "czekaj: od 0 do 30 sekund"],
    [[{ action: "paste", text: "a" }, { action: "paste", text: "b" }], "jedna akcja wklej na wywołanie"],
  ];
  for (const [list, reason] of invalid) expect((await local.run("windows", { op: "pointer", actions: list })).stderr).toBe(reason);

  vnc.failure = "połączenie odrzucone";
  expect((await local.run("windows", { op: "screenshot", targetFile: image })).stderr).toBe("zrzut ekranu nie powiódł się: połączenie odrzucone");
  expect((await local.run("windows", { op: "pointer", actions: [{ action: "move", x: 1, y: 1 }, { action: "move", x: 2, y: 2 }] })).stderr).toBe("sterowanie nie powiodło się: połączenie odrzucone (wykonano 1 z 2 akcji)");
});

test("windows: wzorzec z innym kluczem SSH hosta jest instalowany ponownie, a instalacja przerwana przez maszynę daje czytelny błąd", async () => {
  let local = windowsHarness(fakeVnc());
  expect((await local.run("windows", START)).code).toBe(0);
  expect((await local.run("windows", { op: "stop" })).code).toBe(0);
  const meta = join(local.storage, "windows", "template", "WZORZEC.json");
  writeFileSync(meta, JSON.stringify({ system: "Windows 11", klucz: "ssh-ed25519 INNY" }));
  expect((await local.run("windows", START)).code).toBe(0);
  expect(local.calls().filter((call) => call.args.includes(local.name("windows", "template")) && call.args[0] === "run")).toHaveLength(2);
  await local.close();

  local = windowsHarness(fakeVnc());
  local.mark("dies");
  const failed = await local.run("windows", START);
  expect(failed).toMatchObject({ code: 1, stderr: "instalacja Windows zakończyła się przed uruchomieniem SSH" });
  expect(existsSync(join(local.storage, "windows", "template-build"))).toBe(false);
  expect(existsSync(join(local.storage, "windows", "template"))).toBe(false);
});
