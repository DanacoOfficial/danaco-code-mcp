// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { expect, test } from "bun:test";
import { join } from "node:path";
import { checkAll, checkHeaders, systemClock, toolProblems } from "../../core/index.ts";
import { ManualClock } from "../../core/testing.ts";
import { fetchConfig, readWebSettings } from "../config.ts";
import { tools } from "../index.ts";
import { WebError, blockedReason, deniedMatch, parseUrl, resolveHost, sanitizeHeaders, sleep } from "../url.ts";

const cfg = (env: Record<string, string> = {}) => fetchConfig(readWebSettings(env), "");

/** Kod błędu zgłoszonego przez działanie albo pusty napis. */
async function codeOf(action: () => unknown): Promise<string> {
  try {
    await action();
    return "";
  } catch (failure) {
    return failure instanceof WebError ? failure.code + ": " + failure.message : String(failure);
  }
}

test("adres jest normalizowany, a adresy niepoprawne są odrzucane", async () => {
  expect(parseUrl(" HTTPS://Example.ORG./a b?x=1#frag ", 100)).toEqual({ scheme: "https", host: "example.org", port: 443, pathQuery: "/a%20b?x=1", url: "https://example.org/a%20b?x=1" });
  expect(parseUrl("http://[2001:db8::1]:8080", 100).url).toBe("http://[2001:db8::1]:8080/");
  expect(await codeOf(() => parseUrl("", 100))).toContain("Pole url jest wymagane.");
  expect(await codeOf(() => parseUrl(42, 100))).toContain("invalid_argument");
  expect(await codeOf(() => parseUrl("https://example.org/" + "a".repeat(100), 50))).toContain("dłuższy niż 50 znaków");
  expect(await codeOf(() => parseUrl("https://example.org/\u0001", 100))).toContain("znaki sterujące");
  expect(await codeOf(() => parseUrl("file:///etc/passwd", 100))).toContain("wyłącznie adresy http i https");
  expect(await codeOf(() => parseUrl("https://user:haslo@example.org/", 100))).toContain("danymi uwierzytelniającymi");
  expect(await codeOf(() => parseUrl("http://", 100))).toContain("invalid_argument");
});

test("adresy niepubliczne mają powód blokady, publiczne nie", () => {
  const reasons: Record<string, string> = {
    "127.0.0.1": "adres pętli zwrotnej",
    "10.1.2.3": "adres prywatny",
    "172.16.0.1": "adres prywatny",
    "192.168.1.1": "adres prywatny",
    "169.254.169.254": "adres metadanych chmury",
    "169.254.1.1": "adres łącza lokalnego",
    "0.0.0.0": "adres nieokreślony",
    "224.0.0.1": "adres grupowy",
    "240.0.0.1": "adres prywatny",
    "4000::1": "adres zarezerwowany",
    "100.64.0.1": "adres niepubliczny",
    "::1": "adres pętli zwrotnej",
    "::": "adres nieokreślony",
    "fe80::1": "adres łącza lokalnego",
    "ff02::1": "adres grupowy",
    "fc00::1": "adres prywatny",
    "::ffff:10.0.0.1": "adres prywatny",
    "::ffff:127.0.0.1": "adres pętli zwrotnej",
    "nie-adres": "adres niepoprawny",
    "8.8.8.8": "",
    "2606:4700:4700::1111": "",
    "::ffff:8.8.8.8": "",
  };
  for (const [address, reason] of Object.entries(reasons)) expect(address + " " + blockedReason(address)).toBe(address + " " + reason);
});

test("lista hostów dopasowuje nazwy z poddomenami oraz sieci adresów", () => {
  expect(deniedMatch("api.example.org", [], ["example.org"], false)).toBe(true);
  expect(deniedMatch("example.org", [], ["*.example.org"], false)).toBe(true);
  expect(deniedMatch("przyklad.org", [], ["example.org"], false)).toBe(false);
  expect(deniedMatch("x.test", ["203.0.113.7"], ["203.0.113.0/24"], true)).toBe(true);
  expect(deniedMatch("x.test", ["2001:db8::5"], ["2001:db8::/32"], true)).toBe(true);
  expect(deniedMatch("x.test", ["198.51.100.1"], ["203.0.113.0/24", "203.0.113.0/99", "2001:db8::/32"], true)).toBe(false);
  expect(deniedMatch("example.org", [], ["example.org"], true)).toBe(false);
});

