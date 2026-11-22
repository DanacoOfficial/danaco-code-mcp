// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { existsSync, mkdirSync } from "node:fs";
import { join } from "node:path";
import type { PermissionRequest } from "../../../core/index.ts";
import type { HookFinding, PlannedCall, Prediction } from "../index.ts";
import { builtinProfile, readWriteScope } from "../profile.ts";
import { createOperatorHarness, readLines } from "./support.ts";
import type { OperatorHarness } from "./support.ts";

let harness: OperatorHarness | null = null;
/** Wszystkie sesje otwarte w teście; każda jest zamykana i usuwana po teście. */
const opened: OperatorHarness[] = [];

function open(env: Record<string, string> = {}, services?: Record<string, unknown>): OperatorHarness {
  harness = createOperatorHarness(services === undefined ? { env } : { env, services });
  opened.push(harness);
  return harness;
}

afterEach(async () => {
  for (const item of opened.splice(0)) {
    await item.executor.shutdown();
    item.cleanup();
  }
  harness = null;
});

const catalog = {
  describe: (name: string, input: Record<string, unknown>) => {
    if (name === "Grep") return null;
    return { sideEffects: name === "Read" ? ("read" as const) : ("write" as const), problems: input["bad"] === true ? ["bad: nieznane pole"] : [] };
  },
};

function fullServices(findings: HookFinding[] = [], behavior: "allow" | "ask" | "deny" = "allow", seen: PermissionRequest[] = []): Record<string, unknown> {
  return {
    tools: catalog,
    hooks: { preview: (_call: PlannedCall) => findings },
    permissions: {
      preview: (request: PermissionRequest) => {
        seen.push(request);
        return behavior === "allow" ? { behavior } : { behavior, reason: "tryb " + behavior };
      },
    },
  };
}

test("ścieżka chroniona daje odmowę strażnicy bez wykonania wywołania", async () => {
  const session = open();
  const target = join(session.sessionDir, "projekt", ".env");
  const event = await session.call("SessionPolicy", { tool: "Write", input: { file_path: target, content: "A=1" } });
  const lines = event.text.split("\n");
  expect(lines[0]).toBe("deny Write [write] — ocena częściowa, warstw bez oceny: 2");
  expect(lines[1]).toBe("deny strażnica ścieżek: ścieżka chroniona: file_path=" + target);
  expect(lines[2]).toBe("? hooki: usługa podglądu hooków niepodłączona");
  expect(lines[3]).toBe("? uprawnienia: usługa podglądu uprawnień niepodłączona (skutek write)");
  expect(existsSync(target)).toBe(false);
  const audit = readLines(session.native("audit.jsonl")).map((line) => JSON.parse(line) as Record<string, unknown>);
  const preview = audit.find((item) => item["event"] === "policy_preview");
  expect(preview).toMatchObject({ target: "Write", verdict: "deny", complete: false, tool: "SessionPolicy" });
  expect(JSON.stringify(audit)).not.toContain("A=1");
  expect(audit.some((item) => item["event"] === "path")).toBe(false);
});

test("polecenie czekające jest przewidywane jako odmowa", async () => {
  const session = open();
  const event = await session.call("SessionPolicy", { tool: "Bash", input: { command: "make build && sleep 30" } });
  expect(event.text).toContain("deny Bash [exec]");
  expect(event.text).toContain("deny polecenie czekające: polecenie sleep jest odrzucane");
});

test("polecenie usuwające pliki daje alarm i wymaga potwierdzenia", async () => {
  const session = open();
  const event = await session.call("SessionPolicy", { tool: "Bash", input: { command: "rm -rf build" }, verbose: true });
  const lines = event.text.split("\n");
  expect(lines[0]).toStartWith("ask Bash [exec]");
  expect(lines).toContain("allow rejestr narzędzi: profil wbudowany, skutek exec");
  expect(lines).toContain("allow polecenie czekające: brak polecenia czekającego");
  expect(lines).toContain("allow zakres zapisu: brak ograniczenia zakresu zapisu");
  expect(lines.find((line) => line.startsWith("ask polecenie zmieniające pliki"))).toContain("rm-recursive [masowe]");
  const safe = await session.call("SessionPolicy", { tool: "PowerShell", input: { command: "Get-ChildItem" }, verbose: true });
  expect(safe.text).toContain("allow polecenie zmieniające pliki: brak wzorca edycji albo usuwania plików");
});

