// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { existsSync, mkdirSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import type { Clock, EnvSource, ResultEvent } from "../../core/index.ts";
import { createHarness, temporarySession } from "../../core/testing.ts";
import type { TestHarness } from "../../core/testing.ts";
import { encodeChunk, encodeWav } from "../audio.ts";
import { SERVICES, loadManifest, readMediaSettings, tools } from "../index.ts";
import type { Bitmap, InputFrame, Keyframe, MediaBackends, MediaProbe, ModelRequest, OcrRequest, Pcm, SessionModelPort, SpeechResult, VoiceAgentPort, VoiceClientPort, VoiceEvent, VoiceRequest } from "../index.ts";

const FIXTURES = join(import.meta.dir, "fixtures");
const SPEECH_RATE = 16_000;

/** `true`, gdy katalog zasobów zawiera komplet plików z wykazu; testy modułów rzeczywistych tego wymagają. */
function assetsReady(): boolean {
  const directory = readMediaSettings(process.env).assetsDir;
  return loadManifest().assets.every((asset) => existsSync(join(directory, asset.file)));
}

/** Dźwięk próbny: ton o stałej głośności udający mowę. */
function tone(seconds: number, rate = SPEECH_RATE, level = 0.3): Pcm {
  const samples = new Float32Array(Math.round(seconds * rate));
  for (let index = 0; index < samples.length; index += 1) samples[index] = level * Math.sin((2 * Math.PI * 220 * index) / rate);
  return { samples, rate };
}

function silence(seconds: number, rate = SPEECH_RATE): Pcm {
  return { samples: new Float32Array(Math.round(seconds * rate)), rate };
}

function joined(...parts: Pcm[]): Pcm {
  const samples = new Float32Array(parts.reduce((sum, part) => sum + part.samples.length, 0));
  let offset = 0;
  for (const part of parts) {
    samples.set(part.samples, offset);
    offset += part.samples.length;
  }
  return { samples, rate: parts[0]?.rate ?? SPEECH_RATE };
}

/** Ramki wejściowe klienta po 100 ms z podanego dźwięku. */
function frames(audio: Pcm): InputFrame[] {
  const size = audio.rate / 10;
  const found: InputFrame[] = [];
  for (let start = 0; start < audio.samples.length; start += size) found.push({ type: "audio", seq: found.length + 1, rate: audio.rate, data: encodeChunk(audio.samples.subarray(start, start + size)) });
  return found;
}

interface StubOptions {
  probe?: Partial<MediaProbe>;
  audio?: Pcm;
  keyframes?: number;
  /** Tekst rozpoznany na obrazie; funkcja dostaje żądanie. */
  ocrText?: (request: OcrRequest) => string;
  pdfPages?: string[];
  /** Bramka syntezy: kolejne wywołania czekają na zwolnienie przez test. */
  gate?: Gate;
  /** Bramka rozpoznawania mowy. */
  speechGate?: Gate;
  fail?: Partial<Record<"ocr" | "pdf" | "decode" | "speech" | "voice", Error>>;
}

/** Bramka zdarzeń testu: `open` zwalnia najstarsze oczekujące wywołanie. */
class Gate {
  private readonly holds: Array<() => void> = [];
  private readonly arrivals: Array<() => void> = [];
  private free = 0;

  pass(): Promise<void> {
    this.arrivals.shift()?.();
    if (this.free > 0) {
      this.free -= 1;
      return Promise.resolve();
    }
    return new Promise((resolve) => this.holds.push(resolve));
  }

  open(): void {
    const hold = this.holds.shift();
    if (hold === undefined) this.free += 1;
    else hold();
  }

  /** Obietnica spełniana, gdy następne wywołanie dotrze do bramki. */
  arrival(): Promise<void> {
    return new Promise((resolve) => this.arrivals.push(resolve));
  }
}

interface StubBackends extends MediaBackends {
  calls: { ocr: OcrRequest[]; speech: number[]; voice: VoiceRequest[]; audio: Array<{ startS: number; endS: number }>; render: number[]; image: string[] };
}

const BITMAP: Bitmap = { width: 2, height: 2, rgba: new Uint8Array(16).fill(255) };

function stubProbe(options: StubOptions): MediaProbe {
  return {
    format: "mov,mp4,m4a",
    durationS: 12,
    bitRate: 128_000,
    tags: { title: "Film próbny" },
    streams: [
      { index: 0, kind: "video", codec: "h264", durationS: 12, width: 640, height: 360, fps: 25 },
      { index: 1, kind: "audio", codec: "aac", durationS: 12, sampleRate: 48_000, channels: 2, language: "pol" },
      { index: 2, kind: "subtitle", codec: "subrip", durationS: 0 },
      { index: 3, kind: "other", codec: "bin_data", durationS: 0 },
    ],
    ...options.probe,
  };
}

