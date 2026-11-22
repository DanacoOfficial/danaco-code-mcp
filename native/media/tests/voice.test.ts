// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { ManualClock } from "../../core/testing.ts";
import { Gate, frames, mediaHarness, silence, tone, wavBytes } from "./helpers.ts";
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

/** Uruchamia polecenie strumieniowe z rolą Operatora i czeka, aż narzędzie zacznie odbierać strumień. */
async function open(h: MediaHarness, input: Record<string, unknown>): Promise<string> {
  const receipt = h.executor.submit("MediaVoice", input, { role: "operator" });
  expect(receipt.text).toStartWith("work-");
  await h.client.joined(String(input["stream"]));
  return receipt.id ?? "";
}

test("polecenia inicjowane przez Operatora wymagają roli Operatora", () => {
  const h = start();
  for (const input of [{ action: "listen", stream: "mic" }, { action: "talk", stream: "mic" }, { action: "stop" }]) {
    const receipt = h.executor.submit("MediaVoice", input);
    expect(receipt.accepted).toBe(false);
    expect(receipt.text).toStartWith("ERR operator_required: Polecenie " + input.action + " wymaga roli Operatora.");
  }
});

test("voices podaje głosy i głos domyślny ustawiony przez Operatora", async () => {
  const h = start({ env: { DANACO_TOOLS_MEDIA_VOICE: "darkman" } });
  const event = await h.call("MediaVoice", { action: "voices" });
  expect(event.text).toBe("gosia: Gosia, język pl, 22050 Hz\ndarkman: Darkman, język pl, 22050 Hz, domyślny");
});

test("speak zapisuje nagranie w katalogu sesji; bez roli Operatora nie wysyła dźwięku klientowi", async () => {
  const h = start();
  const event = await h.call("MediaVoice", { action: "speak", text: "Dzień dobry. Mam 2 pliki.", rate: 2 });
  const data = event.data as { path: string; seconds: number; streamed: boolean };
  expect(event.text).toBe("Odczyt: 0,5 s, zdania: 2, głos: gosia, tempo: 2,00\n" + data.path);
  expect(data.path).toStartWith(join(h.sessionDir, "native", "media", "voice", "voice-1-work-1-1"));
  expect(readFileSync(data.path).subarray(0, 4).toString()).toBe("RIFF");
  expect(readFileSync(data.path).length).toBe(44 + 2 * Math.round(0.25 * 22_050) * 2);
  expect(h.backends.calls.voice.map((call) => call.sentences[0])).toEqual(["dʑˈɛɲ dˈɔbrɨ.", "mˈam dvˈa plˈiki."]);
  expect(h.backends.calls.voice[0]).toMatchObject({ voice: "gosia", rate: 2 });
  expect(data.streamed).toBe(false);
  expect(h.client.events).toHaveLength(0);
});

test("speak z rolą Operatora wysyła klientowi stany i fragmenty dźwięku do odtworzenia", async () => {
  const h = start();
  const event = await h.call("MediaVoice", { action: "speak", text: "Pierwsze zdanie. Drugie zdanie.", voice: "darkman" }, "operator");
  expect(event.text).toContain("głos: darkman, tempo: 1,00, strumień wysłany do klienta");
  const audio = h.client.of("audio");
  expect(audio.map((chunk) => chunk.seq)).toEqual([1, 2, 3, 4]);
  expect(audio.map((chunk) => chunk.last)).toEqual([false, false, false, true]);
  expect(audio[0]).toMatchObject({ session: "voice-1", rate: 22_050 });
  expect(Buffer.from(audio[0]?.data ?? "", "base64").length).toBe(2 * Math.round(0.25 * 22_050));
  expect(h.client.of("state").map((state) => state.state)).toEqual(["speaking", "finished"]);
  const log = readFileSync(join(h.sessionDir, "native", "media", "voice", "events.jsonl"), "utf8").trim().split("\n").map((line) => JSON.parse(line) as { type: string; data?: unknown });
  expect(log.filter((entry) => entry.type === "audio").every((entry) => typeof entry.data === "number")).toBe(true);
  await h.call("MediaVoice", { action: "speak", text: "Bez odtwarzania.", playback: false }, "operator");
  expect(h.client.of("audio")).toHaveLength(4);
});

