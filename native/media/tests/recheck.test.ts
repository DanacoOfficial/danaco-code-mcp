// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterAll, afterEach, expect, test } from "bun:test";
import { existsSync, readFileSync, readdirSync, rmSync } from "node:fs";
import { join } from "node:path";
import { inflateSync } from "node:zlib";
import { ToolError } from "../../core/index.ts";
import { temporarySession } from "../../core/testing.ts";
import { InProcessBackends, sharedBackends } from "../backends/index.ts";
import { PdfiumPdf } from "../backends/pdf.ts";
import { encodePng } from "../png.ts";
import { readMediaSettings } from "../settings.ts";
import { encodeBmp } from "../sniff.ts";
import { fileDamage, imageDamage } from "../validate.ts";
import { FIXTURES, assetsReady, mediaHarness, stubBackends } from "./helpers.ts";
import type { MediaHarness } from "./helpers.ts";

/** Testy modułów rzeczywistych wymagają katalogu zasobów przygotowanego poleceniem `assets/prepare.ts`. */
const real = test.skipIf(!assetsReady());
const TIMEOUT = 120_000;
/** Próg przerwy pętli zdarzeń w milisekundach. */
const GAP_LIMIT_MS = 50;
const PNG = join(FIXTURES, "tekst.png");
const MP4 = join(FIXTURES, "film.mp4");
const backends = sharedBackends(readMediaSettings(process.env));
const scratch = temporarySession("danaco-media-recheck-");
let harness: MediaHarness | null = null;

function start(options: Parameters<typeof mediaHarness>[0] = {}): MediaHarness {
  harness = mediaHarness(options);
  return harness;
}

afterEach(async () => {
  await harness?.close();
  harness = null;
});

afterAll(async () => {
  await backends.close();
  rmSync(scratch, { recursive: true, force: true });
});

/** Strona wzorcowa A4: 69 wierszy tekstu krojem 9 pt, po około 110 znaków. */
function densePdf(pages = 1): Uint8Array {
  const words = "Faktura numer 2026 kwota netto brutto podatek termin platnosci odbiorca sprzedawca adres ulica miasto kod pocztowy rachunek bankowy pozycja ilosc cena wartosc razem uwagi".split(" ");
  const lines: string[] = [];
  let count = 0;
  for (let row = 0; row < 69; row += 1) {
    let line = "";
    while (line.length < 110) {
      line += words[(count * 7 + row) % words.length] + " ";
      count += 1;
    }
    lines.push(line.trim());
  }
  const content = "BT /F1 9 Tf 36 800 Td 11 TL " + lines.map((line) => "(" + line + ") Tj T*").join(" ") + " ET";
  const font = 3 + pages * 2;
  const bodies = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [" + Array.from({ length: pages }, (_unused, index) => 3 + index * 2 + " 0 R").join(" ") + "] /Count " + pages + " >>"];
  for (let index = 0; index < pages; index += 1) {
    bodies.push("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents " + (4 + index * 2) + " 0 R /Resources << /Font << /F1 " + font + " 0 R >> >> >>");
    bodies.push("<< /Length " + content.length + " >>\nstream\n" + content + "\nendstream");
  }
  bodies.push("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>");
  let text = "%PDF-1.4\n";
  const offsets = bodies.map((body, index) => {
    const offset = text.length;
    text += index + 1 + " 0 obj\n" + body + "\nendobj\n";
    return offset;
  });
  const startAt = text.length;
  text += "xref\n0 " + (bodies.length + 1) + "\n0000000000 65535 f \n" + offsets.map((offset) => String(offset).padStart(10, "0") + " 00000 n \n").join("") + "trailer\n<< /Size " + (bodies.length + 1) + " /Root 1 0 R >>\nstartxref\n" + startAt + "\n%%EOF\n";
  return new TextEncoder().encode(text);
}

