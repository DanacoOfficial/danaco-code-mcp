// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, beforeEach, expect, test } from "bun:test";
import { existsSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { deflateSync } from "node:zlib";
import { decodePng, diffRasters, encodePng, pngSize, transform } from "../png.ts";
import { createVmHarness, hostPath, samplePng, temporaryDirectory } from "./helpers.ts";
import type { VmHarness } from "./helpers.ts";

let harness: VmHarness;
beforeEach(() => {
  harness = createVmHarness();
});
afterEach(async () => {
  await harness.executor.shutdown();
  harness.cleanup();
});

/** Backend zrzutu zapisujący kolejne obrazy pod ścieżką hosta z żądania. */
function serveScreens(...images: Uint8Array[]): void {
  let index = 0;
  harness.backend.on("screenshot", (request) => {
    writeFileSync(hostPath(request), images[Math.min(index, images.length - 1)] ?? new Uint8Array(0));
    index += 1;
    return {};
  });
}

test("zrzut trafia do katalogu sesji; wynik podaje ścieżkę, wymiary i skrót bez obrazu", async () => {
  serveScreens(samplePng(40, 20));
  const result = await harness.call("VmWindowsScreenshot");
  const path = join(harness.sessionDir, "native", "vm", "screens", "windows-abcd1234-ekran-1.png");
  expect(result.text).toMatch(new RegExp("^zrzut: " + path + " 40x20 [0-9a-f]{12}$"));
  expect(existsSync(path)).toBe(true);
  expect(result.data).toEqual({ path, width: 40, height: 20 });
  expect(result.text.length).toBeLessThan(200);
});

test("diff_since ocenia zmianę ekranu, attach dołącza obraz, region i scale zmniejszają plik", async () => {
  serveScreens(samplePng(40, 20), samplePng(40, 20, { x: 10, y: 5, width: 4, height: 2 }), samplePng(40, 20, { x: 10, y: 5, width: 4, height: 2 }));
  expect((await harness.call("VmWindowsScreenshot", { diff_since: "last" })).text).toEndWith("; brak poprzedniego zrzutu do porównania");
  const changed = await harness.call("VmWindowsScreenshot", { diff_since: "last", attach: true });
  expect(changed.text).toEndWith("; zmiana 1% w 10,5 4x2");
  expect((changed.data as { image: { mimeType: string; base64: string } }).image.mimeType).toBe("image/png");
  expect((await harness.call("VmWindowsScreenshot", { diff_since: "last" })).text).toEndWith("; zmiana 0%");
  const custom = join(temporaryDirectory("danaco-vm-shot-"), "wycinek.png");
  const reduced = await harness.call("VmWindowsScreenshot", { path: custom, region: { x: 8, y: 4, width: 16, height: 8 }, scale: 0.5 });
  expect(reduced.text).toContain(custom + " 8x4 ");
  expect(pngSize(readFileSync(custom))).toEqual({ width: 8, height: 4 });
});

test("zrzut na istniejący plik z path: alarm bez zapisu i bez operacji maszyny, potwierdzenie w intended nadpisuje z migawką dla Undo", async () => {
  serveScreens(samplePng(40, 20));
  const target = join(temporaryDirectory("danaco-vm-shot-"), "grafika.png");
  writeFileSync(target, "grafika projektu");
  const blocked = await harness.call("VmWindowsScreenshot", { path: target });
  expect(blocked.text).toBe("!!! ALARM: zrzut nadpisałby istniejący plik " + target + " (16 B); zapis wstrzymany, nic nie zmieniono.\nKontynuacja: to samo wywołanie z intended: " + JSON.stringify([target]) + " (poprzednia treść trafi do migawki sesji; cofnięcie narzędziem Undo).");
  expect(blocked.isError).toBe(true);
  expect(readFileSync(target, "utf8")).toBe("grafika projektu");
  expect(harness.backend.of("screenshot")).toHaveLength(0);
  const replaced = await harness.call("VmWindowsScreenshot", { path: target, intended: [target] });
  expect(replaced.text).toMatch(new RegExp("^zrzut: " + target + " 40x20 [0-9a-f]{12}; nadpisano \\(op-1, cofnięcie: Undo\\)$"));
  expect(replaced.data).toMatchObject({ path: target, operation: "op-1" });
  expect(pngSize(readFileSync(target))).toEqual({ width: 40, height: 20 });
  const operation = join(harness.sessionDir, "native", "safety", "operations", "op-1");
  const snapshot = readdirSync(operation).find((name) => name.startsWith("before-")) ?? "";
  expect(readFileSync(join(operation, snapshot), "utf8")).toBe("grafika projektu");
  const fresh = join(temporaryDirectory("danaco-vm-shot-"), "nowy.png");
  expect((await harness.call("VmWindowsScreenshot", { path: fresh })).text).toMatch(new RegExp("^zrzut: " + fresh + " 40x20 [0-9a-f]{12}$"));
});

test("zrzut: błąd klienta, brak pliku, nieobsługiwany obraz, limit załącznika, ścieżka chroniona", async () => {
  harness.backend.on("screenshot", { code: 1, stderr: "danaco-vm: brak sesji" });
  expect((await harness.call("VmAndroidScreenshot")).text).toBe("EXIT 1 1.2 s\ndanaco-vm: brak sesji");
  harness.backend.on("screenshot", {});
  expect((await harness.call("VmAndroidScreenshot")).text).toContain("klient nie zapisał pliku");
  serveScreens(new TextEncoder().encode("to nie jest obraz png, tylko tekst"));
  expect((await harness.call("VmAndroidScreenshot", { diff_since: "/nie/ma.png" })).text).toContain(" ? ");
  expect((await harness.call("VmAndroidScreenshot", { scale: 0.5 })).text).toStartWith("ERR unsupported_image");
  expect((await harness.call("VmAndroidScreenshot", { path: "/etc/danaco/secrets/x.png" })).text).toStartWith("ERR protected_path");
  await harness.executor.shutdown();
  harness.cleanup();
  harness = createVmHarness({ env: { DANACO_TOOLS_VM_IMAGE_LIMIT_BYTES: "10" } });
  serveScreens(samplePng(4, 4));
  const big = await harness.call("VmDesignStudioScreenshot", { attach: true, profile: "3d", diff_since: "/nie/ma.png" });
  expect(big.text).toEndWith("; obraz odniesienia nieczytelny; obraz ponad limit załącznika");
  expect(harness.backend.of("screenshot")[0]).toMatchObject({ environment: "design-studio", profile: "3d", operation: { op: "screenshot" } });
});

test("wejście VNC: jedno żądanie z serią akcji, potwierdzenie bez echa, zrzut po serii", async () => {
  serveScreens(samplePng(100, 50));
  const actions = [
    { action: "move", x: 10, y: 20 },
    { action: "click" },
    { action: "click", button: 3 },
    { action: "click", x: 30, y: 40 },
    { action: "type", text: "ala ma kota" },
    { action: "paste", text: "wklejka" },
    { action: "key", key: "Return" },
    { action: "key_combo", keys: ["Ctrl", "s"] },
    { action: "pause", seconds: 0.5 },
  ];
  const result = await harness.call("VmWindowsInput", { actions, screenshot_after: true });
  expect(result.text).toMatch(/^9\/9 akcji\nzrzut: \S+ 100x50 [0-9a-f]{12}$/);
  expect(harness.backend.of("pointer")[0]?.operation.actions).toEqual([
    { action: "move", x: 10, y: 20 },
    { action: "click", x: 10, y: 20, button: 1 },
    { action: "click", x: 10, y: 20, button: 3 },
    { action: "move", x: 30, y: 40 },
    { action: "click", x: 30, y: 40, button: 1 },
    { action: "type", text: "ala ma kota" },
    { action: "paste", text: "wklejka" },
    { action: "key", key: "return" },
    { action: "key", key: "ctrl-s" },
    { action: "pause", seconds: 0.5 },
  ]);
  expect((await harness.call("VmWindowsInput", { actions: [{ action: "click" }] })).text).toBe("ERR invalid_argument: Akcja click wymaga pól x i y albo wcześniejszej akcji move w tej samej serii.");
  expect((await harness.call("VmWindowsInput", { actions: [{ action: "paste", text: "a" }, { action: "paste", text: "b" }] })).text).toStartWith("ERR invalid_argument: Seria akcji może zawierać jedną akcję paste.");
  expect((await harness.call("VmWindowsInput", { actions: [{ action: "type", text: "x".repeat(501) }] })).text).toStartWith("ERR invalid_argument: Akcja type przyjmuje do 500 znaków");
  expect((await harness.call("VmWindowsInput", { actions: [{ action: "type", text: "a\nb" }] })).text).toContain("wyślij akcją paste");
  const zeroPause = await harness.call("VmWindowsInput", { actions: [{ action: "pause", seconds: 0 }] });
  expect(zeroPause.state).toBe("rejected");
  expect(zeroPause.text).toContain("więcej niż 0");
  const oneAxis = "ERR invalid_argument: Akcja click wymaga obu pól x i y albo żadnego z nich.";
  expect((await harness.call("VmWindowsInput", { actions: [{ action: "move", x: 10, y: 10 }, { action: "click", x: 50 }] })).text).toBe(oneAxis);
  expect((await harness.call("VmWindowsInput", { actions: [{ action: "click", y: 5 }] })).text).toBe(oneAxis);
  expect(harness.backend.of("pointer")).toHaveLength(1);
  expect((await harness.call("VmWindowsInput", { actions: [{ action: "move", x: 100, y: 5 }] })).text).toBe("ERR invalid_argument: Akcja move: x=100 poza ekranem 100x50.");
  expect((await harness.call("VmWindowsInput", { actions: [{ action: "pause", seconds: 30 }] })).text).toStartWith("ERR waiting_command: Akcja pause może trwać najwyżej 1 s.");
  expect((await harness.call("VmWindowsInput", { actions: [{ action: "drag", x: 1, y: 1, x2: 2, y2: 2 }] })).state).toBe("rejected");
  expect((await harness.call("VmWindowsInput", { actions: [{ action: "move", x: 1 }] })).text).toStartWith("ERR invalid_argument: Akcja move wymaga pola y");
  expect((await harness.call("VmWindowsInput", { actions: [{ action: "type" }] })).text).toStartWith("ERR invalid_argument: Akcja type wymaga pola text");
  expect((await harness.call("VmWindowsInput", { actions: [{ action: "key_combo" }] })).text).toStartWith("ERR invalid_argument: Akcja key_combo");
  expect((await harness.call("VmWindowsInput", { actions: [] })).state).toBe("rejected");
  harness.backend.on("pointer", { code: 1, stderr: "danaco-vm: brak sesji" });
  expect((await harness.call("VmDesignStudioInput", { actions: [{ action: "click", x: 1, y: 1 }], profile: "web" })).text).toBe("0/1 akcji potwierdzonych\nEXIT 1 1.2 s\ndanaco-vm: brak sesji");
});

test("wejście dotykowe: akcje kolejno, przerwanie na pierwszym błędzie", async () => {
  const actions = [
    { action: "tap", x: 5, y: 6 },
    { action: "swipe", x: 1, y: 2, x2: 3, y2: 4 },
    { action: "drag", x: 1, y: 2, x2: 3, y2: 4 },
    { action: "scroll", x: 100, y: 500, direction: "down", amount: 300 },
    { action: "scroll", x: 100, y: 500, direction: "left" },
    { action: "type", text: "abc" },
    { action: "key", key: "BACK" },
  ];
  expect((await harness.call("VmAndroidInput", { actions })).text).toBe("7/7 akcji");
  expect(harness.backend.of("touch").map((call) => call.operation.action)).toEqual([
    { action: "tap", x: 5, y: 6 },
    { action: "swipe", x: 1, y: 2, x2: 3, y2: 4 },
    { action: "swipe", x: 1, y: 2, x2: 3, y2: 4 },
    { action: "swipe", x: 100, y: 500, x2: 100, y2: 200 },
    { action: "swipe", x: 100, y: 500, x2: 500, y2: 500 },
    { action: "type", text: "abc" },
    { action: "key", key: "BACK" },
  ]);
  expect(harness.backend.requests).toHaveLength(7);
  expect(harness.backend.of("touch")[0]).toMatchObject({ environment: "android", timeoutS: 60 });
  harness.backend.on("touch", (request) => (request.operation.op === "touch" && request.operation.action.action === "type" ? { code: 1, stderr: "danaco-vm: pole nieaktywne" } : {}));
  const failed = await harness.call("VmAndroidInput", { actions: [{ action: "tap", x: 1, y: 1 }, { action: "type", text: "x" }, { action: "key", key: "HOME" }] });
  expect(failed.text).toBe("1/3 akcji; błąd w akcji 2 (type)\nEXIT 1 1.2 s\ndanaco-vm: pole nieaktywne");
  expect(harness.backend.of("touch")).toHaveLength(9);
  expect((await harness.call("VmAndroidInput", { actions: [{ action: "move", x: 1, y: 1 }] })).state).toBe("rejected");
});

/** Obraz PNG złożony ręcznie z wierszy o podanych filtrach i liczbie kanałów. */
function filteredPng(width: number, colorType: number, rows: number[][]): Uint8Array {
  const template = Buffer.from(encodePng({ width, height: rows.length, pixels: new Uint8Array(width * rows.length * 4) }));
  const raw = deflateSync(Buffer.from(rows.flat()));
  const head = Buffer.from(template.subarray(0, 33));
  head[25] = colorType;
  const length = Buffer.alloc(4);
  length.writeUInt32BE(raw.length);
  return Buffer.concat([head, length, Buffer.from("IDAT"), raw, Buffer.alloc(4), template.subarray(template.length - 12)]);
}

test("PNG: filtry wierszy, warianty barwne, kodowanie, wycinek i różnica", () => {
  const rgb = decodePng(filteredPng(2, 2, [[1, 10, 20, 30, 1, 1, 1], [2, 5, 5, 5, 5, 5, 5], [3, 2, 2, 2, 2, 2, 2], [4, 1, 1, 1, 1, 1, 1]]));
  expect(rgb?.height).toBe(4);
  expect([...(rgb?.pixels.subarray(0, 8) ?? [])]).toEqual([10, 20, 30, 255, 11, 21, 31, 255]);
  expect([...(rgb?.pixels.subarray(8, 16) ?? [])]).toEqual([15, 25, 35, 255, 16, 26, 36, 255]);
  const gray = decodePng(filteredPng(2, 0, [[0, 7, 9]]));
  expect([...(gray?.pixels ?? [])]).toEqual([7, 7, 7, 255, 9, 9, 9, 255]);
  const grayAlpha = decodePng(filteredPng(1, 4, [[0, 7, 100]]));
  expect([...(grayAlpha?.pixels ?? [])]).toEqual([7, 7, 7, 100]);
  expect(decodePng(filteredPng(2, 3, [[0, 1, 2]]))).toBeNull();
  expect(decodePng(new Uint8Array(40))).toBeNull();
  expect(decodePng(samplePng(4, 4).subarray(0, 50))).toBeNull();
  expect(decodePng(filteredPng(4, 6, [[0, 1]]))).toBeNull();
  const raster = decodePng(samplePng(6, 4, { x: 1, y: 1, width: 2, height: 2 }));
  expect(raster).not.toBeNull();
  if (raster === null) return;
  expect(decodePng(encodePng(raster))?.pixels).toEqual(raster.pixels);
  const cut = transform(raster, { x: 1, y: 1, width: 50, height: 50 }, 1);
  expect([cut.width, cut.height]).toEqual([5, 3]);
  expect([...cut.pixels.subarray(0, 4)]).toEqual([200, 0, 0, 255]);
  expect(diffRasters(raster, cut)).toEqual({ percent: 100, box: { x: 0, y: 0, width: 5, height: 3 } });
  expect(diffRasters(raster, raster)).toEqual({ percent: 0, box: null });
});

test("zrzut z region i scale zachowuje rozdzielczość pełnego ekranu i poprzedni obraz odniesienia", async () => {
  serveScreens(samplePng(100, 50), samplePng(100, 50), samplePng(100, 50));
  await harness.call("VmWindowsScreenshot");
  expect((await harness.call("VmWindowsScreenshot", { scale: 0.5, region: { x: 0, y: 0, width: 40, height: 20 } })).text).toContain(" 20x10 ");
  expect((await harness.call("VmWindowsInput", { actions: [{ action: "move", x: 99, y: 49 }] })).text).toBe("1/1 akcji");
  expect((await harness.call("VmWindowsInput", { actions: [{ action: "move", x: 100, y: 5 }] })).text).toBe("ERR invalid_argument: Akcja move: x=100 poza ekranem 100x50.");
  expect((await harness.call("VmWindowsScreenshot", { diff_since: "last" })).text).toEndWith("; zmiana 0%");
});

test("schemat akcji zawiera wyłącznie pola używane w puli, a start sandboxa wymaga profilu i projektu", () => {
  const schema = (name: string): { properties: Record<string, { items?: { properties?: Record<string, unknown> }; description?: string }>; required?: string[] } => harness.registry.get(name)?.inputSchema as never;
  expect(Object.keys(schema("VmWindowsInput").properties["actions"]?.items?.properties ?? {})).toEqual(["action", "x", "y", "button", "text", "key", "keys", "seconds"]);
  expect(Object.keys(schema("VmDesignStudioInput").properties["actions"]?.items?.properties ?? {})).toEqual(["action", "x", "y", "button", "text", "key", "keys", "seconds"]);
  expect(Object.keys(schema("VmAndroidInput").properties["actions"]?.items?.properties ?? {})).toEqual(["action", "x", "y", "x2", "y2", "text", "key", "direction", "amount"]);
  expect(schema("VmDesignStudioStart").required).toEqual(["profile", "project"]);
  expect(schema("VmLinuxStart").required).toBeUndefined();
  expect(schema("VmAndroidGet").properties["paths"]?.description).toContain("plików urządzenia");
  expect(schema("VmLinuxGet").properties["paths"]?.description).toContain("względne wobec katalogu pracy maszyny");
  expect(schema("VmLinuxStart").properties["ttl_min"]?.description).toContain("DANACO_TOOLS_VM_MAX_TTL_MIN");
});
