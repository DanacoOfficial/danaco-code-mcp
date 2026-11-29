// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { existsSync, mkdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { createCloudBackend } from "../cloud/backend.ts";
import { environmentPrefix } from "../cloud/settings.ts";
import { POOLS } from "../names.ts";
import type { Pool } from "../names.ts";
import type { VmRequest } from "../requests.ts";
import { backendCall, cloudContext, cloudDirectory, CloudServer, removeCloudDirectories, vmRequest } from "./cloud-server.ts";
import { packBytes, removeTemporary, samplePng, writeTree } from "./helpers.ts";

const servers: CloudServer[] = [];

afterEach(() => {
  for (const server of servers.splice(0)) server.stop();
  removeCloudDirectories();
  removeTemporary();
});

const SESSION = "abcd1234";

/** Listing operacji `strefy`: trzy strefy studia z profilami, sesja zadania w strefie 3d i strefa spoza studia. */
const LISTING = {
  linux: { strefa: "linux", gniazda: 2, sesje: [], kolejka: [] },
  "design-studio-graphics": { strefa: "design-studio-graphics", gniazda: 2, wolne_gb: 50, profile: ["grafika", "strony"], sesje: [{ rola: "agent", gniazdo: 1, gotowa: true }], kolejka: [] },
  "design-studio-3d": { strefa: "design-studio-3d", gniazda: 2, wolne_gb: 40, profile: ["3d", "animacja"], sesje: [{ zadanie: SESSION, gniazdo: 2, gotowa: true, profil: "3d" }], kolejka: [{ rola: "agent", czeka_s: 5 }] },
  "design-studio-video": { strefa: "design-studio-video", gniazda: 1, profile: ["wideo"], sesje: [], kolejka: [] },
};

/** Cztery chmury, każda na własnym gnieździe uniksowym; zmienne `DANACO_VM_CLOUD_<ŚRODOWISKO>_ENDPOINT` wskazują je osobno. */
function fourClouds(extra: Record<string, string> = {}): { env: Record<string, string>; clouds: Record<Pool, CloudServer> } {
  const directory = cloudDirectory();
  const clouds = Object.fromEntries(POOLS.map((pool) => [pool, new CloudServer({ unix: join(directory, pool + ".sock") })])) as Record<Pool, CloudServer>;
  servers.push(...Object.values(clouds));
  clouds["design-studio"].on("strefy", { wynik: LISTING });
  const env = { ...Object.fromEntries(POOLS.map((pool) => [environmentPrefix(pool) + "ENDPOINT", clouds[pool].endpoint])), ...extra };
  return { env, clouds };
}

async function run(env: Record<string, string>, request: VmRequest): Promise<{ code: number; stdout: string; stderr: string; timedOut: boolean; progress: string[]; lines: string[] }> {
  const context = cloudContext(env);
  const recorded = backendCall(context, request);
  const result = await createCloudBackend().execute(recorded.call);
  return { ...result, progress: recorded.progress, lines: recorded.lines };
}

function last(server: CloudServer): Record<string, unknown> {
  return server.received.at(-1)?.header ?? {};
}

test("stan, start, koniec i wykaz stref trafiają do chmury własnego środowiska z polami klienta maszyn Danaco", async () => {
  const { env, clouds } = fourClouds();
  for (const pool of ["linux", "windows", "android"] as const) {
    clouds[pool].on("stan", { wynik: { strefa: pool, gniazda: 2, sesje: [], kolejka: [] } });
    const status = await run(env, vmRequest(pool, { op: "status" }));
    expect(status.code).toBe(0);
    expect(JSON.parse(status.stdout)).toEqual({ strefa: pool, gniazda: 2, sesje: [], kolejka: [] });
    expect(last(clouds[pool])).toEqual({ strefa: pool, zadanie: SESSION, op: "stan" });
    await run(env, vmRequest(pool, { op: "start", queueS: 600, device: pool === "android" ? "tablet" : "", project: "" }));
    expect(last(clouds[pool])).toEqual({ strefa: pool, zadanie: SESSION, op: "start", tryb: "praca", czekaj_s: 600, profil: pool === "android" ? "tablet" : "" });
    await run(env, vmRequest(pool, { op: "stop" }));
    expect(last(clouds[pool])).toEqual({ strefa: pool, zadanie: SESSION, op: "koniec", wymus: false, gniazdo: 0 });
    expect(clouds[pool].received).toHaveLength(3);
  }
  const pools = await run(env, vmRequest("linux", { op: "pools" }, { vmSession: "" }));
  expect(last(clouds.linux)).toEqual({ op: "strefy" });
  expect(JSON.parse(pools.stdout)).toEqual({ op: "strefy" });
  expect(clouds["design-studio"].received).toHaveLength(0);
});

