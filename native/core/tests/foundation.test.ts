// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterAll, describe, expect, test } from "bun:test";
import { existsSync, mkdirSync, readFileSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { AuditLog, CALL_MARKER, DEFAULTS, Guard, MetricsLog, PolicyDenied, SessionStore, WorkRegistry, canonical, childEnvironment, cleanOutput, eventHeading, findWaitingCommand, formatDuration, isUnder, isoStamp, mask, maskMarker, maskResult, maskValue, parseMetrics, readSettings, rejectWaitingCommand, resolveLimit, shapeResult, systemClock, toolSetting, verifyAudit } from "../index.ts";
import type { MaskKind } from "../index.ts";
import { ManualClock, temporarySession } from "../testing.ts";
import { sampleReader, sampleTool } from "./sample-tool.ts";

const directories: string[] = [];

function sessionDirectory(): string {
  const directory = temporarySession();
  directories.push(directory);
  return directory;
}

function store(): SessionStore {
  return new SessionStore({ DANACO_SESSION: sessionDirectory() });
}

afterAll(() => {
  for (const directory of directories) rmSync(directory, { recursive: true, force: true });
});

describe("katalog sesji", () => {
  test("ścieżki powstają wyłącznie w podkatalogu native katalogu sesji", () => {
    const session = store();
    expect(session.root).toBe(join(session.dir, "native"));
    expect(session.path("results", "a.txt")).toBe(join(session.root, "results", "a.txt"));
    expect(session.area("files")).toBe(join(session.root, "files"));
    expect(existsSync(join(session.root, "files"))).toBe(true);
    expect(session.write("files/plan/p1.json", "{}")).toBe(join(session.root, "files", "plan", "p1.json"));
    expect(session.read("files/plan/p1.json")).toBe("{}");
    expect(session.read("files/brak.json")).toBeNull();
    session.append("files/log.txt", "a\n");
    session.append("files/log.txt", "b\n");
    expect(session.read("files/log.txt")).toBe("a\nb\n");
    expect(session.create("files/once.txt", "1")).toBe(true);
    expect(session.create("files/once.txt", "2")).toBe(false);
    expect(session.read("files/once.txt")).toBe("1");
  });

  test("wyjście poza katalog sesji jest błędem: ścieżka, dowiązanie katalogu i pliku", () => {
    const session = store();
    const foreign = sessionDirectory();
    for (const segments of [["..", "x"], ["a", "..", "..", "x"], ["/etc/passwd"], [".."], []]) expect(() => session.path(...segments)).toThrow("poza katalogiem sesji");
    expect(() => session.area("../x")).toThrow("Niepoprawna nazwa obszaru");
    symlinkSync(foreign, join(session.root, "link"));
    expect(() => session.write("link/a.txt", "x")).toThrow("poza katalogiem sesji");
    expect(existsSync(join(foreign, "a.txt"))).toBe(false);
    symlinkSync(join(foreign, "target.txt"), join(session.root, "dangling.txt"));
    expect(() => session.write("dangling.txt", "x")).toThrow("poza katalogiem sesji");
    expect(() => session.append("dangling.txt", "x")).toThrow("poza katalogiem sesji");
    expect(existsSync(join(foreign, "target.txt"))).toBe(false);
    writeFileSync(join(session.root, "real.txt"), "r");
    symlinkSync(join(session.root, "real.txt"), join(session.root, "inner-link.txt"));
    expect(() => session.write("inner-link.txt", "x")).toThrow("poza katalogiem sesji");
  });

  test("obszar natywny będący dowiązaniem poza sesję jest odrzucany", () => {
    const directory = sessionDirectory();
    symlinkSync(sessionDirectory(), join(directory, "native"));
    expect(() => new SessionStore({ DANACO_SESSION: directory })).toThrow("poza katalogiem sesji");
  });
});

describe("wynik", () => {
  test("ucinanie zachowuje początek, koniec albo oba końce", () => {
    expect(shapeResult("krótki", 1000, "/p")).toEqual({ text: "krótki", chars: 6, omitted: 0 });
    expect(shapeResult("0123456789", 4, "/s/r.txt").text).toBe("0123\n[pominięto 6 zn.; pełny wynik: /s/r.txt]");
    expect(shapeResult("0123456789", 4, "/s/r.txt", "tail").text).toBe("6789\n[pominięto 6 zn.; pełny wynik: /s/r.txt]");
    expect(shapeResult("0123456789", 4, "/s/r.txt", "both").text).toBe("01\n…\n89\n[pominięto 6 zn.; pełny wynik: /s/r.txt]");
    expect(shapeResult("0123456789", 1, "/s/r.txt", "both").text).toBe("0\n…\n[pominięto 9 zn.; pełny wynik: /s/r.txt]");
    expect(shapeResult("0123456789", 0, "/s/r.txt")).toEqual({ text: "[pominięto 10 zn.; pełny wynik: /s/r.txt]", chars: 10, omitted: 10 });
    expect(shapeResult("ab\ncd\nef", 3, "/p").text).toBe("ab\n[pominięto 5 zn.; pełny wynik: /p]");
  });

  test("cięcie nie rozdziela pary zastępczej", () => {
    expect(shapeResult("a😀b", 2, "/p").text.startsWith("a\n[")).toBe(true);
    expect(shapeResult("a😀b", 2, "/p", "tail").text.startsWith("b\n[")).toBe(true);
  });

  test("limit z wywołania mieści się w granicach Operatora", () => {
    const settings = { ...DEFAULTS, resultLimit: 1000, resultLimitMax: 5000 };
    expect(resolveLimit(sampleTool, {}, settings)).toBe(1000);
    expect(resolveLimit(sampleTool, { max_chars: 20 }, settings)).toBe(20);
    expect(resolveLimit(sampleTool, { max_chars: 0 }, settings)).toBe(0);
    expect(resolveLimit(sampleTool, { max_chars: 9e9 }, settings)).toBe(5000);
    expect(resolveLimit(sampleTool, { max_chars: "20" }, settings)).toBe(1000);
    expect(resolveLimit(sampleReader, { max_output_chars: 7, max_chars: 9 }, settings)).toBe(7);
    expect(resolveLimit(sampleReader, { max_chars: 9 }, settings)).toBe(9);
  });

  test("czyszczenie wyjścia usuwa szum terminala i zwija powtórzenia", () => {
    expect(cleanOutput("\u001b[32mOK\u001b[0m  \r\n\u001b]0;tytuł\u0007koniec\n")).toBe("OK\nkoniec");
    expect(cleanOutput("10%\r50%\r100%\n")).toBe("100%");
    expect(cleanOutput("a\na\na\na\nb\nb\n\n\n\n\nc")).toBe("a (×4)\nb\nb\n\nc");
    expect(cleanOutput("a\na\na", { repeats: false })).toBe("a\na\na");
  });
});

describe("polecenia czekające", () => {
  test("wykrywa czekanie w pozycji polecenia", () => {
    const waiting: Array<[string, string]> = [
      ["sleep 5", "sleep"],
      ["make && sleep 2", "sleep"],
      ["sudo -n sleep 1", "sleep"],
      ["tail -f log.txt", "tail -f"],
      ["tail -n 5 --follow log.txt", "tail -f"],
      ["watch -n1 date", "watch"],
      ["wait $pid", "wait"],
      ["read -t 5 x", "read -t"],
      ["while ! test -f x; do sleep 1; done", "sleep"],
      ["until curl -s localhost; do\n  sleep 2\ndone", "sleep"],
      ["x=$(sleep 3; echo ok)", "sleep"],
      ["bash -c 'sleep 10'", "sleep"],
      ["Start-Sleep -Seconds 5", "start-sleep"],
      ["Get-Process x | Wait-Process", "wait-process"],
      ["timeout 30 tail -F app.log", "tail -f"],
    ];
    for (const [command, name] of waiting) expect(findWaitingCommand(command)).toBe(name);
  });

  test("nie zgłasza poleceń, które nie czekają", () => {
    for (const command of ["echo sleep", "git commit -m 'fix; sleep 5'", 'grep "wait 3" plik', "tail -n 5 log.txt", "read x", "cat sleep.txt", "./wait.sh", "ls | head"])
      expect(findWaitingCommand(command)).toBeNull();
    expect(() => rejectWaitingCommand("ls -la")).not.toThrow();
    expect(() => rejectWaitingCommand("sleep 60")).toThrow("Polecenie czekające (sleep) jest odrzucane.");
  });
});

describe("ustawienia i zegar", () => {
  test("wartości domyślne i odczyt ze zmiennych", () => {
    expect(readSettings({})).toEqual(DEFAULTS);
    expect(DEFAULTS).toMatchObject({ resultLimit: 1000, timerThresholdMs: 60_000, parallel: 8 });
    const settings = readSettings({
      DANACO_TOOLS_CORE_RESULT_LIMIT: "250",
      DANACO_TOOLS_CORE_WORK_PARALLEL: "0",
      DANACO_TOOLS_CORE_WORK_PARALLEL_BASH: "2",
      DANACO_TOOLS_CORE_WORK_PRIORITY_BASH: "-3",
      DANACO_TOOLS_CORE_WORK_PRIORITY_READ: "wysoki",
      DANACO_TOOLS_CORE_WORK_TIMER_THRESHOLD_MS: "abc",
      DANACO_TOOLS_CORE_MASK_RESULTS: "off",
      DANACO_TOOLS_FILES_PATHS_PROTECTED: "/a:/b",
    });
    expect(settings).toMatchObject({ resultLimit: 250, parallel: 1, parallelPerTool: { BASH: 2 }, priorities: { BASH: -3 }, timerThresholdMs: 60_000, maskResults: false, protectedPaths: "/a:/b" });
    expect(readSettings({ DANACO_TOOLS_CORE_MASK_RESULTS: "1" }).maskResults).toBe(true);
    expect(toolSetting({ BASH: 2 }, "Bash", 9)).toBe(2);
    expect(toolSetting({}, "Bash", 9)).toBe(9);
  });

  test("zegar systemowy, znaczniki czasu i zapis czasu trwania", async () => {
    expect(Math.abs(systemClock.now() - Date.now())).toBeLessThan(1000);
    expect(systemClock.monotonicNow()).toBeGreaterThan(0);
    const fired = await new Promise<string>((resolve) => {
      systemClock.setTimeout(() => resolve("anulowane"), 1, { unref: true })();
      systemClock.setTimeout(() => resolve("wykonane"), 2);
    });
    expect(fired).toBe("wykonane");
    expect(isoStamp(0)).toBe("1970-01-01T00:00:00Z");
    expect([formatDuration(12.4), formatDuration(1500), formatDuration(61_000)]).toEqual(["12 ms", "1.5 s", "1 min 1 s"]);
    expect([formatDuration(59_960), formatDuration(599_600), formatDuration(600_400)]).toEqual(["1 min 0 s", "10 min 0 s", "10 min 0 s"]);
    expect(eventHeading({ type: "result", id: "work-3", tool: "Bash", command: null, at: 0, text: "", state: "done", isError: false, chars: 0, omitted: 0, resultPath: "", durationMs: 1200 })).toBe("work-3 Bash [done, 1.2 s]");
    expect(eventHeading({ type: "timer", id: "work-3", tool: "Bash", command: null, at: 0, text: "", elapsedMs: 1, intervalMs: 1 })).toBe("");
  });

  test("zegar ręczny uruchamia odliczania w kolejności i pozwala je anulować", () => {
    const clock = new ManualClock(1000);
    const order: string[] = [];
    clock.setTimeout(() => order.push("b"), 20);
    clock.setTimeout(() => order.push("a"), 10);
    clock.setTimeout(() => order.push("c"), 30)();
    clock.advance(25);
    expect(order).toEqual(["a", "b"]);
    expect([clock.now(), clock.monotonicNow(), clock.pending]).toEqual([1025, 1025, 0]);
  });
});

describe("strażnica ścieżek", () => {
  const home = sessionDirectory();
  const events: Array<Record<string, unknown>> = [];
  const guard = new Guard({ env: { HOME: home }, cwd: home, settings: { protectedPaths: join(home, "vault") + "::relative-secret", pathHashLength: 12 }, tool: "Read", audit: (event) => events.push(event) });

  test("chroni listę Operatora, człony sekretów i pliki środowiska", () => {
    for (const path of ["vault/a.txt", "relative-secret", "~/.ssh/id_ed25519", ".gnupg/x", "project/.env", ".env.production", "prod.env", "/root/x", "/etc/shadow", "/etc/shadow-", "/etc/danaco/secrets/key-index.md", ".aws/credentials", "x/.netrc", "", "a\u0000b", 5])
      expect(guard.isProtected(path)).toBe(true);
    for (const path of ["src/a.ts", ".env.example", "vault-public/a", "/etc/hosts", "envoy.yaml"]) expect(guard.isProtected(path)).toBe(false);
    expect(guard.isProtected("a.txt", join(home, "vault"))).toBe(true);
  });

  test("dowiązanie do ścieżki chronionej jest chronione", () => {
    mkdirSync(join(home, "vault"));
    writeFileSync(join(home, "vault", "key"), "k");
    symlinkSync(join(home, "vault", "key"), join(home, "innocent.txt"));
    expect(guard.isProtected("innocent.txt")).toBe(true);
    expect(canonical("innocent.txt", home, {})[1]).toEndWith("/vault/key");
  });

  test("decyzja trafia do dziennika jako skrót ścieżki", () => {
    events.length = 0;
    writeFileSync(join(home, "open.txt"), "o");
    expect(guard.check("read", "open.txt")).toEndWith("/open.txt");
    expect(() => guard.check("write", "vault/key")).toThrow(PolicyDenied);
    expect(() => guard.check("read", " ")).toThrow("pusta");
    expect(events.map((event) => event["decision"])).toEqual(["allow", "deny", "deny"]);
    expect(events[0]).toMatchObject({ event: "path", tool: "Read", op: "read" });
    expect(String(events[1]?.["path_hash"])).toMatch(/^[0-9a-f]{12}$/);
    expect(JSON.stringify(events)).not.toContain("vault");
  });

  test("podział ścieżek, wzorce wykluczeń i zewnętrzne źródło decyzji", () => {
    expect(guard.partition(["src/a.ts", ".env", "vault/x", "b.md"])).toEqual([["src/a.ts", "b.md"], 2]);
    expect(guard.exclusionGlobs(home)).toEqual(["!**/.sekrety/**", "!**/.ssh/**", "!**/.gnupg/**", "!**/.aws/**", "!**/vault/**", "!**/relative-secret/**"]);
    const secrets = { file: "/guards/secrets.ts", secretPath: (path: string) => path.includes("tajne") || (path.includes("awaria") && raise()) };
    const external = new Guard({ env: {}, cwd: home, settings: { protectedPaths: "", pathHashLength: 8 }, secrets });
    expect([external.isProtected("tajne/a"), external.isProtected("awaria"), external.isProtected(".gnupg/a"), external.isProtected(".env")]).toEqual([true, true, true, false]);
    expect(external.exclusionGlobs(home)).toEqual(["!**/.gnupg/**"]);
    expect(external.check("read", "jawne.txt")).toEndWith("/jawne.txt");
    expect([isUnder("/a/b", "/a"), isUnder("/ab", "/a"), isUnder("/x", "/")]).toEqual([true, false, true]);
  });
});

function raise(): never {
  throw new Error("źródło decyzji niedostępne");
}

describe("maskowanie sekretów", () => {
  test("maskuje poświadczenia znanych postaci i zwraca rodzaje", () => {
    const cases: Array<[string, MaskKind]> = [
      ["-----BEGIN OPENSSH PRIVATE KEY-----\nabc\n-----END OPENSSH PRIVATE KEY-----", "private key"],
      ["Authorization: Basic dXNlcjpwYXNz", "authorization header"],
      ["curl -H 'X: bearer abcdefghijklmnop'", "Bearer token"],
      ["ghp_" + "a1".repeat(18), "provider token"],
      ["https://user:haslo123@host/repo.git", "credentials in URL"],
      ["tool --password hunter22", "password in command"],
      ["mysql -u root -pSekret99 db", "password in command"],
      ["x-api-key: 0123456789abcdef", "key header"],
      ['DB_PASSWORD="bardzo-dlugie-haslo-123456"', "credential value"],
    ];
    for (const [text, kind] of cases) {
      const [masked, kinds] = maskResult(text, DEFAULTS);
      expect(kinds).toContain(kind);
      expect(masked).toContain(maskMarker(kind));
    }
  });

  test("nie maskuje wartości krótkich, ścieżek ani wyrażeń kodu", () => {
    for (const text of ["TOKEN_FILE=/etc/danaco/secrets/very-long-file-name", "password = 12345", "token = config.auth.token_value_here", "const apiKey = getKey(environment)", "zwykły tekst", ""])
      expect(maskResult(text, DEFAULTS)).toEqual([text, []]);
  });

  test("maskowanie dziennika i wartości zagnieżdżonych", () => {
    expect(mask("SECRET=abcdefgh", DEFAULTS)).toBe("SECRET=[ZAMASKOWANO: wartość poświadczenia]");
    expect(mask("SECRET=abc", DEFAULTS)).toBe("SECRET=abc");
    expect(mask("", DEFAULTS)).toBe("");
    const found: MaskKind[] = [];
    const value = maskValue({ a: ["API_TOKEN=abcdefghijklmnopqrstuvwxyz", 5], b: { c: null } }, found, DEFAULTS);
    expect(value).toEqual({ a: ["API_TOKEN=[ZAMASKOWANO: wartość poświadczenia]", 5], b: { c: null } });
    expect(found).toEqual(["credential value"]);
  });

  test("środowisko procesu potomnego nie zawiera poświadczeń", () => {
    const env = childEnvironment({ PATH: "/bin", GH_TOKEN: "x", DB_PASSWORD: "y", MY_API_KEY: "z", LANG: "pl", EMPTY: undefined }, { EXTRA: "1", SKIPPED: undefined });
    expect(env).toEqual({ PATH: "/bin", LANG: "pl", EXTRA: "1", [CALL_MARKER]: "1" });
  });
});

describe("dziennik audytu, pomiary i rejestr zadań", () => {
  test("łańcuch skrótów trwa między procesami, a zmiana wiersza go zrywa", () => {
    const session = store();
    const clock = new ManualClock();
    const first = new AuditLog(session, clock, DEFAULTS);
    first.append({ event: "a", detail: "PASSWORD=tajnehaslo123" });
    first.append({ event: "b" });
    new AuditLog(session, clock, DEFAULTS).append({ event: "c" });
    first.append({ event: "d" });
    const text = readFileSync(first.path, "utf8");
    expect(verifyAudit(text)).toEqual({ ok: true, records: 4, brokenAt: null });
    expect(text).not.toContain("tajnehaslo123");
    expect(text.split("\n").filter(Boolean).map((line) => (JSON.parse(line) as { seq: number }).seq)).toEqual([1, 2, 3, 4]);
    expect(verifyAudit(text.replace('"event":"b"', '"event":"x"'))).toEqual({ ok: false, records: 4, brokenAt: 2 });
    expect(verifyAudit(text.split("\n").slice(1).join("\n")).brokenAt).toBe(1);
    expect(verifyAudit("nie-json\n").brokenAt).toBe(1);
    expect(verifyAudit("")).toEqual({ ok: true, records: 0, brokenAt: null });
  });

  test("zapis dziennika i pomiarów nie zgłasza wyjątku", () => {
    const session = store();
    mkdirSync(join(session.root, "audit.jsonl"));
    mkdirSync(join(session.root, "metrics.jsonl"));
    expect(() => new AuditLog(session, new ManualClock(), DEFAULTS).append({ event: "a" })).not.toThrow();
    const metrics = new MetricsLog(session);
    expect(() => metrics.record({ id: "work-1", tool: "Read", command: null, state: "done", at: 0, queuedMs: 0, runMs: 1, totalMs: 1, chars: 2, delivered: 2, omitted: 0 })).not.toThrow();
    expect(metrics.summary().calls).toBe(1);
    expect(parseMetrics('{"id":"work-1"}\nzepsuty\n\n')).toEqual([{ id: "work-1" } as never]);
  });

  test("rejestr zadań przydziela wolne numery i czyta stan z dysku", () => {
    const session = store();
    const clock = new ManualClock();
    const first = new WorkRegistry(session, clock);
    const second = new WorkRegistry(session, clock);
    expect(first.create("Read", null, 0, "h").id).toBe("work-1");
    expect(second.create("Bash", null, 0, "h").id).toBe("work-2");
    expect(first.create("Read", null, 0, "h").id).toBe("work-3");
    expect(first.list().map((record) => record.id)).toEqual(["work-1", "work-2", "work-3"]);
    expect(first.get("work-2")?.tool).toBe("Bash");
    writeFileSync(join(session.root, "work", "work-9.json"), "zepsuty");
    expect(first.get("work-9")).toBeUndefined();
    expect(first.recoverLost()).toEqual([]);
  });
});
