// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, beforeEach, expect, test } from "bun:test";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { ManualClock } from "../../core/testing.ts";
import { elementLine, shortenTraces, sinceLaunch } from "../android.ts";
import { compact, parseJson, sizeText } from "../output.ts";
import { createVmHarness, hostPath, samplePng, temporaryDirectory, writeTree } from "./helpers.ts";
import type { VmHarness } from "./helpers.ts";

let harness: VmHarness;
beforeEach(() => {
  harness = createVmHarness();
});
afterEach(async () => {
  await harness.executor.shutdown();
  harness.cleanup();
});

test("android: instalacja z uruchomieniem jednym wywołaniem", async () => {
  harness.backend.on("install", { stdout: JSON.stringify({ pakiet: "pl.danaco.app", wersja: "1.2", aktywnosc: ".Main" }, null, 2) });
  harness.backend.on("launch", { stdout: '{"aktywnosc": "pl.danaco.app/.Main", "pierwszy_plan": true}' });
  harness.backend.on("logcat", { stdout: "I app: start\n" });
  const result = await harness.call("VmAndroidInstall", { file: "build/app.apk", run: true, logcat_lines: 20 });
  expect(result.text).toBe("pakiet: pl.danaco.app\nwersja: 1.2\naktywnosc: .Main\naktywnosc: pl.danaco.app/.Main\npierwszy_plan: true\n--- dziennik pakietu ---\nI app: start");
  expect(harness.backend.of("install")[0]).toMatchObject({ environment: "android", timeoutS: 900, operation: { op: "install", file: "build/app.apk" } });
  expect(harness.backend.of("launch")[0]?.operation).toEqual({ op: "launch", packageName: "pl.danaco.app", activity: "" });
  expect(harness.backend.of("logcat")[0]?.operation).toEqual({ op: "logcat", packageName: "pl.danaco.app", lines: 20, filter: "*:W" });
  harness.backend.on("install", { stdout: "" });
  expect((await harness.call("VmAndroidInstall", { file: "a.apk" })).text).toBe("zainstalowano a.apk");
  expect((await harness.call("VmAndroidInstall", { file: "a.apk", run: true })).text).toStartWith("ERR invalid_argument: Instalacja zakończona");
  await harness.call("VmAndroidInstall", { file: "a.apk", run: true, package: "pl.x", activity: ".B" });
  expect(harness.backend.of("launch").at(-1)?.operation).toEqual({ op: "launch", packageName: "pl.x", activity: ".B" });
  harness.backend.on("install", { code: 1, stderr: "danaco-vm: zły plik" });
  expect((await harness.call("VmAndroidInstall", { file: "a.apk", run: true })).text).toBe("EXIT 1 1.2 s\ndanaco-vm: zły plik");
});

test("android: nieudany start dołącza dziennik pakietu, udany potwierdza", async () => {
  harness.backend.on("launch", { code: 1, stderr: "danaco-vm: aplikacja padła" });
  harness.backend.on("logcat", { stdout: "E AndroidRuntime: FATAL EXCEPTION\n" });
  const failed = await harness.call("VmAndroidRun", { package: "pl.danaco.app" });
  expect(failed.text).toBe("EXIT 1 1.2 s\ndanaco-vm: aplikacja padła\n--- dziennik pakietu ---\nE AndroidRuntime: FATAL EXCEPTION");
  expect(harness.backend.of("logcat")[0]?.operation).toEqual({ op: "logcat", packageName: "pl.danaco.app", lines: 30, filter: "*:E" });
  harness.backend.on("launch", {});
  expect((await harness.call("VmAndroidRun", { package: "pl.danaco.app" })).text).toBe("uruchomiono pl.danaco.app");
});