test("start w chmurze przekazuje postęp kolejki i odmowę chmury z kodem błędu", async () => {
  const { env, clouds } = fourClouds();
  clouds.linux.on("start", { frames: [{ typ: "postep", tekst: "W kolejce: pozycja 2" }, { typ: "postep", tekst: "Start maszyny z wzorca" }], wynik: { gniazdo: 1, katalog_pracy: "/home/danaco/praca" } });
  const started = await run(env, vmRequest("linux", { op: "start", queueS: 60, device: "", project: "" }));
  expect(started.progress).toEqual(["W kolejce: pozycja 2", "Start maszyny z wzorca"]);
  expect(JSON.parse(started.stdout)).toEqual({ gniazdo: 1, katalog_pracy: "/home/danaco/praca" });
  clouds.windows.on("stan", { blad: "brak uprawnienia: pula windows nie jest dostępna" });
  const refused = await run(env, vmRequest("windows", { op: "status" }));
  expect(refused).toMatchObject({ code: 1, stdout: "", stderr: "brak uprawnienia: pula windows nie jest dostępna", timedOut: false });
});

test("polecenie: wyjście z ramek wyjscie wierszami, kod polecenia, pulpit Windows i limit polecenia", async () => {
  const { env, clouds } = fourClouds();
  clouds.linux.on("polecenie", { frames: [{ typ: "wyjscie", tekst: "linia 1\nlin" }, { typ: "wyjscie", tekst: "ia 2\nkoniec" }], wynik: { kod: 3, czas_s: 0.4, przerwanie: null } });
  const result = await run(env, vmRequest("linux", { op: "exec", command: "make test", commandTimeoutS: 120, desktop: false }));
  expect(last(clouds.linux)).toEqual({ strefa: "linux", zadanie: SESSION, op: "polecenie", polecenie: "make test", czas_s: 120, pulpit: false });
  expect(result).toMatchObject({ code: 3, stdout: "linia 1\nlinia 2\nkoniec", stderr: "", timedOut: false });
  expect(result.lines).toEqual(["linia 1", "linia 2", "koniec"]);
  clouds.windows.on("polecenie", { wynik: { kod: 0, pulpit: true, dziennik: ".srodowisko\\gui.log" } });
  const desktop = await run(env, vmRequest("windows", { op: "exec", command: "notepad", commandTimeoutS: 60, desktop: true }));
  expect(last(clouds.windows)).toMatchObject({ op: "polecenie", pulpit: true });
  expect(JSON.parse(desktop.stdout)).toEqual({ kod: 0, pulpit: true, dziennik: ".srodowisko\\gui.log" });
  clouds.android.on("polecenie", { frames: [{ typ: "wyjscie", tekst: "część\n" }], wynik: { kod: 124, przerwanie: "przekroczony czas" } });
  const timed = await run(env, vmRequest("android", { op: "exec", command: "logcat -d", commandTimeoutS: 5, desktop: false }));
  expect(timed).toMatchObject({ code: 124, stdout: "część\n", stderr: "polecenie przekroczyło limit 5 s", timedOut: true });
  clouds.linux.on("polecenie", { wynik: { kod: null, przerwanie: "przerwane" } });
  expect(await run(env, vmRequest("linux", { op: "exec", command: "x", commandTimeoutS: 5, desktop: false }))).toMatchObject({ code: 0, stderr: "przerwanie polecenia: przerwane" });
});