test("speak czyta ostatnią odpowiedź agenta i odrzuca brak treści", async () => {
  const h = start({ env: { DANACO_TOOLS_MEDIA_VOICE_MAX_CHARS: "40" } });
  expect((await h.call("MediaVoice", { action: "speak" })).text).toStartWith("ERR empty_text: Agent nie udzielił jeszcze odpowiedzi do odczytu.");
  h.agent.last = "Zadanie wykonane.";
  await h.call("MediaVoice", { action: "speak", source: "last_reply", text: "pominięty" });
  expect(h.backends.calls.voice[0]?.sentences).toEqual(["zadˈaɲʲɛ vɨkɔnˈanɛ."]);
  expect((await h.call("MediaVoice", { action: "speak", text: "x".repeat(41) })).text).toStartWith("ERR too_long: Tekst ma 41 znaków; limit odczytu to 40.");
  const empty = await h.call("MediaVoice", { action: "speak", text: "… !!!" }, "operator");
  expect(empty.text).toStartWith("ERR empty_text: Tekst do odczytu nie zawiera słów.");
  expect(h.client.of("error")[0]).toMatchObject({ code: "empty_text" });
  expect(h.client.of("state").at(-1)?.state).toBe("failed");
  const status = await h.call("MediaVoice", { action: "status" });
  expect(status.text).toContain("voice-2 speak failed (empty_text), tury: 0");
  expect(status.text).not.toContain("speak stopped");
  await harness?.close();
  const alone = start({ without: ["agent"] });
  expect((await alone.call("MediaVoice", { action: "speak", source: "last_reply" })).text).toStartWith("ERR service_missing: Źródło odpowiedzi agenta nie jest podłączone.");
});

test("listen z pliku zwraca treść wiadomości Operatora do pola czatu albo wysyła ją do agenta", async () => {
  const h = start();
  const wav = h.file("dyktowanie.wav", wavBytes());
  const typed = await h.call("MediaVoice", { action: "listen", file_path: wav }, "operator");
  expect(typed.text).toBe("Dyktowanie: 5,0 s, słowa: 4, wstawiono do pola czatu\nDzień dobry, tu test.");
  expect(h.client.of("transcript")).toEqual([{ type: "transcript", session: "voice-1", final: true, text: "Dzień dobry, tu test.", target: "input" }]);
  expect(h.agent.messages).toEqual([]);
  const sent = await h.call("MediaVoice", { action: "listen", file_path: wav, target: "send" }, "operator");
  expect(sent.text).toStartWith("Dyktowanie: 5,0 s, słowa: 4, wysłano do agenta\n");
  expect(h.agent.messages).toEqual(["Dzień dobry, tu test."]);
  expect((await h.call("MediaVoice", { action: "listen" }, "operator")).text).toStartWith("ERR invalid_argument: Polecenie listen wymaga parametru file_path albo stream.");
});

test("listen bez klienta i bez kanału agenta opisuje, co stało się z treścią", async () => {
  const h = start({ without: ["client", "agent"], stub: { audio: silence(0) } });
  const wav = h.file("dyktowanie.wav", wavBytes());
  expect((await h.call("MediaVoice", { action: "listen", file_path: wav }, "operator")).text).toBe("Dyktowanie: 0,0 s, słowa: 0, brak rozpoznanej mowy\n");
  expect((await h.call("MediaVoice", { action: "listen", stream: "mic" }, "operator")).text).toStartWith("ERR service_missing: Strumień dźwięku wymaga podłączonego klienta z mikrofonem.");
  await harness?.close();
  const offline = start({ without: ["client", "agent"] });
  const file = offline.file("dyktowanie.wav", wavBytes());
  expect((await offline.call("MediaVoice", { action: "listen", file_path: file }, "operator")).text).toContain("słowa: 4, treść do wstawienia w pole czatu\n");
  expect((await offline.call("MediaVoice", { action: "listen", file_path: file, target: "send" }, "operator")).text).toContain("kanał rozmowy z agentem nie jest podłączony, treść nie została wysłana");
});

