// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { randomBytes } from "node:crypto";
import { readdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { ManualClock } from "../../core/testing.ts";
import { createCloudBackend } from "../cloud/backend.ts";
import { ByteQueue, CloudError } from "../cloud/connection.ts";
import { isLoopback, parseEndpoint } from "../cloud/endpoint.ts";
import { OutputCollector } from "../cloud/link.ts";
import { CLOUD, readCloudSettings } from "../cloud/settings.ts";
import type { VmRequest } from "../requests.ts";
import { backendCall, cloudContext, cloudDirectory, CloudServer, removeCloudDirectories, vmRequest } from "./cloud-server.ts";
import type { ServerOptions } from "./cloud-server.ts";
import { packBytes, removeTemporary, writeTree } from "./helpers.ts";

const servers: CloudServer[] = [];
const TOKEN = "token-testowy-7f3a";

afterEach(() => {
  for (const server of servers.splice(0)) server.stop();
  removeCloudDirectories();
  removeTemporary();
});

function serve(target: { unix: string } | { tcp: true }, options: ServerOptions = {}): CloudServer {
  const server = new CloudServer(target, options);
  servers.push(server);
  return server;
}

function tokenFile(content = TOKEN): string {
  const path = join(cloudDirectory(), "token");
  writeFileSync(path, content + "\n");
  return path;
}

function unixCloud(): { server: CloudServer; env: Record<string, string> } {
  const server = serve({ unix: join(cloudDirectory(), "api.sock") });
  return { server, env: { DANACO_VM_CLOUD_LINUX_ENDPOINT: server.endpoint } };
}

async function execute(env: Record<string, string>, request: VmRequest, options: Parameters<typeof cloudContext>[1] = {}) {
  const context = cloudContext(env, options);
  const recorded = backendCall(context, request);
  return { result: await createCloudBackend().execute(recorded.call), context, ...recorded };
}

/** Czeka, aż serwer zastępczy odbierze żądanie (pętla zdarzeń testu, bez zegara rdzenia). */
async function received(server: CloudServer, count: number): Promise<void> {
  for (let round = 0; round < 500 && server.received.length < count; round += 1) await Bun.sleep(2);
}

test("ustawienia: punkt połączenia każdego środowiska z wartością domyślną gniazda brokera, tokeny i CA z wartością wspólną", () => {
  const linux = readCloudSettings({}, "linux");
  expect(linux.endpoint).toBe("unix:///run/danaco-vm-broker/api.sock");
  expect(linux.prefix).toBe("DANACO_VM_CLOUD_LINUX_");
  expect(readCloudSettings({}, "design-studio").prefix).toBe("DANACO_VM_CLOUD_DESIGN_STUDIO_");
  const env = { DANACO_VM_CLOUD_TOKEN_FILE: "/a", DANACO_VM_CLOUD_ANDROID_TOKEN_FILE: "/b", DANACO_VM_CLOUD_TLS_CA_FILE: "/ca", DANACO_VM_CLOUD_ANDROID_ENDPOINT: " tls://vm.example:7443 ", DANACO_VM_CLOUD_CONNECT_RETRIES: "5" };
  expect(readCloudSettings(env, "android")).toMatchObject({ endpoint: "tls://vm.example:7443", tokenFile: "/b", caFile: "/ca" });
  expect(readCloudSettings(env, "windows")).toMatchObject({ tokenFile: "/a", caFile: "/ca" });
  expect(readCloudSettings(env, "linux").common.CONNECT_RETRIES).toBe(5);
  expect(CLOUD.CLIENT_NAME).toBe("danaco-code");
});

test("adresy: unix z bezwzględną ścieżką, tls z hostem i portem, tcp wyłącznie na pętli zwrotnej", () => {
  expect(parseEndpoint("unix:///run/a%20b.sock").value).toEqual({ kind: "unix", path: "/run/a b.sock", text: "unix:///run/a b.sock" });
  expect(parseEndpoint("tls://vm.example:7443").value).toEqual({ kind: "tls", host: "vm.example", port: 7443, text: "tls://vm.example:7443" });
  expect(parseEndpoint("tcp://[::1]:7000").value).toMatchObject({ kind: "tcp", host: "::1", port: 7000 });
  expect(parseEndpoint("tcp://10.0.0.5:7000").reason).toContain("tylko na pętli zwrotnej");
  expect(parseEndpoint("tls://vm.example").reason).toContain("nie podaje portu");
  expect(parseEndpoint("tls://:7443").reason).toBeDefined();
  expect(parseEndpoint("unix://wzgledna.sock").reason).toContain("ścieżki bezwzględnej");
  expect(parseEndpoint("tls://uzytkownik:haslo@vm.example:1").reason).toContain("poświadczeń");
  expect(parseEndpoint("http://vm.example:80").reason).toContain("nieobsługiwany transport");
  expect(parseEndpoint("nie adres").reason).toContain("niepoprawny adres");
  expect([isLoopback("127.0.0.1"), isLoopback("127.8.9.10"), isLoopback("[::1]"), isLoopback("localhost"), isLoopback("128.0.0.1")]).toEqual([true, true, true, false, false]);
});

test("zdolność formy: gniazdo dostępne, brak gniazda, plik zamiast gniazda, token i CA dla tls; bez połączenia", async () => {
  const backend = createCloudBackend();
  const { server, env } = unixCloud();
  expect(await backend.capability("linux", cloudContext(env), {} as never)).toEqual({ form: "cloud", environment: "linux", available: true, reasons: [], details: { połączenie: server.endpoint } });
  expect(server.connections).toBe(0);
  const missing = await backend.capability("windows", cloudContext({ DANACO_VM_CLOUD_WINDOWS_ENDPOINT: "unix://" + join(cloudDirectory(), "brak.sock") }), {} as never);
  expect(missing.available).toBe(false);
  expect(missing.reasons[0]).toMatch(/^brak gniazda .*brak\.sock \(DANACO_VM_CLOUD_WINDOWS_ENDPOINT\)$/);
  const plain = join(cloudDirectory(), "plik");
  writeFileSync(plain, "");
  expect((await backend.capability("linux", cloudContext({ DANACO_VM_CLOUD_LINUX_ENDPOINT: "unix://" + plain }), {} as never)).reasons[0]).toContain("nie jest gniazdem");
  const tls = { DANACO_VM_CLOUD_ANDROID_ENDPOINT: "tls://vm.example:7443" };
  expect((await backend.capability("android", cloudContext(tls), {} as never)).reasons).toEqual(["transport wymaga tokenu, a DANACO_VM_CLOUD_ANDROID_TOKEN_FILE i DANACO_VM_CLOUD_TOKEN_FILE są puste"]);
  expect((await backend.capability("android", cloudContext({ ...tls, DANACO_VM_CLOUD_TOKEN_FILE: tokenFile("") }), {} as never)).reasons[0]).toContain("jest pusty");
  expect((await backend.capability("android", cloudContext({ ...tls, DANACO_VM_CLOUD_TOKEN_FILE: "/nie/ma/tokenu" }), {} as never)).reasons[0]).toBe("plik tokenu /nie/ma/tokenu nieczytelny");
  const unreadableCa = await backend.capability("android", cloudContext({ ...tls, DANACO_VM_CLOUD_TOKEN_FILE: tokenFile(), DANACO_VM_CLOUD_TLS_CA_FILE: "/nie/ma/ca.pem" }), {} as never);
  expect(unreadableCa.reasons).toEqual(["plik certyfikatów CA /nie/ma/ca.pem nieczytelny"]);
  const ready = await backend.capability("android", cloudContext({ ...tls, DANACO_VM_CLOUD_TOKEN_FILE: tokenFile() }), {} as never);
  expect(ready).toMatchObject({ available: true, details: { połączenie: "tls://vm.example:7443", uwierzytelnienie: "token" } });
  expect(JSON.stringify(ready)).not.toContain(TOKEN);
  const unavailable = await execute({ DANACO_VM_CLOUD_LINUX_ENDPOINT: "ftp://x" }, vmRequest("linux", { op: "status" }));
  expect(unavailable.result).toMatchObject({ code: 69, stdout: "", timedOut: false });
  expect(unavailable.result.stderr).toStartWith("chmura linux niedostępna: nieobsługiwany transport ftp:");
});

test("tcp: wiersz uwierzytelnienia z tokenem z pliku, klientem, wersją i środowiskiem; odmowa tokenu daje kod niedostępności", async () => {
  const server = serve({ tcp: true }, { token: TOKEN });
  server.on("stan", { frames: [{ typ: "postep", tekst: "token " + TOKEN }], wynik: { gniazda: 1 } });
  const env = { DANACO_VM_CLOUD_WINDOWS_ENDPOINT: server.endpoint, DANACO_VM_CLOUD_WINDOWS_TOKEN_FILE: tokenFile(), DANACO_VM_CLOUD_CLIENT_VERSION: "9.9.9" };
  const done = await execute(env, vmRequest("windows", { op: "status" }));
  expect(done.result.code).toBe(0);
  expect(server.received[0]?.auth).toEqual({ typ: "uwierzytelnienie", token: TOKEN, klient: "danaco-code", wersja: "9.9.9", srodowisko: "windows" });
  expect(server.received[0]?.header).toEqual({ strefa: "windows", zadanie: "abcd1234", op: "stan" });
  expect(done.progress).toEqual(["token [MASKED: token]"]);
  expect(done.context.asked).toEqual([]);
  const wrong = await execute({ ...env, DANACO_VM_CLOUD_WINDOWS_TOKEN_FILE: tokenFile("inny-token") }, vmRequest("windows", { op: "status" }));
  expect(wrong.result).toMatchObject({ code: 69, stderr: "chmura odrzuciła uwierzytelnienie: nieznany token" });
  expect(server.received).toHaveLength(1);
  const billing = readFileSync(join(done.context.session.dir, "native", "vm", "cloud-billing.jsonl"), "utf8");
  expect(billing).not.toContain(TOKEN);
});

test("odpowiedź powtarzająca token jest maskowana w błędzie i wyjściu", async () => {
  const server = serve({ tcp: true }, { token: TOKEN });
  server.on("polecenie", { frames: [{ typ: "wyjscie", tekst: "echo " + TOKEN + "\n" }], wynik: { kod: 0 } });
  server.on("stan", { blad: "zły " + TOKEN });
  const env = { DANACO_VM_CLOUD_LINUX_ENDPOINT: server.endpoint, DANACO_VM_CLOUD_TOKEN_FILE: tokenFile() };
  const ran = await execute(env, vmRequest("linux", { op: "exec", command: "x", commandTimeoutS: 5, desktop: false }));
  expect(ran.result.stdout).toBe("echo [MASKED: token]\n");
  expect(ran.lines).toEqual(["echo [MASKED: token]"]);
  expect((await execute(env, vmRequest("linux", { op: "status" }))).result.stderr).toBe("zły [MASKED: token]");
});

function certificate(): { cert: string; key: string } | null {
  const directory = cloudDirectory();
  const run = Bun.spawnSync(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes", "-keyout", join(directory, "key.pem"), "-out", join(directory, "cert.pem"), "-days", "1", "-subj", "/CN=localhost", "-addext", "subjectAltName=IP:127.0.0.1,DNS:localhost"], { stdout: "ignore", stderr: "ignore" });
  if (run.exitCode !== 0) return null;
  return { cert: readFileSync(join(directory, "cert.pem"), "utf8"), key: readFileSync(join(directory, "key.pem"), "utf8") };
}

const pair = Bun.which("openssl") === null ? null : certificate();

test.skipIf(pair === null)("tls na 127.0.0.1: certyfikat z zaufanego CA przechodzi, niezaufany i inna nazwa są odrzucane, zgoda kontroli uprawnień wymagana", async () => {
  const tls = pair as { cert: string; key: string };
  const server = serve({ tcp: true }, { token: TOKEN, tls });
  const caFile = join(cloudDirectory(), "ca.pem");
  writeFileSync(caFile, tls.cert);
  const env = { DANACO_VM_CLOUD_ANDROID_ENDPOINT: server.endpoint, DANACO_VM_CLOUD_TOKEN_FILE: tokenFile(), DANACO_VM_CLOUD_ANDROID_TLS_CA_FILE: caFile };
  server.on("ui", { wynik: { elementy: [] } });
  const trusted = await execute(env, vmRequest("android", { op: "ui" }));
  expect(trusted.result).toMatchObject({ code: 0, stdout: JSON.stringify({ elementy: [] }, null, 2) });
  expect(trusted.context.asked).toEqual([server.endpoint]);
  expect(server.received[0]?.auth).toMatchObject({ token: TOKEN, srodowisko: "android" });
  const untrusted = await execute({ ...env, DANACO_VM_CLOUD_ANDROID_TLS_CA_FILE: "", DANACO_VM_CLOUD_CONNECT_RETRY_DELAY_MS: "1" }, vmRequest("android", { op: "ui" }));
  expect(untrusted.result.code).toBe(69);
  expect(untrusted.result.stderr).toContain("certyfikat chmury odrzucony");
  expect(untrusted.progress.filter((note) => note.startsWith("ponowienie połączenia"))).toEqual([]);
  const renamed = await execute({ ...env, DANACO_VM_CLOUD_ANDROID_TLS_SERVER_NAME: "inny.example", DANACO_VM_CLOUD_CONNECT_RETRIES: "0" }, vmRequest("android", { op: "ui" }));
  expect(renamed.result.stderr).toContain("certyfikat chmury odrzucony");
  const denied = await execute(env, vmRequest("android", { op: "ui" }), { allow: false });
  expect(denied.result).toMatchObject({ code: 69, stderr: "brak zgody na połączenie z chmurą " + server.endpoint + ": odmowa testowa" });
  expect(server.received).toHaveLength(1);
});

test("ponowienie: operacja tylko do odczytu ponawia nieudane nawiązanie połączenia, operacja zmieniająca nie", async () => {
  const server = serve({ tcp: true }, { token: TOKEN, drop: 1 });
  const env = { DANACO_VM_CLOUD_LINUX_ENDPOINT: server.endpoint, DANACO_VM_CLOUD_TOKEN_FILE: tokenFile(), DANACO_VM_CLOUD_CONNECT_RETRY_DELAY_MS: "1" };
  const status = await execute(env, vmRequest("linux", { op: "status" }));
  expect(status.result.code).toBe(0);
  expect(server.connections).toBe(2);
  expect(status.progress).toEqual(["ponowienie połączenia z chmurą linux (2/3)"]);
  const dropping = serve({ tcp: true }, { token: TOKEN, drop: 5 });
  const exec = await execute({ ...env, DANACO_VM_CLOUD_LINUX_ENDPOINT: dropping.endpoint }, vmRequest("linux", { op: "exec", command: "x", commandTimeoutS: 5, desktop: false }));
  expect(exec.result.code).toBe(69);
  expect(exec.result.stderr).toBe("chmura linux nieosiągalna (" + dropping.endpoint + "): połączenie zamknięte przed uwierzytelnieniem");
  expect(dropping.connections).toBe(1);
  const read = await execute({ ...env, DANACO_VM_CLOUD_LINUX_ENDPOINT: dropping.endpoint }, vmRequest("linux", { op: "status" }));
  expect(read.result.code).toBe(69);
  expect(dropping.connections).toBe(4);
});

test("limit czasu operacji na zegarze rdzenia przerywa połączenie, zachowuje wyjście częściowe i daje kod limitu", async () => {
  const { server, env } = unixCloud();
  server.on("polecenie", { frames: [{ typ: "wyjscie", tekst: "start\n" }], hang: true });
  const clock = new ManualClock();
  const pending = execute(env, vmRequest("linux", { op: "exec", command: "długie", commandTimeoutS: 10, desktop: false }, { timeoutS: 70 }), { clock });
  await received(server, 1);
  for (let round = 0; round < 100 && clock.pending < 1; round += 1) await Bun.sleep(1);
  await Bun.sleep(20);
  clock.advance(70_000);
  const { result, lines } = await pending;
  expect(result).toMatchObject({ code: 124, stdout: "start\n", stderr: "przekroczono limit operacji 70 s", timedOut: true });
  expect(lines).toEqual(["start"]);
  const stopper = new AbortController();
  server.on("stan", { hang: true });
  const stopped = execute(env, vmRequest("linux", { op: "status" }), { signal: stopper.signal });
  await received(server, 2);
  stopper.abort();
  expect((await stopped).result).toMatchObject({ code: 1, stderr: "operacja przerwana", timedOut: false });
});

test("limity: nagłówek ponad limit brokera, dane odpowiedzi i wysyłka ponad limit, wiersz odpowiedzi ponad limit", async () => {
  const { server, env } = unixCloud();
  server.on("polecenie", { wynik: { kod: 0 } });
  const accepted = await execute(env, vmRequest("linux", { op: "exec", command: "x".repeat(100_000), commandTimeoutS: 5, desktop: false }));
  expect(accepted.result.code).toBe(0);
  expect(server.received).toHaveLength(1);
  const long = await execute(env, vmRequest("linux", { op: "exec", command: "x".repeat(1_100_000), commandTimeoutS: 5, desktop: false }));
  expect(long.result.code).toBe(1);
  expect(long.result.stderr).toMatch(/^nagłówek żądania ma \d+ bajtów, limit 1048576 \(DANACO_VM_CLOUD_HEADER_MAX_BYTES\)$/);
  expect(server.received).toHaveLength(1);
  server.on("pobierz", { data: [new Uint8Array(10)], wynik: {} });
  const big = await execute({ ...env, DANACO_VM_CLOUD_DOWNLOAD_MAX_MB: "0" }, vmRequest("linux", { op: "download", paths: ["a"], targetDir: cloudDirectory() }));
  expect(big.result).toMatchObject({ code: 1, stderr: "dane odpowiedzi przekraczają limit 0 MB" });
  const source = cloudDirectory();
  writeTree(source, { "a.bin": "12345" });
  const upload = await execute({ ...env, DANACO_VM_CLOUD_UPLOAD_MAX_MB: "0" }, vmRequest("linux", { op: "upload", sourceDir: source, replace: false }));
  expect(upload.result).toMatchObject({ code: 1, stderr: "pliki przekraczają limit 0 MB" });
  server.on("stan", { wynik: { opis: "y".repeat(500) } });
  const frame = await execute({ ...env, DANACO_VM_CLOUD_FRAME_MAX_BYTES: "100" }, vmRequest("linux", { op: "status" }));
  expect(frame.result).toMatchObject({ code: 1, stderr: "wiersz odpowiedzi przekracza 100 bajtów" });
  server.on("pobierz", { data: [new TextEncoder().encode("to nie jest archiwum")], wynik: {} });
  const broken = await execute(env, vmRequest("linux", { op: "download", paths: ["a"], targetDir: cloudDirectory() }));
  expect(broken.result.code).toBe(1);
  expect(broken.result.stderr).toStartWith("pobrane wyniki odrzucone: ");
});

test("rozliczenie: wiersz JSONL na wywołanie w katalogu sesji z operacjami protokołu, strefami, bajtami i wpisami chmury", async () => {
  const { server, env } = unixCloud();
  server.on("stan", { wynik: { gniazda: 2, rozliczenie: { minuty: 3, koszt: 0.5 } } });
  const first = await execute({ ...env, DANACO_VM_CLOUD_BILLING_FILE: "koszty.jsonl" }, vmRequest("linux", { op: "status" }));
  const path = join(first.context.session.dir, "native", "vm", "koszty.jsonl");
  const entry = JSON.parse(readFileSync(path, "utf8").trim());
  expect(entry).toMatchObject({ forma: "cloud", srodowisko: "linux", polaczenie: server.endpoint, operacja: "status", zadanie: "abcd1234", strefy: ["linux"], operacje_protokolu: ["stan"], kod: 0, przekroczono_czas: false, rozliczenie: [{ minuty: 3, koszt: 0.5 }] });
  expect(entry.wyslano_bajtow).toBeGreaterThan(0);
  expect(entry.odebrano_bajtow).toBeGreaterThan(0);
  expect(entry.czas).toMatch(/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$/);
  server.on("stan", { blad: "odmowa" });
  const second = await execute(env, vmRequest("linux", { op: "status" }));
  const billing = join(second.context.session.dir, "native", "vm", "cloud-billing.jsonl");
  expect(JSON.parse(readFileSync(billing, "utf8").trim())).toMatchObject({ kod: 1 });
});

test("błędy protokołu: ramka nie JSON, zamknięcie przed końcem i urwane dane", async () => {
  const directory = cloudDirectory();
  const listener = Bun.listen<undefined>({
    unix: join(directory, "zly.sock"),
    socket: {
      data: (socket, chunk) => {
        const header = JSON.parse(Buffer.from(chunk).toString("utf8").trim()) as Record<string, unknown>;
        if (header["op"] === "stan") socket.write("to nie json\n");
        if (header["op"] === "ui") socket.write('{"typ":"postep","tekst":"a"}\n');
        if (header["op"] === "ekran") socket.write('{"typ":"dane","rozmiar":100}\nabc');
        socket.end();
      },
    },
  });
  const env = { DANACO_VM_CLOUD_ANDROID_ENDPOINT: "unix://" + join(directory, "zly.sock") };
  try {
    expect((await execute(env, vmRequest("android", { op: "status" }))).result).toMatchObject({ code: 1, stderr: "ramka odpowiedzi nie jest JSON" });
    expect((await execute(env, vmRequest("android", { op: "ui" }))).result).toMatchObject({ code: 1, stderr: "połączenie z chmurą przerwane przed końcem operacji" });
    expect((await execute(env, vmRequest("android", { op: "screenshot", targetFile: join(directory, "a.png") }))).result).toMatchObject({ code: 1, stderr: "urwane dane odpowiedzi" });
  } finally {
    listener.stop(true);
  }
});

test("kolejka bajtów i zbieracz wyjścia: wiersze przez granice porcji, ogon w limicie znaków", async () => {
  const queue = new ByteQueue();
  const encoder = new TextEncoder();
  queue.push(encoder.encode('{"a"'));
  const first = queue.line(100);
  queue.push(encoder.encode(":1"));
  await Bun.sleep(1);
  queue.push(encoder.encode("}\nxy"));
  queue.push(encoder.encode("z\n"));
  expect(await first).toBe('{"a":1}');
  expect(new TextDecoder().decode(await queue.bytes(2))).toBe("xy");
  expect(await queue.line(100)).toBe("z");
  queue.push(encoder.encode("abc"));
  queue.end(null);
  expect(queue.line(100)).rejects.toThrow("urwany wiersz odpowiedzi");
  expect(queue.total).toBe(15);
  const empty = new ByteQueue();
  empty.end(null);
  expect(await empty.line(100)).toBeNull();
  const lines: string[] = [];
  const collector = new OutputCollector(5, (line) => lines.push(line));
  collector.add("ab\ncd");
  collector.add("ef\n");
  collector.add("g");
  collector.finish();
  expect(lines).toEqual(["ab", "cdef", "g"]);
  expect(collector.text).toBe("def\ng");
  expect(collector.dropped).toBe(4);
});

test("przesył strumieniowy: dane odpowiedzi trafiają do pliku przesyłu w katalogu sesji i znikają po operacji, wysyłka idzie z pliku archiwum", async () => {
  const { server, env } = unixCloud();
  const source = cloudDirectory();
  const payload = randomBytes(3 * 1024 * 1024);
  writeTree(source, { "dane.bin": payload, "a/b.txt": "b" });
  const archive = await packBytes(source, { maxBytes: 16 * 1024 * 1024, maxFiles: 10 });
  server.on("pobierz", { data: [archive.data], wynik: { plikow: 2 } });
  const target = cloudDirectory();
  const fetched = await execute(env, vmRequest("linux", { op: "download", paths: ["dane.bin", "a"], targetDir: target }));
  expect(fetched.result).toMatchObject({ code: 0, stderr: "" });
  expect(Buffer.compare(readFileSync(join(target, "dane.bin")), payload)).toBe(0);
  expect(readdirSync(join(fetched.context.session.dir, "native", "vm", "cloud-transfer"))).toEqual([]);
  server.on("przeslij", { wynik: { plikow: 2 } });
  const sent = await execute(env, vmRequest("linux", { op: "upload", sourceDir: source, replace: false }));
  expect(sent.result).toMatchObject({ code: 0, stderr: "" });
  const received = server.of("przeslij")[0];
  expect(received?.header["rozmiar"]).toBe(received?.data?.byteLength);
  expect([...(received?.data ?? new Uint8Array()).subarray(0, 2)]).toEqual([0x1f, 0x8b]);
  expect(readdirSync(join(sent.context.session.dir, "native", "vm", "cloud-transfer"))).toEqual([]);
});

test("odmowa chmury wysłana przed przeczytaniem danych dociera do wyniku mimo zerwania połączenia w trakcie wysyłki", async () => {
  const server = serve({ unix: join(cloudDirectory(), "api.sock") }, { uploadLimit: 1024 });
  const source = cloudDirectory();
  writeTree(source, { "duzy.bin": randomBytes(8 * 1024 * 1024) });
  const sent = await execute({ DANACO_VM_CLOUD_LINUX_ENDPOINT: server.endpoint }, vmRequest("linux", { op: "upload", sourceDir: source, replace: false }));
  expect(sent.result).toMatchObject({ code: 1, stderr: "archiwum: od 1 bajta do 1024 bajtów" });
  expect(server.of("przeslij")).toHaveLength(1);
});

test("kolejka bajtów: ramki odebrane przed błędem połączenia są oddawane przed błędem, dane idą porcjami bez sklejania", async () => {
  const queue = new ByteQueue();
  queue.push(new TextEncoder().encode('{"typ":"koniec","ok":false}\nab'));
  queue.end(new CloudError("protocol", "błąd połączenia z chmurą: EPIPE"));
  expect(await queue.line(100)).toBe('{"typ":"koniec","ok":false}');
  const parts: string[] = [];
  await expect(queue.pipe(3, (chunk) => parts.push(new TextDecoder().decode(chunk)))).rejects.toThrow("EPIPE");
  expect(parts).toEqual(["ab"]);
  const streaming = new ByteQueue();
  const collected: number[] = [];
  const piping = streaming.pipe(5, (chunk) => collected.push(chunk.byteLength));
  streaming.push(new Uint8Array(2));
  streaming.push(new Uint8Array(4));
  await piping;
  expect(collected).toEqual([2, 3]);
  expect(await streaming.bytes(1)).toEqual(new Uint8Array(1));
});
