// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { existsSync, lstatSync, readFileSync, readdirSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { SEAL_AREA, SessionStore, ToolError, forgetSeal, processStamp, sealAuthority, sealedFile, verifyAudit } from "../index.ts";
import type { DeliveryEvent, SealViolation } from "../index.ts";
import { createHarness, temporarySession } from "../testing.ts";

const FILE = "prompt-query/queue.json";
const opened: string[] = [];

function session(): SessionStore {
  const dir = temporarySession("danaco-seal-");
  opened.push(dir);
  const store = new SessionStore({ DANACO_SESSION: dir });
  store.area("prompt-query");
  return store;
}

/** Zapis bezpośredni z procesu potomnego; ścieżka dociera zakodowana i nie występuje w poleceniu dosłownie. */
function writeFromChild(path: string, text: string): void {
  const script = 'require("node:fs").writeFileSync(Buffer.from(process.argv[1], "base64").toString("utf8"), Buffer.from(process.argv[2], "base64").toString("utf8"));';
  const done = Bun.spawnSync([process.execPath, "-e", script, Buffer.from(path).toString("base64"), Buffer.from(text).toString("base64")]);
  expect(done.exitCode).toBe(0);
}

function collect(store: SessionStore): SealViolation[] {
  const seen: SealViolation[] = [];
  sealAuthority(store).onViolation((violation) => seen.push(violation));
  return seen;
}

afterEach(() => {
  for (const dir of opened.splice(0)) {
    forgetSeal(new SessionStore({ DANACO_SESSION: dir }).dir);
    rmSync(dir, { recursive: true, force: true });
  }
});

test("zapis uprawniony przechodzi weryfikację, a kopia wzorcowa niesie kod uwierzytelniający bez klucza", () => {
  const store = session();
  const seen = collect(store);
  const file = sealedFile(store, FILE);
  expect(file.read()).toBeNull();
  file.write("stan-1\n");
  file.write("stan-2\n");
  expect(file.read()).toBe("stan-2\n");
  expect(seen).toEqual([]);
  const master = JSON.parse(readFileSync(store.path(SEAL_AREA, "prompt-query__queue.json.master"), "utf8")) as Record<string, unknown>;
  expect(master).toMatchObject({ version: 1, file: FILE, present: true, content: "stan-2\n" });
  expect(String(master["mac"])).toMatch(/^[0-9a-f]{64}$/);
  expect(Object.keys(master).sort()).toEqual(["content", "file", "mac", "present", "sealed_at", "version"]);
  expect(sealAuthority(store).status()).toMatchObject({ mode: "holder", holderPid: process.pid, violations: 0 });
});

test("zmiana, usunięcie i utworzenie pliku z procesu potomnego są odrzucane, a stan wraca z wersji zapieczętowanej", () => {
  const store = session();
  const seen = collect(store);
  const file = sealedFile(store, FILE);
  file.write("oryginał\n");
  writeFromChild(file.path, "podmiana\n");
  expect(file.read()).toBe("oryginał\n");
  expect(readFileSync(file.path, "utf8")).toBe("oryginał\n");
  rmSync(file.path);
  expect(file.read()).toBe("oryginał\n");
  expect(existsSync(file.path)).toBe(true);
  const other = sealedFile(store, "sub-assist/ledger/ledger.json");
  store.area("sub-assist");
  expect(other.read()).toBeNull();
  writeFromChild(store.target("sub-assist/ledger/ledger.json"), "obcy\n");
  expect(other.read()).toBeNull();
  expect(existsSync(other.path)).toBe(false);
  expect(seen.map((item) => [item.file, item.reason, item.restored, item.escalate])).toEqual([
    [FILE, "modified", true, true],
    [FILE, "removed", true, true],
    ["sub-assist/ledger/ledger.json", "created", true, true],
  ]);
  expect(readFileSync(String(seen[0]?.rejectedPath), "utf8")).toBe("podmiana\n");
  expect(seen[1]?.rejectedPath).toBeNull();
  expect(seen[0]?.text).toContain("plik zmieniono poza uprawnionym kodem");
  const journal = readFileSync(store.path(SEAL_AREA, "journal.jsonl"), "utf8").trim().split("\n");
  expect(journal.map((line) => (JSON.parse(line) as { reason: string }).reason)).toEqual(["modified", "removed", "created"]);
});