/** Licznik w procesie: najdłuższa przerwa między kolejnymi obiegami pętli zdarzeń. */
function loopMeter(): { stop: () => number } {
  let longest = 0;
  let last = performance.now();
  let running = true;
  const tick = (): void => {
    const now = performance.now();
    longest = Math.max(longest, now - last);
    last = now;
    if (running) setImmediate(tick);
  };
  setImmediate(tick);
  return {
    stop: () => {
      running = false;
      return Math.max(longest, performance.now() - last);
    },
  };
}

/** Pliki pochodne programu w katalogu sesji, w podanym obszarze. */
function derived(h: MediaHarness, area: string): string[] {
  const root = join(h.sessionDir, "native", "media", area);
  return existsSync(root) ? readdirSync(root, { recursive: true, withFileTypes: true }).filter((entry) => entry.isFile()).map((entry) => entry.name) : [];
}

test("zatrzymane ocr dokumentu PDF zwraca wynik częściowy ze znacznikiem i nie zapisuje go w pamięci podręcznej", async () => {
  let stop = (): void => undefined;
  let calls = 0;
  const h = start({
    stub: {
      ocrText: () => {
        calls += 1;
        if (calls === 1) stop();
        return "Tekst strony";
      },
    },
  });
  const pdf = h.file("dokument.pdf", "%PDF-1.4\ntreść");
  const receipt = h.executor.submit("MediaRead", { action: "ocr", file_path: pdf, text_layer: "never" });
  stop = () => h.executor.stop(receipt.id ?? "", "test");
  const stopped = await h.channel.result(receipt.id);
  expect(stopped.state).toBe("stopped");
  expect(readFileSync(stopped.resultPath, "utf8")).toStartWith("Strony: 1, wynik niekompletny (zatrzymano przed końcem), znaki: 12");
  const again = await h.call("MediaRead", { action: "ocr", file_path: pdf, text_layer: "never" });
  expect(again.text).toStartWith("Strony: 3, znaki: ");
  expect(again.data as { cached: boolean; partial: boolean; skipped: number[] }).toMatchObject({ cached: false, partial: false, skipped: [] });
  const third = await h.call("MediaRead", { action: "ocr", file_path: pdf, text_layer: "never" });
  expect((third.data as { cached: boolean }).cached).toBe(true);
  expect(calls).toBe(4);
});

test("strona po limicie czasu jest pomijana i wskazana w wyniku niekompletnym, który nie trafia do pamięci podręcznej", async () => {
  let calls = 0;
  const h = start({
    env: { DANACO_TOOLS_MEDIA_OCR_PAGE_TIMEOUT_S: "7" },
    stub: {
      ocrText: () => {
        calls += 1;
        if (calls === 2) throw new ToolError("ocr_timeout", "Rozpoznawanie tekstu przekroczyło limit 7 s.");
        return "Tekst strony";
      },
    },
  });
  const pdf = h.file("dokument.pdf", "%PDF-1.4\ntreść");
  const first = await h.call("MediaRead", { action: "ocr", file_path: pdf, text_layer: "never" });
  expect(first.isError).not.toBe(true);
  expect(first.text).toStartWith("Strony: 2, wynik niekompletny (strony pominięte po limicie czasu: 2), znaki: ");
  expect(first.text).toContain("[strona 1]\nTekst strony\n\n[strona 3]\nTekst strony");
  const data = first.data as { cached: boolean; partial: boolean; skipped: number[]; details: string };
  expect(data).toMatchObject({ cached: false, partial: true, skipped: [2] });
  expect(JSON.parse(readFileSync(data.details, "utf8"))).toMatchObject({ complete: false, skipped: [2] });
  expect(h.backends.calls.ocr.every((request) => request.timeoutMs === 7000 && request.signal instanceof AbortSignal && request.source?.endsWith(" pliku " + pdf) === true)).toBe(true);
  const second = await h.call("MediaRead", { action: "ocr", file_path: pdf, text_layer: "never" });
  expect(second.data as { cached: boolean; partial: boolean }).toMatchObject({ cached: false, partial: false });
  expect(second.text).toStartWith("Strony: 3, znaki: ");
});