test("android: dziennik z poziomem, filtrem, skróconym śladem i wierszami od startu", async () => {
  const clock = new ManualClock(new Date(2026, 10, 19, 15, 0, 0).getTime());
  await harness.executor.shutdown();
  harness.cleanup();
  harness = createVmHarness({ clock });
  await harness.call("VmAndroidRun", { package: "pl.danaco.app" });
  const log = [
    "11-19 14:59:00.000 W stary: przed startem",
    "11-19 15:00:02.000 E AndroidRuntime: java.lang.IllegalStateException",
    "11-19 15:00:02.000 E AndroidRuntime: \tat android.os.Handler.dispatch(Handler.java:1)",
    "11-19 15:00:02.000 E AndroidRuntime: \tat pl.danaco.app.Main.run(Main.kt:7)",
    "11-19 15:00:02.000 E AndroidRuntime: \tat java.lang.Thread.run(Thread.java:2)",
    "bez znacznika",
  ].join("\n");
  harness.backend.on("logcat", { stdout: log });
  const since = await harness.call("VmAndroidLogcat", { package: "pl.danaco.app", since_start: true, level: "E", lines: 100 });
  expect(since.text.split("\n")).toEqual([
    "11-19 15:00:02.000 E AndroidRuntime: java.lang.IllegalStateException",
    "11-19 15:00:02.000 E AndroidRuntime: \tat pl.danaco.app.Main.run(Main.kt:7)",
    "  … 2 ramek pominiętych",
    "bez znacznika",
  ]);
  expect(harness.backend.of("logcat")[0]?.operation).toEqual({ op: "logcat", packageName: "pl.danaco.app", lines: 100, filter: "*:E" });
  await harness.call("VmAndroidLogcat", { filter: "flutter:V *:S" });
  expect(harness.backend.of("logcat")[1]?.operation).toEqual({ op: "logcat", packageName: "", lines: null, filter: "flutter:V *:S" });
  harness.backend.on("logcat", { stdout: "" });
  expect((await harness.call("VmAndroidLogcat")).text).toBe("brak wierszy dziennika");
  harness.backend.on("logcat", { code: 1, stderr: "danaco-vm: brak sesji" });
  expect((await harness.call("VmAndroidLogcat")).isError).toBe(true);
  const frames = Array.from({ length: 8 }, (_unused, index) => "\tat a.B.c" + index + "(B.java:1)");
  expect(shortenTraces(["x", ...frames], "", 5)).toHaveLength(7);
  expect(shortenTraces(["x", ...frames], "", 2)).toHaveLength(4);
  expect(sinceLaunch(["01-01 00:00:00.000 I a: b"], new Date(2026, 10, 19).getTime())).toEqual([]);
});

test("android: elementy interfejsu zwięźle, pełne drzewo w pliku sesji", async () => {
  const elements = [
    { tekst: "Zaloguj", id: "pl.app:id/login", srodek: [540, 1200], klikalny: true },
    { tekst: "", id: "pl.app:id/tlo", srodek: [1, 1], klikalny: false },
    { text: "Hasło", "resource-id": "pl.app:id/pass", x: 540, y: 900 },
    { tekst: "", id: "pl.app:id/menu", srodek: [50, 60], klikalny: true },
  ];
  harness.backend.on("ui", { stdout: JSON.stringify({ elementy: elements }, null, 2) });
  const all = await harness.call("VmAndroidUi");
  const tree = join(harness.sessionDir, "native", "vm", "ui", "work-1.txt");
  expect(all.text).toBe("elementy: 3 z 4; pełne drzewo: " + tree + "\nZaloguj|pl.app:id/login 540,1200\nHasło|pl.app:id/pass 540,900\n|pl.app:id/menu 50,60");
  expect(readFileSync(tree, "utf8")).toContain("pl.app:id/tlo");
  expect((await harness.call("VmAndroidUi", { find: "login|hasło" })).text.split("\n").slice(1)).toEqual(["Zaloguj|pl.app:id/login 540,1200", "Hasło|pl.app:id/pass 540,900"]);
  harness.backend.on("ui", { stdout: "Przycisk OK 10,20\nPole 30,40\n" });
  expect((await harness.call("VmAndroidUi", { find: "pole" })).text.split("\n")[1]).toBe("Pole 30,40");
  const asked = harness.backend.of("ui").length;
  expect((await harness.call("VmAndroidUi", { find: "(" })).text).toBe("ERR invalid_argument: Pole find nie jest poprawnym wyrażeniem regularnym.");
  expect(harness.backend.of("ui")).toHaveLength(asked);
  harness.backend.on("ui", { code: 1, stderr: "x" });
  expect((await harness.call("VmAndroidUi")).isError).toBe(true);
  expect(elementLine({ opis: "Menu", x: 1, y: 2, clickable: true })).toBe("Menu| 1,2");
  harness.backend.on("ui", { stdout: JSON.stringify(elements) });
  expect((await harness.call("VmAndroidUi")).text).toStartWith("elementy: 3 z 4");
});

