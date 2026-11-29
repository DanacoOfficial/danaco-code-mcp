// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterAll, afterEach, expect, test } from "bun:test";
import { existsSync, lstatSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { temporarySession } from "../../core/testing.ts";
import { AssetStore, fileDigest, loadManifest } from "../assets.ts";
import type { AssetManifest } from "../assets.ts";
import { voiceMetadata, voiceTokens } from "../assets/build.ts";
import { USAGE, main as prepareMain } from "../assets/prepare.ts";
import { SilenceDetector, decodeChunk, encodeChunk, encodeWav, frameLevels, resample, slice, splitAtSilence } from "../audio.ts";
import { detectLanguage } from "../language.ts";
import { digitWords, expandNumbers, numberWords } from "../numbers.ts";
import { phonemize, phrasePhonemes, splitSentences } from "../phonemes.ts";
import { readMediaSettings } from "../settings.ts";
import { encodeBmp, imageHeader, sniff } from "../sniff.ts";
import { toSrt, tokensToWords, wordsToSegments } from "../transcript.ts";
import { Gate, joined, mediaHarness, silence, tone, wavBytes } from "./helpers.ts";
import type { MediaHarness } from "./helpers.ts";

const scratch = temporarySession("danaco-media-units-");
let harness: MediaHarness | null = null;

afterEach(async () => {
  await harness?.close();
  harness = null;
});
afterAll(() => rmSync(scratch, { recursive: true, force: true }));

const VOICE_CONFIG = { audio: { sample_rate: 22_050 }, espeak: { voice: "pl" }, language: { name_english: "Polish" }, num_speakers: 1, phoneme_id_map: { _: [0], a: [14], " ": [3] } };

test("liczebniki główne mają poprawne formy rzędów wielkości", () => {
  const cases: Array<[string, string]> = [
    ["0", "zero"], ["7", "siedem"], ["12", "dwanaście"], ["21", "dwadzieścia jeden"], ["115", "sto piętnaście"], ["1000", "tysiąc"], ["2000", "dwa tysiące"],
    ["5000", "pięć tysięcy"], ["12000", "dwanaście tysięcy"], ["22000", "dwadzieścia dwa tysiące"], ["1000000", "milion"], ["2500000", "dwa miliony pięćset tysięcy"],
    ["7000000000", "siedem miliardów"], ["0042", "czterdzieści dwa"], ["2026", "dwa tysiące dwadzieścia sześć"],
  ];
  for (const [digits, words] of cases) expect(numberWords(digits)).toBe(words);
  expect(numberWords("1234567890123")).toBe(digitWords("1234567890123"));
  expect(digitWords("907")).toBe("dziewięć zero siedem");
});

test("zapisy liczbowe i znaki są rozwijane do słów", () => {
  expect(expandNumbers("3,14")).toBe("trzy przecinek czternaście");
  expect(expandNumbers("0,05")).toBe("zero przecinek zero pięć");
  expect(expandNumbers("Mam 12 zł i 1 000 punktów")).toBe("Mam dwanaście złotych i tysiąc punktów");
  expect(expandNumbers("50% + 2 = 52 & 3€ $")).toBe("pięćdziesiąt procent   plus  dwa  równa się  pięćdziesiąt dwa  i  trzy euro   dolarów ");
});

test("zapis fonemów wyrazów zgadza się z wymową wzorcową głosów", () => {
  const cases: Array<[string, string]> = [
    ["dzień dobry", "dʑˈɛɲ dˈɔbrɨ"], ["książka", "kɕˈɔ̃ʃka"], ["pięć", "pʲˈɛɲtɕ"], ["ręka", "rˈɛŋka"], ["dąb", "dˈɔmp"], ["kwiat", "kfʲˈat"], ["trzeba", "tʃˈɛba"],
    ["wszystko", "fʃˈɨstkɔ"], ["także", "tˈaɡʒɛ"], ["jabłko", "jˈapkɔ"], ["chleb", "xlˈɛp"], ["niebo", "ɲʲˈɛbɔ"], ["dzisiaj", "dʑˈiɕaj"], ["miasto", "mʲˈastɔ"],
    ["hiena", "xjˈɛna"], ["nauka", "naˈuka"], ["europa", "ɛwrˈɔpa"], ["marznąć", "mˈarznɔɲtɕ"], ["drzwi", "dʒvˈi"], ["szczęście", "ʃtʃˈɛɲɕtɕɛ"], ["język", "jˈɛ̃zɨk"],
    ["bank", "bˈaŋk"], ["chiny", "çˈinɨ"], ["bilet", "bʲˈilɛt"], ["biały", "bjˈawɨ"], ["muzeum", "muzˈɛum"], ["wziął", "vʑˈɔw"], ["mózg", "mˈusk"], ["polityka", "pɔlˈitɨka"],
    ["zrobiliśmy", "zrɔbʲˈiliɕmɨ"], ["do domu", "dɔ dˈɔmu"], ["bez domu", "bˈɛz dˈɔmu"], ["od tego", "ɔt tˈɛɡɔ"], ["z nami", "z nˈami"], ["w szkole", "f ʃkˈɔlɛ"], ["taxi", "tˈaksi"],
    ["ile", "ˈilɛ"], ["iloraz", "ilˈɔras"], ["jod", "jˈɔt"], ["pauza", "pˈawza"], ["pięćdziesiąt", "pʲɛɲdʑˈɛɕɔnt"], ["błąd", "bwˈɔnt"], ["wątek", "vˈɔntɛk"], ["mąż", "mˈɔ̃ʃ"],
  ];
  for (const [words, phonemes] of cases) expect(phrasePhonemes(words.split(" ")).join(" ")).toBe(phonemes);
});

test("tekst jest dzielony na zdania z interpunkcją, liczbami słownie i skrótowcami literowanymi", () => {
  expect(phonemize("Mam 3 pliki PDF. Czy to działa?\nTak!")).toEqual(["mˈam tʃˈɨ plˈiki pˈɛ dˈɛ ˈɛf.", "tʃɨ tɔ dʑˈawa?", "tˈak!"]);
  expect(phonemize("Tak, nie; może: zobaczymy")).toEqual(["tˈak, ɲʲˈɛ; mˈɔʒɛ: zɔbatʃˈɨmɨ"]);
  expect(phonemize("... 123 !!!")).toEqual(["stˈɔ dvadʑˈɛɕtɕa tʃˈɨ!!!"]);
  expect(phonemize("— … !")).toEqual([]);
  const long = splitSentences(("słowo, " + "wyraz ".repeat(20)).repeat(6) + "koniec.");
  expect(long.length).toBeGreaterThan(2);
  expect(long.every((sentence) => sentence.length <= 280)).toBe(true);
  expect(splitSentences("a".repeat(100) + " " + "b".repeat(250)).map((part) => part.length)).toEqual([100, 250]);
});

test("język tekstu jest rozpoznawany po słowach funkcyjnych", () => {
  expect(detectLanguage("To jest nagranie w języku polskim i nie ma w nim błędów").language).toBe("pl");
  expect(detectLanguage("This is the recording of the meeting and it was long").language).toBe("en");
  expect(detectLanguage("Das ist nicht der Plan und wir sind auch nicht fertig").language).toBe("de");
  expect(detectLanguage("xyz qwerty asdf zxcv")).toEqual({ language: "und", share: 0 });
  expect(detectLanguage("tak")).toEqual({ language: "und", share: 0 });
});

test("plik WAV, fragmenty strumienia i zmiana częstotliwości zachowują dźwięk", () => {
  const audio = tone(0.5, 16_000);
  const wav = encodeWav(audio);
  const view = new DataView(wav.buffer);
  expect(Buffer.from(wav.subarray(0, 4)).toString() + Buffer.from(wav.subarray(8, 16)).toString()).toBe("RIFFWAVEfmt ");
  expect([view.getUint32(4, true), view.getUint16(22, true), view.getUint32(24, true), view.getUint16(34, true), view.getUint32(40, true)]).toEqual([wav.length - 8, 1, 16_000, 16, 16_000]);
  const back = decodeChunk(encodeChunk(audio.samples));
  expect(back.length).toBe(audio.samples.length);
  expect(Math.abs((back[100] ?? 0) - (audio.samples[100] ?? 0))).toBeLessThan(0.001);
  expect(resample(audio, 8000).samples.length).toBe(4000);
  expect(resample(audio, 16_000).samples).toBe(audio.samples);
  expect(resample(silence(0), 8000).samples.length).toBe(0);
  expect(decodeChunk(encodeChunk(new Float32Array([2, -2])))[0]).toBeCloseTo(1, 2);
});

test("nagranie jest dzielone w ciszy, a wykrywacz zgłasza początek i koniec mowy", () => {
  const audio = joined(tone(3), silence(0.5), tone(3), silence(0.5), tone(1));
  const spans = splitAtSilence(audio, 4);
  expect(spans.length).toBe(3);
  expect(spans[0]?.endS).toBeGreaterThan(3);
  expect(spans[0]?.endS).toBeLessThanOrEqual(3.5);
  expect(spans.at(-1)?.endS).toBe(8);
  expect(slice(audio, spans[1] ?? { startS: 0, endS: 0 }).samples.length).toBeGreaterThan(0);
  expect(splitAtSilence(tone(2), 4)).toEqual([{ startS: 0, endS: 2 }]);
  expect(frameLevels(tone(0.1)).length).toBe(5);
  const detector = new SilenceDetector(400);
  expect(detector.push(silence(0.3))).toBe("none");
  expect(detector.push(tone(0.2))).toBe("speech_start");
  expect(detector.active).toBe(true);
  expect(detector.push(silence(0.2))).toBe("none");
  expect(detector.push(silence(0.3))).toBe("speech_end");
  expect(detector.active).toBe(false);
});

test("typ pliku wynika z treści, a nagłówki obrazów podają wymiary", () => {
  const bytes = (text: string, at = 0, size = 64): Uint8Array => {
    const buffer = new Uint8Array(size);
    buffer.set(new TextEncoder().encode(text), at);
    return buffer;
  };
  expect(sniff(bytes("ftypM4A ", 4))).toMatchObject({ kind: "audio", format: "m4a" });
  expect(sniff(bytes("ftypqt  ", 4))).toMatchObject({ kind: "video", format: "mov" });
  expect(sniff(bytes("ftypisom", 4))).toMatchObject({ kind: "video", format: "mp4" });
  expect(sniff(bytes("ftypavif", 4))).toMatchObject({ kind: "image", format: "avif", mime: "image/avif" });
  expect(sniff(bytes("ftypheic", 4))).toMatchObject({ kind: "image", format: "heif" });
  expect(sniff(bytes("RIFF\0\0\0\0AVI "))).toMatchObject({ kind: "video", format: "avi" });
  expect(sniff(bytes("RIFF\0\0\0\0XXXX")).kind).toBe("unknown");
  expect(sniff(bytes("OggS"))).toMatchObject({ kind: "audio", format: "ogg" });
  expect(sniff(bytes("ID3"))).toMatchObject({ kind: "audio", format: "mp3" });
  expect(sniff(new Uint8Array([0xff, 0xfb, 0x90, 0]))).toMatchObject({ format: "mp3" });
  expect(sniff(new Uint8Array([0x49, 0x49, 0x2a, 0x00, 8, 0, 0, 0]))).toMatchObject({ kind: "image", format: "tiff" });
  expect(sniff(new Uint8Array(0)).kind).toBe("unknown");
  expect(imageHeader(new Uint8Array(10), "png")).toBeNull();
  expect(imageHeader(new Uint8Array([0xff, 0xd8, 0xff, 0xd9, ...new Array<number>(40).fill(0)]), "jpeg")).toBeNull();
  expect(imageHeader(new Uint8Array(64), "tiff")).toBeNull();
  const broken = new Uint8Array([0xff, 0xd8, 0xff, 0xe1, 0, 12, 0x45, 0x78, 0x69, 0x66, 0, 0, 0x49, 0x49, 0x2a, 0, 0xff, 0xc0, 0, 11, 8, 0, 4, 0, 6, ...new Array<number>(20).fill(0)]);
  expect(imageHeader(broken, "jpeg")).toEqual({ width: 6, height: 4, exif: {} });
  const bmp = encodeBmp({ width: 3, height: 2, rgba: new Uint8Array([255, 0, 0, 255, ...new Array<number>(20).fill(9)]) });
  expect(bmp.length).toBe(54 + 12 * 2);
  expect([...bmp.subarray(54, 57)]).toEqual([0, 0, 255]);
  expect(imageHeader(bmp, "bmp")).toMatchObject({ width: 3, height: 2 });
});

test("ustawienia Operatora mają wartości domyślne i granice", () => {
  const defaults = readMediaSettings({});
  expect(defaults).toMatchObject({ assetsVerify: "full", threads: 4, ocrLanguages: ["pol", "eng"], ocrMaxPages: 50, pdfDpi: 200, voice: "gosia", talkSilenceMs: 800, talkIdleMs: 300_000, cache: true });
  expect(defaults.assetsDir).toEndWith(join("media", "assets", "store"));
  const changed = readMediaSettings({ DANACO_TOOLS_MEDIA_ASSETS_DIR: "/zasoby", DANACO_TOOLS_MEDIA_ASSETS_VERIFY: "size", DANACO_TOOLS_MEDIA_THREADS: "999", DANACO_TOOLS_MEDIA_OCR_LANGUAGES: "deu, X1,eng", DANACO_TOOLS_MEDIA_PDF_DPI: "abc", DANACO_TOOLS_MEDIA_CACHE: "0" });
  expect(changed).toMatchObject({ assetsDir: "/zasoby", assetsVerify: "size", threads: 64, ocrLanguages: ["deu", "eng"], pdfDpi: 200, cache: false });
  expect(readMediaSettings({ DANACO_TOOLS_MEDIA_OCR_LANGUAGES: "!!" }).ocrLanguages).toEqual(["pol", "eng"]);
});

test("zasób głosu dostaje metadane modelu i tablicę symboli", () => {
  const metadata = voiceMetadata(VOICE_CONFIG);
  const text = Buffer.from(metadata).toString("latin1");
  expect(metadata[0]).toBe(0x72);
  for (const pair of ["model_type\x12\x04vits", "comment\x12\x05piper", "language\x12\x06Polish", "sample_rate\x12\x0522050", "n_speakers\x12\x011"]) expect(text).toContain(pair);
  expect(voiceTokens(VOICE_CONFIG)).toBe("_ 0\na 14\n  3\n");
  const long = voiceMetadata({ ...VOICE_CONFIG, language: { name_english: "x".repeat(200) } });
  expect(Buffer.from(long).toString("latin1")).toContain("x".repeat(200));
});

/** Katalog źródeł i wykaz zasobów próbnych: plik łączony dowiązaniem, model głosu i tablica symboli. */
function sampleManifest(name: string): { manifestPath: string; dir: string; sources: string } {
  const sources = join(scratch, name, "sources");
  mkdirSync(sources, { recursive: true });
  writeFileSync(join(sources, "dane.bin"), "dane modelu");
  writeFileSync(join(sources, "glos.onnx"), "ONNX");
  writeFileSync(join(sources, "glos.onnx.json"), JSON.stringify(VOICE_CONFIG));
  const asset = (id: string, file: string, source: string, build: string): Record<string, unknown> => ({ id, group: id.split("-")[0], file, bytes: 0, sha256: "", source: join(sources, source), license: "test", build });
  const manifest = { version: 1, assets: [asset("ocr-pol", "ocr/pol.bin", "dane.bin", "link"), asset("voice-model", "voice/glos.onnx", "glos.onnx", "voice_model"), asset("voice-tokens", "voice/glos.tokens.txt", "glos.onnx.json", "voice_tokens")], voices: [] };
  const manifestPath = join(scratch, name, "manifest.json");
  writeFileSync(manifestPath, JSON.stringify(manifest));
  return { manifestPath, dir: join(scratch, name, "store"), sources };
}

test("polecenie przygotowania tworzy katalog zasobów, zapisuje skróty w wykazie i wykrywa niezgodność", async () => {
  const sample = sampleManifest("prepare");
  const lines: string[] = [];
  const run = (...argv: string[]): Promise<number> => prepareMain(["--dir", sample.dir, "--manifest", sample.manifestPath, ...argv], (text) => lines.push(text));
  expect(await run("--check")).toBe(1);
  expect(lines).toEqual(["ocr-pol\tbrak", "voice-model\tbrak", "voice-tokens\tbrak"]);
  expect(await run("--write-manifest")).toBe(0);
  expect(lstatSync(join(sample.dir, "ocr", "pol.bin")).isSymbolicLink()).toBe(true);
  expect(readFileSync(join(sample.dir, "voice", "glos.onnx")).length).toBe(4 + voiceMetadata(VOICE_CONFIG).length);
  expect(readFileSync(join(sample.dir, "voice", "glos.tokens.txt"), "utf8")).toBe(voiceTokens(VOICE_CONFIG));
  const written = loadManifest(sample.manifestPath);
  expect(written.assets[0]).toMatchObject({ bytes: 11, sha256: await fileDigest(join(sample.sources, "dane.bin")) });
  lines.length = 0;
  expect(await run()).toBe(0);
  expect(lines.every((line) => line.endsWith("\tzgodny"))).toBe(true);
  writeFileSync(join(sample.dir, "voice", "glos.tokens.txt"), "_ 0\na 15\n  3\n");
  writeFileSync(join(sample.sources, "dane.bin"), "inne dane, dłuższe");
  lines.length = 0;
  expect(await run("--check")).toBe(1);
  expect(lines).toEqual(["ocr-pol\tzły rozmiar 20 zamiast 11", "voice-model\tzgodny", "voice-tokens\tzły skrót SHA-256"]);
  expect(await prepareMain(["--nieznana"], (text) => lines.push(text))).toBe(2);
  expect(await prepareMain(["--help"], (text) => lines.push(text))).toBe(0);
  expect(lines.at(-1)).toBe(USAGE);
});

test("brak pliku źródłowego jest zgłaszany przy przygotowaniu zasobów", async () => {
  const sample = sampleManifest("missing");
  rmSync(join(sample.sources, "glos.onnx"));
  const lines: string[] = [];
  expect(await prepareMain(["--dir", sample.dir, "--manifest", sample.manifestPath, "--write-manifest"], (text) => lines.push(text))).toBe(1);
  expect(lines[1]).toBe("voice-model\tbrak źródła " + join(sample.sources, "glos.onnx"));
});

test("katalog zasobów odmawia pliku brakującego, o złym rozmiarze i o złym skrócie", async () => {
  const dir = join(scratch, "store");
  mkdirSync(join(dir, "ocr"), { recursive: true });
  writeFileSync(join(dir, "ocr", "a.bin"), "abc");
  const manifest: AssetManifest = {
    version: 1,
    voices: [],
    assets: [
      { id: "ocr-a", group: "ocr", file: "ocr/a.bin", bytes: 3, sha256: await fileDigest(join(dir, "ocr", "a.bin")), source: "", license: "", build: "link" },
      { id: "ocr-b", group: "ocr", file: "ocr/b.bin", bytes: 3, sha256: "", source: "", license: "", build: "link" },
      { id: "speech-c", group: "speech", file: "ocr/a.bin", bytes: 4, sha256: "", source: "", license: "", build: "link" },
      { id: "speech-d", group: "speech", file: "ocr/a.bin", bytes: 3, sha256: "00", source: "", license: "", build: "link" },
    ],
  };
  const store = new AssetStore(dir, "full", manifest);
  expect(store.path("ocr-a")).toBe(join(dir, "ocr", "a.bin"));
  expect(store.group("ocr").map((asset) => asset.id)).toEqual(["ocr-a", "ocr-b"]);
  expect(store.status()).toEqual([
    { id: "ocr-a", group: "ocr", present: true, bytes: 3, expected: 3 },
    { id: "ocr-b", group: "ocr", present: false, bytes: 0, expected: 3 },
    { id: "speech-c", group: "speech", present: true, bytes: 3, expected: 4 },
    { id: "speech-d", group: "speech", present: true, bytes: 3, expected: 3 },
  ]);
  await store.require("ocr", ["ocr-a"]);
  writeFileSync(join(dir, "ocr", "a.bin"), "xyz");
  await store.require("ocr", ["ocr-a"]);
  expect(store.require("ocr", ["ocr-b"])).rejects.toThrow("Moduł ocr niedostępny: brak pliku zasobu ocr/b.bin.");
  expect(store.require("mowy", ["speech-c"])).rejects.toThrow("Moduł mowy niedostępny: zasób ocr/a.bin ma rozmiar 3 zamiast 4.");
  expect(store.require("mowy", ["speech-d"])).rejects.toThrow("ma inny skrót SHA-256 niż wykaz zasobów");
  expect(() => store.entry("brak")).toThrow("zasób brak nie występuje w wykazie zasobów");
  await new AssetStore(dir, "size", manifest).require("mowy", ["speech-d"]);
});

test("jednostki modelu mowy składają się w słowa, odcinki i napisy", () => {
  const tokens = [" Ala", " ma", "▁ko", "ta", ".", " ", " Potem", " cisza"].map((text, index) => ({ text, startS: index < 6 ? index * 0.2 : 5 + index, endS: index < 6 ? index * 0.2 + 0.2 : 5.5 + index, confidence: index === 3 ? 0.5 : 0.9 }));
  const words = tokensToWords(tokens, 10);
  expect(words.map((word) => word.text)).toEqual(["Ala", "ma", "kota.", "Potem", "cisza"]);
  expect(words[2]).toMatchObject({ startS: 10.4, confidence: 0.5 });
  const segments = wordsToSegments(words);
  expect(segments.map((segment) => segment.text)).toEqual(["Ala ma kota.", "Potem cisza"]);
  expect(toSrt(segments.slice(0, 1))).toBe("1\n00:00:10,000 --> 00:00:11,000\nAla ma kota.\n");
  const long = wordsToSegments(Array.from({ length: 60 }, (_unused, index) => ({ text: "wyraz", startS: index * 0.3, endS: index * 0.3 + 0.2, confidence: 1 })));
  expect(long.length).toBe(2);
  expect(wordsToSegments([])).toEqual([]);
  const apart = wordsToSegments([{ text: "raz", startS: 0, endS: 0.2, confidence: 1 }, { text: "dwa", startS: 5, endS: 5.2, confidence: 1 }]);
  expect(apart).toEqual([{ startS: 0, endS: 0.2, text: "raz" }, { startS: 5, endS: 5.2, text: "dwa" }]);
});

test("zatrzymana transkrypcja zwraca część rozpoznaną i nie trafia do pamięci podręcznej", async () => {
  const speechGate = new Gate();
  harness = mediaHarness({ env: { DANACO_TOOLS_MEDIA_AUDIO_CHUNK_S: "5" }, stub: { speechGate, audio: joined(tone(4), silence(1), tone(4), silence(1), tone(4)) } });
  const wav = harness.file("nagranie.wav", wavBytes());
  const arrived = speechGate.arrival();
  const receipt = harness.executor.submit("MediaRead", { action: "audio", file_path: wav });
  await arrived;
  harness.executor.stop(receipt.id ?? "", "test");
  speechGate.open();
  const event = await harness.channel.result(receipt.id);
  expect(event.state).toBe("stopped");
  expect(readFileSync(event.resultPath, "utf8")).toContain("wynik częściowy po zatrzymaniu");
  for (let index = 0; index < 5; index += 1) speechGate.open();
  const again = await harness.call("MediaRead", { action: "audio", file_path: wav });
  expect((again.data as { cached: boolean; partial: boolean })).toMatchObject({ cached: false, partial: false });
});

test("wpis pamięci podręcznej bez pliku pochodnego jest liczony ponownie", async () => {
  harness = mediaHarness();
  const png = join(import.meta.dir, "fixtures", "tekst.png");
  const first = await harness.call("MediaRead", { action: "ocr", file_path: png });
  rmSync((first.data as { details: string }).details);
  const second = await harness.call("MediaRead", { action: "ocr", file_path: png });
  expect((second.data as { cached: boolean }).cached).toBe(false);
  expect(existsSync((second.data as { details: string }).details)).toBe(true);
  await harness.close();
  harness = mediaHarness({ env: { DANACO_TOOLS_MEDIA_CACHE: "0" } });
  await harness.call("MediaRead", { action: "ocr", file_path: png });
  expect(((await harness.call("MediaRead", { action: "ocr", file_path: png })).data as { cached: boolean }).cached).toBe(false);
});
