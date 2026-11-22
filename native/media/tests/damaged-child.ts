// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { readFileSync } from "node:fs";
import { join } from "node:path";
import { sharedBackends } from "../backends/index.ts";
import { readMediaSettings } from "../settings.ts";
import { encodeBmp } from "../sniff.ts";
import { FIXTURES, mediaHarness, wavBytes } from "./helpers.ts";

/** Plik uszkodzony i polecenia narzędzia MediaRead, które go czytają. */
interface DamagedCase {
  name: string;
  bytes: Uint8Array;
  actions: string[];
}

interface CallReport {
  file: string;
  action: string;
  text: string;
  error: boolean;
  cached: boolean;
}

const PNG = new Uint8Array(readFileSync(join(FIXTURES, "tekst.png")));
const MP4 = new Uint8Array(readFileSync(join(FIXTURES, "film.mp4")));

/** Bajty pseudolosowe o stałym ciągu: treść niebędąca żadnym formatem. */
function noise(length: number, seed = 7): Uint8Array {
  const bytes = new Uint8Array(length);
  let state = seed;
  for (let index = 0; index < length; index += 1) {
    state = (state * 1_103_515_245 + 12_345) & 0x7fffffff;
    bytes[index] = (state >> 16) & 0xff;
  }
  return bytes;
}

function joinBytes(...parts: Array<Uint8Array | number[] | string>): Uint8Array {
  const arrays = parts.map((part) => (typeof part === "string" ? new TextEncoder().encode(part) : new Uint8Array(part)));
  const bytes = new Uint8Array(arrays.reduce((sum, part) => sum + part.length, 0));
  let offset = 0;
  for (const part of arrays) {
    bytes.set(part, offset);
    offset += part.length;
  }
  return bytes;
}

function withByte(bytes: Uint8Array, offset: number, value: number): Uint8Array {
  const copy = new Uint8Array(bytes);
  copy[offset] = value;
  return copy;
}

function riff(form: string, declared: number, body: Uint8Array): Uint8Array {
  const bytes = joinBytes("RIFF", [0, 0, 0, 0], form, body);
  new DataView(bytes.buffer).setUint32(4, declared, true);
  return bytes;
}

/** Klatka filmu próbnego jako poprawny plik JPEG: materiał do ucięcia. */
async function jpegFrame(): Promise<Uint8Array> {
  const decode = await sharedBackends(readMediaSettings({})).decode();
  let jpeg = new Uint8Array(0);
  await decode.keyframes(join(FIXTURES, "film.mp4"), { startS: 0, endS: 0, intervalS: 1, limit: 1 }, (frame) => void (jpeg = new Uint8Array(frame.jpeg)));
  return jpeg;
}

function pdfBytes(): Uint8Array {
  const content = "BT /F1 28 Tf 50 740 Td (Faktura numer 2026) Tj ET";
  const bodies = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [3 0 R] /Count 1 >>", "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R >>", "<< /Length " + content.length + " >>\nstream\n" + content + "\nendstream"];
  return new TextEncoder().encode("%PDF-1.4\n" + bodies.map((body, index) => index + 1 + " 0 obj\n" + body + "\nendobj\n").join(""));
}

