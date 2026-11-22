// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { ToolError } from "../../core/index.ts";
import { FIXTURES, joined, mediaHarness, silence, tone, wavBytes } from "./helpers.ts";
import type { MediaHarness } from "./helpers.ts";

let harness: MediaHarness | null = null;

function start(options: Parameters<typeof mediaHarness>[0] = {}): MediaHarness {
  harness = mediaHarness(options);
  return harness;
}

afterEach(async () => {
  await harness?.close();
  harness = null;
});

const PNG = join(FIXTURES, "tekst.png");
const MP4 = join(FIXTURES, "film.mp4");
const GIF = new Uint8Array([0x47, 0x49, 0x46, 0x38, 0x39, 0x61, 0x40, 0x01, 0xf0, 0x00, ...new Array<number>(40).fill(1)]);

/** Plik JPEG z segmentem EXIF (model, orientacja) i nagłówkiem ramki 800×600. */
function jpegWithExif(): Uint8Array {
  const model = "Aparat X\0";
  const tiff = new Uint8Array(8 + 2 + 2 * 12 + 4 + model.length);
  const view = new DataView(tiff.buffer);
  tiff.set([0x4d, 0x4d, 0x00, 0x2a]);
  view.setUint32(4, 8);
  view.setUint16(8, 2);
  view.setUint16(10, 0x0110);
  view.setUint16(12, 2);
  view.setUint32(14, model.length);
  view.setUint32(18, 38);
  view.setUint16(22, 0x0112);
  view.setUint16(24, 3);
  view.setUint32(26, 1);
  view.setUint16(30, 6);
  tiff.set(new TextEncoder().encode(model), 38);
  const exif = [0xff, 0xe1, 0, tiff.length + 8, 0x45, 0x78, 0x69, 0x66, 0, 0, ...tiff];
  const frame = [0xff, 0xc0, 0, 17, 8, 0x02, 0x58, 0x03, 0x20, 3, 1, 0x22, 0, 2, 0x11, 1, 3, 0x11, 1];
  return new Uint8Array([0xff, 0xd8, ...exif, ...frame, 0xff, 0xd9]);
}

test("potwierdzenie wraca przed wynikiem, a wynik przychodzi zdarzeniem", async () => {
  const h = start();
  const receipt = h.executor.submit("MediaRead", { action: "info", file_path: PNG });
  expect(receipt.accepted).toBe(true);
  expect(["running", "queued"]).toContain(receipt.state);
  expect(h.channel.of("result")).toHaveLength(0);
  const event = await h.channel.result(receipt.id);
  expect(event.text).toContain("obraz png (image/png)");
  expect(event.text).toContain("png 720×260");
});

test("ocr obrazu zwraca tekst, pewność i plik układu wierszy; drugi odczyt pochodzi z pamięci podręcznej", async () => {
  const h = start();
  const first = await h.call("MediaRead", { action: "ocr", file_path: PNG, languages: ["pol"], layout: "block" });
  expect(first.text).toStartWith("Strony: 1, znaki: 16, pewność: 80%, języki: pol, układ wierszy: ");
  expect(first.text).toEndWith("Tekst pewny\nszum");
  const data = first.data as { details: string; cached: boolean };
  expect(data.cached).toBe(false);
  expect(JSON.parse(readFileSync(data.details, "utf8")).pages[0].lines[0]).toEqual({ text: "Tekst pewny", confidence: 92, box: [0, 0, 100, 9] });
  expect(h.backends.calls.ocr[0]).toMatchObject({ languages: ["pol"], layout: "block" });
  const second = await h.call("MediaRead", { action: "ocr", file_path: PNG, languages: ["pol"], layout: "block" });
  expect((second.data as { cached: boolean }).cached).toBe(true);
  expect(second.text).toBe(first.text);
  await h.call("MediaRead", { action: "ocr", file_path: PNG, languages: ["pol"], layout: "block", cache: false });
  await h.call("MediaRead", { action: "ocr", file_path: PNG, languages: ["pol"], layout: "line" });
  expect(h.backends.calls.ocr).toHaveLength(3);
});