test("studio: arkusz jako stan, plik w katalogu sesji albo wskazany cel", async () => {
  const sheet = { arkusz_id: "20261119-150000-abcdef", czas: "15:00", profil: "strony", ocena: { ostrosc: 0.9 }, uzupelnienie: null };
  harness.backend.on("sheet", (request) => {
    const path = hostPath(request);
    if (path === "") return { stdout: JSON.stringify(sheet, null, 2) };
    writeFileSync(path, samplePng(30, 10));
    return { stdout: JSON.stringify({ ...sheet, plik: path }) };
  });
  const state = await harness.call("VmDesignStudioSheet", { profile: "web" });
  expect(state.text).toBe("arkusz 20261119-150000-abcdef: ocena {ostrosc=0.9}\nczas: 15:00\nprofil: strony");
  expect(harness.backend.of("sheet")[0]).toMatchObject({ profile: "web", operation: { op: "sheet", targetFile: "", file: "" } });
  const attached = await harness.call("VmDesignStudioSheet", { attach: true, file: "index.html" });
  const path = join(harness.sessionDir, "native", "vm", "screens", "design-studio-abcd1234-arkusz-1.png");
  expect(attached.text.split("\n").at(-1)).toMatch(new RegExp("^plik: " + path + " 30x10 [0-9a-f]{12}$"));
  expect(harness.backend.of("sheet")[1]).toMatchObject({ profile: "", operation: { op: "sheet", targetFile: path, file: "index.html" } });
  expect((attached.data as { image?: unknown }).image).toBeDefined();
  const target = join(temporaryDirectory("danaco-vm-sheet-"), "arkusz.png");
  expect((await harness.call("VmDesignStudioSheet", { target, diff_since: path })).text).toEndWith("; zmiana 0%");
  expect((await harness.call("VmDesignStudioSheet", { state: true, target })).text).toStartWith("ERR invalid_argument: Pole state=true");
  harness.backend.on("sheet", { stdout: "arkusz w budowie" });
  expect((await harness.call("VmDesignStudioSheet", { state: true })).text).toBe("arkusz w budowie");
  harness.backend.on("sheet", { code: 1, stderr: "danaco-vm: brak sandboxa" });
  expect((await harness.call("VmDesignStudioSheet")).text).toBe("EXIT 1 1.2 s\ndanaco-vm: brak sandboxa");
});