test("limit czasu rozpoznawania obrazu daje błąd narzędzia, a ustawienia limitów mają wartości domyślne i granice", async () => {
  const h = start({ stub: { fail: { ocr: new ToolError("ocr_timeout", "Rozpoznawanie tekstu przekroczyło limit 120 s.") } } });
  expect((await h.call("MediaRead", { action: "ocr", file_path: PNG })).text).toStartWith("ERR ocr_timeout: Rozpoznawanie tekstu przekroczyło limit 120 s.");
  expect(readMediaSettings({})).toMatchObject({ ocrMaxPixels: 12_000_000, ocrPageTimeoutMs: 120_000 });
  expect(readMediaSettings({ DANACO_TOOLS_MEDIA_OCR_MAX_MEGAPIXELS: "500", DANACO_TOOLS_MEDIA_OCR_PAGE_TIMEOUT_S: "0" })).toMatchObject({ ocrMaxPixels: 100_000_000, ocrPageTimeoutMs: 1000 });
});

test("obraz większy niż limit pikseli oraz plik BMP są dekodowane i przekazywane do rozpoznawania jako PNG", async () => {
  const h = start({ env: { DANACO_TOOLS_MEDIA_OCR_MAX_MEGAPIXELS: "1" } });
  const header = new Uint8Array(readFileSync(PNG));
  await h.call("MediaRead", { action: "ocr", file_path: PNG });
  expect(h.backends.calls.image).toEqual([]);
  const bmp = h.file("obraz.bmp", encodeBmp({ width: 8, height: 8, rgba: new Uint8Array(256).fill(255) }));
  await h.call("MediaRead", { action: "ocr", file_path: bmp });
  expect(h.backends.calls.image).toEqual([bmp]);
  expect([...(h.backends.calls.ocr.at(-1)?.image.subarray(0, 4) ?? [])]).toEqual([0x89, 0x50, 0x4e, 0x47]);
  expect(await imageDamage(h.backends.calls.ocr.at(-1)?.image ?? new Uint8Array(0), "png")).toBe("");
  // Nagłówek PNG z wymiarami 2000×2000 i poprawną sumą kontrolną: obraz ponad limit 1 Mpx idzie przez dekoder.
  const large = new Uint8Array(header);
  const view = new DataView(large.buffer);
  view.setUint32(16, 2000);
  view.setUint32(20, 2000);
  view.setUint32(29, Bun.hash.crc32(large.subarray(12, 29)));
  const big = h.file("duzy.png", large);
  await h.call("MediaRead", { action: "ocr", file_path: big });
  expect(h.backends.calls.image).toEqual([bmp, big]);
  view.setUint32(16, 30_000);
  view.setUint32(20, 30_000);
  view.setUint32(29, Bun.hash.crc32(large.subarray(12, 29)));
  expect((await h.call("MediaRead", { action: "ocr", file_path: h.file("ogromny.png", large) })).text).toStartWith("ERR too_large: Obraz ");
  // Nagłówek WebP w odmianie VP8X z obszarem 4000×4000: także ponad limit.
  const webp = new Uint8Array(64);
  webp.set(new TextEncoder().encode("RIFF"), 0);
  webp.set(new TextEncoder().encode("WEBPVP8X"), 8);
  const riff = new DataView(webp.buffer);
  riff.setUint32(4, 56, true);
  riff.setUint32(16, 10, true);
  webp.set([0x9f, 0x0f, 0x00, 0x9f, 0x0f, 0x00], 24);
  const wide = h.file("duzy.webp", webp);
  await h.call("MediaRead", { action: "ocr", file_path: wide });
  expect(h.backends.calls.image).toEqual([bmp, big, wide]);
  riff.setUint32(24, 99, true);
  riff.setUint32(27, 99, true);
  await h.call("MediaRead", { action: "ocr", file_path: h.file("maly.webp", webp) });
  expect(h.backends.calls.image).toHaveLength(3);
});