test("listen ze strumienia wysyła transkrypcję częściową i kończy wypowiedź po ciszy", async () => {
  const h = start({ env: { DANACO_TOOLS_MEDIA_PARTIAL_MS: "1000" } });
  const id = await open(h, { action: "listen", stream: "mic" });
  expect(h.channel.of("result")).toHaveLength(0);
  h.client.push("mic", ...frames(silence(0.5)), ...frames(tone(2.5)));
  const partial = await h.client.next((event) => event.type === "transcript" && !event.final);
  expect(partial).toMatchObject({ final: false, target: "input", text: "Dzień dobry, tu test." });
  h.client.push("mic", ...frames(silence(1)));
  const event = await h.channel.result(id);
  expect(event.text).toMatch(/^Dyktowanie: 3,[0-9] s, słowa: 4, wstawiono do pola czatu\nDzień dobry, tu test\.$/);
  expect(h.client.of("state").map((state) => state.state)).toEqual(["listening", "recognizing", "finished"]);
  expect(h.client.subscribed("mic")).toBe(false);
});

test("listen ze strumienia kończy się po ramce końca, po limicie długości i po bezczynności", async () => {
  const clock = new ManualClock();
  const h = start({ clock, env: { DANACO_TOOLS_MEDIA_TALK_MAX_UTTERANCE_S: "1", DANACO_TOOLS_MEDIA_TALK_IDLE_S: "30" } });
  const limited = await open(h, { action: "listen", stream: "a" });
  h.client.push("a", ...frames(tone(1.5)));
  expect((await h.channel.result(limited)).text).toMatch(/^Dyktowanie: 1,[0-9] s, słowa: 4/);
  const ended = await open(h, { action: "listen", stream: "b" });
  h.client.push("b", ...frames(tone(0.5)), { type: "interrupt" }, { type: "end" }, ...frames(tone(0.5)));
  expect((await h.channel.result(ended)).text).toMatch(/^Dyktowanie: 0,[0-9] s, słowa: 4/);
  const idle = await open(h, { action: "listen", stream: "c" });
  h.client.push("c", ...frames(silence(0.4)));
  clock.advance(30_000);
  expect((await h.channel.result(idle)).text).toBe("Dyktowanie: 0,0 s, słowa: 0, brak rozpoznanej mowy\n");
});

test("talk z pliku prowadzi jedną turę: wypowiedź, wiadomość do agenta, odczyt odpowiedzi", async () => {
  const h = start();
  const event = await h.call("MediaVoice", { action: "talk", file_path: h.file("pytanie.wav", wavBytes()), voice: "darkman" }, "operator");
  const data = event.data as { path: string };
  expect(event.text).toBe("Rozmowa: tury: 1, odczyt: " + data.path + "\nOperator: Dzień dobry, tu test.\nAgent: Odpowiedź pierwsza. Odpowiedź druga.");
  expect(existsSync(data.path)).toBe(true);
  expect(h.agent.messages).toEqual(["Dzień dobry, tu test."]);
  expect(h.client.events.map((item) => (item.type === "state" ? item.state : item.type)).filter((name) => name !== "audio")).toEqual(["recognizing", "transcript", "thinking", "reply", "speaking", "finished"]);
  expect(h.client.of("transcript")[0]?.target).toBe("talk");
  expect((await h.call("MediaVoice", { action: "talk" }, "operator")).text).toStartWith("ERR invalid_argument: Polecenie talk wymaga parametru file_path albo parametru stream");
});

test("talk wymaga kanału rozmowy z agentem i zgłasza brak mowy w pliku", async () => {
  const h = start({ without: ["agent"] });
  expect((await h.call("MediaVoice", { action: "talk", stream: "mic" }, "operator")).text).toStartWith("ERR service_missing: Rozmowa głosowa wymaga podłączonego kanału rozmowy z agentem.");
  await harness?.close();
  const mute = start({ stub: { audio: silence(0) } });
  expect((await mute.call("MediaVoice", { action: "talk", file_path: mute.file("cisza.wav", wavBytes()) }, "operator")).text).toBe("Rozmowa: brak rozpoznanej mowy w pliku.");
});