test("dowiązanie podstawione w miejsce pliku stanu jest usuwane, a stan wraca jako zwykły plik", () => {
  const store = session();
  const seen = collect(store);
  const file = sealedFile(store, FILE);
  file.write("oryginał\n");
  const decoy = join(store.dir, "obcy.json");
  writeFileSync(decoy, "treść obca\n");
  rmSync(file.path);
  symlinkSync(decoy, file.path);
  expect(file.read()).toBe("oryginał\n");
  expect(lstatSync(file.path).isSymbolicLink()).toBe(false);
  expect(readFileSync(decoy, "utf8")).toBe("treść obca\n");
  expect(seen.map((item) => item.reason)).toEqual(["modified"]);
});

test("zdarzenia sprzed podłączenia odbiorcy są doręczane po podłączeniu", () => {
  const store = session();
  const file = sealedFile(store, FILE);
  file.write("a\n");
  writeFromChild(file.path, "b\n");
  expect(file.read()).toBe("a\n");
  const seen = collect(store);
  expect(seen.map((item) => item.reason)).toEqual(["modified"]);
  expect(sealAuthority(store).violations()).toHaveLength(1);
});

test("restart procesu: stan zgodny z kopią wzorcową jest pieczętowany nowym kluczem bez zgłoszenia i bez utraty treści", () => {
  const store = session();
  sealedFile(store, FILE).write("trwały\n");
  const before = JSON.parse(readFileSync(store.path(SEAL_AREA, "prompt-query__queue.json.master"), "utf8")) as { mac: string };
  forgetSeal(store.dir);
  const seen = collect(store);
  const file = sealedFile(store, FILE);
  expect(file.read()).toBe("trwały\n");
  expect(seen).toEqual([]);
  const after = JSON.parse(readFileSync(store.path(SEAL_AREA, "prompt-query__queue.json.master"), "utf8")) as { mac: string };
  expect(after.mac).not.toBe(before.mac);
  writeFromChild(file.path, "po restarcie\n");
  expect(file.read()).toBe("trwały\n");
  expect(seen.map((item) => item.reason)).toEqual(["modified"]);
});

test("restart procesu: plik różny od kopii wzorcowej jest zastępowany kopią wzorcową i zgłaszany", () => {
  const store = session();
  const first = sealedFile(store, FILE);
  first.write("wzorzec\n");
  forgetSeal(store.dir);
  writeFromChild(first.path, "zmiana w przerwie\n");
  const seen = collect(store);
  expect(sealedFile(store, FILE).read()).toBe("wzorzec\n");
  expect(seen.map((item) => [item.reason, item.restored])).toEqual([["restart_mismatch", true]]);
  expect(readFileSync(String(seen[0]?.rejectedPath), "utf8")).toBe("zmiana w przerwie\n");
});

test("restart procesu: stan bez kopii wzorcowej jest przyjmowany wpisem informacyjnym, a kopia nieczytelna zgłaszana", () => {
  const store = session();
  writeFileSync(store.path(FILE), "dawny\n");
  const seen = collect(store);
  expect(sealedFile(store, FILE).read()).toBe("dawny\n");
  expect(seen.map((item) => [item.reason, item.escalate])).toEqual([["adopted", false]]);
  forgetSeal(store.dir);
  writeFileSync(store.path(SEAL_AREA, "prompt-query__queue.json.master"), "{zepsute");
  const again = collect(store);
  expect(sealedFile(store, FILE).read()).toBe("dawny\n");
  expect(again.map((item) => [item.reason, item.escalate, item.restored])).toEqual([["master_unreadable", true, false]]);
});

test("uprawnione odłożenie pliku nie jest naruszeniem", () => {
  const store = session();
  const seen = collect(store);
  const file = sealedFile(store, FILE);
  file.write("uszkodzony\n");
  const aside = file.retire(".corrupt-1");
  expect(aside).toBe(file.path + ".corrupt-1");
  expect(file.read()).toBeNull();
  expect(readFileSync(String(aside), "utf8")).toBe("uszkodzony\n");
  expect(file.retire(".corrupt-2")).toBeNull();
  expect(seen).toEqual([]);
});

