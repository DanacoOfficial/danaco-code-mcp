// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { expect, test } from "bun:test";
import { join } from "node:path";
import { assetsReady } from "./helpers.ts";

/** Testy modułów rzeczywistych wymagają katalogu zasobów przygotowanego poleceniem `assets/prepare.ts`. */
const real = test.skipIf(!assetsReady());
const TIMEOUT = 120_000;
const CHILD = join(import.meta.dir, "damaged-child.ts");

interface CallReport {
  file: string;
  action: string;
  text: string;
  error: boolean;
  cached: boolean;
}

/** Oczekiwany początek wyniku każdego polecenia; ścieżka katalogu plików ma postać `<pliki>`. */
type Expected = ReadonlyArray<readonly [file: string, action: string, start: string]>;

const DAMAGED = "ERR decode_failed: Plik <pliki>/";
const REJECTED = "ERR decode_failed: Nie udało się odczytać obrazu pliku <pliki>/";
const UNDECODED = "ERR decode_failed: Nie udało się zdekodować pliku <pliki>/";

const CASES: Record<string, Expected> = {
  png: [
    ["uciety.png", "ocr", DAMAGED + "uciety.png jest uszkodzony: plik ucięty w bloku IDAT."],
    ["uciety.png", "image", DAMAGED + "uciety.png jest uszkodzony: plik ucięty w bloku IDAT."],
    ["uciety.png", "video", DAMAGED + "uciety.png jest uszkodzony: plik ucięty w bloku IDAT."],
    ["uciety.png", "info", "obraz png (image/png), 600 B\npng 720×260, 600 B\nUszkodzenie: plik ucięty w bloku IDAT"],
    ["suma.png", "ocr", DAMAGED + "suma.png jest uszkodzony: błędna suma kontrolna bloku IDAT."],
    ["suma.png", "info", "obraz png (image/png), 12,9 kB\npng 720×260, 12,9 kB\nUszkodzenie: błędna suma kontrolna bloku IDAT"],
    ["sygnatura.png", "ocr", DAMAGED + "sygnatura.png jest uszkodzony: brak bloku nagłówka IHDR."],
    ["sygnatura.png", "image", DAMAGED + "sygnatura.png jest uszkodzony: brak bloku nagłówka IHDR."],
  ],
  jpeg: [
    ["uciety.jpg", "ocr", DAMAGED + "uciety.jpg jest uszkodzony: plik ucięty: brak znacznika końca obrazu."],
    ["uciety.jpg", "image", DAMAGED + "uciety.jpg jest uszkodzony: plik ucięty: brak znacznika końca obrazu."],
    ["uciety.jpg", "info", "obraz jpeg (image/jpeg), "],
    ["bez-danych.jpg", "ocr", REJECTED + "bez-danych.jpg: biblioteka rozpoznawania tekstu odrzuciła dane (Error attempting to read image)."],
    ["bez-danych.jpg", "image", REJECTED + "bez-danych.jpg: biblioteka rozpoznawania tekstu odrzuciła dane (Error attempting to read image)."],
    ["smieci.jpg", "ocr", DAMAGED + "smieci.jpg jest uszkodzony: plik ucięty w segmencie nagłówka."],
  ],
  bmp: [
    ["uciety.bmp", "ocr", DAMAGED + "uciety.bmp jest uszkodzony: plik ucięty: dane obrazu mają 146 B zamiast 12288 B."],
    ["uciety.bmp", "image", DAMAGED + "uciety.bmp jest uszkodzony: plik ucięty: dane obrazu mają 146 B zamiast 12288 B."],
    ["uciety.bmp", "info", "obraz bmp (image/bmp), 200 B\nbmp 64×64, 200 B\nUszkodzenie: plik ucięty: dane obrazu mają 146 B zamiast 12288 B"],
    ["naglowek.bmp", "ocr", DAMAGED + "naglowek.bmp jest uszkodzony: niepoprawny nagłówek BMP."],
  ],
  webp: [
    ["uciety.webp", "ocr", DAMAGED + "uciety.webp jest uszkodzony: plik ucięty: nagłówek deklaruje 5008 B, plik ma 64 B."],
    ["uciety.webp", "image", DAMAGED + "uciety.webp jest uszkodzony: plik ucięty: nagłówek deklaruje 5008 B, plik ma 64 B."],
    ["uciety.webp", "info", "obraz webp (image/webp), 64 B\n"],
    ["smieci.webp", "ocr", REJECTED + "smieci.webp: biblioteka rozpoznawania tekstu odrzuciła dane (Error attempting to read image)."],
    ["smieci.webp", "image", REJECTED + "smieci.webp: biblioteka rozpoznawania tekstu odrzuciła dane (Error attempting to read image)."],
  ],
  gif: [
    ["smieci.gif", "ocr", UNDECODED + "smieci.gif: "],
    ["smieci.gif", "image", UNDECODED + "smieci.gif: "],
  ],
  tiff: [
    ["smieci.tif", "ocr", UNDECODED + "smieci.tif: "],
    ["smieci.tif", "image", UNDECODED + "smieci.tif: "],
  ],
  wav: [
    ["uciety.wav", "audio", DAMAGED + "uciety.wav jest uszkodzony: plik ucięty: nagłówek deklaruje 32044 B, plik ma 2000 B."],
    ["uciety.wav", "info", "dźwięk wav (audio/wav), 2,0 kB\n"],
    ["smieci.wav", "audio", UNDECODED + "smieci.wav: "],
  ],
  mp3: [
    ["smieci.mp3", "audio", UNDECODED + "smieci.mp3: "],
    ["smieci.flac", "audio", UNDECODED + "smieci.flac: "],
    ["smieci.ogg", "audio", UNDECODED + "smieci.ogg: "],
  ],
  mp4: [
    ["uciety.mp4", "video", DAMAGED + "uciety.mp4 jest uszkodzony: plik ucięty w pudełku mdat: brakuje "],
    ["uciety.mp4", "audio", DAMAGED + "uciety.mp4 jest uszkodzony: plik ucięty w pudełku mdat: brakuje "],
    ["uciety.mp4", "info", "wideo mp4 (video/mp4), 39,1 kB\nUszkodzenie: plik ucięty w pudełku mdat: brakuje "],
    ["naglowek.mp4", "video", DAMAGED + "naglowek.mp4 jest uszkodzony: plik ucięty w nagłówku pudełka na pozycji 28."],
  ],
  mkv: [
    ["smieci.mkv", "video", UNDECODED + "smieci.mkv: "],
    ["smieci.mkv", "audio", UNDECODED + "smieci.mkv: "],
    ["smieci.mkv", "info", "wideo matroska (video/x-matroska), 404 B\nUszkodzenie: Nie udało się zdekodować pliku <pliki>/smieci.mkv: "],
  ],
  pdf: [
    ["smieci.pdf", "ocr", "ERR decode_failed: Nie udało się otworzyć dokumentu PDF <pliki>/smieci.pdf: plik nie ma budowy PDF albo jest uszkodzony."],
    ["smieci.pdf", "info", "dokument PDF (application/pdf), 409 B\nUszkodzenie: Nie udało się otworzyć dokumentu PDF <pliki>/smieci.pdf: plik nie ma budowy PDF albo jest uszkodzony."],
    ["uciety.pdf", "ocr", "ERR decode_failed: Nie udało się otworzyć dokumentu PDF <pliki>/uciety.pdf: plik nie ma budowy PDF albo jest uszkodzony."],
  ],
  other: [
    ["pusty.png", "ocr", "ERR empty_file: Plik <pliki>/pusty.png jest pusty."],
    ["pusty.png", "info", "ERR empty_file: Plik <pliki>/pusty.png jest pusty."],
    ["krotki.png", "ocr", "ERR unsupported_type: Plik <pliki>/krotki.png nie jest obrazem ani dokumentem PDF."],
    ["sygnatura.bmp", "ocr", DAMAGED + "sygnatura.bmp jest uszkodzony: plik ucięty w nagłówku."],
    ["notatka.png", "ocr", "ERR unsupported_type: Plik <pliki>/notatka.png nie jest obrazem ani dokumentem PDF."],
    ["notatka.png", "image", "ERR unsupported_type: Plik <pliki>/notatka.png nie jest obrazem."],
    ["dzwiek.png", "ocr", "ERR unsupported_type: Plik <pliki>/dzwiek.png nie jest obrazem ani dokumentem PDF."],
    ["obraz.mp3", "audio", "ERR no_audio: Plik <pliki>/obraz.mp3 nie zawiera ścieżki dźwiękowej."],
  ],
};

