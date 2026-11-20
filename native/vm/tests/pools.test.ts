// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, beforeEach, expect, test } from "bun:test";
import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { ManualClock } from "../../core/testing.ts";
import { elementLine, shortenTraces, sinceLaunch } from "../android.ts";
import { clientArgv } from "../client.ts";
import { compact, parseJson, sizeText } from "../output.ts";
import { createVmHarness, samplePng, temporaryDirectory } from "./helpers.ts";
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
  harness.client.on("instaluj", { stdout: JSON.stringify({ pakiet: "pl.danaco.app", wersja: "1.2", aktywnosc: ".Main" }, null, 2) });
  harness.client.on("uruchom", { stdout: '{"aktywnosc": "pl.danaco.app/.Main", "pierwszy_plan": true}' });
  harness.client.on("logcat", { stdout: "I app: start\n" });
  const result = await harness.call("VmAndroidInstall", { file: "build/app.apk", run: true, logcat_lines: 20 });
  expect(result.text).toBe("pakiet: pl.danaco.app\nwersja: 1.2\naktywnosc: .Main\naktywnosc: pl.danaco.app/.Main\npierwszy_plan: true\n--- dziennik pakietu ---\nI app: start");
  expect(harness.client.of("uruchom")[0]?.operation).toEqual(["uruchom", "pl.danaco.app"]);
  expect(harness.client.of("logcat")[0]?.operation).toEqual(["logcat", "pl.danaco.app", "--linie", "20", "--filtr", "*:W"]);
  harness.client.on("instaluj", { stdout: "" });
  expect((await harness.call("VmAndroidInstall", { file: "a.apk" })).text).toBe("zainstalowano a.apk");
  expect((await harness.call("VmAndroidInstall", { file: "a.apk", run: true })).text).toStartWith("ERR invalid_argument: Instalacja zakończona");
  await harness.call("VmAndroidInstall", { file: "a.apk", run: true, package: "pl.x", activity: ".B" });
  expect(harness.client.of("uruchom").at(-1)?.operation).toEqual(["uruchom", "pl.x", ".B"]);
  harness.client.on("instaluj", { code: 1, stderr: "danaco-vm: zły plik" });
  expect((await harness.call("VmAndroidInstall", { file: "a.apk", run: true })).text).toBe("EXIT 1 1.2 s\ndanaco-vm: zły plik");
});

test("android: nieudany start dołącza dziennik pakietu, udany potwierdza", async () => {
  harness.client.on("uruchom", { code: 1, stderr: "danaco-vm: aplikacja padła" });
  harness.client.on("logcat", { stdout: "E AndroidRuntime: FATAL EXCEPTION\n" });
  const failed = await harness.call("VmAndroidRun", { package: "pl.danaco.app" });
  expect(failed.text).toBe("EXIT 1 1.2 s\ndanaco-vm: aplikacja padła\n--- dziennik pakietu ---\nE AndroidRuntime: FATAL EXCEPTION");
  expect(harness.client.of("logcat")[0]?.operation).toEqual(["logcat", "pl.danaco.app", "--linie", "30", "--filtr", "*:E"]);
  harness.client.on("uruchom", {});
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
  harness.client.on("logcat", { stdout: log });
  const since = await harness.call("VmAndroidLogcat", { package: "pl.danaco.app", since_start: true, level: "E", lines: 100 });
  expect(since.text.split("\n")).toEqual([
    "11-19 15:00:02.000 E AndroidRuntime: java.lang.IllegalStateException",
    "11-19 15:00:02.000 E AndroidRuntime: \tat pl.danaco.app.Main.run(Main.kt:7)",
    "  … 2 ramek pominiętych",
    "bez znacznika",
  ]);
  expect(harness.client.of("logcat")[0]?.operation).toEqual(["logcat", "pl.danaco.app", "--linie", "100", "--filtr", "*:E"]);
  await harness.call("VmAndroidLogcat", { filter: "flutter:V *:S" });
  expect(harness.client.of("logcat")[1]?.operation).toEqual(["logcat", "--filtr", "flutter:V *:S"]);
  harness.client.on("logcat", { stdout: "" });
  expect((await harness.call("VmAndroidLogcat")).text).toBe("brak wierszy dziennika");
  harness.client.on("logcat", { code: 1, stderr: "danaco-vm: brak sesji" });
  expect((await harness.call("VmAndroidLogcat")).isError).toBe(true);
  const frames = Array.from({ length: 8 }, (_unused, index) => "\tat a.B.c" + index + "(B.java:1)");
  expect(shortenTraces(["x", ...frames], "")).toHaveLength(7);
  expect(sinceLaunch(["01-01 00:00:00.000 I a: b"], new Date(2026, 10, 19).getTime())).toEqual([]);
});

