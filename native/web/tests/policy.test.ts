// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterAll, afterEach, beforeAll, expect, test } from "bun:test";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import type { TestHarness } from "../../core/testing.ts";
import { fetchConfig, readWebSettings } from "../config.ts";
import type { FetchConfig } from "../config.ts";
import { fetchUrl } from "../http.ts";
import type { Sender, WebResponse } from "../http.ts";
import { WebError } from "../url.ts";
import { TestServer, call, webHarness } from "./helpers.ts";

const PUBLIC = "93.184.216.34";
const START = "http://start.test/a";

const cfg = (env: Record<string, string> = {}, cacheDir = ""): FetchConfig => fetchConfig(readWebSettings({ DANACO_TOOLS_WEB_RETRY_BASE_S: "0", ...env }), cacheDir);

function reply(status: number, headers: Record<string, string> = {}, body = "<p>treść publiczna</p>"): WebResponse {
  return { status, reason: "", url: "", headers, rawHeaders: Object.entries(headers), body: new TextEncoder().encode(body), truncated: false, redirects: [], cache: "miss", elapsedMs: 0, version: "1.1" };
}

/** Wysyłka zastępcza: zapisuje adres celu i adresy IP połączenia, odpowiada kolejnymi odpowiedziami trasy. */
function recorder(routes: Record<string, WebResponse[]>): { sent: Array<{ url: string; ips: string[] }>; send: Sender } {
  const sent: Array<{ url: string; ips: string[] }> = [];
  const send: Sender = async (target, ips) => {
    sent.push({ url: target.url, ips });
    const queue = routes[target.url] ?? [];
    return queue.length > 1 ? queue.shift()! : (queue[0] ?? reply(404));
  };
  return { sent, send };
}

/** Kod i komunikat błędu pobrania albo pusty napis. */
async function failureOf(action: () => Promise<unknown>): Promise<string> {
  try {
    await action();
    return "";
  } catch (failure) {
    return failure instanceof WebError ? failure.code + ": " + failure.message : String(failure);
  }
}

const names = async (host: string): Promise<string[]> => (host === "start.test" ? [PUBLIC] : host === "wewn.test" ? ["10.0.0.5"] : host === "mieszany.test" ? [PUBLIC, "192.168.1.10"] : []);

test("przekierowanie na adres prywatny, lokalny albo metadanych jest blokowane przed połączeniem", async () => {
  const blocked = ["http://wewn.test/", "http://127.0.0.1/", "http://[::1]/", "http://169.254.169.254/latest/meta-data/", "http://[::ffff:127.0.0.1]/", "http://2130706433/", "http://0x7f.1/", "http://localhost/", "http://metadata.google.internal/", "http://mieszany.test/", "//10.1.2.3/x"];
  for (const location of blocked) {
    const { sent, send } = recorder({ [START]: [reply(302, { location })] });
    expect(await failureOf(() => fetchUrl(START, { cfg: cfg(), resolver: names, send }))).toStartWith("ssrf_blocked:");
    expect(sent).toEqual([{ url: START, ips: [PUBLIC] }]);
  }
});

test("przekierowanie na inny schemat i niepoprawny adres jest błędem, a względne zostaje na sprawdzonym hoście", async () => {
  for (const location of ["ftp://start.test/x", "file:///etc/passwd", "gopher://start.test/"]) {
    const { sent, send } = recorder({ [START]: [reply(301, { location })] });
    expect(await failureOf(() => fetchUrl(START, { cfg: cfg(), resolver: names, send }))).toBe("invalid_argument: Dozwolone są wyłącznie adresy http i https.");
    expect(sent.length).toBe(1);
  }
  const broken = recorder({ [START]: [reply(302, { location: "http://[zly" })] });
  expect(await failureOf(() => fetchUrl(START, { cfg: cfg(), resolver: names, send: broken.send }))).toBe("network: Serwer wskazał niepoprawny adres przekierowania.");
  const withCredentials = recorder({ [START]: [reply(302, { location: "http://konto:haslo@start.test/b" })] });
  expect(await failureOf(() => fetchUrl(START, { cfg: cfg(), resolver: names, send: withCredentials.send }))).toStartWith("invalid_argument: Adres z danymi uwierzytelniającymi");
  const relative = recorder({ [START]: [reply(302, { location: "/b" })], "http://start.test/b": [reply(200)] });
  const resp = await fetchUrl(START, { cfg: cfg(), resolver: names, send: relative.send });
  expect(resp.status).toBe(200);
  expect(resp.redirects).toEqual([[302, "http://start.test/b"]]);
  expect(relative.sent.map((item) => item.ips)).toEqual([[PUBLIC], [PUBLIC]]);
});