test("ocr pomija wiersze poniżej progu pewności i dekoduje formaty spoza listy bezpośredniej", async () => {
  const h = start();
  const filtered = await h.call("MediaRead", { action: "ocr", file_path: PNG, min_confidence: 50 });
  expect(filtered.text).toEndWith("pewność: 92%, języki: pol+eng, układ wierszy: " + (filtered.data as { details: string }).details + "\nTekst pewny");
  const empty = await h.call("MediaRead", { action: "ocr", file_path: PNG, min_confidence: 99 });
  expect(empty.text).toContain("znaki: 0, pewność: 0%");
  const gif = h.file("obraz.gif", GIF);
  await h.call("MediaRead", { action: "ocr", file_path: gif });
  expect(h.backends.calls.image).toEqual([gif]);
  expect([...(h.backends.calls.ocr.at(-1)?.image.subarray(0, 4) ?? [])]).toEqual([0x89, 0x50, 0x4e, 0x47]);
});

test("ocr PDF używa warstwy tekstowej, rasteryzuje strony bez niej i respektuje zakres stron", async () => {
  const h = start({ env: { DANACO_TOOLS_MEDIA_OCR_MAX_PAGES: "3" } });
  const pdf = h.file("dokument.pdf", "%PDF-1.4\ntreść");
  const all = await h.call("MediaRead", { action: "ocr", file_path: pdf });
  expect(all.text).toStartWith("Strony: 3 (warstwa tekstowa: 2), znaki: ");
  expect(all.text).toContain("[strona 1]\nWarstwa tekstowa strony pierwszej.\n\n[strona 2]\nTekst pewny\nszum\n\n[strona 3]\nTrzecia strona");
  expect(h.backends.calls.render).toEqual([1]);
  const ranged = await h.call("MediaRead", { action: "ocr", file_path: pdf, pages: "3,7-9", text_layer: "never", dpi: 144 });
  expect(ranged.text).toStartWith("Strony: 1, znaki: 16");
  expect(h.backends.calls.render).toEqual([1, 2]);
  const wrong = await h.call("MediaRead", { action: "ocr", file_path: pdf, pages: "3-1" });
  expect(wrong.text).toStartWith("ERR invalid_argument: Zakres stron „3-1” jest niepoprawny.");
});

test("limit stron Operatora ogranicza liczbę odczytanych stron PDF", async () => {
  const h = start({ env: { DANACO_TOOLS_MEDIA_OCR_MAX_PAGES: "1" } });
  const event = await h.call("MediaRead", { action: "ocr", file_path: h.file("dokument.pdf", "%PDF-1.7\n") });
  expect(event.text).toStartWith("Strony: 1 (warstwa tekstowa: 1)");
});

test("odczyt odrzuca ścieżkę chronioną, brak pliku, plik za duży i typ nieobsługiwany", async () => {
  const h = start({ env: { DANACO_TOOLS_MEDIA_MAX_FILE_MB: "1" } });
  expect((await h.call("MediaRead", { action: "ocr", file_path: h.file(".env", "KLUCZ=1") })).text).toStartWith("ERR protected_path");
  expect((await h.call("MediaRead", { action: "info", file_path: join(h.files, "brak.png") })).text).toStartWith("ERR not_found: Plik ");
  expect((await h.call("MediaRead", { action: "info", file_path: h.file("duzy.bin", new Uint8Array(1024 * 1024 + 1)) })).text).toStartWith("ERR too_large: Plik ");
  const text = h.file("notatka.txt", "zwykły tekst");
  expect((await h.call("MediaRead", { action: "ocr", file_path: text })).text).toStartWith("ERR unsupported_type: Plik " + text + " nie jest obrazem ani dokumentem PDF.");
  expect((await h.call("MediaRead", { action: "image", file_path: text })).text).toStartWith("ERR unsupported_type: Plik " + text + " nie jest obrazem.");
});