test("android: elementy interfejsu zwięźle, pełne drzewo w pliku sesji", async () => {
  const elements = [
    { tekst: "Zaloguj", id: "pl.app:id/login", srodek: [540, 1200], klikalny: true },
    { tekst: "", id: "pl.app:id/tlo", srodek: [1, 1], klikalny: false },
    { text: "Hasło", "resource-id": "pl.app:id/pass", x: 540, y: 900 },
    { tekst: "", id: "pl.app:id/menu", srodek: [50, 60], klikalny: true },
  ];
  harness.client.on("ui", { stdout: JSON.stringify({ elementy: elements }, null, 2) });
  const all = await harness.call("VmAndroidUi");
  const tree = join(harness.sessionDir, "native", "vm", "ui", "work-1.txt");
  expect(all.text).toBe("elementy: 3 z 4; pełne drzewo: " + tree + "\nZaloguj|pl.app:id/login 540,1200\nHasło|pl.app:id/pass 540,900\n|pl.app:id/menu 50,60");
  expect(readFileSync(tree, "utf8")).toContain("pl.app:id/tlo");
  expect((await harness.call("VmAndroidUi", { find: "login|hasło" })).text.split("\n").slice(1)).toEqual(["Zaloguj|pl.app:id/login 540,1200", "Hasło|pl.app:id/pass 540,900"]);
  harness.client.on("ui", { stdout: "Przycisk OK 10,20\nPole 30,40\n" });
  expect((await harness.call("VmAndroidUi", { find: "pole" })).text.split("\n")[1]).toBe("Pole 30,40");
  const asked = harness.client.of("ui").length;
  expect((await harness.call("VmAndroidUi", { find: "(" })).text).toBe("ERR invalid_argument: Pole find nie jest poprawnym wyrażeniem regularnym.");
  expect(harness.client.of("ui")).toHaveLength(asked);
  harness.client.on("ui", { code: 1, stderr: "x" });
  expect((await harness.call("VmAndroidUi")).isError).toBe(true);
  expect(elementLine({ opis: "Menu", x: 1, y: 2, clickable: true })).toBe("Menu| 1,2");
  harness.client.on("ui", { stdout: JSON.stringify(elements) });
  expect((await harness.call("VmAndroidUi")).text).toStartWith("elementy: 3 z 4");
});