test("kodowanie PNG zachowuje wymiary i jasność pikseli, a kontrola budowy wykrywa każdy rodzaj uszkodzenia", async () => {
  const png = await encodePng({ width: 3, height: 2, rgba: new Uint8Array([255, 255, 255, 255, 0, 0, 0, 255, 255, 0, 0, 255, ...new Array<number>(12).fill(128)]) });
  expect(await imageDamage(png, "png")).toBe("");
  expect(new DataView(png.buffer).getUint32(16)).toBe(3);
  expect(new DataView(png.buffer).getUint32(20)).toBe(2);
  expect([...inflateSync(png.subarray(41, png.length - 16))]).toEqual([0, 255, 0, 76, 0, 128, 128, 128]);
  expect(await imageDamage(png.subarray(0, 50), "png")).toBe("plik ucięty w bloku IDAT");
  expect(await imageDamage(png.subarray(0, png.length - 12), "png")).toBe("plik ucięty: brak bloku końcowego IEND");
  const zero = new Uint8Array(png);
  new DataView(zero.buffer).setUint32(16, 0);
  expect(await imageDamage(zero, "png")).toBe("wymiary obrazu równe zeru");
  const jpeg = [0xff, 0xd8, 0xff, 0xc0, 0, 11, 8, 0, 16, 0, 16, 1, 1, 0x11, 0];
  expect(await imageDamage(new Uint8Array([...jpeg, 0xff, 0xda, 0, 8, 1, 1, 0, 0, 63, 0, 1, 2, 3, 0xff, 0xd9]), "jpeg")).toBe("");
  expect(await imageDamage(new Uint8Array([...jpeg, 0xff, 0xda, 0, 8, 1, 1, 0, 0, 63, 0, 1, 2, 3]), "jpeg")).toBe("plik ucięty: brak znacznika końca obrazu");
  expect(await imageDamage(new Uint8Array([0xff, 0xd8, 0xff, 0xd9]), "jpeg")).toBe("brak nagłówka ramki z wymiarami obrazu");
  expect(await imageDamage(new Uint8Array([0xff, 0xd8, 0x00, 0x01, 0x02]), "jpeg")).toBe("niepoprawny znacznik segmentu na pozycji 2");
  expect(await imageDamage(new Uint8Array([0xff, 0xd8]), "jpeg")).toBe("plik ucięty: brak danych obrazu");
  const bmp = encodeBmp({ width: 4, height: 4, rgba: new Uint8Array(64) });
  expect(await imageDamage(bmp, "bmp")).toBe("");
  expect(await imageDamage(bmp.subarray(0, 60), "bmp")).toBe("plik ucięty: dane obrazu mają 6 B zamiast 48 B");
  expect(await imageDamage(new Uint8Array([0x47, 0x49, 0x46, 0x38, 0x39, 0x61, 0, 0, 1, 0, 0, 0, 0]), "gif")).toBe("wymiary obrazu równe zeru");
  expect(await imageDamage(new Uint8Array([0x49, 0x49, 0x2a, 0x00, 0xff, 0xff, 0, 0]), "tiff")).toBe("plik ucięty: katalog obrazu poza plikiem");
  expect(await imageDamage(new Uint8Array(40), "heif")).toBe("");
  expect(await fileDamage(MP4, readFileSync(MP4).length, { kind: "video", format: "mp4", mime: "video/mp4" })).toBe("");
  expect(await fileDamage(PNG, readFileSync(PNG).length, { kind: "image", format: "png", mime: "image/png" })).toBe("");
});