test("image podaje parametry pliku, tekst i opis modelu sesji", async () => {
  const h = start();
  const event = await h.call("MediaRead", { action: "image", file_path: PNG });
  expect(event.text).toBe("png 720×260, 12,9 kB\nTekst (pewność 80%): Tekst pewny\nszum\nOpis: Opis modelu: zrzut ekranu.");
  expect(h.model.requests[0]).toMatchObject({ kind: "image", path: PNG, mime: "image/png" });
  expect(h.model.requests[0]?.question).toContain("Opisz zwięźle");
  await h.call("MediaRead", { action: "image", file_path: PNG, question: "Jaki to numer faktury?", ocr: false });
  expect(h.model.requests[1]?.question).toBe("Jaki to numer faktury?");
  const plain = await h.call("MediaRead", { action: "image", file_path: PNG, ocr: false, describe: false });
  expect(plain.text).toBe("png 720×260, 12,9 kB");
  h.model.failure = new Error("limit modelu");
  const failed = await h.call("MediaRead", { action: "image", file_path: PNG, ocr: false, question: "Co widać?" });
  expect(failed.text).toEndWith("Opis: model sesji nie zwrócił opisu: limit modelu");
  h.model.failure = null;
  const retried = await h.call("MediaRead", { action: "image", file_path: PNG, ocr: false, question: "Co widać?" });
  expect(retried.text).toEndWith("Opis: Opis modelu: zrzut ekranu.");
  expect((retried.data as { cached: boolean }).cached).toBe(false);
});

test("image bez kanału modelu sesji zwraca pozostałe dane; EXIF i formaty bez nagłówka są obsłużone", async () => {
  const h = start({ without: ["model"], stub: { ocrText: () => "" } });
  const jpeg = await h.call("MediaRead", { action: "image", file_path: h.file("zdjecie.jpg", jpegWithExif()) });
  expect(jpeg.text).toBe("jpeg 800×600, 80 B, EXIF: model Aparat X, orientacja 6\nTekst: brak\nOpis: kanał modelu sesji nie jest podłączony");
  const webp = new Uint8Array(64);
  webp.set(new TextEncoder().encode("RIFF"), 0);
  webp.set(new TextEncoder().encode("WEBPVP8 "), 8);
  const info = await h.call("MediaRead", { action: "info", file_path: h.file("obraz.webp", webp) });
  expect(info.text).toBe("obraz webp (image/webp), 64 B\nwebp 640×360, 64 B");
  const bmp = new Uint8Array(64);
  bmp.set([0x42, 0x4d]);
  new DataView(bmp.buffer).setInt32(18, 10, true);
  new DataView(bmp.buffer).setInt32(22, -20, true);
  expect((await h.call("MediaRead", { action: "info", file_path: h.file("obraz.bmp", bmp) })).text).toContain("bmp 10×20");
  expect((await h.call("MediaRead", { action: "info", file_path: h.file("obraz.gif", GIF) })).text).toContain("gif 320×240");
});

test("audio zwraca transkrypcję z sygnaturami czasu, językiem, plikiem słów i napisami", async () => {
  const audio = joined(tone(4), silence(1), tone(4), silence(1), tone(2));
  const h = start({ env: { DANACO_TOOLS_MEDIA_AUDIO_CHUNK_S: "5" }, stub: { audio } });
  const wav = h.file("nagranie.wav", wavBytes());
  const event = await h.call("MediaRead", { action: "audio", file_path: wav, start_s: 2, end_s: 14 });
  const data = event.data as { details: string; subtitles: string; words: number };
  expect(event.text).toStartWith("Transkrypcja: 12,0 s, słowa: " + data.words + ", język nierozpoznany, pewność: 90%, słowa z czasem: " + data.details + ", napisy: " + data.subtitles + "\n[0:02] Dzień dobry, tu test.");
  expect(h.backends.calls.audio).toEqual([{ startS: 2, endS: 14 }]);
  expect(h.backends.calls.speech.length).toBeGreaterThan(1);
  expect(readFileSync(data.subtitles, "utf8")).toStartWith("1\n00:00:02,000 --> ");
  const words = JSON.parse(readFileSync(data.details, "utf8")).words as Array<{ text: string; startS: number }>;
  expect(words[0]).toMatchObject({ text: "Dzień", startS: 2 });
  expect(words.map((word) => word.startS)).toEqual([...words.map((word) => word.startS)].sort((left, right) => left - right));
  const plain = await h.call("MediaRead", { action: "audio", file_path: wav, timestamps: "none" });
  expect(plain.text.split("\n")[1]).toStartWith("Dzień dobry, tu test. Dzień dobry");
});