test("studio: render w czterech trybach, podgląd i zmiana profilu", async () => {
  const target = temporaryDirectory("danaco-vm-render-");
  harness.backend.on("render", { stdout: JSON.stringify({ render: "0123456789ab", stan: "zlecony" }, null, 2) });
  const ordered = await harness.call("VmDesignStudioRender", { path: "scena.blend", samples: 64, resolution: "1920x1080", frames: "1-10", format: "png", quality: "draft", fps: 24, crf: 20, profile: "3d" });
  expect(ordered.text).toBe("render: 0123456789ab\nstan: zlecony");
  expect(harness.backend.of("render")[0]).toMatchObject({
    profile: "3d",
    operation: { op: "render", render: { mode: "order", path: "scena.blend", options: { samples: 64, resolution: "1920x1080", frames: "1-10", format: "png", quality: "draft", fps: 24, crf: 20 } } },
  });
  await harness.call("VmDesignStudioRender", { list: true, all: true });
  await harness.call("VmDesignStudioRender", { cancel_id: "0123456789ab" });
  await harness.call("VmDesignStudioRender", { fetch_id: "0123456789ab", target_dir: target });
  expect(harness.backend.of("render").slice(1).map((call) => call.operation.render)).toEqual([{ mode: "list", all: true }, { mode: "cancel", id: "0123456789ab" }, { mode: "fetch", id: "0123456789ab", targetDir: expect.stringContaining(join("native", "vm", "incoming")) }]);
  harness.backend.on("render", { stdout: "[]" });
  expect((await harness.call("VmDesignStudioRender", { list: true })).text).toBe("brak renderów");
  expect((await harness.call("VmDesignStudioRender", { list: true, path: "x" })).text).toStartWith("ERR invalid_argument: Podaj dokładnie jedno");
  expect((await harness.call("VmDesignStudioRender", { list: true, wait_s: 10 })).state).toBe("rejected");
  harness.backend.on("preview", { stdout: JSON.stringify({ tunel: "ssh -L 6080:127.0.0.1:6080 danaco-nexus", adres: "http://127.0.0.1:6080/vnc.html", opis: "długi opis", port: 6080 }, null, 2) });
  expect((await harness.call("VmDesignStudioPreview")).text).toBe("tunel: ssh -L 6080:127.0.0.1:6080 danaco-nexus\nadres: http://127.0.0.1:6080/vnc.html");
  harness.backend.on("preview", { stdout: '{"port": 6080}' });
  expect((await harness.call("VmDesignStudioPreview")).text).toBe("port: 6080");
  harness.backend.on("preview", { code: 1, stderr: "brak" });
  expect((await harness.call("VmDesignStudioPreview")).isError).toBe(true);
  harness.backend.on("status", { stdout: JSON.stringify({ sesje: [{ zadanie: "abcd1234", gotowa: true }] }) });
  expect((await harness.call("VmDesignStudioProfile", { new_profile: "web", profile: "graphics" })).text).toBe("profil zmieniony na web; sesja gotowa");
  expect(harness.backend.of("profile")[0]).toMatchObject({ profile: "graphics", operation: { op: "profile", next: "web" } });
  expect(harness.backend.of("status").at(-1)).toMatchObject({ profile: "web", operation: { op: "status" } });
  harness.backend.on("status", { stdout: JSON.stringify({ sesje: [{ zadanie: "abcd1234", gotowa: false }] }) });
  expect((await harness.call("VmDesignStudioProfile", { new_profile: "video" })).text).toBe("profil zmieniony na video; sesja jeszcze się przełącza");
  harness.backend.on("status", { code: 1 });
  expect((await harness.call("VmDesignStudioProfile", { new_profile: "video" })).text).toContain("gotowość niepotwierdzona");
  harness.backend.on("profile", { code: 1, stderr: "danaco-vm: inny rodzaj" });
  expect((await harness.call("VmDesignStudioProfile", { new_profile: "3d" })).isError).toBe(true);
  expect((await harness.call("VmDesignStudioProfile", { new_profile: "cad" })).state).toBe("rejected");
});

test("backendy wbudowane: forma lokalna na hoście bez wirtualizacji i chmura bez gniazda zgłaszają niedostępność, a narzędzie nie wykonuje operacji", async () => {
  await harness.executor.shutdown();
  harness.cleanup();
  const empty = temporaryDirectory("danaco-vm-empty-path-");
  harness = createVmHarness({ env: { PATH: empty, DANACO_VM_LOCAL_KVM_DEVICE: join(empty, "kvm") }, services: { vm_backends: undefined } });
  const runtimes = "środowisko kontenerów docker: brak programu na PATH; środowisko kontenerów podman: brak programu na PATH";
  const info = await harness.call("VmAndroidInfo");
  expect(info.text).toContain("formy pracy: local niedostępna: " + runtimes);
  expect(info.text).toMatch(/; cloud niedostępna: brak gniazda \S+brak\.sock \(DANACO_VM_CLOUD_ANDROID_ENDPOINT\)\n/);
  expect(info.text).toContain("forma wywołania: cloud (wartość domyślna)");
  const status = await harness.call("VmAndroidStatus");
  expect(status.text).toMatch(/^forma cloud niedostępna dla puli android \(wartość domyślna\):\n- brak gniazda \S+brak\.sock \(DANACO_VM_CLOUD_ANDROID_ENDPOINT\)\nforma local również niedostępna:\n- środowisko kontenerów docker: brak programu na PATH\n/);
  expect(status.isError).toBe(true);
  const forced = harness.executor.submit("VmLinuxStatus", { form: "local" });
  const event = await harness.channel.result(forced.id);
  expect(event.exitCode).toBe(69);
  expect(event.text).toContain("forma local niedostępna dla puli linux (pole form):\n- środowisko kontenerów docker: brak programu na PATH\n");
  expect(event.text).toContain("- wirtualizacja KVM niedostępna: brak urządzenia " + join(empty, "kvm") + "\n- brak programów hosta na PATH: ssh, ssh-keygen, scp\n");
  const catalog = (await harness.call("VmCatalog")).text;
  expect(catalog).toContain("formy linux: local niedostępna: " + runtimes + "; wirtualizacja KVM niedostępna");
  expect(catalog).toMatch(/formy linux: [^\n]*; cloud niedostępna: brak gniazda \S+brak\.sock \(DANACO_VM_CLOUD_LINUX_ENDPOINT\)/);
});