test("info oznacza plik bez strumieni i obraz bez wymiarów jako uszkodzone, a wyniku nie zapisuje w pamięci podręcznej", async () => {
  const h = start({ stub: { probe: { streams: [] } } });
  const mkv = h.file("pusty.mkv", new Uint8Array([0x1a, 0x45, 0xdf, 0xa3, 1, 2, 3, 4]));
  for (let round = 0; round < 2; round += 1) {
    const event = await h.call("MediaRead", { action: "info", file_path: mkv });
    expect(event.text).toEndWith("\nUszkodzenie: plik nie zawiera strumieni dźwięku ani obrazu");
    expect(event.data as { cached: boolean; damaged: boolean; damage: string }).toMatchObject({ cached: false, damaged: true, damage: "plik nie zawiera strumieni dźwięku ani obrazu" });
  }
  const healthy = await h.call("MediaRead", { action: "info", file_path: PNG });
  expect(healthy.data as { damaged: boolean }).toMatchObject({ damaged: false });
  expect(healthy.text).not.toContain("Uszkodzenie");
  expect(((await h.call("MediaRead", { action: "info", file_path: PNG })).data as { cached: boolean }).cached).toBe(true);
  await h.close();
  const flat = start({ stub: { probe: { streams: [{ index: 0, kind: "video", codec: "png", durationS: 0, width: 0, height: 0 }] } } });
  const info = await flat.call("MediaRead", { action: "info", file_path: MP4 });
  expect(info.text).toEndWith("\nUszkodzenie: strumień obrazu bez wymiarów");
  const video = await flat.call("MediaRead", { action: "video", file_path: MP4 });
  expect(video.text).toStartWith("ERR decode_failed: Plik " + MP4 + " jest uszkodzony: strumień obrazu bez wymiarów.");
  expect(derived(flat, "video")).toEqual([]);
});

test("video bez zdekodowanej klatki daje błąd, a błąd w trakcie nie zostawia plików pochodnych w katalogu sesji", async () => {
  const h = start({ stub: { keyframes: 0 } });
  for (let round = 0; round < 2; round += 1) {
    const event = await h.call("MediaRead", { action: "video", file_path: MP4 });
    expect(event.text).toStartWith("ERR decode_failed: Plik " + MP4 + " jest uszkodzony: nie udało się zdekodować żadnej klatki obrazu.");
  }
  expect(derived(h, "video")).toEqual([]);
  await h.close();
  let calls = 0;
  const failing = start({
    stub: {
      ocrText: () => {
        calls += 1;
        if (calls === 2) throw new ToolError("decode_failed", "Nie udało się odczytać obrazu.");
        return "Napis";
      },
    },
  });
  const broken = await failing.call("MediaRead", { action: "video", file_path: MP4, transcribe: false });
  expect(broken.text).toStartWith("ERR decode_failed: Nie udało się odczytać obrazu.");
  expect(calls).toBe(2);
  expect(derived(failing, "video")).toEqual([]);
});

test("video sprawdza dostępność modułów przed zapisem pierwszej klatki", async () => {
  const wanted: string[][] = [];
  const stub = stubBackends();
  const guarded = {
    ...stub,
    require: async (features: readonly string[]): Promise<void> => {
      wanted.push([...features]);
      if (features.includes("speech")) throw new ToolError("backend_unavailable", "Moduł rozpoznawania mowy niedostępny: brak pliku zasobu speech/encoder.int8.onnx.");
    },
  };
  const h = start({ backends: guarded });
  const refused = await h.call("MediaRead", { action: "video", file_path: MP4 });
  expect(refused.text).toStartWith("ERR backend_unavailable: Moduł rozpoznawania mowy niedostępny: brak pliku zasobu speech/encoder.int8.onnx.");
  expect(derived(h, "video")).toEqual([]);
  const frames = await h.call("MediaRead", { action: "video", file_path: MP4, transcribe: false, ocr: false, max_frames: 1 });
  expect(frames.text).toContain("Klatki kluczowe: 1 w ");
  expect(wanted).toEqual([["ocr", "speech"], []]);
});

