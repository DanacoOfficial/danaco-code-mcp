// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { chmodSync, existsSync, readFileSync, statSync, symlinkSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { undo } from "../../../safety/index.ts";
import { createFixture, createRepository, gitRun } from "./helpers.ts";
import type { Fixture, Repository } from "./helpers.ts";

let fixture: Fixture;
let repository: Repository;

beforeEach(() => {
  repository = createRepository();
  fixture = createFixture({ cwd: repository.main, extraTools: [undo] });
});
afterEach(async () => {
  await fixture.close();
  repository.cleanup();
});

const ALPHA_NEW = "export function alpha(): number {\n  return 100;\n}\n";

function planOf(text: string): string {
  return /^(plan-\d+) PODGLĄD/.exec(text)?.[1] ?? "";
}

function preview(extra: Record<string, unknown> = {}): ReturnType<Fixture["call"]> {
  return fixture.call("AgentMerge", { worktree: repository.worktree, ...extra });
}

describe("AgentMerge: podgląd i wykonanie", () => {
  test("podgląd wymienia pliki, odwołania do usuwanego pliku i niczego nie zapisuje", async () => {
    repository.write(repository.worktree, "src/alpha.ts", ALPHA_NEW);
    repository.write(repository.worktree, "src/new_module.ts", "export const added = 1;\n");
    gitRun(repository.worktree, "rm", "-q", "src/legacy_helper.ts");
    repository.commit(repository.worktree, "agent work");
    const event = await preview({ diff_lines: 6 });
    const lines = event.text.split("\n");
    expect(lines[0]).toBe("plan-1 PODGLĄD scalenia worktree agent → " + repository.main + ": plików 3 (dodane 1, zmienione 1, usunięte 1); +2 −2");
    expect(lines[1]).toBe("Wykonanie: AgentMerge action=apply plan_id=plan-1 (plan traci ważność po zmianie plików); pełna różnica: action=diff plan_id=plan-1");
    expect(lines[2]).toStartWith("Pozostawione odwołania do usuwanego src/legacy_helper.ts:");
    const first = lines.indexOf("  M src/alpha.ts +1 −1");
    expect(lines.slice(first, first + 3)).toEqual(["  M src/alpha.ts +1 −1", "  D src/legacy_helper.ts −1", "  A src/new_module.ts +1 −0"]);
    expect(event.text).toContain("uses.ts:1");
    expect(event.text).toContain("Wykonanie: AgentMerge action=apply plan_id=plan-1");
    expect(event.text).toContain("-  return 1;\n+  return 100;");
    expect(repository.read(repository.main, "src/alpha.ts")).toContain("return 1;");
    expect(existsSync(join(repository.main, "src/legacy_helper.ts"))).toBe(true);
  });

  test("wykonanie przenosi wszystkie pliki jedną operacją, a Undo przywraca stan sprzed scalenia", async () => {
    repository.write(repository.worktree, "src/alpha.ts", ALPHA_NEW);
    repository.write(repository.worktree, "src/new_module.ts", "export const added = 1;\n");
    gitRun(repository.worktree, "rm", "-q", "src/legacy_helper.ts");
    const plan = planOf((await preview()).text);
    const event = await fixture.call("AgentMerge", { action: "apply", plan_id: plan });
    const lines = event.text.split("\n");
    expect(lines[0]).toBe("op-1 scalono worktree agent → " + repository.main + ": plików 3 (dodane 1, zmienione 1, usunięte 1); +2 −2; niezatwierdzone w worktree 3");
    expect(lines[1]).toBe("Cofnięcie: Undo action=operation operation_id=op-1");
    expect(event.text).toContain("Pozostawione odwołania do usuwanego src/legacy_helper.ts");
    expect(repository.read(repository.main, "src/alpha.ts")).toBe(ALPHA_NEW);
    expect(repository.read(repository.main, "src/new_module.ts")).toBe("export const added = 1;\n");
    expect(existsSync(join(repository.main, "src/legacy_helper.ts"))).toBe(false);
    expect((await fixture.call("AgentMerge", { action: "apply", plan_id: plan })).text).toStartWith("ERR plan_used");
    const undone = await fixture.call("Undo", { action: "operation", operation_id: "op-1" });
    const confirmed = /plan-\d+/.exec(undone.text)?.[0];
    if (confirmed !== undefined) await fixture.call("Undo", { action: "operation", operation_id: "op-1", plan_id: confirmed });
    expect(repository.read(repository.main, "src/alpha.ts")).toContain("return 1;");
    expect(existsSync(join(repository.main, "src/legacy_helper.ts"))).toBe(true);
    expect(existsSync(join(repository.main, "src/new_module.ts"))).toBe(false);
  });

  test("potwierdzenie wraca natychmiast, a obszerny podgląd zachowuje wiersz planu i wykonania w części doręczonej", async () => {
    for (let index = 0; index < 60; index += 1) repository.write(repository.worktree, "src/generated/module_" + String(index) + ".ts", "export const value" + String(index) + " = " + String(index) + ";\n");
    const started = performance.now();
    const receipt = fixture.harness.executor.submit("AgentMerge", { worktree: repository.worktree });
    expect(performance.now() - started).toBeLessThan(100);
    expect(receipt.state === "running" || receipt.state === "queued").toBe(true);
    expect(fixture.harness.channel.of("result")).toHaveLength(0);
    const event = await fixture.harness.channel.result(receipt.id);
    expect(event.text).toStartWith("plan-1 PODGLĄD scalenia worktree agent → " + repository.main + ": plików 60 (dodane 60, zmienione 0, usunięte 0); +60 −0");
    expect(event.text.split("\n")[1]).toStartWith("Wykonanie: AgentMerge action=apply plan_id=plan-1");
    expect(event.text).toMatch(/\[pominięto [0-9]+ zn\.; pełny wynik: \/.*work-1\.txt\]$/);
    expect(readFileSync(event.resultPath, "utf8")).toContain("  A src/generated/module_59.ts +1 −0");
  });

  test("wykonanie bez planu jest odrzucane", async () => {
    const receipt = fixture.harness.executor.submit("AgentMerge", { action: "apply" });
    expect(receipt.accepted).toBe(false);
    expect(receipt.text).toContain("plan_id: wymagane");
    expect((await fixture.call("AgentMerge", { action: "apply", plan_id: "plan-7" })).text).toStartWith("ERR plan_not_found");
  });

  test("plan traci ważność po zmianie pliku w drzewie głównym, w worktree i po dodaniu pliku", async () => {
    repository.write(repository.worktree, "src/alpha.ts", ALPHA_NEW);
    const first = planOf((await preview()).text);
    repository.write(repository.main, "src/alpha.ts", "export function alpha(): number {\n  return 5;\n}\n");
    expect((await fixture.call("AgentMerge", { action: "apply", plan_id: first })).text).toStartWith("ERR plan_stale");
    gitRun(repository.main, "checkout", "-q", "--", "src/alpha.ts");
    const second = planOf((await preview()).text);
    repository.write(repository.worktree, "src/alpha.ts", ALPHA_NEW.replace("100", "200"));
    expect((await fixture.call("AgentMerge", { action: "apply", plan_id: second })).text).toStartWith("ERR plan_stale");
    const third = planOf((await preview()).text);
    repository.write(repository.worktree, "src/late.ts", "export const late = 1;\n");
    expect((await fixture.call("AgentMerge", { action: "apply", plan_id: third })).text).toStartWith("ERR plan_stale: Stan worktree albo drzewa głównego zmienił się po podglądzie");
    expect(repository.read(repository.main, "src/alpha.ts")).toContain("return 1;");
  });

  test("zmiany po obu stronach w różnych miejscach pliku są scalane trójstronnie", async () => {
    repository.write(repository.main, "src/beta.ts", repository.read(repository.main, "src/beta.ts").replace("return 2;", "return 20;"));
    repository.write(repository.worktree, "src/beta.ts", repository.read(repository.worktree, "src/beta.ts").replace("return 3;", "return 30;"));
    const event = await preview();
    expect(event.text).toContain("  M src/beta.ts +1 −1 [scalenie trójstronne]");
    expect(event.text.split("\n")[0]).toEndWith("trójstronnie 1; niezatwierdzone w worktree 1");
    const applied = await fixture.call("AgentMerge", { action: "apply", plan_id: planOf(event.text) });
    expect(applied.text).toContain("  M src/beta.ts +1 −1 [scalenie trójstronne]");
    const merged = repository.read(repository.main, "src/beta.ts");
    expect(merged).toContain("return 20;");
    expect(merged).toContain("return 30;");
  });

  test("konflikt wstrzymuje zapis bez planu; skip pomija plik, theirs wymaga potwierdzenia", async () => {
    repository.write(repository.main, "src/alpha.ts", ALPHA_NEW.replace("100", "7"));
    repository.write(repository.worktree, "src/alpha.ts", ALPHA_NEW);
    repository.write(repository.worktree, "docs/guide.md", "# Guide\n\nNew text.\n");
    const blocked = await preview();
    expect(blocked.isError).toBe(true);
    expect(blocked.text.split("\n").slice(0, 2)).toEqual(["KONFLIKTY 1 — ZAPIS WSTRZYMANY, plan nie powstał (worktree agent)", "  K src/alpha.ts (kolidujące fragmenty: 1)"]);
    const skipped = await preview({ on_conflict: "skip" });
    expect(skipped.text).toContain("  S src/alpha.ts (pominięty: kolidujące fragmenty: 1)");
    expect(skipped.text.split("\n")[0]).toContain("plików 1 (dodane 0, zmienione 1, usunięte 0)");
    const alarm = await preview({ on_conflict: "theirs" });
    expect(alarm.isError).toBe(true);
    expect(alarm.text).toStartWith("!!! ALARM: ZMIANA WYKRACZA POZA WSKAZANY CEL — ZAPIS WSTRZYMANY !!!");
    expect(alarm.text).toContain("  - plik z rozbieżną zmianą w drzewie głównym src/alpha.ts: zmieniony");
    expect(alarm.text).toContain("intended=[\"src/alpha.ts\"]");
    const confirmed = await preview({ on_conflict: "theirs", intended: ["src/alpha.ts"] });
    expect(confirmed.text).toContain("  M src/alpha.ts +1 −1 [nadpisuje zmianę drzewa głównego (kolidujące fragmenty: 1)]");
    await fixture.call("AgentMerge", { action: "apply", plan_id: planOf(confirmed.text) });
    expect(repository.read(repository.main, "src/alpha.ts")).toBe(ALPHA_NEW);
  });

  test("konflikty usunięcia, dodania po obu stronach i pliku binarnego", async () => {
    gitRun(repository.worktree, "rm", "-q", "src/alpha.ts");
    repository.write(repository.main, "src/alpha.ts", ALPHA_NEW);
    gitRun(repository.main, "rm", "-q", "src/beta.ts");
    repository.write(repository.worktree, "src/beta.ts", "export const beta = 0;\n");
    repository.write(repository.main, "src/both.ts", "export const side = \"main\";\n");
    repository.write(repository.worktree, "src/both.ts", "export const side = \"agent\";\n");
    const event = await preview();
    expect(event.text.split("\n").slice(0, 4)).toEqual([
      "KONFLIKTY 3 — ZAPIS WSTRZYMANY, plan nie powstał (worktree agent)",
      "  K src/alpha.ts (usunięty w worktree, zmieniony w drzewie głównym)",
      "  K src/beta.ts (usunięty w drzewie głównym, zmieniony w worktree)",
      "  K src/both.ts (dodany po obu stronach z różną treścią)",
    ]);
    const forced = await preview({ on_conflict: "theirs", intended: ["src/alpha.ts", "src/beta.ts", "src/both.ts"] });
    expect(forced.text).toContain("  D src/alpha.ts −3 [nadpisuje zmianę drzewa głównego");
    await fixture.call("AgentMerge", { action: "apply", plan_id: planOf(forced.text) });
    expect(existsSync(join(repository.main, "src/alpha.ts"))).toBe(false);
    expect(repository.read(repository.main, "src/both.ts")).toContain("agent");
  });

  test("plik binarny jest przenoszony bez zmiany bajtów i z prawami pliku, a rozbieżny binarny jest konfliktem", async () => {
    const bytes = new Uint8Array([0, 1, 2, 255, 0, 10, 13]);
    writeFileSync(join(repository.worktree, "tool.bin"), bytes);
    chmodSync(join(repository.worktree, "tool.bin"), 0o755);
    const event = await preview();
    expect(event.text).toContain("  A tool.bin +0 −0");
    expect(event.text).toContain("Plik binarny: tool.bin");
    await fixture.call("AgentMerge", { action: "apply", plan_id: planOf(event.text) });
    expect(new Uint8Array(readFileSync(join(repository.main, "tool.bin")))).toEqual(bytes);
    expect(statSync(join(repository.main, "tool.bin")).mode & 0o777).toBe(0o755);
    repository.commit(repository.worktree, "binary in agent");
    repository.commit(repository.main, "binary in main");
    gitRun(repository.worktree, "merge", "-q", "--no-edit", "main");
    writeFileSync(join(repository.main, "tool.bin"), new Uint8Array([0, 9]));
    writeFileSync(join(repository.worktree, "tool.bin"), new Uint8Array([0, 8]));
    expect((await preview()).text).toContain("  K tool.bin (plik binarny zmieniony po obu stronach)");
  });

  test("nowy błąd składni po zapisie wycofuje wszystkie pliki scalenia", async () => {
    repository.write(repository.worktree, "config/settings.json", "{\n  \"mode\": \"b\",\n}\n");
    repository.write(repository.worktree, "src/alpha.ts", ALPHA_NEW);
    const event = await fixture.call("AgentMerge", { action: "apply", plan_id: planOf((await preview()).text) });
    expect(event.isError).toBe(true);
    expect(event.text).toStartWith("WYCOFANO op-1: scalenie wprowadziło nowy błąd składni, przywrócono wszystkie pliki (2).");
    expect(event.text).toContain(join(repository.main, "config/settings.json") + ":3:");
    expect(repository.read(repository.main, "config/settings.json")).toContain("\"a\"");
    expect(repository.read(repository.main, "src/alpha.ts")).toContain("return 1;");
  });

  test("committed_only pomija zmiany niezatwierdzone, a files zawęża przenoszone pliki", async () => {
    repository.write(repository.worktree, "src/alpha.ts", ALPHA_NEW);
    repository.write(repository.worktree, "docs/guide.md", "# Guide\n\nCommitted.\n");
    repository.commit(repository.worktree, "committed");
    repository.write(repository.worktree, "src/alpha.ts", ALPHA_NEW.replace("100", "999"));
    repository.write(repository.worktree, "src/draft.ts", "export const draft = 1;\n");
    const event = await preview({ committed_only: true, files: [join(repository.worktree, "src")] });
    expect(event.text.split("\n")[0]).toBe("plan-1 PODGLĄD scalenia worktree agent → " + repository.main + ": plików 1 (dodane 0, zmienione 1, usunięte 0); +1 −1");
    expect(event.text.split("\n")[2]).toBe("  M src/alpha.ts +1 −1");
    await fixture.call("AgentMerge", { action: "apply", plan_id: planOf(event.text) });
    expect(repository.read(repository.main, "src/alpha.ts")).toBe(ALPHA_NEW);
    expect(repository.read(repository.main, "docs/guide.md")).toContain("Text.");
    expect(existsSync(join(repository.main, "src/draft.ts"))).toBe(false);
    repository.write(repository.main, "docs/guide.md", "# Guide\n\nText.\n\nMain note.\n");
    repository.write(repository.worktree, "docs/guide.md", "# Guide (agent)\n\nCommitted.\n");
    repository.commit(repository.worktree, "title");
    const merged = await preview({ committed_only: true, files: ["docs/"] });
    expect(merged.text).toContain("K docs/guide.md");
  });

  test("brak różnic daje jeden wiersz bez planu", async () => {
    const event = await preview();
    expect(event.text).toBe("Brak zmian do przeniesienia (worktree agent): plików 0 (dodane 0, zmienione 0, usunięte 0); +0 −0");
    repository.write(repository.worktree, "src/alpha.ts", ALPHA_NEW);
    repository.write(repository.main, "src/alpha.ts", ALPHA_NEW);
    expect((await preview()).text).toEndWith("już zgodne 1; niezatwierdzone w worktree 1");
  });

  test("polecenie diff zwraca pełną różnicę planu albo jednego pliku", async () => {
    repository.write(repository.worktree, "src/alpha.ts", ALPHA_NEW);
    repository.write(repository.worktree, "docs/guide.md", "# Guide\n\nOther.\n");
    const plan = planOf((await preview({ diff_lines: 0 })).text);
    const whole = await fixture.call("AgentMerge", { action: "diff", plan_id: plan });
    expect(whole.text).toContain("+Other.");
    expect(whole.text).toContain("+  return 100;");
    const single = await fixture.call("AgentMerge", { action: "diff", plan_id: plan, file_path: join(repository.main, "src/alpha.ts") });
    expect(single.text).not.toContain("Other.");
    expect(single.text).toContain("+  return 100;");
    expect((await fixture.call("AgentMerge", { action: "diff", plan_id: plan, file_path: "src/none.ts" })).text).toStartWith("ERR not_found");
    expect((await fixture.call("AgentMerge", { action: "diff", plan_id: "plan-99" })).text).toStartWith("ERR plan_not_found");
  });
});