test("pomoce wyniku: zwięzły zapis JSON i rozmiary", () => {
  expect(compact({ a: 1, pusty: null, lista: [1, 2], obiekty: [{ x: 1, y: { z: 2 } }], tekst: "" })).toBe("a: 1\nlista: 1, 2\nobiekty (1):\n- x=1, y={z=2}");
  expect(compact([{ a: 1 }])).toBe("pozycje (1):\n- a=1");
  expect(compact("x")).toBe("x");
  expect(parseJson("{zepsuty")).toBeUndefined();
  expect(parseJson("tekst")).toBeUndefined();
  expect(sizeText(5 * 1024 * 1024)).toBe("5.0 MB");
});

test("android: wiersze od startu są wybierane według czasu urządzenia, nie zegara serwera", async () => {
  harness.backend.on("exec", { stdout: "11-19 10:00:05\n" });
  await harness.call("VmAndroidRun", { package: "pl.danaco.app" });
  expect(harness.backend.of("exec")[0]?.operation.command).toBe("date '+%m-%d %H:%M:%S'");
  harness.backend.on("logcat", { stdout: "11-19 10:00:04.999 E a: stary\n11-19 10:00:05.000 E a: nowy\n--------- beginning of main\n" });
  const log = await harness.call("VmAndroidLogcat", { since_start: true });
  expect(log.text).toBe("11-19 10:00:05.000 E a: nowy\n--------- beginning of main");
  expect(sinceLaunch(["12-31 23:59:59.000 I a: b", "bez znacznika"], 0, "12-31 23:59:59")).toEqual(["12-31 23:59:59.000 I a: b", "bez znacznika"]);
});

test("odbiór renderu idzie przez katalog sesji: pliki chronione pominięte, nadpisanie z migawką do cofnięcia, katalog docelowy w wyniku", async () => {
  await harness.executor.shutdown();
  harness.cleanup();
  harness = createVmHarness({ env: { DANACO_TOOLS_VM_SKILL_GUARD: "0" } });
  const target = temporaryDirectory("danaco-vm-render-");
  writeTree(target, { "render-0123456789ab/film.mp4": "stary" });
  harness.backend.on("render", (request) => {
    const staging = (request.operation as { render: { targetDir: string } }).render.targetDir;
    writeTree(join(staging, "render-0123456789ab"), { "film.mp4": "nowy", "klatki/1.png": "png", ".env": "SEKRET=1\n" });
    return { stdout: JSON.stringify({ render: "0123456789ab", katalog: join(staging, "render-0123456789ab"), plikow: 3 }) };
  });
  const fetched = await harness.call("VmDesignStudioRender", { fetch_id: "0123456789ab", target_dir: target, profile: "3d" });
  const directory = join(target, "render-0123456789ab");
  expect(fetched.text.split("\n")[0]).toMatch(new RegExp("^pobrano 2 plików \\(.+\\) do " + directory + "; nadpisano 1 \\(.+\\), chronione pominięte 1$"));
  expect(readFileSync(join(directory, "film.mp4"), "utf8")).toBe("nowy");
  expect(readFileSync(join(directory, "klatki", "1.png"), "utf8")).toBe("png");
  expect(existsSync(join(directory, ".env"))).toBe(false);
  expect(fetched.data).toMatchObject({ response: { render: "0123456789ab", katalog: directory } });
  expect(String((fetched.data as { operation: string }).operation)).not.toBe("");
});
