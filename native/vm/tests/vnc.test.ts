// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, describe, expect, test } from "bun:test";
import { systemClock } from "../../core/index.ts";
import { ManualClock } from "../../core/testing.ts";
import { encryptBlock, vncAuthResponse } from "../local/cipher.ts";
import { charKeysym, keyCombination, textKeysyms } from "../local/keysyms.ts";
import { keyEvent, PIXEL_FORMAT, pointerEvent, setEncodings, setPixelFormat, updateRequest } from "../local/rfb.ts";
import { readVncSettings, VNC, vncInput, vncScreenshot } from "../local/vnc.ts";
import type { VncSettings, VncTarget } from "../local/vnc.ts";
import { decodePng } from "../png.ts";
import type { PointerAction } from "../requests.ts";
import { samplePixel, VncServer } from "./vnc-server.ts";
import type { VncServerOptions } from "./vnc-server.ts";

const servers: VncServer[] = [];
afterEach(() => {
  for (const server of servers.splice(0)) server.stop();
});

function serve(options: VncServerOptions = {}): VncServer {
  const server = new VncServer(options);
  servers.push(server);
  return server;
}

function targetOf(server: VncServer, overrides: Partial<VncTarget> = {}): VncTarget {
  return { host: "127.0.0.1", port: server.port, password: "", timeoutMs: 5000, clock: systemClock, signal: new AbortController().signal, ...overrides };
}

function settingsWith(values: Record<string, string>): VncSettings {
  return readVncSettings(Object.fromEntries(Object.entries(values).map(([name, value]) => ["DANACO_VM_LOCAL_VNC_" + name, value])));
}

async function until(check: () => boolean): Promise<void> {
  for (let attempt = 0; attempt < 400 && !check(); attempt += 1) await Bun.sleep(5);
  expect(check()).toBe(true);
}

/** Zrzut udany: PNG o wymiarach ekranu, którego piksele odpowiadają funkcji `expected`. */
async function expectImage(target: VncTarget, width: number, height: number, expected: (x: number, y: number) => [number, number, number]): Promise<void> {
  const capture = await vncScreenshot(target);
  if (!capture.ok) throw new Error(capture.reason);
  expect([capture.width, capture.height]).toEqual([width, height]);
  const raster = decodePng(capture.png);
  expect(raster === null ? null : [raster.width, raster.height]).toEqual([width, height]);
  for (let y = 0; y < height; y += 1) {
    for (let x = 0; x < width; x += 1) {
      const offset = (y * width + x) * 4;
      expect([...(raster?.pixels.subarray(offset, offset + 4) ?? [])]).toEqual([...expected(x, y), 255]);
    }
  }
}

function hex(bytes: Uint8Array): string {
  return Buffer.from(bytes).toString("hex");
}

describe("uwierzytelnienie VNC (DES)", () => {
  test("blok DES zgodny z wektorami FIPS i odpowiedź VNC z odwróconymi bitami klucza", () => {
    expect(hex(encryptBlock(Buffer.from("133457799bbcdff1", "hex"), Buffer.from("0123456789abcdef", "hex")))).toBe("85e813540f0ab405");
    expect(hex(encryptBlock(Buffer.from("0e329232ea6d0d73", "hex"), Buffer.from("8787878787878787", "hex")))).toBe("0000000000000000");
    expect(hex(vncAuthResponse("haslo", Buffer.from("00112233445566778899aabbccddeeff", "hex")))).toBe("fd034746526a19a0d8e28be658f17b51");
    expect(hex(vncAuthResponse("haslo-dluzsze", new Uint8Array(16)))).toBe(hex(vncAuthResponse("haslo-dl", new Uint8Array(16))));
  });

  test("zła długość klucza, bloku albo wyzwania jest odrzucana", () => {
    expect(() => encryptBlock(new Uint8Array(7), new Uint8Array(8))).toThrow("DES: klucz i blok mają po 8 bajtów");
    expect(() => vncAuthResponse("x", new Uint8Array(8))).toThrow("VNC: wyzwanie ma 16 bajtów");
  });
});