test("połączenie idzie wyłącznie do adresów sprawdzonych, a zmiana adresu przy kolejnym rozwiązaniu jest blokowana", async () => {
  let calls = 0;
  const rebinding = async (): Promise<string[]> => (++calls === 1 ? [PUBLIC] : ["127.0.0.1"]);
  const single = recorder({ [START]: [reply(200)] });
  expect((await fetchUrl(START, { cfg: cfg(), resolver: rebinding, send: single.send })).status).toBe(200);
  expect(single.sent).toEqual([{ url: START, ips: [PUBLIC] }]);
  expect(calls).toBe(1);

  calls = 0;
  const retried = recorder({ [START]: [reply(503), reply(200)] });
  expect(await failureOf(() => fetchUrl(START, { cfg: cfg(), resolver: rebinding, send: retried.send, retries: 2 }))).toBe("ssrf_blocked: Adres docelowy jest zablokowany przez politykę sieci (adres pętli zwrotnej).");
  expect(retried.sent.length).toBe(1);
  expect(calls).toBe(2);

  calls = 0;
  const redirected = recorder({ [START]: [reply(307, { location: "/b" })], "http://start.test/b": [reply(200)] });
  expect(await failureOf(() => fetchUrl(START, { cfg: cfg(), resolver: rebinding, send: redirected.send }))).toStartWith("ssrf_blocked:");
  expect(redirected.sent.map((item) => item.url)).toEqual([START]);

  const mixed = recorder({ "http://mieszany.test/": [reply(200)] });
  expect(await failureOf(() => fetchUrl("http://mieszany.test/", { cfg: cfg(), resolver: names, send: mixed.send }))).toContain("(adres prywatny)");
  expect(mixed.sent.length).toBe(0);
});

test("trafienie w pamięci podręcznej nie rozwiązuje nazwy, a listy hostów obowiązują także przed trafieniem", async () => {
  const directory = mkdtempSync(join(tmpdir(), "danaco-native-web-policy-"));
  try {
    let calls = 0;
    const counting = async (host: string): Promise<string[]> => {
      calls++;
      return names(host);
    };
    const { sent, send } = recorder({ [START]: [reply(200, { "content-type": "text/html" })] });
    expect((await fetchUrl(START, { cfg: cfg({}, directory), resolver: counting, send })).cache).toBe("miss");
    expect((await fetchUrl(START, { cfg: cfg({}, directory), resolver: counting, send })).cache).toBe("hit");
    expect((await fetchUrl(START, { cfg: cfg({}, directory), resolver: counting, send, cacheMode: "only" })).cache).toBe("hit");
    expect([calls, sent.length]).toEqual([1, 1]);
    expect(await failureOf(() => fetchUrl("http://inny.test/", { cfg: cfg({}, directory), resolver: counting, send, cacheMode: "only" }))).toStartWith("not_found:");
    expect(calls).toBe(1);
    expect(await failureOf(() => fetchUrl(START, { cfg: cfg({ DANACO_TOOLS_WEB_BLOCKED_HOSTS: "start.test" }, directory), resolver: counting, send }))).toStartWith("ssrf_blocked: Host jest na liście hostów zablokowanych");
    expect(await failureOf(() => fetchUrl(START, { cfg: cfg({ DANACO_TOOLS_WEB_BLOCKED_HOSTS: "93.184.0.0/16" }, directory), resolver: counting, send }))).toStartWith("ssrf_blocked: Adres hosta jest na liście hostów zablokowanych");
    expect([calls, sent.length]).toEqual([2, 1]);
  } finally {
    rmSync(directory, { recursive: true, force: true });
  }
});