test("wysyłka pakuje katalog do tar.gz z polem rozmiar, pobranie rozpakowuje archiwum odpowiedzi w katalogu docelowym", async () => {
  const { env, clouds } = fourClouds();
  const source = cloudDirectory();
  writeTree(source, { "a.txt": "alfa", "dir/b.txt": "beta" });
  clouds.linux.on("przeslij", { wynik: { plikow: 2, bajtow: 8 } });
  const sent = await run(env, vmRequest("linux", { op: "upload", sourceDir: source, replace: true }));
  expect(sent.code).toBe(0);
  const received = clouds.linux.of("przeslij")[0];
  expect(received?.header).toEqual({ strefa: "linux", zadanie: SESSION, op: "przeslij", zastap: true, rozmiar: received?.data?.byteLength });
  const files = await new Bun.Archive(received?.data ?? new Uint8Array()).files();
  expect([...files.keys()].sort()).toEqual(["a.txt", "dir/b.txt"]);
  const results = cloudDirectory();
  writeTree(results, { "wynik.txt": "gotowe", "logi/run.log": "ok" });
  const archive = await packBytes(results, { maxBytes: 1_000_000, maxFiles: 10 });
  clouds.windows.on("pobierz", { data: [archive.data], wynik: { plikow: 2, bajtow: 8, pominiete: [] } });
  const target = join(cloudDirectory(), "cel");
  const fetched = await run(env, vmRequest("windows", { op: "download", paths: ["wynik.txt", "logi"], targetDir: target }));
  expect(fetched.code).toBe(0);
  expect(last(clouds.windows)).toEqual({ strefa: "windows", zadanie: SESSION, op: "pobierz", sciezki: ["wynik.txt", "logi"] });
  expect(readFileSync(join(target, "wynik.txt"), "utf8")).toBe("gotowe");
  expect(readFileSync(join(target, "logi", "run.log"), "utf8")).toBe("ok");
  clouds.android.on("pobierz", { wynik: { plikow: 0 } });
  expect(await run(env, vmRequest("android", { op: "download", paths: ["/sdcard/x"], targetDir: target }))).toMatchObject({ code: 1, stderr: "usługa nie przesłała archiwum wyników" });
});

test("ekran zapisuje PNG z ramki dane, a sterowanie VNC i dotyk mają zapis akcji klienta maszyn Danaco", async () => {
  const { env, clouds } = fourClouds();
  const png = samplePng(4, 3);
  clouds.windows.on("ekran", { data: [png], wynik: { bajtow: png.byteLength } });
  const file = join(cloudDirectory(), "zrzuty", "ekran.png");
  const shot = await run(env, vmRequest("windows", { op: "screenshot", targetFile: file }));
  expect(shot.code).toBe(0);
  expect(Buffer.from(readFileSync(file)).equals(Buffer.from(png))).toBe(true);
  expect(last(clouds.windows)).toEqual({ strefa: "windows", zadanie: SESSION, op: "ekran" });
  clouds.android.on("ekran", { wynik: { bajtow: 0 } });
  expect(await run(env, vmRequest("android", { op: "screenshot", targetFile: file }))).toMatchObject({ code: 1, stderr: "usługa nie przesłała obrazu ekranu" });
  const actions = [
    { action: "move", x: 10, y: 20 },
    { action: "click", x: 10, y: 20, button: 1 },
    { action: "click", x: 10, y: 20, button: 3 },
    { action: "type", text: "abc" },
    { action: "paste", text: "wiersz\nwiersz" },
    { action: "key", key: "ctrl-s" },
    { action: "pause", seconds: 0.5 },
  ] as const;
  await run(env, vmRequest("windows", { op: "pointer", actions }));
  expect(last(clouds.windows)).toEqual({ strefa: "windows", zadanie: SESSION, op: "sterowanie", akcje: [{ ruch: [10, 20] }, { klik: [10, 20] }, { prawy: [10, 20] }, { pisz: "abc" }, { wklej: "wiersz\nwiersz" }, { klawisz: "ctrl-s" }, { czekaj: 0.5 }] });
  const gestures = [
    [{ action: "tap", x: 1, y: 2 }, { klik: [1, 2] }],
    [{ action: "swipe", x: 1, y: 2, x2: 3, y2: 4 }, { przesun: { od: [1, 2], do: [3, 4], ms: 300 } }],
    [{ action: "type", text: "tekst" }, { pisz: "tekst" }],
    [{ action: "key", key: "home" }, { klawisz: "home" }],
  ] as const;
  for (const [action, expected] of gestures) {
    await run(env, vmRequest("android", { op: "touch", action }));
    expect(last(clouds.android)).toEqual({ strefa: "android", zadanie: SESSION, op: "sterowanie", akcje: [expected] });
  }
});

