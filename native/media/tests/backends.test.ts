// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterAll, expect, test } from "bun:test";
import { existsSync, readFileSync, rmSync } from "node:fs";
import { join } from "node:path";
import { temporarySession } from "../../core/testing.ts";
import { resample } from "../audio.ts";
import { InProcessBackends, sharedBackends } from "../backends/index.ts";
import { phonemize } from "../phonemes.ts";
import { readMediaSettings } from "../settings.ts";
import { encodeBmp } from "../sniff.ts";
import { FIXTURES, assetsReady, mediaHarness } from "./helpers.ts";

/** Testy modułów rzeczywistych wymagają katalogu zasobów przygotowanego poleceniem `assets/prepare.ts`. */
const real = test.skipIf(!assetsReady());
const TIMEOUT = 120_000;
const PNG = join(FIXTURES, "tekst.png");
const WAV = join(FIXTURES, "mowa.wav");
const MP4 = join(FIXTURES, "film.mp4");
const backends = sharedBackends(readMediaSettings(process.env));
const scratch = temporarySession("danaco-media-real-");

afterAll(async () => {
  await backends.close();
  rmSync(scratch, { recursive: true, force: true });
});

/** Dokument PDF z jedną stroną tekstu krojem wbudowanym w czytnik. */
function simplePdf(lines: string[]): Uint8Array {
  const content = "BT /F1 28 Tf 50 740 Td 40 TL " + lines.map((line) => "(" + line + ") Tj T*").join(" ") + " ET";
  const bodies = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
    "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
    "<< /Length " + content.length + " >>\nstream\n" + content + "\nendstream",
    "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
  ];
  let text = "%PDF-1.4\n";
  const offsets = bodies.map((body, index) => {
    const offset = text.length;
    text += index + 1 + " 0 obj\n" + body + "\nendobj\n";
    return offset;
  });
  const start = text.length;
  text += "xref\n0 6\n0000000000 65535 f \n" + offsets.map((offset) => String(offset).padStart(10, "0") + " 00000 n \n").join("") + "trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n" + start + "\n%%EOF\n";
  return new TextEncoder().encode(text);
}

real("rozpoznawanie tekstu czyta polskie znaki z obrazu i podaje położenie wierszy", async () => {
  const ocr = await backends.ocr();
  expect(ocr.languages()).toEqual(["pol", "eng"]);
  const page = await ocr.recognize({ image: new Uint8Array(readFileSync(PNG)), languages: ["pol", "eng"], layout: "auto" });
  expect(page.text).toBe("Zażółć gęślą jaźń\nFaktura numer 2026");
  expect(page.confidence).toBeGreaterThan(80);
  expect(page.lines).toHaveLength(2);
  expect(page.lines[1]?.box[1]).toBeGreaterThan(page.lines[0]?.box[1] ?? 0);
  const line = await ocr.recognize({ image: new Uint8Array(readFileSync(PNG)), languages: ["pol"], layout: "sparse" });
  expect(line.text).toContain("Faktura numer 2026");
  expect(ocr.recognize({ image: new Uint8Array(0), languages: ["xxx"], layout: "auto" })).rejects.toThrow("brak danych języka xxx; dostępne: pol, eng");
}, TIMEOUT);

real("odczyt PDF zwraca warstwę tekstową i raster strony nadający się do rozpoznania", async () => {
  const document = await (await backends.pdf()).open(simplePdf(["Faktura numer 2026/11/19", "Kwota 1500 PLN"]));
  expect(document.pages).toBe(1);
  expect(await document.text(0)).toBe("Faktura numer 2026/11/19\nKwota 1500 PLN");
  const bitmap = await document.render(0, 2);
  document.close();
  expect([bitmap.width, bitmap.height, bitmap.rgba.length]).toEqual([1224, 1584, 1224 * 1584 * 4]);
  const page = await (await backends.ocr()).recognize({ image: encodeBmp(bitmap), languages: ["pol", "eng"], layout: "auto" });
  expect(page.text).toContain("Faktura numer 2026/11/19");
  expect(page.text).toContain("Kwota 1500 PLN");
}, TIMEOUT);