real("rasteryzacja strony PDF i kodowanie obrazu nie zatrzymują pętli zdarzeń dłużej niż próg", async () => {
  const pdf = new PdfiumPdf();
  try {
    const warm = await pdf.open(densePdf());
    await warm.render(0, 1);
    warm.close();
    for (const dpi of [200, 600]) {
      const meter = loopMeter();
      const document = await pdf.open(densePdf(2));
      const bitmap = await document.render(0, dpi / 72);
      const png = await encodePng(bitmap);
      const layer = await document.text(1);
      document.close();
      const gap = meter.stop();
      expect(bitmap.width).toBe(Math.floor((595 * dpi) / 72));
      expect(await imageDamage(png, "png")).toBe("");
      expect(layer).toContain("Faktura");
      expect(gap).toBeLessThan(GAP_LIMIT_MS);
    }
    const limited = await (await pdf.open(densePdf())).render(0, 600 / 72, 2_000_000);
    expect(limited.width * limited.height).toBeLessThanOrEqual(2_000_000);
    expect(limited.width * limited.height).toBeGreaterThan(1_900_000);
    expect(Math.abs(limited.height / limited.width - 842 / 595)).toBeLessThan(0.01);
  } finally {
    await pdf.close();
  }
}, TIMEOUT);

real("wątek odczytu PDF odrzuca dokument uszkodzony błędem ze ścieżką i po zamknięciu powstaje ponownie", async () => {
  const pdf = new PdfiumPdf();
  try {
    await expect(pdf.open(new TextEncoder().encode("%PDF-1.4\nto nie jest dokument"), "/pliki/zly.pdf")).rejects.toThrow("Nie udało się otworzyć dokumentu PDF /pliki/zly.pdf: plik nie ma budowy PDF albo jest uszkodzony.");
    const first = await pdf.open(densePdf());
    expect(first.pages).toBe(1);
    const lost = first.render(0, 1);
    const closing = pdf.close();
    await expect(lost).rejects.toThrow("Wątek odczytu PDF został zamknięty.");
    await closing;
    const second = await pdf.open(densePdf(2));
    expect(second.pages).toBe(2);
    expect((await second.text(0)).length).toBeGreaterThan(5000);
    second.close();
  } finally {
    await pdf.close();
  }
}, TIMEOUT);

real("gęsta strona A4 w 300 dpi jest rozpoznawana w całości w rozsądnym czasie bez zatrzymania pętli zdarzeń", async () => {
  const h = start({ without: ["backends"] });
  const pdf = h.file("gesta.pdf", densePdf());
  const meter = loopMeter();
  const started = performance.now();
  const event = await h.call("MediaRead", { action: "ocr", file_path: pdf, dpi: 300, text_layer: "never", max_chars: 300 });
  const elapsed = performance.now() - started;
  const gap = meter.stop();
  expect(event.isError).not.toBe(true);
  expect(event.text).toStartWith("Strony: 1, znaki: ");
  const data = event.data as { chars: number; confidence: number; partial: boolean; details: string };
  expect(data.partial).toBe(false);
  expect(data.chars).toBeGreaterThan(7000);
  expect(data.confidence).toBeGreaterThan(85);
  const lines = (JSON.parse(readFileSync(data.details, "utf8")) as { pages: Array<{ lines: Array<{ text: string }> }> }).pages[0]?.lines ?? [];
  expect(lines).toHaveLength(69);
  expect(lines[0]?.text).toStartWith("Faktura termin kod wartosc netto adres");
  expect(elapsed).toBeLessThan(60_000);
  expect(gap).toBeLessThan(GAP_LIMIT_MS);
  expect(((await h.call("MediaRead", { action: "ocr", file_path: pdf, dpi: 300, text_layer: "never" })).data as { cached: boolean }).cached).toBe(true);
}, TIMEOUT);

real("rozpoznawanie przerwane limitem czasu albo zatrzymaniem daje błąd narzędzia, a następne zadanie dostaje nowy wątek roboczy", async () => {
  const ocr = await backends.ocr();
  const document = await (await backends.pdf()).open(densePdf());
  const page = await encodePng(await document.render(0, 300 / 72));
  document.close();
  const started = performance.now();
  await expect(ocr.recognize({ image: page, languages: ["pol", "eng"], layout: "auto", timeoutMs: 20 })).rejects.toMatchObject({ code: "ocr_timeout" });
  const stopped = new AbortController();
  stopped.abort();
  await expect(ocr.recognize({ image: page, languages: ["pol", "eng"], layout: "auto", signal: stopped.signal })).rejects.toMatchObject({ code: "ocr_stopped" });
  await expect(ocr.recognize({ image: new Uint8Array([1, 2, 3, 4]), languages: ["pol", "eng"], layout: "auto", source: "pliku /pliki/zly.png" })).rejects.toThrow("Nie udało się odczytać obrazu pliku /pliki/zly.png: biblioteka rozpoznawania tekstu odrzuciła dane (Error attempting to read image).");
  const healthy = await ocr.recognize({ image: new Uint8Array(readFileSync(PNG)), languages: ["pol", "eng"], layout: "auto", timeoutMs: 60_000 });
  expect(healthy.text).toBe("Zażółć gęślą jaźń\nFaktura numer 2026");
  expect(performance.now() - started).toBeLessThan(30_000);
}, TIMEOUT);