describe("keysymy", () => {
  test("znaki Latin-1 wprost, polskie litery jako keysym Unicode, znaki sterujące bez keysymu", () => {
    expect([..."aZ ~ó"].map((char) => charKeysym(char.codePointAt(0) ?? 0))).toEqual([0x61, 0x5a, 0x20, 0x7e, 0xf3]);
    expect([..."ąćęłńśźżĄĆĘŁŃÓŚŹŻ"].map((char) => charKeysym(char.codePointAt(0) ?? 0))).toEqual([
      0x1000105, 0x1000107, 0x1000119, 0x1000142, 0x1000144, 0x100015b, 0x100017a, 0x100017c, 0x1000104, 0x1000106, 0x1000118, 0x1000141, 0x1000143, 0xd3, 0x100015a, 0x1000179, 0x100017b,
    ]);
    expect(charKeysym(0x1f600)).toBe(0x101f600);
    expect([0x0a, 0x7f, 0x85, 0xd800].map(charKeysym)).toEqual([null, null, null, null]);
  });

  test("wklejany tekst zamienia końce wierszy na Return i tabulator na Tab", () => {
    expect(textKeysyms("a\r\nb\tc\rd\n", true)).toEqual({ keysyms: [0x61, 0xff0d, 0x62, 0xff09, 0x63, 0xff0d, 0x64, 0xff0d] });
    expect(textKeysyms("a\nb", false)).toEqual({ invalid: 0x0a });
    expect(textKeysyms("a\u0007", true)).toEqual({ invalid: 0x07 });
  });

  test("kombinacje z członami łączonymi '-' i '+', nazwy vncdotool i X11, klawisze funkcyjne i numeryczne", () => {
    expect(keyCombination("ctrl-alt-del", 4)).toEqual([0xffe3, 0xffe9, 0xffff]);
    expect(keyCombination("ctrl+shift+t", 4)).toEqual([0xffe3, 0xffe1, 0x74]);
    expect(keyCombination("super+e", 4)).toEqual([0xffeb, 0x65]);
    expect(keyCombination("alt-f4", 4)).toEqual([0xffe9, 0xffc1]);
    expect(keyCombination("Return", 4)).toEqual([0xff0d]);
    expect(keyCombination("page_down", 4)).toEqual([0xff56]);
    expect(keyCombination("f12", 4)).toEqual([0xffc9]);
    expect(keyCombination("kp5", 4)).toEqual([0xffb5]);
    expect(keyCombination("-", 4)).toEqual([0x2d]);
    expect(keyCombination("ctrl-ą", 4)).toEqual([0xffe3, 0x1000105]);
    expect(keyCombination("ctrl-", 4)).toBeNull();
    expect(keyCombination("ctrl-nieznany", 4)).toBeNull();
    expect(keyCombination("f36", 4)).toBeNull();
    expect(keyCombination("a-b-c-d-e", 4)).toBeNull();
  });
});

describe("komunikaty klienta RFB", () => {
  test("bajty KeyEvent, PointerEvent, FramebufferUpdateRequest, SetEncodings i SetPixelFormat", () => {
    expect([...keyEvent(true, 0xff0d)]).toEqual([4, 1, 0, 0, 0, 0, 0xff, 0x0d]);
    expect([...keyEvent(false, 0x1000105)]).toEqual([4, 0, 0, 0, 1, 0, 1, 5]);
    expect([...pointerEvent(4, 300, 20)]).toEqual([5, 4, 1, 44, 0, 20]);
    expect([...updateRequest(false, 0, 0, 1920, 1080)]).toEqual([3, 0, 0, 0, 0, 0, 7, 128, 4, 56]);
    expect([...setEncodings([0, 1, -223])]).toEqual([2, 0, 0, 3, 0, 0, 0, 0, 0, 0, 0, 1, 255, 255, 255, 33]);
    expect([...setPixelFormat()]).toEqual([0, 0, 0, 0, ...PIXEL_FORMAT]);
  });
});