real("dekodowanie podaje parametry pliku, dźwięk w zakresie czasu, klatki kluczowe i obraz", async () => {
  const decode = await backends.decode();
  const probe = await decode.probe(MP4);
  expect(probe.format).toContain("mp4");
  expect(probe.durationS).toBeGreaterThan(3);
  expect(probe.streams.map((stream) => stream.kind + " " + stream.codec)).toEqual(["video mpeg4", "audio aac"]);
  expect(probe.streams[0]).toMatchObject({ width: 640, height: 240 });
  expect(probe.streams[1]).toMatchObject({ sampleRate: 22_050, channels: 1 });
  const whole = await decode.audio(WAV, 16_000, { startS: 0, endS: 0 });
  const seconds = whole.samples.length / 16_000;
  expect(Math.abs(seconds - (readFileSync(WAV).length - 44) / 32_000)).toBeLessThan(0.1);
  const part = await decode.audio(MP4, 16_000, { startS: 1, endS: 2 });
  expect(part.samples.length / 16_000).toBeGreaterThan(0.9);
  expect(part.samples.length / 16_000).toBeLessThan(1.3);
  const frames: Array<{ timeS: number; head: number[]; width: number }> = [];
  expect(await decode.keyframes(MP4, { startS: 0, endS: 0, intervalS: 1, limit: 3 }, (frame) => void frames.push({ timeS: frame.timeS, head: [...frame.jpeg.subarray(0, 2)], width: frame.width }))).toBe(3);
  expect(frames.map((frame) => Math.round(frame.timeS))).toEqual([0, 1, 2]);
  expect(frames.every((frame) => frame.head[0] === 0xff && frame.head[1] === 0xd8 && frame.width === 640)).toBe(true);
  expect(await decode.keyframes(MP4, { startS: 2, endS: 2.5, intervalS: 0, limit: 9 }, () => undefined)).toBe(1);
  const bitmap = await decode.image(PNG);
  expect([bitmap.width, bitmap.height]).toEqual([720, 260]);
  expect([...bitmap.rgba.subarray(0, 4)]).toEqual([255, 255, 255, 255]);
  expect(decode.audio(PNG, 16_000, { startS: 0, endS: 0 })).rejects.toThrow("nie zawiera ścieżki dźwiękowej");
  expect(decode.image(WAV)).rejects.toThrow("nie zawiera obrazu");
  expect(decode.probe(join(FIXTURES, "make.ts"))).rejects.toThrow("Nie udało się zdekodować pliku");
}, TIMEOUT);

real("rozpoznawanie mowy zwraca polski tekst z czasem jednostek", async () => {
  const speech = await backends.speech();
  const audio = await (await backends.decode()).audio(WAV, speech.rate, { startS: 0, endS: 0 });
  const result = await speech.transcribe(audio);
  expect(result.text).toBe("Dzień dobry, to jest próba rozpoznawania mowy w języku polskim.");
  expect(result.tokens.length).toBeGreaterThan(10);
  expect(result.tokens.every((token, index) => token.confidence > 0 && token.confidence <= 1 && token.startS >= (result.tokens[index - 1]?.startS ?? 0))).toBe(true);
  expect(await speech.transcribe({ samples: new Float32Array(1599), rate: 16_000 })).toEqual({ text: "", tokens: [] });
  expect(speech.transcribe({ samples: new Float32Array(10), rate: 8000 })).rejects.toThrow("dźwięk ma częstotliwość 8000 Hz zamiast 16000");
}, TIMEOUT);

real("synteza mowy daje nagranie zrozumiałe dla rozpoznawania mowy", async () => {
  const voice = await backends.voice();
  expect(voice.voices().map((item) => item.id)).toEqual(["gosia", "darkman", "mc_speech"]);
  const audio = await voice.synthesize({ sentences: phonemize("Narzędzie działa poprawnie. Wynik zapisano w katalogu sesji."), voice: "darkman", rate: 1 });
  expect(audio.rate).toBe(22_050);
  expect(audio.samples.length / audio.rate).toBeGreaterThan(2);
  const heard = await (await backends.speech()).transcribe(resample(audio, 16_000));
  expect(heard.text.toLowerCase()).toContain("narzędzie działa poprawnie");
  expect(heard.text.toLowerCase()).toContain("katalogu sesji");
  const fast = await voice.synthesize({ sentences: phonemize("Narzędzie działa poprawnie."), voice: "darkman", rate: 2 });
  const slow = await voice.synthesize({ sentences: phonemize("Narzędzie działa poprawnie."), voice: "darkman", rate: 1 });
  expect(fast.samples.length).toBeLessThan(slow.samples.length * 0.7);
  expect((await voice.synthesize({ sentences: ["€€"], voice: "gosia", rate: 1 })).samples.length).toBe(0);
  expect(voice.synthesize({ sentences: ["a"], voice: "nikt", rate: 1 })).rejects.toThrow("nieznany głos nikt; dostępne: gosia, darkman, mc_speech");
}, TIMEOUT);