test("audio odrzuca błędny zakres, nagranie za długie i plik bez dźwięku", async () => {
  const h = start({ env: { DANACO_TOOLS_MEDIA_AUDIO_MAX_S: "5" } });
  const wav = h.file("nagranie.wav", wavBytes());
  expect((await h.call("MediaRead", { action: "audio", file_path: wav, start_s: 5, end_s: 4 })).text).toStartWith("ERR invalid_argument: Koniec zakresu (4 s) musi być większy od początku (5 s).");
  expect((await h.call("MediaRead", { action: "audio", file_path: wav })).text).toStartWith("ERR too_long: Zakres ma 12 s; limit to 5 s.");
  expect((await h.call("MediaRead", { action: "audio", file_path: wav, end_s: 4 })).text).toStartWith("Transkrypcja: ");
  await harness?.close();
  const silent = start({ stub: { probe: { streams: [{ index: 0, kind: "video", codec: "h264", durationS: 3, width: 4, height: 4 }] } } });
  expect((await silent.call("MediaRead", { action: "audio", file_path: MP4 })).text).toStartWith("ERR no_audio: Plik " + MP4 + " nie zawiera ścieżki dźwiękowej.");
});

test("video zapisuje klatki kluczowe w katalogu sesji, czyta z nich tekst i transkrybuje dźwięk", async () => {
  const h = start({ stub: { ocrText: () => "Napis  na\nklatce" } });
  const event = await h.call("MediaRead", { action: "video", file_path: MP4, interval_s: 5, max_frames: 3 });
  const data = event.data as { frames: Array<{ time_s: number; path: string }>; details: string; words: number };
  expect(event.text).toStartWith("mp4; czas 0:12 (12,0 s); obraz h264 640×360 25,00 kl./s; dźwięk aac 48000 Hz, kanały: 2, język pol; napisy subrip; strumień bin_data; tytuł: Film próbny\nKlatki kluczowe: 3 w " + join(h.sessionDir, "native", "media", "video"));
  expect(event.text).toContain("Tekst na klatkach:\n[0:00] Napis na klatce\nTranskrypcja (5,0 s, słowa: " + data.words);
  expect(data.frames.map((frame) => frame.time_s)).toEqual([0, 5, 10]);
  expect(data.frames.every((frame) => existsSync(frame.path) && frame.path.startsWith(h.sessionDir))).toBe(true);
  expect(data.frames[1]?.path).toEndWith("frame-0002-5s.jpg");
  expect(JSON.parse(readFileSync(data.details, "utf8")).frames).toHaveLength(3);
  const bare = await h.call("MediaRead", { action: "video", file_path: MP4, ocr: false, transcribe: false, max_frames: 1 });
  expect(bare.text.split("\n")).toHaveLength(2);
});

test("video respektuje limit klatek Operatora, pomija tekst niepewny i wymaga obrazu", async () => {
  const h = start({ env: { DANACO_TOOLS_MEDIA_VIDEO_MAX_FRAMES: "2" }, stub: { ocrText: () => "", keyframes: 9 } });
  const event = await h.call("MediaRead", { action: "video", file_path: MP4, max_frames: 50, transcribe: false, start_s: 3, end_s: 9 });
  expect(event.text).toContain("Klatki kluczowe: 2 w ");
  expect(event.text).not.toContain("Tekst na klatkach");
  await harness?.close();
  const audioOnly = start({ stub: { probe: { streams: [{ index: 0, kind: "audio", codec: "mp3", durationS: 3, sampleRate: 44_100, channels: 2 }] } } });
  expect((await audioOnly.call("MediaRead", { action: "video", file_path: MP4 })).text).toStartWith("ERR no_video: Plik " + MP4 + " nie zawiera obrazu.");
});