describe("zrzut ekranu", () => {
  test("RFB 3.8 bez hasła: uzgodnienie, format pikseli 32 bpp, kodowania i zapis PNG zgodny z ekranem", async () => {
    const server = serve();
    await expectImage(targetOf(server), 8, 6, samplePixel);
    expect(server.of("version")).toEqual([{ type: "version", text: "RFB 003.008\n" }]);
    expect(server.of("security")).toEqual([{ type: "security", value: 1 }]);
    expect(server.of("init")).toEqual([{ type: "init", shared: 1 }]);
    expect(server.of("pixel-format")).toEqual([{ type: "pixel-format", bytes: [...PIXEL_FORMAT] }]);
    expect(server.of("encodings")).toEqual([{ type: "encodings", list: [0, 1, -223] }]);
    expect(server.of("request")).toEqual([{ type: "request", incremental: 0, x: 0, y: 0, width: 8, height: 6 }]);
  });

  test("RFB 3.3 i 3.7 z uwierzytelnieniem VNC przy poprawnym haśle", async () => {
    for (const greeting of ["RFB 003.003\n", "RFB 003.007\n"]) {
      const server = serve({ greeting, security: [2], password: "tajne-haslo" });
      await expectImage(targetOf(server, { password: "tajne-haslo" }), 8, 6, samplePixel);
      expect(server.of("version")[0]?.text).toBe(greeting);
      expect(server.of("auth")).toEqual([{ type: "auth", ok: true }]);
    }
  });

  test("serwer oferujący None i VNC Authentication dostaje wybór None", async () => {
    const server = serve({ security: [2, 1] });
    await expectImage(targetOf(server, { password: "niepotrzebne" }), 8, 6, samplePixel);
    expect(server.of("security")).toEqual([{ type: "security", value: 1 }]);
  });

  test("RFB 3.7 bez hasła i wersje serwera spoza 3.3, 3.7 i 3.8 dostają odpowiedź najbliższej obsługiwanej", async () => {
    const answers: string[] = [];
    for (const greeting of ["RFB 003.007\n", "RFB 003.889\n", "RFB 004.001\n", "RFB 003.005\n"]) {
      const server = serve({ greeting, security: [1] });
      await expectImage(targetOf(server), 8, 6, samplePixel);
      answers.push(server.of("version")[0]?.text ?? "");
    }
    expect(answers).toEqual(["RFB 003.007\n", "RFB 003.008\n", "RFB 003.008\n", "RFB 003.003\n"]);
  });

  test("złe hasło: powód od serwera 3.8, a dla 3.3 opis zastępczy", async () => {
    const modern = serve({ security: [2], password: "dobre" });
    expect(await vncScreenshot(targetOf(modern, { password: "zle" }))).toEqual({ ok: false, reason: "zrzut ekranu nie powiódł się: uwierzytelnienie VNC odrzucone: Authentication failure" });
    expect(modern.of("auth")).toEqual([{ type: "auth", ok: false }]);
    const legacy = serve({ greeting: "RFB 003.003\n", security: [2], password: "dobre" });
    expect(await vncScreenshot(targetOf(legacy, { password: "zle" }))).toEqual({ ok: false, reason: "zrzut ekranu nie powiódł się: uwierzytelnienie VNC odrzucone (złe hasło)" });
  });

  test("odmowa serwera, nieobsługiwane zabezpieczenie i powitanie spoza RFB", async () => {
    const results = [
      await vncScreenshot(targetOf(serve({ security: [] }))),
      await vncScreenshot(targetOf(serve({ greeting: "RFB 003.003\n", security: [] }))),
      await vncScreenshot(targetOf(serve({ security: [16, 19] }))),
      await vncScreenshot(targetOf(serve({ greeting: "RFB 003.003\n", security: [16] }))),
      await vncScreenshot(targetOf(serve({ greeting: "HTTP/1.1 400" }))),
      await vncScreenshot(targetOf(serve({ greeting: "RFB 002.000\n" }))),
    ];
    expect(results.map((result) => (result.ok ? "" : result.reason))).toEqual([
      "zrzut ekranu nie powiódł się: serwer odrzucił połączenie: odmowa testowa",
      "zrzut ekranu nie powiódł się: serwer odrzucił połączenie: odmowa testowa",
      "zrzut ekranu nie powiódł się: brak obsługiwanego zabezpieczenia (serwer: 16, 19; klient: 1 None, 2 VNC Authentication)",
      "zrzut ekranu nie powiódł się: brak obsługiwanego zabezpieczenia (serwer: 16; klient: 1 None, 2 VNC Authentication)",
      'zrzut ekranu nie powiódł się: serwer nie przedstawił się protokołem RFB ("HTTP/1.1 400")',
      "zrzut ekranu nie powiódł się: nieobsługiwana wersja RFB 2.0",
    ]);
  });

  test("aktualizacja częściowa wymusza kolejne żądanie, CopyRect kopiuje piksele, dzwonek, paleta i schowek są pomijane", async () => {
    const split = serve({ mode: "split", noise: true });
    await expectImage(targetOf(split), 8, 6, samplePixel);
    expect(split.of("request")).toHaveLength(2);
    const copy = serve({ mode: "copy" });
    await expectImage(targetOf(copy), 8, 6, (x, y) => samplePixel(x, y % 3));
  });

  test("DesktopSize zmienia rozmiar ekranu i daje zrzut w nowym rozmiarze", async () => {
    const server = serve({ mode: "resize" });
    await expectImage(targetOf(server), 10, 7, samplePixel);
    expect(server.of("request").map((request) => [request.width, request.height])).toEqual([
      [8, 6],
      [10, 7],
    ]);
  });

  test("nieobsługiwane kodowanie, nieznany komunikat serwera i ekran ponad limit przerywają zrzut", async () => {
    expect(await vncScreenshot(targetOf(serve({ mode: "hextile" })))).toEqual({ ok: false, reason: "zrzut ekranu nie powiódł się: nieobsługiwane kodowanie prostokąta: 5" });
    expect(await vncScreenshot(targetOf(serve({ unknownMessage: true })))).toEqual({ ok: false, reason: "zrzut ekranu nie powiódł się: nieobsługiwany komunikat serwera: 9" });
    const settings = settingsWith({ SCREEN_SIDE_MAX: "4" });
    expect(await vncScreenshot(targetOf(serve(), { settings }))).toEqual({ ok: false, reason: "zrzut ekranu nie powiódł się: ekran 8x6 przekracza limit 4 px boku" });
  });

  test("limit czasu z zegara wykonawcy kończy zrzut przy milczącym serwerze i zamyka połączenie", async () => {
    const server = serve({ greeting: null });
    const clock = new ManualClock();
    const pending = vncScreenshot(targetOf(server, { clock, timeoutMs: 2000 }));
    await server.connected();
    clock.advance(1999);
    clock.advance(1);
    expect(await pending).toEqual({ ok: false, reason: "zrzut ekranu nie powiódł się: przekroczony czas (2.0 s)" });
    await until(() => server.closed === 1);
    expect(clock.pending).toBe(0);
  });

  test("brak serwera na porcie daje powód z adresem", async () => {
    const free = serve();
    const port = free.port;
    free.stop();
    const result = await vncScreenshot({ ...targetOf(free), port });
    expect(result.ok).toBe(false);
    expect(result.ok ? "" : result.reason).toMatch(new RegExp("^zrzut ekranu nie powiódł się: brak połączenia z 127\\.0\\.0\\.1:" + port + " \\(.+\\)$"));
  });

  test("ustawienie SHARED=nie wysyła ClientInit bez współdzielenia, a nazwa ekranu ponad limit nie psuje uzgodnienia", async () => {
    const server = serve({ name: "x".repeat(500) });
    await expectImage(targetOf(server, { settings: settingsWith({ SHARED: "nie", SERVER_TEXT_MAX_BYTES: "10" }) }), 8, 6, samplePixel);
    expect(server.of("init")).toEqual([{ type: "init", shared: 0 }]);
  });
});