test("operacje Androida: instalacja, uruchomienie, drzewo interfejsu i dziennik z buforem awarii", async () => {
  const { env, clouds } = fourClouds();
  clouds.android.on("instaluj", { wynik: { pakiet: "pl.danaco.demo" } });
  expect(JSON.parse((await run(env, vmRequest("android", { op: "install", file: "app.apk" }))).stdout)).toEqual({ pakiet: "pl.danaco.demo" });
  expect(last(clouds.android)).toEqual({ strefa: "android", zadanie: SESSION, op: "instaluj", plik: "app.apk" });
  await run(env, vmRequest("android", { op: "launch", packageName: "pl.danaco.demo", activity: ".Main" }));
  expect(last(clouds.android)).toEqual({ strefa: "android", zadanie: SESSION, op: "uruchom", pakiet: "pl.danaco.demo", aktywnosc: ".Main" });
  clouds.android.on("ui", { wynik: { elementy: [{ tekst: "OK", klikalny: true, srodek: [5, 6] }] } });
  expect(JSON.parse((await run(env, vmRequest("android", { op: "ui" }))).stdout)).toEqual({ elementy: [{ tekst: "OK", klikalny: true, srodek: [5, 6] }] });
  clouds.android.on("dziennik", { wynik: { dziennik: "E/App: błąd\n", awarie: "FATAL EXCEPTION" } });
  const log = await run(env, vmRequest("android", { op: "logcat", packageName: "pl.danaco.demo", lines: null, filter: "*:W" }));
  expect(last(clouds.android)).toEqual({ strefa: "android", zadanie: SESSION, op: "dziennik", pakiet: "pl.danaco.demo", linie: 500, filtr: "*:W" });
  expect(log.stdout).toBe("E/App: błąd\n\n--- bufor awarii ---\nFATAL EXCEPTION");
  clouds.android.on("dziennik", { wynik: { dziennik: "I/x\n", awarie: "" } });
  expect((await run(env, vmRequest("android", { op: "logcat", packageName: "", lines: 20, filter: "" }))).stdout).toBe("I/x\n");
  expect(last(clouds.android)).toMatchObject({ linie: 20, pakiet: "" });
});