real("plik BMP i obraz ponad limit pikseli są rozpoznawane po dekodowaniu i pomniejszeniu", async () => {
  const decode = await backends.decode();
  const full = await decode.image(PNG);
  const small = await decode.image(PNG, 50_000);
  expect(small.width * small.height).toBeLessThanOrEqual(51_000);
  expect(Math.abs(small.width / small.height - full.width / full.height)).toBeLessThan(0.05);
  const h = start({ without: ["backends"] });
  const bmp = h.file("tekst.bmp", encodeBmp(full));
  const event = await h.call("MediaRead", { action: "ocr", file_path: bmp });
  expect(event.text).toEndWith("Zażółć gęślą jaźń\nFaktura numer 2026");
}, TIMEOUT);

real("brak zasobów modeli: video nie zostawia plików w katalogu sesji, a status podaje stan każdego modułu", async () => {
  const h = start({ without: ["backends"], env: { DANACO_TOOLS_MEDIA_ASSETS_DIR: scratch } });
  const video = await h.call("MediaRead", { action: "video", file_path: MP4, max_frames: 2 });
  expect(video.text).toBe("ERR backend_unavailable: Moduł rozpoznawania tekstu niedostępny: brak pliku zasobu ocr/pol.traineddata. Zasoby przygotowuje polecenie: bun native/media/assets/prepare.ts.");
  expect(derived(h, "video")).toEqual([]);
  const speech = await h.call("MediaRead", { action: "video", file_path: MP4, max_frames: 2, ocr: false });
  expect(speech.text).toStartWith("ERR backend_unavailable: Moduł rozpoznawania mowy niedostępny: brak pliku zasobu speech/encoder.int8.onnx.");
  expect(derived(h, "video")).toEqual([]);
  const frames = await h.call("MediaRead", { action: "video", file_path: MP4, interval_s: 2, max_frames: 2, ocr: false, transcribe: false });
  expect(frames.text).toContain("Klatki kluczowe: 2 w ");
  const status = await h.call("MediaVoice", { action: "status" });
  const lines = status.text.split("\n");
  expect(lines.filter((line) => /^(ocr|speech|voice): ERR backend_unavailable: Moduł (ocr|speech|voice) niedostępny: brak pliku zasobu /.test(line))).toHaveLength(3);
  expect(lines).toContain("pdf: dostępny (@hyzyla/pdfium)");
  expect(lines).toContain("decode: dostępny (node-av-lgpl)");
  const features = (status.data as { features: Array<{ feature: string; available: boolean }> }).features;
  expect(features.map((state) => state.feature + ":" + state.available)).toEqual(["ocr:false", "pdf:true", "decode:true", "speech:false", "voice:false"]);
  const partial = new InProcessBackends(readMediaSettings({ DANACO_TOOLS_MEDIA_OCR_LANGUAGES: "pol,deu" }));
  const state = (await partial.describe())[0];
  expect(state).toMatchObject({ feature: "ocr", available: false });
  expect(state?.reason).toContain("zasób ocr-deu nie występuje w wykazie zasobów");
  await expect(partial.require(["decode", "pdf"])).resolves.toBeUndefined();
  await expect(partial.require(["ocr"])).rejects.toThrow("Moduł rozpoznawania tekstu niedostępny");
  await partial.close();
}, TIMEOUT);