test("zakres zapisu odrzuca zapis poza katalogami, a katalog sesji jest zawsze dozwolony", async () => {
  const session = open();
  const project = join(session.sessionDir, "projekt");
  mkdirSync(join(project, "src"), { recursive: true });
  const outside = await session.call("SessionPolicy", { tool: "Edit", input: { file_path: "/srv/inne/a.ts" }, write_scope: [join(project, "src")] });
  expect(outside.text).toContain("deny zakres zapisu: zapis poza zakresem: file_path=/srv/inne/a.ts");
  const inside = await session.call("SessionPolicy", { tool: "Edit", input: { file_path: "src/a.ts", save_to: join(session.sessionDir, "wynik.txt") }, write_scope: ["src"], cwd: project, verbose: true });
  expect(inside.text).toContain("allow zakres zapisu: zapis w zakresie: 2");
  expect(inside.text.split("\n")[0]).toStartWith("allow Edit [write] — ocena częściowa");
  const read = await session.call("SessionPolicy", { tool: "Read", input: { file_path: "/srv/inne/a.ts" }, write_scope: [project], verbose: true });
  expect(read.text).toContain("allow zakres zapisu: wywołanie niczego nie zapisuje");
  const command = await session.call("SessionPolicy", { tool: "Bash", input: { command: "rm /srv/inne/a.ts", cwd: project }, write_scope: [project] });
  expect(command.text).toContain("deny zakres zapisu: zapis poza zakresem: command=/srv/inne/a.ts");
  const unknown = await session.call("SessionPolicy", { tool: "Bash", input: { command: "make" }, write_scope: [project] });
  expect(unknown.text).toContain("? zakres zapisu: skutków zapisu wykonywanego polecenia nie da się w pełni przewidzieć");
  const blind = await session.call("SessionPolicy", { tool: "GitCommit", input: { message: "x" }, write_scope: [project] });
  expect(blind.text).toContain("? zakres zapisu: narzędzie zapisujące bez wskazanej ścieżki docelowej");
});

test("zakres zapisu jest czytany ze środowiska jako lista JSON albo ścieżki z dwukropkiem", async () => {
  const session = open({ DANACO_WRITE_SCOPE: JSON.stringify(["/srv/a", "/srv/b"]) });
  const event = await session.call("SessionPolicy", { action: "paths", paths: ["/srv/a/x.ts", "/srv/c/y.ts", "/srv/c/.ssh/id_rsa"], op: "write" });
  expect(event.text.split("\n")).toEqual(["allow /srv/a/x.ts", "deny /srv/c/y.ts: poza zakresem zapisu", "deny /srv/c/.ssh/id_rsa: ścieżka chroniona"]);
  const read = await session.call("SessionPolicy", { action: "paths", paths: ["/srv/c/y.ts"], op: "read" });
  expect(read.text).toBe("allow /srv/c/y.ts");
  expect(readWriteScope(undefined, "/tmp", { DANACO_RUNTIME_AGENTS_WRITE_SCOPE: "/srv/a:/srv/b:" })).toEqual(["/srv/a", "/srv/b"]);
  expect(readWriteScope(undefined, "/tmp", { DANACO_WRITE_SCOPE: "[zepsute" })).toEqual([]);
  expect(readWriteScope(undefined, "/tmp", { HOME: "/home/x", DANACO_WRITE_SCOPE: "~/p" })).toEqual(["/home/x/p"]);
  expect(readWriteScope([], "/tmp", { DANACO_WRITE_SCOPE: "/srv/a" })).toEqual([]);
});