const server = new TestServer();
const harnesses: TestHarness[] = [];

beforeAll(async () => {
  await server.start();
});
afterAll(async () => {
  await server.stop();
});
afterEach(async () => {
  for (const created of harnesses.splice(0)) {
    await created.executor.shutdown();
    created.cleanup();
  }
  server.hits.length = 0;
});

test("Fetch łączy się z adresem zwróconym przy kontroli, nie z wynikiem ponownego rozwiązania nazwy", async () => {
  let calls = 0;
  const resolver = async (host: string): Promise<string[]> => (host === "przypiety.test" && ++calls === 1 ? ["127.0.0.1"] : ["10.255.255.1"]);
  const created = webHarness({}, { resolver });
  harnesses.push(created);
  const address = server.base.replace("127.0.0.1", "przypiety.test");
  const outcome = await call(created, "Fetch", { url: address + "/article" });
  expect(outcome.text).toContain("# Główny tytuł");
  expect(server.hits.map((hit) => hit[2]["host"])).toEqual([address.replace("http://", "")]);
  expect(calls).toBe(1);
  expect((await call(created, "Fetch", { url: address + "/article" })).data["cache"]).toBe("hit");
  expect(calls).toBe(1);
});

test("Fetch po przekierowaniu rozwiązuje nazwę celu i sprawdza jego adres przed połączeniem", async () => {
  const resolver = async (host: string): Promise<string[]> => (host === "brama.test" ? ["127.0.0.1"] : host === "internal.test" ? ["10.0.0.7"] : []);
  const created = webHarness({ DANACO_TOOLS_WEB_BLOCKED_HOSTS: "10.0.0.0/8 169.254.0.0/16" }, { resolver });
  harnesses.push(created);
  const gate = server.base.replace("127.0.0.1", "brama.test");
  expect((await call(created, "Fetch", { url: gate + "/to-internal" })).text).toContain("ERR ssrf_blocked: Adres hosta jest na liście hostów zablokowanych przez Operatora.");
  expect((await call(created, "Fetch", { url: gate + "/to-metadata" })).text).toContain("ERR ssrf_blocked");
  expect(server.hits.map((hit) => hit[1])).toEqual(["/to-internal", "/to-metadata"]);
});

test("Fetch nie kieruje połączenia przez serwer pośredniczący ze zmiennych środowiska", async () => {
  const proxy = new TestServer();
  const names = ["HTTP_PROXY", "http_proxy", "ALL_PROXY"];
  const saved = names.map((name) => process.env[name]);
  try {
    const address = await proxy.start();
    for (const name of names) process.env[name] = address;
    const created = webHarness();
    harnesses.push(created);
    expect((await call(created, "Fetch", { url: server.pages + "/article" })).text).toContain("# Główny tytuł");
    expect([server.hits.length, proxy.hits.length]).toEqual([1, 0]);
  } finally {
    names.forEach((name, index) => (saved[index] === undefined ? delete process.env[name] : (process.env[name] = saved[index])));
    await proxy.stop();
  }
});

test("Fetch otwiera nowe połączenie dla każdego żądania: kolejne pobrania z tego samego hosta nie kończą się zerwaniem połączenia", async () => {
  const origin = Bun.serve({ port: 0, hostname: "127.0.0.1", fetch: () => new Response("<p>treść serwera</p>", { headers: { "content-type": "text/html; charset=utf-8" } }) });
  try {
    const created = webHarness();
    harnesses.push(created);
    const texts: string[] = [];
    for (let attempt = 0; attempt < 6; attempt++) texts.push((await call(created, "Fetch", { url: "http://127.0.0.1:" + origin.port + "/s", cache: "bypass", verbosity: "quiet" })).text);
    expect(texts).toEqual(Array.from({ length: 6 }, () => "treść serwera"));
  } finally {
    await origin.stop(true);
  }
});