describe("wejście", () => {
  test("ruch, kliknięcia lewym i prawym, pisanie po polsku, klawisze i wklejenie; serwer potwierdza żądaniem 1x1", async () => {
    const server = serve({ security: [2], password: "pw" });
    const actions: PointerAction[] = [
      { action: "move", x: 300, y: 20 },
      { action: "click", x: 300, y: 20, button: 1 },
      { action: "click", x: 5, y: 6, button: 3 },
      { action: "type", text: "zażółć Ó" },
      { action: "key", key: "ctrl-alt-del" },
      { action: "key", key: "ctrl+s" },
      { action: "paste", text: "a\nb" },
    ];
    expect(await vncInput(targetOf(server, { password: "pw" }), actions)).toEqual({ ok: true, done: 7 });
    expect(server.of("pointer").map((event) => event.bytes)).toEqual([
      [5, 0, 1, 44, 0, 20],
      [5, 1, 1, 44, 0, 20],
      [5, 0, 1, 44, 0, 20],
      [5, 4, 0, 5, 0, 6],
      [5, 0, 0, 5, 0, 6],
    ]);
    const keys = server.of("key").map((event) => (event.down === 1 ? "+" : "-") + event.keysym.toString(16));
    expect(keys.slice(0, 16)).toEqual(["+7a", "-7a", "+61", "-61", "+100017c", "-100017c", "+f3", "-f3", "+1000142", "-1000142", "+1000107", "-1000107", "+20", "-20", "+d3", "-d3"]);
    expect(keys.slice(16)).toEqual(["+ffe3", "+ffe9", "+ffff", "-ffff", "-ffe9", "-ffe3", "+ffe3", "+73", "-73", "-ffe3", "+61", "-61", "+ff0d", "-ff0d", "+62", "-62"]);
    expect(server.of("key")[0]?.bytes).toEqual([4, 1, 0, 0, 0, 0, 0, 0x7a]);
    expect(server.of("request")).toEqual([{ type: "request", incremental: 0, x: 0, y: 0, width: 1, height: 1 }]);
  });

  test("błędne akcje są odrzucane przed połączeniem tekstami brokera", async () => {
    const server = serve();
    const target = targetOf(server);
    const cases: Array<[readonly PointerAction[], string]> = [
      [[], "podaj od 1 do 100 akcji"],
      [Array.from({ length: 101 }, () => ({ action: "move", x: 1, y: 1 }) as PointerAction), "podaj od 1 do 100 akcji"],
      [[{ action: "move", x: -1, y: 0 }], "współrzędne podaje się jako [x, y] w pikselach ekranu"],
      [[{ action: "click", x: 8193, y: 0, button: 1 }], "współrzędne podaje się jako [x, y] w pikselach ekranu"],
      [[{ action: "click", x: 1, y: 1, button: 2 as 1 }], "nieznany przycisk myszy: 2 (1 albo 3)"],
      [[{ action: "type", text: "a\tb" }], "pisz: tekst od 1 do 500 znaków, bez znaków sterujących"],
      [[{ action: "type", text: "" }], "pisz: tekst od 1 do 500 znaków, bez znaków sterujących"],
      [[{ action: "paste", text: "" }], "wklej: tekst od 1 do 20000 znaków"],
      [[{ action: "paste", text: "a\u0007" }], "wklej: znak sterujący U+0007 bez odpowiednika klawisza"],
      [
        [
          { action: "paste", text: "a" },
          { action: "paste", text: "b" },
        ],
        "jedna akcja wklej na wywołanie",
      ],
      [[{ action: "key", key: "ctrl-nieznany" }], "niedozwolony klawisz: 'ctrl-nieznany' (np. enter, tab, esc, ctrl-a, alt-f4)"],
      [[{ action: "pause", seconds: 0 }], "czekaj: od 0 do 30 sekund"],
      [[{ action: "pause", seconds: 31 }], "czekaj: od 0 do 30 sekund"],
      [[{ action: "scroll" } as unknown as PointerAction], "nieznana akcja sterowania: scroll"],
    ];
    for (const [actions, reason] of cases) expect(await vncInput(target, actions)).toEqual({ ok: false, done: 0, reason });
    expect(server.connections).toBe(0);
  });

  test("limity akcji pochodzą z ustawień DANACO_VM_LOCAL_VNC_*", async () => {
    expect(readVncSettings({})).toEqual({ ...VNC });
    const settings = settingsWith({ MAX_ACTIONS: "1", TYPE_MAX_CHARS: "3", PAUSE_MAX_S: "2", KEY_PARTS_MAX: "1", COORDINATE_MAX: "100" });
    const target = targetOf(serve(), { settings });
    const reasons = await Promise.all([
      vncInput(target, [
        { action: "move", x: 1, y: 1 },
        { action: "move", x: 2, y: 2 },
      ]),
      vncInput(target, [{ action: "type", text: "abcd" }]),
      vncInput(target, [{ action: "pause", seconds: 3 }]),
      vncInput(target, [{ action: "key", key: "ctrl-a" }]),
      vncInput(target, [{ action: "move", x: 101, y: 1 }]),
    ]);
    expect(reasons.map((result) => (result.ok ? "" : result.reason))).toEqual([
      "podaj od 1 do 1 akcji",
      "pisz: tekst od 1 do 3 znaków, bez znaków sterujących",
      "czekaj: od 0 do 2 sekund",
      "niedozwolony klawisz: 'ctrl-a' (np. enter, tab, esc, ctrl-a, alt-f4)",
      "współrzędne podaje się jako [x, y] w pikselach ekranu",
    ]);
  });

  test("pauza odmierzana zegarem wykonawcy wstrzymuje kolejne akcje", async () => {
    const server = serve();
    const clock = new ManualClock();
    const pending = vncInput(targetOf(server, { clock, timeoutMs: 60_000 }), [
      { action: "move", x: 1, y: 2 },
      { action: "pause", seconds: 5 },
      { action: "click", x: 3, y: 4, button: 1 },
    ]);
    await until(() => clock.pending === 2 && server.of("pointer").length === 1);
    clock.advance(4999);
    await Bun.sleep(10);
    expect(server.of("pointer")).toHaveLength(1);
    clock.advance(1);
    expect(await pending).toEqual({ ok: true, done: 3 });
    expect(server.of("pointer").map((event) => [event.mask, event.x, event.y])).toEqual([
      [0, 1, 2],
      [1, 3, 4],
      [0, 3, 4],
    ]);
  });

  test("przerwanie sygnałem w trakcie pauzy i sygnał przerwany przed startem", async () => {
    const server = serve();
    const clock = new ManualClock();
    const controller = new AbortController();
    const pending = vncInput(targetOf(server, { clock, signal: controller.signal }), [
      { action: "move", x: 1, y: 2 },
      { action: "pause", seconds: 5 },
      { action: "click", x: 3, y: 4, button: 1 },
    ]);
    await until(() => clock.pending === 2);
    controller.abort();
    expect(await pending).toEqual({ ok: false, done: 1, reason: "sterowanie nie powiodło się: przerwane" });
    const idle = serve();
    const aborted = new AbortController();
    aborted.abort();
    expect(await vncInput(targetOf(idle, { signal: aborted.signal }), [{ action: "move", x: 1, y: 1 }])).toEqual({ ok: false, done: 0, reason: "sterowanie nie powiodło się: przerwane" });
    expect(idle.connections).toBe(0);
  });

  test("seria kończy się na pierwszym błędzie: po zamknięciu połączenia przez serwer kolejne akcje nie są wysyłane", async () => {
    const server = serve({ closeOnPointer: true });
    const clock = new ManualClock();
    const pending = vncInput(targetOf(server, { clock, timeoutMs: 60_000 }), [
      { action: "move", x: 1, y: 2 },
      { action: "pause", seconds: 1 },
      { action: "click", x: 3, y: 4, button: 1 },
    ]);
    await until(() => server.closed === 1);
    await Bun.sleep(30);
    clock.advance(1000);
    expect(await pending).toEqual({ ok: false, done: 2, reason: "sterowanie nie powiodło się: serwer zamknął połączenie" });
    expect(server.of("pointer")).toHaveLength(1);
  });

  test("limit czasu przerywa serię i podaje liczbę wykonanych akcji", async () => {
    const server = serve();
    const clock = new ManualClock();
    const pending = vncInput(targetOf(server, { clock, timeoutMs: 3000 }), [
      { action: "move", x: 1, y: 2 },
      { action: "pause", seconds: 10 },
    ]);
    await until(() => clock.pending === 2);
    clock.advance(3000);
    expect(await pending).toEqual({ ok: false, done: 1, reason: "sterowanie nie powiodło się: przekroczony czas (3.0 s)" });
  });
});