test("usługi podglądu dają ocenę pełną: rejestr, hooki i uprawnienia", async () => {
  const seen: PermissionRequest[] = [];
  const session = open({}, fullServices([{ rule: "bez-rm", decision: "warn", reason: "uwaga" }, { rule: "obserwacja", decision: "deny", observe: true }], "ask", seen));
  const event = await session.call("SessionPolicy", { tool: "Edit", input: { file_path: "/srv/a.ts" }, verbose: true });
  const lines = event.text.split("\n");
  expect(lines[0]).toBe("ask Edit [write] — ocena pełna");
  expect(lines).toContain("allow rejestr narzędzi: skutek write");
  expect(lines).toContain("allow hooki: bez blokady; uwagi reguł: bez-rm (uwaga), obserwacja");
  expect(lines).toContain("ask uprawnienia: tryb ask");
  expect(seen[0]).toEqual({ tool: "Edit", sideEffects: "write", input: { file_path: "/srv/a.ts" }, target: "/srv/a.ts" });
  expect((event.data as Prediction).complete).toBe(true);
});

test("odmowa i pytanie hooka oraz odmowa uprawnień wyznaczają werdykt", async () => {
  const denied = open({}, fullServices([{ rule: "zakaz", decision: "deny", reason: "polityka" }, { rule: "pytanie", decision: "ask" }]));
  expect((await denied.call("SessionPolicy", { tool: "Read", input: {} })).text).toBe("deny Read [read] — ocena pełna\ndeny hooki: odmowa reguły: zakaz (polityka)");
  await denied.executor.shutdown();
  denied.cleanup();
  const asked = open({}, fullServices([{ rule: "pytanie", decision: "ask" }]));
  expect((await asked.call("SessionPolicy", { tool: "Read", input: {} })).text).toContain("ask hooki: pytanie reguły: pytanie");
  await asked.executor.shutdown();
  asked.cleanup();
  const refused = open({}, fullServices([], "deny"));
  expect((await refused.call("SessionPolicy", { tool: "Read", input: {} })).text).toBe("deny Read [read] — ocena pełna\ndeny uprawnienia: tryb deny");
  await refused.executor.shutdown();
  refused.cleanup();
  const allowed = open({}, fullServices());
  const event = await allowed.call("SessionPolicy", { tool: "Read", input: {}, verbose: true });
  expect(event.text).toContain("allow hooki: żadna reguła nie blokuje");
  expect(event.text).toContain("allow uprawnienia: decyzja bramki uprawnień");
  expect(event.text.split("\n")[0]).toBe("allow Read [read] — ocena pełna");
});

test("rejestr odrzuca nieznane narzędzie i wejście niezgodne ze schematem", async () => {
  const session = open({}, fullServices());
  const unknown = await session.call("SessionPolicy", { tool: "Grep", input: {} });
  expect(unknown.text).toContain("deny rejestr narzędzi: narzędzie nie istnieje w rejestrze");
  const invalid = await session.call("SessionPolicy", { tool: "Edit", input: { bad: true }, format: "json" });
  const data = invalid.data as Prediction;
  expect(data.verdict).toBe("deny");
  expect(data.layers[0]).toEqual({ layer: "registry", verdict: "deny", detail: "wejście niezgodne ze schematem: bad: nieznane pole" });
});

test("narzędzie spoza profilu wbudowanego jest oceniane ostrożnie", async () => {
  const session = open();
  const event = await session.call("SessionPolicy", { tool: "Nieznane", input: { file_path: "/srv/a" }, write_scope: ["/srv/b"] });
  expect(event.text).toContain("? rejestr narzędzi: narzędzie spoza profilu wbudowanego; przyjęto skutek write");
  expect(event.text).toContain("deny zakres zapisu");
  expect(builtinProfile("Fetch").effects).toBe("network");
  expect(builtinProfile("VmLinuxExec").effects).toBe("exec");
  expect(builtinProfile("TaskGet").effects).toBe("read");
});