describe("AgentMerge: zakres zapisu, agent i sterowanie Operatora", () => {
  test("plik poza zakresem zapisu wstrzymuje podgląd głośnym alarmem do potwierdzenia", async () => {
    repository.write(repository.worktree, "src/alpha.ts", ALPHA_NEW);
    repository.write(repository.worktree, "docs/guide.md", "# Guide\n\nOut of scope.\n");
    const alarm = await preview({ write_scope: ["src"] });
    expect(alarm.isError).toBe(true);
    const lines = alarm.text.split("\n");
    expect(lines.slice(0, 5)).toEqual([
      "!!! ALARM: ZMIANA WYKRACZA POZA WSKAZANY CEL — ZAPIS WSTRZYMANY !!!",
      "Cel: zakres zapisu: src",
      "Elementy poza celem: 1",
      repository.main,
      "  - plik docs/guide.md: poza zakresem",
    ]);
    expect(alarm.text).toContain("powtórz wywołanie z intended=[\"docs/guide.md\"]");
    expect(existsSync(join(fixture.harness.sessionDir, "native", "safety", "plans", "plan-1.json"))).toBe(false);
    expect((await preview({ write_scope: ["src"], intended: ["src/alpha.ts"] })).text).toStartWith("!!! ALARM");
    const confirmed = await preview({ write_scope: ["src"], intended: ["docs/guide.md"] });
    expect(confirmed.text).toContain("  M docs/guide.md +1 −1 [poza zakresem zapisu]");
    await fixture.call("AgentMerge", { action: "apply", plan_id: planOf(confirmed.text) });
    expect(repository.read(repository.main, "docs/guide.md")).toContain("Out of scope.");
  });

  test("numer agenta dostarcza worktree, drzewo główne i zakres zapisu z rekordu", async () => {
    repository.write(repository.worktree, "src/alpha.ts", ALPHA_NEW);
    await fixture.close();
    fixture = createFixture({ extraTools: [undo] });
    fixture.agents.records.set(3, { number: 3, active: false, directory: repository.main, worktree: repository.worktree, branch: "agent", writeScope: [join(repository.worktree, "src")] });
    const event = await fixture.call("AgentMerge", { number: 3 });
    expect(event.text).toStartWith("plan-1 PODGLĄD scalenia agenta #3 → " + repository.main + ": plików 1");
    expect((await fixture.call("AgentMerge", { number: 3, write_scope: ["docs"] })).text).toStartWith("ERR invalid_argument: Zakres zapisu agenta #3 pochodzi z jego rekordu.");
    repository.write(repository.worktree, "docs/guide.md", "# Changed\n");
    expect((await fixture.call("AgentMerge", { number: 3 })).text).toContain("  - plik docs/guide.md: poza zakresem");
    fixture.agents.records.set(4, { number: 4, active: true, directory: repository.main, worktree: repository.worktree, branch: "agent", writeScope: [] });
    expect((await fixture.call("AgentMerge", { number: 4 })).text).toStartWith("ERR agent_running");
    fixture.agents.records.set(5, { number: 5, active: false, directory: repository.main, worktree: null, branch: null, writeScope: [] });
    expect((await fixture.call("AgentMerge", { number: 5 })).text).toStartWith("ERR no_worktree");
    expect((await fixture.call("AgentMerge", { number: 6 })).text).toStartWith("ERR agent_not_found");
    fixture.agents.records.set(7, { number: 7, active: false, directory: repository.main, worktree: repository.worktree, branch: "agent", writeScope: [] });
    expect((await fixture.call("AgentMerge", { number: 7, write_scope: ["docs", "./src/"] })).text).toStartWith("plan-");
  });

  test("błędne źródło: brak worktree, ten sam katalog, katalog spoza repozytorium, zakres spoza drzew", async () => {
    expect((await fixture.call("AgentMerge", {})).text).toStartWith("ERR invalid_argument: Brak źródła zmian.");
    expect((await preview({ worktree: repository.main })).text).toStartWith("ERR same_tree");
    expect((await preview({ worktree: "/" })).text).toStartWith("ERR not_repository");
    expect((await preview({ write_scope: ["/var/elsewhere"] })).text).toStartWith("ERR invalid_argument: Ścieżka leży poza worktree i poza drzewem głównym");
    expect((await preview({ directory: "/etc/danaco/secrets" })).text).toStartWith("ERR protected_path");
  });

  test("ustawienia Operatora: wymóg zakresu, zakaz nadpisywania, limit plików", async () => {
    await fixture.close();
    fixture = createFixture({ cwd: repository.main, env: { DANACO_TOOLS_AGENTS_MERGE_REQUIRE_SCOPE: "1", DANACO_TOOLS_AGENTS_MERGE_ALLOW_THEIRS: "0", DANACO_TOOLS_AGENTS_MERGE_MAX_FILES: "1" } });
    repository.write(repository.worktree, "src/alpha.ts", ALPHA_NEW);
    repository.write(repository.worktree, "src/second.ts", "export const second = 2;\n");
    expect((await preview()).text).toStartWith("ERR scope_required");
    expect((await preview({ write_scope: ["."], on_conflict: "theirs" })).text).toStartWith("ERR policy_denied");
    expect((await preview({ write_scope: ["."] })).text).toStartWith("ERR too_many_files: Zmiana obejmuje 2 plików, limit Operatora 1.");
    expect((await preview({ write_scope: ["."], files: ["src/second.ts"] })).text).toStartWith("plan-1 PODGLĄD");
  });

  test("pliki chronione nie są przenoszone, a dowiązanie jest pomijane z przyczyną", async () => {
    repository.write(repository.worktree, ".env", "SECRET=1\n");
    repository.write(repository.worktree, "src/alpha.ts", ALPHA_NEW);
    symlinkSync("alpha.ts", join(repository.worktree, "src/link.ts"));
    const event = await preview();
    expect(event.text.split("\n")[0]).toContain("pominięte 1; chronione 1");
    expect(event.text).toContain("  S src/link.ts (pominięty: nie jest zwykłym plikiem)");
    await fixture.call("AgentMerge", { action: "apply", plan_id: planOf(event.text) });
    expect(existsSync(join(repository.main, ".env"))).toBe(false);
    expect(existsSync(join(repository.main, "src/link.ts"))).toBe(false);
  });

  test("odmowa zgody nie zmienia plików i nie zużywa planu", async () => {
    await fixture.close();
    let allow = false;
    fixture = createFixture({ cwd: repository.main, permission: async () => (allow ? { behavior: "allow" } : { behavior: "deny", reason: "tryb tylko do odczytu" }) });
    repository.write(repository.worktree, "src/alpha.ts", ALPHA_NEW);
    const plan = planOf((await preview()).text);
    expect((await fixture.call("AgentMerge", { action: "apply", plan_id: plan })).text).toBe("ERR permission_denied: Brak zgody na scalenie: tryb tylko do odczytu.");
    expect(repository.read(repository.main, "src/alpha.ts")).toContain("return 1;");
    allow = true;
    expect((await fixture.call("AgentMerge", { action: "apply", plan_id: plan })).text).toStartWith("op-1 scalono");
  });

  test("worktree bez wspólnej rewizji jest odrzucany", async () => {
    const other = createRepository();
    try {
      gitRun(other.main, "commit", "-q", "--amend", "-m", "inna historia", "--date", "2020-01-01T00:00:00");
      expect((await preview({ worktree: other.main })).text).toStartWith("ERR unrelated");
    } finally {
      other.cleanup();
    }
  });
});