test("studio: arkusz jako stan, plik w katalogu sesji albo wskazany cel", async () => {
  const sheet = { arkusz_id: "20261119-150000-abcdef", czas: "15:00", profil: "strony", ocena: { ostrosc: 0.9 }, uzupelnienie: null };
  harness.client.on("arkusz", (request) => {
    const index = request.operation.indexOf("--do");
    if (index < 0) return { stdout: JSON.stringify(sheet, null, 2) };
    const path = request.operation[index + 1] ?? "";
    writeFileSync(path, samplePng(30, 10));
    return { stdout: JSON.stringify({ ...sheet, plik: path }) };
  });
  const state = await harness.call("VmDesignStudioSheet", { profile: "web" });
  expect(state.text).toBe("arkusz 20261119-150000-abcdef: ocena {ostrosc=0.9}\nczas: 15:00\nprofil: strony");
  expect(harness.client.of("arkusz")[0]?.operation).toEqual(["arkusz", "--stan", "--profil", "strony"]);
  const attached = await harness.call("VmDesignStudioSheet", { attach: true, file: "index.html" });
  const path = join(harness.sessionDir, "native", "vm", "screens", "design-studio-abcd1234-arkusz-1.png");
  expect(attached.text.split("\n").at(-1)).toMatch(new RegExp("^plik: " + path + " 30x10 [0-9a-f]{12}$"));
  expect(harness.client.of("arkusz")[1]?.operation).toEqual(["arkusz", "--do", path, "--plik", "index.html"]);
  expect((attached.data as { image?: unknown }).image).toBeDefined();
  const target = join(temporaryDirectory("danaco-vm-sheet-"), "arkusz.png");
  expect((await harness.call("VmDesignStudioSheet", { target, diff_since: path })).text).toEndWith("; zmiana 0%");
  expect((await harness.call("VmDesignStudioSheet", { state: true, target })).text).toStartWith("ERR invalid_argument: Pole state=true");
  harness.client.on("arkusz", { stdout: "arkusz w budowie" });
  expect((await harness.call("VmDesignStudioSheet", { state: true })).text).toBe("arkusz w budowie");
  harness.client.on("arkusz", { code: 1, stderr: "danaco-vm: brak sandboxa" });
  expect((await harness.call("VmDesignStudioSheet")).text).toBe("EXIT 1 1.2 s\ndanaco-vm: brak sandboxa");
});

test("studio: render w czterech trybach, podgląd i zmiana profilu", async () => {
  const target = temporaryDirectory("danaco-vm-render-");
  harness.client.on("renderuj", { stdout: JSON.stringify({ render: "0123456789ab", stan: "zlecony" }, null, 2) });
  const ordered = await harness.call("VmDesignStudioRender", { path: "scena.blend", samples: 64, resolution: "1920x1080", frames: "1-10", format: "png", quality: "draft", fps: 24, crf: 20, profile: "3d" });
  expect(ordered.text).toBe("render: 0123456789ab\nstan: zlecony");
  expect(harness.client.of("renderuj")[0]?.operation).toEqual(["renderuj", "scena.blend", "--probki", "64", "--rozdzielczosc", "1920x1080", "--klatki", "1-10", "--format", "png", "--jakosc", "draft", "--fps", "24", "--crf", "20", "--profil", "3d"]);
  await harness.call("VmDesignStudioRender", { list: true, all: true });
  await harness.call("VmDesignStudioRender", { cancel_id: "0123456789ab" });
  await harness.call("VmDesignStudioRender", { fetch_id: "0123456789ab", target_dir: target });
  expect(harness.client.of("renderuj").slice(1).map((call) => call.operation)).toEqual([["renderuj", "--lista", "--wszystkie"], ["renderuj", "--anuluj", "0123456789ab"], ["renderuj", "--pobierz", "0123456789ab", "--do", target]]);
  harness.client.on("renderuj", { stdout: "[]" });
  expect((await harness.call("VmDesignStudioRender", { list: true })).text).toBe("brak renderów");
  expect((await harness.call("VmDesignStudioRender", { list: true, path: "x" })).text).toStartWith("ERR invalid_argument: Podaj dokładnie jedno");
  expect((await harness.call("VmDesignStudioRender", { list: true, wait_s: 10 })).state).toBe("rejected");
  harness.client.on("podglad", { stdout: JSON.stringify({ tunel: "ssh -L 6080:127.0.0.1:6080 danaco-nexus", adres: "http://127.0.0.1:6080/vnc.html", opis: "długi opis", port: 6080 }, null, 2) });
  expect((await harness.call("VmDesignStudioPreview")).text).toBe("tunel: ssh -L 6080:127.0.0.1:6080 danaco-nexus\nadres: http://127.0.0.1:6080/vnc.html");
  harness.client.on("podglad", { stdout: '{"port": 6080}' });
  expect((await harness.call("VmDesignStudioPreview")).text).toBe("port: 6080");
  harness.client.on("podglad", { code: 1, stderr: "brak" });
  expect((await harness.call("VmDesignStudioPreview")).isError).toBe(true);
  harness.client.on("stan", { stdout: JSON.stringify({ sesje: [{ zadanie: "abcd1234", gotowa: true }] }) });
  expect((await harness.call("VmDesignStudioProfile", { new_profile: "web", profile: "graphics" })).text).toBe("profil zmieniony na web; sesja gotowa");
  expect(harness.client.of("zmien-profil")[0]?.operation).toEqual(["zmien-profil", "strony", "--profil", "grafika"]);
  harness.client.on("stan", { stdout: JSON.stringify({ sesje: [{ zadanie: "abcd1234", gotowa: false }] }) });
  expect((await harness.call("VmDesignStudioProfile", { new_profile: "video" })).text).toBe("profil zmieniony na video; sesja jeszcze się przełącza");
  harness.client.on("stan", { code: 1 });
  expect((await harness.call("VmDesignStudioProfile", { new_profile: "video" })).text).toContain("gotowość niepotwierdzona");
  harness.client.on("zmien-profil", { code: 1, stderr: "danaco-vm: inny rodzaj" });
  expect((await harness.call("VmDesignStudioProfile", { new_profile: "3d" })).isError).toBe(true);
  expect((await harness.call("VmDesignStudioProfile", { new_profile: "cad" })).state).toBe("rejected");
});