async function casesOf(format: string): Promise<DamagedCase[]> {
  const jpeg = format === "jpeg" ? await jpegFrame() : new Uint8Array(0);
  const bmp = encodeBmp({ width: 64, height: 64, rgba: new Uint8Array(64 * 64 * 4).fill(200) });
  const wav = wavBytes(1);
  const all: Record<string, DamagedCase[]> = {
    png: [
      { name: "uciety.png", bytes: PNG.subarray(0, 600), actions: ["ocr", "image", "video", "info"] },
      { name: "suma.png", bytes: withByte(PNG, 200, (PNG[200] ?? 0) ^ 0xff), actions: ["ocr", "info"] },
      { name: "sygnatura.png", bytes: joinBytes(PNG.subarray(0, 8), noise(40)), actions: ["ocr", "image"] },
    ],
    jpeg: [
      { name: "uciety.jpg", bytes: jpeg.subarray(0, Math.floor(jpeg.length / 2)), actions: ["ocr", "image", "info"] },
      { name: "bez-danych.jpg", bytes: joinBytes([0xff, 0xd8, 0xff, 0xc0, 0, 17, 8, 0, 16, 0, 16, 3, 1, 0x22, 0, 2, 0x11, 1, 3, 0x11, 1, 0xff, 0xd9]), actions: ["ocr", "image"] },
      { name: "smieci.jpg", bytes: joinBytes([0xff, 0xd8, 0xff, 0xe0], noise(300)), actions: ["ocr"] },
    ],
    bmp: [
      { name: "uciety.bmp", bytes: bmp.subarray(0, 200), actions: ["ocr", "image", "info"] },
      { name: "naglowek.bmp", bytes: joinBytes("BM", new Uint8Array(62)), actions: ["ocr"] },
    ],
    webp: [
      { name: "uciety.webp", bytes: riff("WEBP", 5000, joinBytes("VP8 ", noise(48))), actions: ["ocr", "image", "info"] },
      { name: "smieci.webp", bytes: riff("WEBP", 52, joinBytes("VP8 ", [40, 0, 0, 0], noise(6), [16, 0, 16, 0], noise(30))), actions: ["ocr", "image"] },
    ],
    gif: [{ name: "smieci.gif", bytes: joinBytes("GIF89a", [0x40, 0x01, 0xf0, 0x00], noise(200)), actions: ["ocr", "image"] }],
    tiff: [{ name: "smieci.tif", bytes: joinBytes([0x49, 0x49, 0x2a, 0x00, 8, 0, 0, 0], noise(200)), actions: ["ocr", "image"] }],
    wav: [
      { name: "uciety.wav", bytes: wav.subarray(0, 2000), actions: ["audio", "info"] },
      { name: "smieci.wav", bytes: riff("WAVE", 236, noise(232)), actions: ["audio"] },
    ],
    mp3: [
      { name: "smieci.mp3", bytes: joinBytes("ID3", noise(400)), actions: ["audio"] },
      { name: "smieci.flac", bytes: joinBytes("fLaC", noise(400)), actions: ["audio"] },
      { name: "smieci.ogg", bytes: joinBytes("OggS", noise(400)), actions: ["audio"] },
    ],
    mp4: [
      { name: "uciety.mp4", bytes: MP4.subarray(0, 40_000), actions: ["video", "audio", "info"] },
      { name: "naglowek.mp4", bytes: MP4.subarray(0, 32), actions: ["video"] },
    ],
    mkv: [{ name: "smieci.mkv", bytes: joinBytes([0x1a, 0x45, 0xdf, 0xa3], noise(400)), actions: ["video", "audio", "info"] }],
    pdf: [
      { name: "smieci.pdf", bytes: joinBytes("%PDF-1.4\n", noise(400)), actions: ["ocr", "info"] },
      { name: "uciety.pdf", bytes: pdfBytes().subarray(0, 150), actions: ["ocr"] },
    ],
    other: [
      { name: "pusty.png", bytes: new Uint8Array(0), actions: ["ocr", "info"] },
      { name: "krotki.png", bytes: PNG.subarray(0, 3), actions: ["ocr"] },
      { name: "sygnatura.bmp", bytes: joinBytes("BM"), actions: ["ocr"] },
      { name: "notatka.png", bytes: joinBytes("to jest zwykły tekst"), actions: ["ocr", "image"] },
      { name: "dzwiek.png", bytes: wav, actions: ["ocr"] },
      { name: "obraz.mp3", bytes: PNG, actions: ["audio"] },
    ],
  };
  return all[format] ?? [];
}

/** Wykonuje polecenia na plikach uszkodzonych, a po nich odczyt pliku poprawnego; raport trafia na standardowe wyjście. */
async function main(format: string): Promise<void> {
  const harness = mediaHarness({ without: ["backends"] });
  const reports: CallReport[] = [];
  try {
    for (const item of await casesOf(format)) {
      const path = harness.file(item.name, item.bytes);
      for (const action of [...item.actions, ...item.actions.filter((name) => name === "info")]) {
        const event = await harness.call("MediaRead", callInput(action, path));
        reports.push({ file: item.name, action, text: event.text.replaceAll(harness.files, "<pliki>"), error: event.isError === true, cached: (event.data as { cached?: boolean } | undefined)?.cached === true });
      }
    }
    const healthy = await harness.call("MediaRead", { action: "ocr", file_path: join(FIXTURES, "tekst.png"), cache: false });
    reports.push({ file: "tekst.png", action: "ocr", text: healthy.text.split("\n").slice(1).join("\n"), error: healthy.isError === true, cached: false });
  } finally {
    await harness.close();
    await sharedBackends(readMediaSettings({})).close();
  }
  process.stdout.write(JSON.stringify(reports) + "\n");
}

function callInput(action: string, path: string): Record<string, unknown> {
  if (action === "image") return { action, file_path: path, describe: false };
  return action === "video" ? { action, file_path: path, transcribe: false } : { action, file_path: path };
}

await main(process.argv[2] ?? "");