test("studio: strefa z profilu (operacja strefy), projekt jako ścieżka na gnieździe uniksowym, stan i koniec bez profilu w strefie sesji", async () => {
  const { env, clouds } = fourClouds();
  const studio = clouds["design-studio"];
  const project = cloudDirectory();
  await run(env, vmRequest("design-studio", { op: "start", queueS: 600, device: "", project }, { profile: "animation" }));
  expect(studio.received.map((item) => item.header)).toEqual([
    { zadanie: SESSION, op: "strefy" },
    { strefa: "design-studio-3d", zadanie: SESSION, op: "start", tryb: "praca", czekaj_s: 600, profil: "animacja", projekt: project },
  ]);
  studio.on("stan", { wynik: { strefa: "design-studio-graphics", gniazda: 2 } });
  await run(env, vmRequest("design-studio", { op: "status" }, { profile: "web" }));
  expect(last(studio)).toEqual({ strefa: "design-studio-graphics", zadanie: SESSION, op: "stan" });
  expect(studio.of("strefy")).toHaveLength(1);
  const own = await run(env, vmRequest("design-studio", { op: "status" }));
  expect(JSON.parse(own.stdout)).toEqual(LISTING["design-studio-3d"]);
  await run(env, vmRequest("design-studio", { op: "stop" }));
  expect(last(studio)).toEqual({ strefa: "design-studio-3d", zadanie: SESSION, op: "koniec", wymus: false, gniazdo: 0 });
  expect(await run(env, vmRequest("design-studio", { op: "preview" }, { profile: "video" }))).toMatchObject({ code: 0 });
  expect(last(studio)).toEqual({ strefa: "design-studio-video", zadanie: SESSION, op: "podglad" });
  expect(await run(env, vmRequest("design-studio", { op: "start", queueS: 1, device: "", project: "" }, { profile: "3d" }))).toMatchObject({ code: 1, stderr: "start sandboxa studia wymaga profile (graphics, web, 3d, animation, video) i project" });
});

test("studio bez sesji zadania: stan zbiorczy stref, a operacja bez profilu i profil nieznany dają odmowę klienta", async () => {
  const { env, clouds } = fourClouds();
  const other = { vmSession: "inna" };
  const merged = JSON.parse((await run(env, vmRequest("design-studio", { op: "status" }, other))).stdout);
  expect(merged).toMatchObject({ strefa: "design-studio", strefy: ["design-studio-graphics", "design-studio-3d", "design-studio-video"], gniazda: 5, wolne_gb: 40 });
  expect(merged.sesje).toEqual([
    { rola: "agent", gniazdo: 1, gotowa: true, strefa: "design-studio-graphics" },
    { zadanie: SESSION, gniazdo: 2, gotowa: true, profil: "3d", strefa: "design-studio-3d" },
  ]);
  expect(merged.kolejka).toEqual([{ rola: "agent", czeka_s: 5, strefa: "design-studio-3d" }]);
  expect(await run(env, vmRequest("design-studio", { op: "preview" }, other))).toMatchObject({ code: 1, stderr: "nie masz otwartego sandboxa studia — start z polami profile i project" });
  expect(await run(env, vmRequest("design-studio", { op: "preview" }, { profile: "nieznany" }))).toMatchObject({ code: 1, stderr: 'nieznany profil studia "nieznany"; profile: grafika, strony, 3d, animacja, wideo' });
  const doubled = { ...LISTING, "design-studio-video": { ...LISTING["design-studio-video"], sesje: [{ zadanie: SESSION }] } };
  clouds["design-studio"].on("strefy", { wynik: doubled });
  expect(await run(env, vmRequest("design-studio", { op: "ui" }))).toMatchObject({ code: 1, stderr: "masz kilka sandboxów studia (design-studio-3d, design-studio-video) — wskaż profile" });
});