/** Uruchamia osobny proces z modułami rzeczywistymi i zwraca jego kod wyjścia, raport i wyjście błędów. */
async function runChild(format: string): Promise<{ code: number; reports: CallReport[]; errors: string }> {
  const child = Bun.spawn([process.execPath, CHILD, format], { stdout: "pipe", stderr: "pipe", env: process.env });
  const [output, errors, code] = await Promise.all([new Response(child.stdout).text(), new Response(child.stderr).text(), child.exited]);
  const line = output.trim().split("\n").at(-1) ?? "";
  return { code, reports: line.startsWith("[") ? (JSON.parse(line) as CallReport[]) : [], errors };
}

for (const [format, expected] of Object.entries(CASES)) {
  real("plik uszkodzony (" + format + ") daje błąd narzędzia, a proces kończy pracę kodem 0", async () => {
    const { code, reports, errors } = await runChild(format);
    expect(errors).not.toMatch(/uncaught|unhandled/i);
    expect(code).toBe(0);
    for (const [file, action, start] of expected) {
      const found = reports.filter((report) => report.file === file && report.action === action);
      // Polecenie info jest wywoływane dwukrotnie: wynik z oznaczeniem uszkodzenia nie pochodzi z pamięci podręcznej.
      expect(found).toHaveLength(action === "info" ? 2 : 1);
      for (const report of found) {
        expect(report.text).toStartWith(start);
        expect(report.cached).toBe(false);
        expect(report.error).toBe(action !== "info" || start.startsWith("ERR "));
        if (!report.error) expect(report.text).toContain("\nUszkodzenie: ");
      }
    }
    expect(reports).toHaveLength(expected.reduce((sum, [, action]) => sum + (action === "info" ? 2 : 1), 0) + 1);
    // Po plikach uszkodzonych ten sam proces czyta plik poprawny: wątek roboczy został odtworzony.
    expect(reports.at(-1)).toMatchObject({ file: "tekst.png", action: "ocr", error: false, text: "Zażółć gęślą jaźń\nFaktura numer 2026" });
  }, TIMEOUT);
}