test("batch ocenia wiele wywołań po jednym wierszu", async () => {
  const session = open();
  const event = await session.call("SessionPolicy", {
    action: "batch",
    calls: [
      { tool: "Read", input: { file_path: "/srv/a.ts" } },
      { tool: "Bash", input: { command: "tail -f log" } },
      { tool: "Bash", input: { command: "sed -i s/a/b/ src/x.ts" } },
      { tool: "Read", input: { paths: ["/srv/a", "/root/.bashrc", "/x/.ssh/a", "/x/.aws/b", "/x/.gnupg/c", "/x/.netrc"] } },
      { tool: "Stat" },
    ],
  });
  const lines = event.text.split("\n");
  expect(lines[0]).toBe("allow 2, ask 1, deny 2 | ocena częściowa: 5");
  expect(lines[1]).toBe("1 allow Read (ocena częściowa)");
  expect(lines[2]).toStartWith("2 deny Bash: polecenie czekające — polecenie tail -f");
  expect(lines[3]).toStartWith("3 ask Bash: polecenie zmieniające pliki — alarm przed wykonaniem");
  expect(lines[4]).toBe("4 deny Read: strażnica ścieżek — ścieżka chroniona: paths=/root/.bashrc, paths=/x/.ssh/a, paths=/x/.aws/b, paths=/x/.gnupg/c +1");
  expect(lines[5]).toBe("5 allow Stat (ocena częściowa)");
  const full = open({}, fullServices());
  const complete = await full.call("SessionPolicy", { action: "batch", calls: [{ tool: "Read" }] });
  expect(complete.text).toBe("allow 1, ask 0, deny 0\n1 allow Read");
});

test("rules pokazuje zakres zapisu i podłączone usługi podglądu", async () => {
  const session = open({ DANACO_WRITE_SCOPE: "/srv/a" }, { hooks: { preview: () => [] } });
  const event = await session.call("SessionPolicy", { action: "rules" });
  const lines = event.text.split("\n");
  expect(lines[0]).toBe("zakres zapisu: /srv/a; katalog sesji zawsze dozwolony");
  expect(lines[4]).toBe("usługi podglądu: rejestr niepodłączona, hooki podłączona, uprawnienia niepodłączona");
  expect(lines[5]).toBe("przestrzeń robocza: bez korzeni, zapis nie jest ograniczony do korzeni");
  expect(lines).toHaveLength(6);
  const open2 = await session.call("SessionPolicy", { action: "rules", write_scope: [], format: "json" });
  expect((open2.data as { writeScope: string[] }).writeScope).toEqual([]);
  expect(JSON.parse(open2.text)).toMatchObject({ services: { tools: false, hooks: true, permissions: false } });
});

test("wywołanie bez nazwy narzędzia jest odrzucane przed przyjęciem", () => {
  const session = open();
  const receipt = session.executor.submit("SessionPolicy", { input: {} });
  expect(receipt.accepted).toBe(false);
  expect(receipt.text).toContain("tool: wymagane");
  const wrong = session.executor.submit("SessionPolicy", { action: "batch", calls: [{ input: {} }] });
  expect(wrong.accepted).toBe(false);
});

test("rules opisuje listę chronioną regułami strażnicy rdzenia", async () => {
  const session = open({ DANACO_TOOLS_FILES_PATHS_PROTECTED: "/srv/tajne:/srv/klucze" });
  const event = await session.call("SessionPolicy", { action: "rules" });
  const line = event.text.split("\n")[1] ?? "";
  expect(line).toStartWith("strażnica ścieżek: katalogi Operatora /srv/tajne, /srv/klucze; człony ");
  expect(line).toContain("wnętrze repozytorium (zapis) .git");
  const guard = (event.data as { guard: { roots: string[]; segments: string[]; external: boolean } }).guard;
  expect(guard.roots).toEqual(["/srv/tajne", "/srv/klucze"]);
  expect(guard.segments).toContain(".ssh");
  expect(guard.external).toBe(false);
  expect(event.text.length).toBeLessThanOrEqual(1000);
});

test("rules bez katalogów Operatora pomija ich grupę w wierszu strażnicy", async () => {
  const plain = await open().call("SessionPolicy", { action: "rules" });
  expect(plain.text.split("\n")[1]).toStartWith("strażnica ścieżek: człony ");
  expect((plain.data as { guard: { roots: string[] } }).guard.roots).toEqual([]);
});