test("arkusz: pola odpowiedzi klienta, obraz w katalogu jako studio-arkusz-<id>.png, sam stan bez obrazu i kontrola identyfikatora", async () => {
  const { env, clouds } = fourClouds();
  const studio = clouds["design-studio"];
  const png = samplePng(2, 2);
  const sheet = { arkusz_id: "20261120-101500-abcdef", czas: "10:15", profil: "3d", zrodlo: "scena.blend", ocena: { ostrosc: "ok" }, czas_generowania_s: 1.5, pliki_dodatkowe: ["a.png"], nadmiarowe: 1 };
  studio.on("arkusz", { data: [png], wynik: sheet });
  const directory = join(cloudDirectory(), "arkusze") + "/";
  const saved = await run(env, vmRequest("design-studio", { op: "sheet", targetFile: directory, file: "" }, { profile: "3d" }));
  const answer = JSON.parse(saved.stdout);
  const path = join(directory, "studio-arkusz-20261120-101500-abcdef.png");
  expect(answer).toEqual({ arkusz_id: sheet.arkusz_id, czas: "10:15", profil: "3d", zrodlo: "scena.blend", ocena: { ostrosc: "ok" }, plik: path, czas_generowania_s: 1.5, uzupelnienie: null, pliki_dodatkowe: ["a.png"] });
  expect(existsSync(path)).toBe(true);
  expect(last(studio)).toEqual({ strefa: "design-studio-3d", zadanie: SESSION, op: "arkusz", tylko_stan: false, czekaj_s: 30, profil: "3d", plik: "" });
  const state = await run(env, vmRequest("design-studio", { op: "sheet", targetFile: "", file: "scena.blend" }, { profile: "3d" }));
  expect(JSON.parse(state.stdout)).not.toHaveProperty("plik");
  expect(last(studio)).toMatchObject({ tylko_stan: true, czekaj_s: 90, plik: "scena.blend" });
  await run(env, vmRequest("design-studio", { op: "sheet", targetFile: "", file: "" }, { profile: "3d" }));
  expect(last(studio)).toMatchObject({ tylko_stan: true, czekaj_s: 0 });
  const file = join(cloudDirectory(), "jeden.png");
  expect(JSON.parse((await run(env, vmRequest("design-studio", { op: "sheet", targetFile: file, file: "" }, { profile: "3d" }))).stdout).plik).toBe(file);
  studio.on("arkusz", { wynik: sheet });
  expect(await run(env, vmRequest("design-studio", { op: "sheet", targetFile: file, file: "" }, { profile: "3d" }))).toMatchObject({ code: 1, stderr: "usługa nie przesłała obrazu arkusza" });
  studio.on("arkusz", { wynik: { ...sheet, arkusz_id: "zly" } });
  expect(await run(env, vmRequest("design-studio", { op: "sheet", targetFile: "", file: "" }, { profile: "3d" }))).toMatchObject({ code: 1, stderr: "usługa zwróciła niepoprawny identyfikator arkusza" });
});