real("stan funkcji podaje bibliotekę albo przyczynę braku zasobów", async () => {
  expect(sharedBackends(readMediaSettings(process.env))).toBe(backends);
  expect((await backends.describe()).map((state) => state.feature + ":" + state.available)).toEqual(["ocr:true", "pdf:true", "decode:true", "speech:true", "voice:true"]);
  const empty = new InProcessBackends(readMediaSettings({ DANACO_TOOLS_MEDIA_ASSETS_DIR: scratch }));
  const states = await empty.describe();
  expect(states.map((state) => state.available)).toEqual([false, true, true, false, false]);
  expect(states[0]?.reason).toBe("ERR backend_unavailable: Moduł ocr niedostępny: brak pliku zasobu ocr/pol.traineddata. Zasoby przygotowuje polecenie: bun native/media/assets/prepare.ts.");
  expect((await empty.speech()).transcribe({ samples: new Float32Array(16_000), rate: 16_000 })).rejects.toThrow("Moduł rozpoznawania mowy niedostępny: brak pliku zasobu speech/encoder.int8.onnx.");
  expect((await empty.voice()).synthesize({ sentences: ["a"], voice: "gosia", rate: 1 })).rejects.toThrow("Moduł syntezy mowy niedostępny: brak pliku zasobu voice/gosia.onnx.");
  await empty.close();
}, TIMEOUT);

real("narzędzia z modułami rzeczywistymi czytają film i prowadzą turę rozmowy", async () => {
  const harness = mediaHarness({ without: ["backends"] });
  try {
    const video = await harness.call("MediaRead", { action: "video", file_path: MP4, interval_s: 2, max_frames: 2, max_chars: 4000 });
    expect(video.text).toStartWith("mp4; czas 0:0");
    expect(video.text).toContain("obraz mpeg4 640×240");
    expect(video.text).toContain("Klatki kluczowe: 2 w ");
    expect(video.text).toMatch(/Tekst na klatkach:\n\[0:00\] .*Faktura numer 2026/);
    expect(video.text).toMatch(/język pl, pewność: [0-9]+%\):\n\[0:00\] Dzień dobry, to jest próba rozpoznawania mowy w języku polskim\./);
    const frame = (video.data as { frames: Array<{ path: string }> }).frames[0]?.path ?? "";
    expect(existsSync(frame) && frame.startsWith(harness.sessionDir)).toBe(true);
    const image = await harness.call("MediaRead", { action: "image", file_path: PNG, describe: false });
    expect(image.text).toMatch(/^png 720×260, 12,9 kB\nTekst \(pewność [0-9]+%\): Zażółć gęślą jaźń\nFaktura numer 2026$/);
    harness.agent.replies = ["Rozumiem. Zaczynam pracę."];
    const talk = await harness.call("MediaVoice", { action: "talk", file_path: WAV }, "operator");
    expect(harness.agent.messages).toEqual(["Dzień dobry, to jest próba rozpoznawania mowy w języku polskim."]);
    const spoken = (talk.data as { path: string }).path;
    const reply = await (await backends.speech()).transcribe(await (await backends.decode()).audio(spoken, 16_000, { startS: 0, endS: 0 }));
    expect(reply.text.toLowerCase()).toContain("zaczynam pracę");
  } finally {
    await harness.close();
  }
}, TIMEOUT);

real("brak zasobów w katalogu Operatora wyłącza funkcję z jednoznacznym komunikatem", async () => {
  const harness = mediaHarness({ without: ["backends"], env: { DANACO_TOOLS_MEDIA_ASSETS_DIR: scratch } });
  try {
    const ocr = await harness.call("MediaRead", { action: "ocr", file_path: PNG });
    expect(ocr.text).toBe("ERR backend_unavailable: Moduł rozpoznawania tekstu niedostępny: brak pliku zasobu ocr/pol.traineddata. Zasoby przygotowuje polecenie: bun native/media/assets/prepare.ts.");
    const speak = await harness.call("MediaVoice", { action: "speak", text: "Dzień dobry." });
    expect(speak.text).toStartWith("ERR backend_unavailable: Moduł syntezy mowy niedostępny: brak pliku zasobu voice/gosia.onnx.");
    const info = await harness.call("MediaRead", { action: "info", file_path: MP4 });
    expect(info.text).toStartWith("wideo mp4 (video/mp4)");
  } finally {
    await harness.close();
  }
}, TIMEOUT);