describe("AgentMerge: etykieta źródła scalenia", () => {
  test("katalog o nazwie worktree dostaje w etykiecie nazwę katalogu nadrzędnego, pozostałe samą nazwę", async () => {
    const nested = join(repository.main, "..", "zadanie-7", "worktree");
    gitRun(repository.main, "worktree", "add", "-q", "-b", "zadanie-7", nested);
    repository.write(nested, "src/alpha.ts", ALPHA_NEW);
    const named = await fixture.call("AgentMerge", { worktree: nested });
    expect(named.text.split("\n")[0]).toStartWith("plan-1 PODGLĄD scalenia worktree zadanie-7/worktree → " + repository.main + ":");
    repository.write(repository.worktree, "src/alpha.ts", ALPHA_NEW);
    const plain = await preview();
    expect(plain.text.split("\n")[0]).toStartWith("plan-2 PODGLĄD scalenia worktree agent → " + repository.main + ":");
  });

  test("scalenie agenta w tle ma w etykiecie numer agenta", async () => {
    repository.write(repository.worktree, "src/alpha.ts", ALPHA_NEW);
    fixture.agents.records.set(4, { number: 4, active: false, directory: repository.main, worktree: repository.worktree, branch: "agent", writeScope: [] });
    const event = await fixture.call("AgentMerge", { number: 4 });
    expect(event.text.split("\n")[0]).toStartWith("plan-1 PODGLĄD scalenia agenta #4 → " + repository.main + ":");
  });
});