function stubSpeech(audio: Pcm): SpeechResult {
  const seconds = audio.samples.length / audio.rate;
  const words = [" Dzie", "ń", " dobry", ",", " tu", " test", "."];
  const step = seconds / words.length;
  return { text: "Dzień dobry, tu test.", tokens: words.map((text, index) => ({ text, startS: index * step, endS: (index + 1) * step, confidence: 0.9 })) };
}

/** Moduły przetwarzania zastąpione zaślepkami o wyniku zależnym wyłącznie od wejścia. */
function stubBackends(options: StubOptions = {}): StubBackends {
  const calls: StubBackends["calls"] = { ocr: [], speech: [], voice: [], audio: [], render: [], image: [] };
  const failing = async (name: keyof NonNullable<StubOptions["fail"]>): Promise<void> => {
    const error = options.fail?.[name];
    if (error !== undefined) throw error;
  };
  return {
    calls,
    ocr: async () => {
      await failing("ocr");
      return {
        name: "stub-ocr",
        languages: () => ["pol", "eng"],
        close: async () => undefined,
        recognize: async (request) => {
          calls.ocr.push(request);
          const text = options.ocrText?.(request) ?? "Tekst pewny\nszum";
          const lines = text.split("\n").filter((line) => line !== "").map((line, index) => ({ text: line, confidence: line === "szum" ? 30 : 92, box: [0, index * 10, 100, index * 10 + 9] as [number, number, number, number] }));
          return { text, confidence: lines.length === 0 ? 0 : 80, lines };
        },
      };
    },
    pdf: async () => {
      await failing("pdf");
      return {
        name: "stub-pdf",
        open: async () => {
          const pages = options.pdfPages ?? ["Warstwa tekstowa strony pierwszej.", "", "Trzecia strona z warstwą tekstową."];
          return { pages: pages.length, text: (page) => pages[page] ?? "", render: async (page) => (calls.render.push(page), BITMAP), close: () => undefined };
        },
      };
    },
    decode: async () => {
      await failing("decode");
      return {
        name: "stub-decode",
        probe: async () => stubProbe(options),
        audio: async (_path, rate, range) => {
          calls.audio.push({ startS: range.startS, endS: range.endS });
          return options.audio ?? joined(tone(2, rate), silence(1, rate), tone(2, rate));
        },
        keyframes: async (_path, request, onFrame, signal) => {
          let count = 0;
          for (let index = 0; index < Math.min(options.keyframes ?? 3, request.limit) && signal?.aborted !== true; index += 1) {
            const frame: Keyframe = { timeS: request.startS + index * Math.max(1, request.intervalS), width: 640, height: 360, jpeg: new Uint8Array([0xff, 0xd8, 0xff, index]) };
            await onFrame(frame);
            count += 1;
          }
          return count;
        },
        image: async (path) => (calls.image.push(path), BITMAP),
      };
    },
    speech: async () => {
      await failing("speech");
      return {
        name: "stub-speech",
        rate: SPEECH_RATE,
        transcribe: async (audio) => {
          calls.speech.push(audio.samples.length);
          await options.speechGate?.pass();
          return audio.samples.length === 0 ? { text: "", tokens: [] } : stubSpeech(audio);
        },
      };
    },
    voice: async () => {
      await failing("voice");
      return {
        name: "stub-voice",
        voices: () => [{ id: "gosia", label: "Gosia", language: "pl", sampleRate: 22_050 }, { id: "darkman", label: "Darkman", language: "pl", sampleRate: 22_050 }],
        synthesize: async (request) => {
          calls.voice.push(request);
          await options.gate?.pass();
          return tone(0.5 / request.rate, 22_050);
        },
      };
    },
    describe: async () => [{ feature: "ocr", library: "stub-ocr", available: true, reason: "" }, { feature: "speech", library: "stub-speech", available: false, reason: "ERR backend_unavailable: Moduł speech niedostępny: brak pliku zasobu." }],
    close: async () => undefined,
  };
}

/** Klient okienkowy w pamięci: zapis zdarzeń narzędzia i podawanie ramek mikrofonu. */
class ClientStub implements VoiceClientPort {
  readonly events: VoiceEvent[] = [];
  private readonly receivers = new Map<string, (frame: InputFrame) => void>();
  private readonly joins = new Map<string, () => void>();
  private waiters: Array<{ matches: (event: VoiceEvent) => boolean; resolve: (event: VoiceEvent) => void; from: number }> = [];

  subscribe(stream: string, receive: (frame: InputFrame) => void): () => void {
    this.receivers.set(stream, receive);
    this.joins.get(stream)?.();
    return () => void this.receivers.delete(stream);
  }