test("talk w strumieniu: mowa Operatora przerywa odczyt i staje się następną wypowiedzią", async () => {
  const gate = new Gate();
  const h = start({ stub: { gate } });
  h.agent.replies = ["Pierwsze zdanie. Drugie zdanie. Trzecie zdanie.", "Koniec."];
  const id = await open(h, { action: "talk", stream: "mic", silence_ms: 400 });
  const speaking = gate.arrival();
  h.client.push("mic", ...frames(tone(1)), ...frames(silence(0.6)));
  await speaking;
  h.client.push("mic", ...frames(tone(0.5)));
  for (let index = 0; index < 10; index += 1) gate.open();
  await h.client.next((event) => event.type === "interrupted");
  expect(h.client.of("interrupted")).toEqual([{ type: "interrupted", session: "voice-1", reason: "speech" }]);
  expect(h.backends.calls.voice).toHaveLength(1);
  h.client.push("mic", ...frames(silence(0.6)));
  await h.client.next((event) => event.type === "reply" && event.text === "Koniec.");
  const mark = h.client.events.length;
  await h.client.next((event) => event.type === "state" && event.state === "listening", mark);
  h.client.push("mic", { type: "end" });
  const event = await h.channel.result(id);
  const data = event.data as { lastPath: string; turns: number };
  expect(event.text).toBe("Rozmowa: tury: 2, koniec: koniec strumienia, ostatni odczyt: " + data.lastPath + "\nAgent: Koniec.");
  expect(h.agent.messages).toHaveLength(2);
  expect(h.client.of("state").at(-1)?.state).toBe("finished");
  expect(h.client.subscribed("mic")).toBe(false);
});

test("talk w strumieniu: sygnał klienta przerywa odczyt, a bezczynność kończy rozmowę", async () => {
  const gate = new Gate();
  const clock = new ManualClock();
  const h = start({ stub: { gate }, clock, env: { DANACO_TOOLS_MEDIA_TALK_IDLE_S: "20" } });
  const id = await open(h, { action: "talk", stream: "mic" });
  const speaking = gate.arrival();
  h.client.push("mic", ...frames(tone(1)), ...frames(silence(1)));
  await speaking;
  h.client.push("mic", { type: "interrupt" });
  gate.open();
  await h.client.next((event) => event.type === "interrupted" && event.reason === "client");
  const mark = h.client.events.length;
  await h.client.next((event) => event.type === "state" && event.state === "listening", mark);
  clock.advance(20_000);
  const event = await h.channel.result(id);
  expect(event.text).toStartWith("Rozmowa: tury: 1, koniec: bezczynność, ostatni odczyt: ");
});

test("stop zatrzymuje czynną rozmowę, a status pokazuje sesje i dostępność funkcji", async () => {
  const h = start();
  expect((await h.call("MediaVoice", { action: "stop" }, "operator")).text).toBe("Brak czynnej sesji głosowej.");
  const id = await open(h, { action: "talk", stream: "mic" });
  const running = await h.call("MediaVoice", {});
  expect(running.text).toStartWith("Sesje czynne: 1, zakończone: 0, klient: podłączony, kanał agenta: podłączony, głos domyślny: gosia\nvoice-1 talk listening, tury: 0, głos: gosia, zadanie: " + id);
  expect(running.text).toContain("ocr: dostępny (stub-ocr)\nspeech: ERR backend_unavailable: Moduł speech niedostępny: brak pliku zasobu.");
  expect((await h.call("MediaVoice", { action: "stop", session_id: "voice-9" }, "operator")).text).toStartWith("ERR not_found: Sesja głosowa voice-9 nie istnieje.");
  const stopped = await h.call("MediaVoice", { action: "stop", session_id: "voice-1" }, "operator");
  expect(stopped.text).toBe("Zatrzymano: voice-1 (talk)");
  const event = await h.channel.result(id);
  expect(event.text).toStartWith("Rozmowa: tury: 0, koniec: zatrzymanie");
  expect(h.client.of("interrupted")).toEqual([{ type: "interrupted", session: "voice-1", reason: "stop" }]);
  const after = await h.call("MediaVoice", { action: "status" });
  expect(after.text).toStartWith("Sesje czynne: 0, zakończone: 1");
  expect(after.text).toEndWith("voice-1 talk stopped, tury: 0, głos: gosia, zadanie: " + id);
  expect(JSON.parse(readFileSync(join(h.sessionDir, "native", "media", "voice", "state.json"), "utf8")).sessions[0].state).toBe("stopped");
});