test("klient procesowy: wiersz poleceń, postęp z wyjścia błędów, brak polecenia", async () => {
  await harness.executor.shutdown();
  harness.cleanup();
  const fixture = join(import.meta.dir, "fixtures", "danaco-vm");
  harness = createVmHarness({ env: { DANACO_TOOLS_VM_CLIENT: fixture }, services: { vm_client: undefined } });
  const started = await harness.call("VmAndroidRun", { vm_session: "s1", package: "pl.app" });
  expect(started.text).toBe("argumenty: --zadanie s1 android uruchom pl.app\nostrzezenie");
  const failed = await harness.call("VmAndroidRun", { package: "padnij" });
  expect(failed.text).toStartWith("EXIT 3 ");
  expect(failed.text).toContain("danaco-vm: blad");
  expect((await harness.call("VmCatalog")).text).toContain("linux — Debian 13, gniazda 2");
  await harness.executor.shutdown();
  harness.cleanup();
  harness = createVmHarness({ env: { DANACO_TOOLS_VM_CLIENT: "danaco-vm-nie-ma" }, services: { vm_client: undefined } });
  const missing = await harness.call("VmLinuxStatus");
  expect(missing.text).toBe("EXIT 127 0 ms\nBrak polecenia danaco-vm-nie-ma w PATH.");
  expect(clientArgv("danaco-vm", { pool: "", vmSession: "", operation: ["strefy"], timeoutS: 1 })).toEqual(["danaco-vm", "strefy"]);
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
  harness.client.on("shell", { stdout: "11-19 10:00:05\n" });
  await harness.call("VmAndroidRun", { package: "pl.danaco.app" });
  expect(harness.client.of("shell")[0]?.operation.slice(0, 2)).toEqual(["shell", "date '+%m-%d %H:%M:%S'"]);
  harness.client.on("logcat", { stdout: "11-19 10:00:04.999 E a: stary\n11-19 10:00:05.000 E a: nowy\n--------- beginning of main\n" });
  const log = await harness.call("VmAndroidLogcat", { since_start: true });
  expect(log.text).toBe("11-19 10:00:05.000 E a: nowy\n--------- beginning of main");
  expect(sinceLaunch(["12-31 23:59:59.000 I a: b", "bez znacznika"], 0, "12-31 23:59:59")).toEqual(["12-31 23:59:59.000 I a: b", "bez znacznika"]);
});