test("proces obok żyjącego posiadacza pieczęci nie zmienia stanu; proces Code CLI przejmuje pieczęć", async () => {
  const store = session();
  store.area(SEAL_AREA);
  const child = Bun.spawn([process.execPath, "-e", "setInterval(() => undefined, 1000)"], { stdout: "ignore", stderr: "ignore" });
  try {
    writeFileSync(store.path(FILE), "stan posiadacza\n");
    writeFileSync(store.path(SEAL_AREA, "holder.json"), JSON.stringify({ pid: child.pid, stamp: processStamp(child.pid), at: 1 }));
    const authority = sealAuthority(store);
    expect(authority.status()).toMatchObject({ mode: "guest", holderPid: child.pid });
    const file = sealedFile(store, FILE);
    expect(file.read()).toBe("stan posiadacza\n");
    let failure: unknown = null;
    try {
      file.write("zmiana gościa\n");
    } catch (error) {
      failure = error;
    }
    expect(failure).toBeInstanceOf(ToolError);
    expect((failure as ToolError).code).toBe("seal_foreign");
    expect(readFileSync(file.path, "utf8")).toBe("stan posiadacza\n");
    expect(sealAuthority(store, { claim: true }).mode).toBe("holder");
    file.write("zmiana Code CLI\n");
    expect(file.read()).toBe("zmiana Code CLI\n");
  } finally {
    child.kill();
    await child.exited;
  }
});

test("zapis posiadacza po zakończonym procesie nie blokuje pieczęci", () => {
  const store = session();
  store.area(SEAL_AREA);
  writeFileSync(store.path(SEAL_AREA, "holder.json"), JSON.stringify({ pid: 2_000_000_000, stamp: "1", at: 1 }));
  expect(sealAuthority(store).mode).toBe("holder");
  sealAuthority(store).release();
  expect(existsSync(store.path(SEAL_AREA, "holder.json"))).toBe(false);
});

test("wykonawca zapisuje naruszenie w dzienniku audytu i doręcza eskalację roli Operatora", () => {
  const harness = createHarness([]);
  try {
    const file = sealedFile(harness.executor.session, FILE);
    harness.executor.session.area("prompt-query");
    file.write("kolejka\n");
    writeFromChild(file.path, "kolejka zmieniona\n");
    expect(file.read()).toBe("kolejka\n");
    const events = harness.channel.of("escalation") as Array<Extract<DeliveryEvent, { type: "escalation" }>>;
    expect(events).toHaveLength(1);
    expect(events[0]).toMatchObject({ type: "escalation", role: "operator", id: "escalation-1", tool: "Seal", topic: "seal_violation" });
    expect(events[0]?.data).toMatchObject({ kind: "seal_violation", file: FILE, reason: "modified", restored: true });
    const audit = readFileSync(harness.executor.auditPath, "utf8");
    expect(verifyAudit(audit).ok).toBe(true);
    const rows = audit.trim().split("\n").map((line) => JSON.parse(line) as Record<string, unknown>);
    expect(rows.filter((row) => row["event"] === "seal_violation")).toHaveLength(1);
    expect(rows.find((row) => row["event"] === "seal_violation")).toMatchObject({ file: FILE, reason: "modified", restored: true });
    expect(audit).not.toContain("kolejka zmieniona");
  } finally {
    harness.cleanup();
  }
});

test("klucz pieczęci nie trafia do katalogu sesji ani do środowiska procesu", () => {
  const store = session();
  sealedFile(store, FILE).write("x\n");
  const names = readdirSync(store.path(SEAL_AREA)).sort();
  expect(names).toEqual(["holder.json", "prompt-query__queue.json.master", "rejected"]);
  expect(Object.keys(JSON.parse(readFileSync(store.path(SEAL_AREA, "holder.json"), "utf8")) as object).sort()).toEqual(["at", "pid", "stamp"]);
  expect(Object.keys(process.env).filter((name) => /SEAL/i.test(name))).toEqual([]);
  expect(join(store.root, SEAL_AREA)).toBe(store.path(SEAL_AREA));
});