test("render: zlecenie z ustawieniami, wykaz i anulowanie we wszystkich strefach studia, odbiór do render-<id>", async () => {
  const { env, clouds } = fourClouds();
  const studio = clouds["design-studio"];
  studio.on("renderuj", { wynik: { id: "0123456789ab", stan: "w kolejce", katalog_wynikow: "/projekt/renders/render-0123456789ab", konto_uslugi: "danaco-vm" } });
  const options = { samples: 64, resolution: "1920x1080", frames: "", format: "png", quality: "", fps: null, crf: 18 };
  const ordered = await run(env, vmRequest("design-studio", { op: "render", render: { mode: "order", path: "scena.blend", options } }, { profile: "3d" }));
  expect(last(studio)).toEqual({ strefa: "design-studio-3d", zadanie: SESSION, op: "renderuj", sciezka: "scena.blend", ustawienia: { probki: 64, rozdzielczosc: "1920x1080", format: "png", crf: 18 } });
  expect(JSON.parse(ordered.stdout)).toEqual({ id: "0123456789ab", stan: "w kolejce", katalog_wynikow: null, dostarczenie: "projekt albo pobranie" });
  expect(ordered.stderr).toContain("render z fetch_id=0123456789ab i target_dir");
  const frames = ["klatki/0001.png", "klatki/0002.png", "klatki/0003.png", "klatki/0004.png"];
  studio.on("render-lista", (header) => ({ wynik: { rendery: header["strefa"] === "design-studio-3d" ? [{ id: "0123456789ab", stan: "gotowe", wyniki: [...frames, "film.mp4"] }] : [] } }));
  const listed = JSON.parse((await run(env, vmRequest("design-studio", { op: "render", render: { mode: "list", all: true } }))).stdout);
  expect(listed).toEqual([{ id: "0123456789ab", stan: "gotowe", wyniki: ["film.mp4"], katalogi_klatek: [{ katalog: "klatki", plikow: 4 }], strefa: "design-studio-3d" }]);
  expect(studio.of("render-lista").map((item) => item.header)).toEqual(["design-studio-graphics", "design-studio-3d", "design-studio-video"].map((strefa) => ({ strefa, zadanie: SESSION, op: "render-lista", wszystkie: true })));
  studio.on("render-anuluj", (header) => (header["strefa"] === "design-studio-video" ? { wynik: { anulowano: true } } : { blad: "nie ma renderu 0123456789ab" }));
  expect(JSON.parse((await run(env, vmRequest("design-studio", { op: "render", render: { mode: "cancel", id: "0123456789ab" } }))).stdout)).toEqual({ anulowano: true });
  const results = cloudDirectory();
  writeTree(results, { "film.mp4": "mp4" });
  const archive = await packBytes(results, { maxBytes: 1000, maxFiles: 5 }, false);
  studio.on("render-pobierz", (header) => (header["strefa"] === "design-studio-3d" ? { data: [archive.data], wynik: { plikow: 1 } } : { blad: "nie ma renderu 0123456789ab w tej strefie" }));
  const target = cloudDirectory();
  const fetched = JSON.parse((await run(env, vmRequest("design-studio", { op: "render", render: { mode: "fetch", id: "0123456789ab", targetDir: target } }))).stdout);
  expect(fetched).toEqual({ render: "0123456789ab", strefa: "design-studio-3d", katalog: join(target, "render-0123456789ab"), plikow: 1, bajtow: 3 });
  expect(readFileSync(join(target, "render-0123456789ab", "film.mp4"), "utf8")).toBe("mp4");
  studio.on("render-pobierz", { blad: "nie ma renderu" });
  expect((await run(env, vmRequest("design-studio", { op: "render", render: { mode: "fetch", id: "0123456789ab", targetDir: target } }))).stderr).toStartWith("nie ma renderu 0123456789ab tego konta w strefach studia");
  expect(await run(env, vmRequest("design-studio", { op: "render", render: { mode: "fetch", id: "zly", targetDir: target } }))).toMatchObject({ code: 1, stderr: "identyfikator renderu: 12 znaków szesnastkowych" });
});

test("zmiana profilu: strefa z profilu docelowego, odmowa brak sesji przetłumaczona na wskazówkę", async () => {
  const { env, clouds } = fourClouds();
  const studio = clouds["design-studio"];
  studio.on("zmien-profil", { wynik: { profil: "animacja" } });
  const changed = await run(env, vmRequest("design-studio", { op: "profile", next: "animation" }, { profile: "3d" }));
  expect(JSON.parse(changed.stdout)).toEqual({ profil: "animacja" });
  expect(last(studio)).toEqual({ strefa: "design-studio-3d", zadanie: SESSION, op: "zmien-profil", profil: "animacja" });
  studio.on("zmien-profil", { blad: "brak Twojej sesji w strefie design-studio-graphics — zacznij od operacji start" });
  const refused = await run(env, vmRequest("design-studio", { op: "profile", next: "web" }, { profile: "3d" }));
  expect(refused.stderr).toBe("profil strony należy do sandboxa design-studio-graphics, w którym nie masz sesji — otwórz go obok bieżącego: start z profile web i project");
  studio.on("zmien-profil", { blad: "inny błąd" });
  expect((await run(env, vmRequest("design-studio", { op: "profile", next: "web" }))).stderr).toBe("inny błąd");
});