test("nazwa hosta jest sprawdzana przed rozwiązaniem, a adresy po rozwiązaniu", async () => {
  const resolver = async (host: string): Promise<string[]> => (host === "publiczny.test" ? ["93.184.216.34"] : host === "mieszany.test" ? ["93.184.216.34", "10.0.0.1"] : []);
  expect(await resolveHost("Publiczny.Test.", 443, cfg(), 1000, systemClock, resolver)).toEqual(["93.184.216.34"]);
  expect(await resolveHost("8.8.8.8", 443, cfg(), 1000, systemClock, resolver)).toEqual(["8.8.8.8"]);
  expect(await codeOf(() => resolveHost("mieszany.test", 443, cfg(), 1000, systemClock, resolver))).toContain("ssrf_blocked: Adres docelowy jest zablokowany przez politykę sieci (adres prywatny).");
  expect(await codeOf(() => resolveHost("metadata.google.internal", 80, cfg(), 1000, systemClock, resolver))).toContain("ssrf_blocked");
  expect(await codeOf(() => resolveHost("app.localhost", 80, cfg(), 1000, systemClock, resolver))).toContain("ssrf_blocked");
  expect(await codeOf(() => resolveHost("brak.test", 80, cfg(), 1000, systemClock, resolver))).toContain("network: Nie udało się rozwiązać nazwy hosta.");
  expect(await resolveHost("mieszany.test", 443, cfg({ DANACO_TOOLS_WEB_LOCAL_ALLOWED: "1" }), 1000, systemClock, resolver)).toEqual(["93.184.216.34", "10.0.0.1"]);
  expect(await codeOf(() => resolveHost("publiczny.test", 443, cfg({ DANACO_TOOLS_WEB_BLOCKED_HOSTS: "93.184.216.0/24" }), 1000, systemClock, resolver))).toContain("Adres hosta jest na liście hostów zablokowanych");
  expect(await codeOf(() => resolveHost("publiczny.test", 443, cfg({ DANACO_TOOLS_WEB_HOSTS_DENIED: "publiczny.test" }), 1000, systemClock, resolver))).toContain("Host jest na liście hostów zablokowanych");
  expect(await codeOf(() => resolveHost("publiczny.test", 443, cfg({ DANACO_TOOLS_WEB_ALLOWED_HOSTS: "inny.test" }), 1000, systemClock, resolver))).toContain("poza listą hostów dozwolonych");
});

test("rozwiązywanie nazwy systemowym DNS kończy się błędem sieci dla nazwy nieistniejącej", async () => {
  expect(await codeOf(() => resolveHost("nazwa-nieistniejaca.invalid", 80, cfg(), 2000, systemClock))).toContain("network:");
});

test("nagłówki żądania spoza listy dozwolonej i wartości niepoprawne są błędem", async () => {
  expect(sanitizeHeaders({ " Accept ": "text/html", Range: "bytes=0-9" }, 100)).toEqual({ accept: "text/html", range: "bytes=0-9" });
  expect(sanitizeHeaders(undefined, 100)).toEqual({});
  expect(await codeOf(() => sanitizeHeaders(["a"], 100))).toContain("Pole headers musi być obiektem");
  expect(await codeOf(() => sanitizeHeaders({ Authorization: "Bearer x" }, 100))).toContain("Nagłówek Authorization jest niedozwolony.");
  expect(await codeOf(() => sanitizeHeaders({ Accept: "a\r\nb" }, 100))).toContain("Wartość nagłówka Accept jest niepoprawna.");
  expect(await codeOf(() => sanitizeHeaders({ Accept: "x".repeat(20) }, 10))).toContain("niepoprawna");
});

test("odstęp na zegarze kończy się po czasie albo po sygnale anulowania", async () => {
  const clock = new ManualClock();
  let done = false;
  const waiting = sleep(500, clock).then(() => {
    done = true;
  });
  clock.advance(499);
  await Promise.resolve();
  expect(done).toBe(false);
  clock.advance(1);
  await waiting;
  expect(done).toBe(true);
  const controller = new AbortController();
  const cancelled = sleep(500, clock, controller.signal).then(() => "koniec", () => "anulowano");
  controller.abort();
  expect(await cancelled).toBe("anulowano");
  expect(await sleep(1, clock, controller.signal).then(() => "koniec", () => "anulowano")).toBe("anulowano");
});

test("narzędzia programu przechodzą kontrolę nazw, nagłówków i licencji rdzenia", async () => {
  expect(tools.map((tool) => tool.name)).toEqual(["Fetch", "SearchWeb"]);
  for (const tool of tools) expect(toolProblems(tool)).toEqual([]);
  const directory = join(import.meta.dir, "..");
  expect(checkHeaders(directory)).toEqual([]);
  const report = await checkAll(join(directory, ".."));
  expect(report.discovery.located.filter((item) => item.program === "web").map((item) => item.tool.name).sort()).toEqual(["Fetch", "SearchWeb"]);
  expect(report.names.filter((problem) => /Fetch|SearchWeb|\bweb\b/.test(problem))).toEqual([]);
  expect(report.licenses.filter((problem) => problem.startsWith("web"))).toEqual([]);
});