test("info rozpoznaje typ po treści: PDF, dźwięk, wideo, tekst i plik nieznany", async () => {
  const h = start();
  expect((await h.call("MediaRead", { action: "info", file_path: h.file("skan.dat", "%PDF-1.5\n") })).text).toBe("dokument PDF (application/pdf), 9 B\nstrony: 3, warstwa tekstowa pierwszej strony: jest");
  expect((await h.call("MediaRead", { action: "info", file_path: h.file("nagranie.wav", wavBytes()) })).text).toStartWith("dźwięk wav (audio/wav), 31,3 kB\nmp4; czas 0:12");
  expect((await h.call("MediaRead", { action: "info", file_path: MP4 })).text).toStartWith("wideo mp4 (video/mp4), 125,5 kB\n");
  expect((await h.call("MediaRead", { action: "info", file_path: h.file("notatka.md", "# Tytuł\n") })).text).toBe("tekst text (text/plain), 9 B");
  expect((await h.call("MediaRead", { action: "info", file_path: h.file("dane.bin", new Uint8Array([0, 1, 2, 3])) })).text).toBe("typ nierozpoznany (application/octet-stream), 4 B");
  for (const [name, bytes, label] of [["a.flac", [0x66, 0x4c, 0x61, 0x43], "dźwięk flac"], ["a.mkv", [0x1a, 0x45, 0xdf, 0xa3], "wideo matroska"]] as const) {
    expect((await h.call("MediaRead", { action: "info", file_path: h.file(name, new Uint8Array([...bytes, 0, 0, 0, 0, 0, 0, 0, 0])) })).text).toStartWith(label);
  }
});

test("wynik dłuższy niż limit zachowuje wiersz podsumowania i wskazuje plik pełnego wyniku", async () => {
  const h = start({ stub: { ocrText: () => "Długi wiersz tekstu rozpoznanego. ".repeat(120) } });
  const event = await h.call("MediaRead", { action: "ocr", file_path: PNG });
  expect(event.text).toStartWith("Strony: 1, znaki: ");
  expect(event.text).toMatch(/\[pominięto [0-9]+ zn\.; pełny wynik: \//);
  expect(readFileSync(event.resultPath, "utf8")).toContain("Długi wiersz tekstu rozpoznanego. Długi");
  const short = await h.call("MediaRead", { action: "ocr", file_path: PNG, max_chars: 120 });
  expect(short.text.length).toBeLessThan(400);
});

test("moduł niedostępny daje jednoznaczny błąd zamiast wyniku", async () => {
  const h = start({ stub: { fail: { ocr: new ToolError("backend_unavailable", "Moduł rozpoznawania tekstu niedostępny: brak pliku zasobu ocr/pol.traineddata.") } } });
  const event = await h.call("MediaRead", { action: "ocr", file_path: PNG });
  expect(event.isError).toBe(true);
  expect(event.text).toStartWith("ERR backend_unavailable: Moduł rozpoznawania tekstu niedostępny: brak pliku zasobu ocr/pol.traineddata.");
});

test("wywołanie bez pliku albo z parametrem innego polecenia jest odrzucane w potwierdzeniu", () => {
  const h = start();
  expect(h.executor.submit("MediaRead", { action: "ocr" }).accepted).toBe(false);
  expect(h.executor.submit("MediaRead", { action: "info", file_path: PNG, interval_s: 2 }).text).toContain("interval_s");
  expect(h.executor.submit("MediaRead", { file_path: PNG }).accepted).toBe(false);
});