test("projekt studia dla punktu tcp jedzie archiwum z polem projekt_archiwum", async () => {
  const directory = cloudDirectory();
  const tokenFile = join(directory, "token");
  await Bun.write(tokenFile, "sekret-testowy\n");
  const server = new CloudServer({ tcp: true }, { token: "sekret-testowy" });
  servers.push(server);
  server.on("strefy", { wynik: LISTING });
  const project = join(directory, "projekt");
  mkdirSync(project);
  writeTree(project, { "scena.blend": "blend" });
  const env = { DANACO_VM_CLOUD_DESIGN_STUDIO_ENDPOINT: server.endpoint, DANACO_VM_CLOUD_TOKEN_FILE: tokenFile };
  const result = await run(env, vmRequest("design-studio", { op: "start", queueS: 60, device: "", project }, { profile: "graphics" }));
  expect(result.code).toBe(0);
  const start = server.of("start")[0];
  expect(start?.header).toEqual({ strefa: "design-studio-graphics", zadanie: SESSION, op: "start", tryb: "praca", czekaj_s: 60, profil: "grafika", projekt: "projekt", projekt_archiwum: true, rozmiar: start?.data?.byteLength });
  expect([...(await new Bun.Archive(start?.data ?? new Uint8Array()).files()).keys()]).toEqual(["scena.blend"]);
  server.on("renderuj", { wynik: { id: "0123456789ab", katalog_wynikow: "/x", konto_uslugi: "u" } });
  const ordered = await run(env, vmRequest("design-studio", { op: "render", render: { mode: "order", path: "scena.blend", options: { samples: null, resolution: "", frames: "", format: "", quality: "", fps: null, crf: null } } }, { profile: "graphics" }));
  expect(JSON.parse(ordered.stdout)).toMatchObject({ katalog_wynikow: null, dostarczenie: "pobranie" });
  expect(server.of("renderuj")[0]?.header["ustawienia"]).toEqual({});
});

test("polecenie, wysyłka, pobranie, ekran i sterowanie mają nagłówek klienta w chmurze każdego z czterech środowisk", async () => {
  const { env, clouds } = fourClouds();
  const source = cloudDirectory();
  writeTree(source, { "x.txt": "x" });
  const results = cloudDirectory();
  writeTree(results, { "y.txt": "y" });
  const archive = await packBytes(results, { maxBytes: 100, maxFiles: 5 });
  const png = samplePng(2, 2);
  for (const pool of POOLS) {
    const server = clouds[pool];
    server.on("pobierz", { data: [archive.data], wynik: { plikow: 1 } }).on("ekran", { data: [png], wynik: { bajtow: png.byteLength } });
    const studio = pool === "design-studio";
    const extra = studio ? { profile: "graphics" } : {};
    const base = { strefa: studio ? "design-studio-graphics" : pool, zadanie: SESSION };
    const cases: [VmRequest["operation"], Record<string, unknown>][] = [
      [{ op: "exec", command: "ls", commandTimeoutS: 30, desktop: false }, { ...base, op: "polecenie", polecenie: "ls", czas_s: 30, pulpit: false }],
      [{ op: "upload", sourceDir: source, replace: false }, { ...base, op: "przeslij", zastap: false }],
      [{ op: "download", paths: ["y.txt"], targetDir: join(cloudDirectory(), pool) }, { ...base, op: "pobierz", sciezki: ["y.txt"] }],
    ];
    if (pool !== "linux") cases.push([{ op: "screenshot", targetFile: join(cloudDirectory(), pool + ".png") }, { ...base, op: "ekran" }]);
    if (pool === "android") cases.push([{ op: "touch", action: { action: "tap", x: 3, y: 4 } }, { ...base, op: "sterowanie", akcje: [{ klik: [3, 4] }] }]);
    else if (pool !== "linux") cases.push([{ op: "pointer", actions: [{ action: "move", x: 1, y: 1 }] }, { ...base, op: "sterowanie", akcje: [{ ruch: [1, 1] }] }]);
    for (const [operation, header] of cases) {
      const result = await run(env, vmRequest(pool, operation, extra));
      expect([pool, operation.op, result.code]).toEqual([pool, operation.op, 0]);
      const { rozmiar: _size, ...sent } = last(server);
      expect([pool, sent]).toEqual([pool, header]);
    }
  }
});