  emit(event: VoiceEvent): void {
    this.events.push(event);
    for (const waiter of this.waiters.filter((item) => item.matches(event))) {
      this.waiters = this.waiters.filter((item) => item !== waiter);
      waiter.resolve(event);
    }
  }

  /** Obietnica spełniana, gdy narzędzie zacznie odbierać strumień. */
  joined(stream: string): Promise<void> {
    if (this.receivers.has(stream)) return Promise.resolve();
    return new Promise((resolve) => this.joins.set(stream, resolve));
  }

  subscribed(stream: string): boolean {
    return this.receivers.has(stream);
  }

  push(stream: string, ...input: InputFrame[]): void {
    for (const frame of input) this.receivers.get(stream)?.(frame);
  }

  /** Najbliższe zdarzenie spełniające warunek, licząc od zdarzeń jeszcze nieodebranych tym wywołaniem. */
  next(matches: (event: VoiceEvent) => boolean, from = 0): Promise<VoiceEvent> {
    const present = this.events.slice(from).find(matches);
    if (present !== undefined) return Promise.resolve(present);
    return new Promise((resolve) => this.waiters.push({ matches, resolve, from }));
  }

  of<T extends VoiceEvent["type"]>(type: T): Array<Extract<VoiceEvent, { type: T }>> {
    return this.events.filter((event): event is Extract<VoiceEvent, { type: T }> => event.type === type);
  }
}

class AgentStub implements VoiceAgentPort {
  readonly messages: string[] = [];
  replies: string[] = [];
  last: string | null = null;
  gate: Gate | null = null;

  async message(text: string): Promise<void> {
    this.messages.push(text);
  }

  async reply(): Promise<string> {
    await this.gate?.pass();
    this.last = this.replies.shift() ?? "Odpowiedź pierwsza. Odpowiedź druga.";
    return this.last;
  }

  lastReply(): string | null {
    return this.last;
  }
}

class ModelStub implements SessionModelPort {
  readonly requests: ModelRequest[] = [];
  failure: Error | null = null;

  async describe(request: ModelRequest): Promise<{ text: string }> {
    this.requests.push(request);
    if (this.failure !== null) throw this.failure;
    return { text: " Opis modelu: zrzut ekranu. " };
  }
}

interface MediaHarness extends TestHarness {
  backends: StubBackends;
  client: ClientStub;
  agent: AgentStub;
  model: ModelStub;
  /** Katalog plików wejściowych testu. */
  files: string;
  /** Wywołuje narzędzie i zwraca zdarzenie wyniku. */
  call(tool: string, input: Record<string, unknown>, role?: "operator"): Promise<ResultEvent>;
  file(name: string, content: string | Uint8Array): string;
  close(): Promise<void>;
}

interface MediaHarnessOptions {
  stub?: StubOptions;
  env?: EnvSource;
  clock?: Clock;
  /** Interfejsy pomijane przy podłączeniu, np. `client`. */
  without?: Array<"client" | "agent" | "model" | "backends">;
  backends?: MediaBackends;
}

/** Wykonawca z narzędziami programu, zaślepkami modułów i interfejsów oraz katalogiem plików wejściowych. */
function mediaHarness(options: MediaHarnessOptions = {}): MediaHarness {
  const backends = stubBackends(options.stub);
  const client = new ClientStub();
  const agent = new AgentStub();
  const model = new ModelStub();
  const all: Record<string, unknown> = { backends: options.backends ?? backends, client, agent, model };
  const services: Record<string, unknown> = {};
  for (const [name, value] of Object.entries(all)) if (options.without?.includes(name as never) !== true) services[SERVICES[name as keyof typeof SERVICES]] = value;
  const harness = createHarness(tools, { program: "media", services, ...(options.env !== undefined ? { env: options.env } : {}), ...(options.clock !== undefined ? { clock: options.clock } : {}) });
  const files = temporarySession("danaco-media-files-");
  return {
    ...harness,
    backends,
    client,
    agent,
    model,
    files,
    call: async (tool, input, role) => {
      const receipt = harness.executor.submit(tool, input, role === undefined ? {} : { role });
      if (!receipt.accepted) throw new Error(receipt.text);
      return harness.channel.result(receipt.id);
    },
    file: (name, content) => {
      const path = join(files, name);
      mkdirSync(files, { recursive: true });
      writeFileSync(path, content);
      return path;
    },
    close: async () => {
      await harness.executor.shutdown();
      harness.cleanup();
      rmSync(files, { recursive: true, force: true });
    },
  };
}

/** Plik WAV z dźwiękiem próbnym. */
function wavBytes(seconds = 1): Uint8Array {
  return encodeWav(tone(seconds));
}

export { AgentStub, ClientStub, FIXTURES, Gate, ModelStub, SPEECH_RATE, assetsReady, frames, joined, mediaHarness, silence, stubBackends, tone, wavBytes };
export type { MediaHarness, StubBackends, StubOptions };
