// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { createFixture, createRepository, gitRun, itemOfTask } from "./helpers.ts";
import type { Fixture, Repository } from "./helpers.ts";

let fixture: Fixture;
let repository: Repository;

beforeEach(() => {
  repository = createRepository();
  fixture = createFixture({ cwd: repository.main });
});
afterEach(async () => {
  await fixture.close();
  repository.cleanup();
});

function changeAlpha(): void {
  repository.write(repository.main, "src/alpha.ts", "export function alpha(): number {\n  return 10;\n}\n");
}

const SQL_FINDING = { severity: "high", file: "src/alpha.ts", line: 2, title: "Zwracana wartość łamie kontrakt wywołujących", detail: "alpha zwraca 10 zamiast 1", fix: "przywrócić 1", confidence: 0.9 };

describe("AgentReview: panel recenzentów", () => {
  test("uruchamia osobnego recenzenta tylko do odczytu na każdy punkt listy i zatwierdza zmianę bez ustaleń", async () => {
    changeAlpha();
    repository.write(repository.main, "src/fresh.ts", "export const fresh = 1;\n");
    const event = await fixture.call("AgentReview", {});
    expect(event.text.split("\n")).toEqual([
      "review-1 APPROVE ocena 100/100; ustalenia 0; recenzenci 5/5; koszt 0.50 USD",
      "correctness 100 · security 100 · coverage 100 · naming 100 · documentation 100",
    ]);
    expect(fixture.agents.requests.map((request) => itemOfTask(request.task)).sort()).toEqual(["correctness", "coverage", "documentation", "naming", "security"]);
    const request = fixture.agents.requests[0];
    expect(request?.type).toBe("weryfikator");
    expect(request?.directory).toBe(repository.main);
    expect(request?.resultSchema.required).toEqual(["verdict", "findings"]);
    const materialPath = join(fixture.harness.sessionDir, "native", "agents", "review", "review-1", "material.diff");
    expect(request?.task).toContain(materialPath);
    expect(request?.task).toContain("- src/alpha.ts");
    const material = readFileSync(materialPath, "utf8");
    expect(material).toContain("+  return 10;");
    expect(material).toContain("- " + join(repository.main, "src/fresh.ts"));
  });

  test("potwierdzenie wraca przed zakończeniem panelu, a postęp trafia do notatki zadania", async () => {
    changeAlpha();
    let release: () => void = () => undefined;
    const gate = new Promise<void>((resolve) => (release = resolve));
    fixture.agents.respond = async (request) => {
      request.onProgress?.("tura 1");
      await gate;
      return { result: { verdict: "pass", findings: [] } };
    };
    const receipt = fixture.harness.executor.submit("AgentReview", { checklist: ["security"] });
    expect(receipt.accepted).toBe(true);
    expect(fixture.harness.channel.of("result")).toHaveLength(0);
    await Bun.sleep(150);
    expect(fixture.harness.channel.of("result")).toHaveLength(0);
    expect(fixture.harness.executor.work(receipt.id as string)?.note).toBe("security: tura 1");
    release();
    expect((await fixture.harness.channel.result(receipt.id)).text).toStartWith("review-1 APPROVE");
  });

  test("łączy to samo ustalenie dwóch recenzentów i wymusza poprawki przy wadze wysokiej", async () => {
    changeAlpha();
    fixture.agents.respond = (request) => {
      const item = itemOfTask(request.task);
      if (item === "correctness") return { result: { verdict: "concerns", summary: "regresja", findings: [SQL_FINDING] } };
      if (item === "security") return { result: { verdict: "pass", findings: [{ ...SQL_FINDING, severity: "medium", title: "Inny opis tego samego wiersza", confidence: 0.5 }] } };
      if (item === "naming") return { result: { verdict: "pass", findings: [{ severity: "low", file: "src/alpha.ts", line: 1, title: "Nazwa alpha nie opisuje funkcji" }] } };
      return { result: { verdict: "pass", findings: [] } };
    };
    const event = await fixture.call("AgentReview", {});
    const lines = event.text.split("\n");
    expect(lines[0]).toBe("review-1 REQUEST_CHANGES ocena 87/100; ustalenia 2 (wysoka 1, niska 1); recenzenci 5/5; koszt 0.50 USD");
    expect(lines[1]).toBe("correctness 78 · security 78 · coverage 100 · naming 98 · documentation 100");
    expect(lines[2]).toBe("1. [wysoka] correctness+security src/alpha.ts:2 Zwracana wartość łamie kontrakt wywołujących — przywrócić 1 (×2)");
    expect(lines[3]).toBe("2. [niska] naming src/alpha.ts:1 Nazwa alpha nie opisuje funkcji");
    const stored = JSON.parse(readFileSync(join(fixture.harness.sessionDir, "native", "agents", "review", "review-1", "report.json"), "utf8"));
    expect(stored.verdict.decision).toBe("request_changes");
    expect(stored.reports).toHaveLength(5);
  });

  test("ustalenie krytyczne odrzuca zmianę, a próg block_on i min_score zmieniają decyzję", async () => {
    changeAlpha();
    fixture.agents.respond = () => ({ result: { verdict: "concerns", findings: [{ severity: "critical", file: "src/alpha.ts", line: 2, title: "Utrata danych przy zapisie" }] } });
    expect((await fixture.call("AgentReview", { checklist: ["security"] })).text).toStartWith("review-1 REJECT ocena 68/100; ustalenia 1 (krytyczna 1)");
    fixture.agents.respond = () => ({ result: { verdict: "concerns", findings: [{ severity: "medium", file: "a.ts", line: 1, title: "Brak testu ścieżki błędu" }] } });
    expect((await fixture.call("AgentReview", { checklist: ["coverage"] })).text).toStartWith("review-2 APPROVE_WITH_COMMENTS ocena 94/100");
    expect((await fixture.call("AgentReview", { checklist: ["coverage"], block_on: "medium" })).text).toStartWith("review-3 REQUEST_CHANGES");
    expect((await fixture.call("AgentReview", { checklist: ["coverage"], min_score: 95 })).text).toStartWith("review-4 REQUEST_CHANGES ocena 94/100");
    fixture.agents.respond = () => ({ result: { verdict: "fail", findings: [] } });
    expect((await fixture.call("AgentReview", { checklist: ["coverage"] })).text).toStartWith("review-5 REQUEST_CHANGES ocena 100/100; ustalenia 0");
  });

  test("wagi punktów listy zmieniają ocenę łączną", async () => {
    changeAlpha();
    fixture.agents.respond = (request) => ({ result: { verdict: "pass", findings: itemOfTask(request.task) === "naming" ? [{ severity: "high", file: "a.ts", line: 1, title: "Nazwa myląca co do skutku", confidence: 1 }] : [] } });
    expect((await fixture.call("AgentReview", { checklist: ["naming", "security"], block_on: "critical" })).text).toStartWith("review-1 APPROVE_WITH_COMMENTS ocena 95/100");
    expect((await fixture.call("AgentReview", { checklist: ["naming", "security"], block_on: "critical", weights: { naming: 3, security: 3 } })).text).toStartWith("review-2 APPROVE_WITH_COMMENTS ocena 90/100");
  });

  test("awaria recenzenta, zły wynik i stan zatrzymania dają werdykt niepełny z przyczynami", async () => {
    changeAlpha();
    fixture.agents.respond = (request) => {
      const item = itemOfTask(request.task);
      if (item === "security") throw new Error("limit budżetu");
      if (item === "coverage") return { result: { verdict: "pass" } };
      if (item === "naming") return { state: "stopped" };
      if (item === "documentation") return { text: "Brak uwag." };
      return { text: "Wynik:\n```json\n{\"verdict\":\"pass\",\"findings\":[]}\n```" };
    };
    const event = await fixture.call("AgentReview", {});
    const lines = event.text.split("\n");
    expect(lines[0]).toBe("review-1 INCOMPLETE ocena 100/100; ustalenia 0; recenzenci 1/5; koszt 0.40 USD");
    expect(lines[1]).toBe("correctness 100");
    expect(lines.slice(2).sort()).toEqual([
      "BRAK OCENY coverage #" + String(event.text.match(/coverage #(\d+)/)?.[1]) + ": findings: wymagane",
      "BRAK OCENY documentation #" + String(event.text.match(/documentation #(\d+)/)?.[1]) + ": brak wyniku strukturalnego",
      "BRAK OCENY naming #" + String(event.text.match(/naming #(\d+)/)?.[1]) + ": agent zakończył pracę stanem stopped",
      "BRAK OCENY security security: limit budżetu",
    ]);
  });

  test("zmiana plików w trakcie panelu jest zgłaszana ostrzeżeniem", async () => {
    changeAlpha();
    fixture.agents.respond = () => {
      repository.write(repository.main, "src/beta.ts", "export const changed = true;\n");
      return { result: { verdict: "pass", findings: [] } };
    };
    const event = await fixture.call("AgentReview", { checklist: ["correctness"] });
    expect(event.text.split("\n")[1]).toStartWith("UWAGA: pliki przedmiotu przeglądu zmieniły się w trakcie pracy panelu");
  });

  test("cele: rewizja, zakres, zmiany przygotowane, pliki i worktree agenta", async () => {
    changeAlpha();
    gitRun(repository.main, "add", "src/alpha.ts");
    await fixture.call("AgentReview", { staged: true, checklist: ["naming"] });
    expect(fixture.agents.requests.at(-1)?.task).toContain("Przedmiot przeglądu: zmiany przygotowane do rewizji.");
    repository.commit(repository.main, "second");
    await fixture.call("AgentReview", { revision: "HEAD", checklist: ["naming"] });
    expect(fixture.agents.requests.at(-1)?.task).toContain("Przedmiot przeglądu: rewizja HEAD.");
    await fixture.call("AgentReview", { revision: "HEAD~1..HEAD", checklist: ["naming"], directory: join(repository.main, "src") });
    expect(readFileSync(join(fixture.harness.sessionDir, "native", "agents", "review", "review-3", "material.diff"), "utf8")).toContain("+  return 10;");
    await fixture.call("AgentReview", { files: ["src/beta.ts", join(repository.main, "docs/guide.md")], checklist: ["documentation"] });
    const filesTask = fixture.agents.requests.at(-1)?.task ?? "";
    expect(filesTask).toContain("Przedmiot przeglądu: pliki: 2.");
    expect(readFileSync(join(fixture.harness.sessionDir, "native", "agents", "review", "review-4", "material.diff"), "utf8")).toContain(join(repository.main, "src/beta.ts") + " (7 wierszy)");
    repository.write(repository.worktree, "src/beta.ts", "export const rewritten = 1;\n");
    repository.write(repository.worktree, "src/extra.ts", "export const extra = 1;\n");
    fixture.agents.records.set(4, { number: 4, active: false, directory: repository.main, worktree: repository.worktree, branch: "agent", writeScope: [] });
    await fixture.call("AgentReview", { number: 4, checklist: ["correctness"], focus: "sprawdź eksporty" });
    const agentTask = fixture.agents.requests.at(-1);
    expect(agentTask?.directory).toBe(repository.worktree);
    expect(agentTask?.task).toContain("zmiany agenta #4 względem ");
    expect(agentTask?.task).toContain("- src/extra.ts");
    expect(agentTask?.task).toContain("Dodatkowe wskazania zlecającego: sprawdź eksporty");
  });

  test("cel: pierwsza rewizja repozytorium bez rodzica jest przeglądana względem pustego drzewa", async () => {
    const event = await fixture.call("AgentReview", { revision: "HEAD", checklist: ["naming"] });
    expect(event.text).toStartWith("review-1 APPROVE");
    expect(fixture.agents.requests.at(-1)?.task).toContain("Przedmiot przeglądu: rewizja HEAD.");
    expect(fixture.agents.requests.at(-1)?.task).toContain("- src/alpha.ts");
    const material = readFileSync(join(fixture.harness.sessionDir, "native", "agents", "review", "review-1", "material.diff"), "utf8");
    expect(material).toContain("+export function alpha(): number {");
  });

  test("błędy celu: wykluczające się parametry, brak zmian, zła rewizja, nieznany agent", async () => {
    expect((await fixture.call("AgentReview", {})).text).toStartWith("ERR nothing_to_review: Brak zmian do przeglądu: zmiany drzewa roboczego względem HEAD.");
    expect((await fixture.call("AgentReview", { staged: true, revision: "HEAD" })).text).toStartWith("ERR invalid_argument: Parametry revision, staged wykluczają się.");
    expect((await fixture.call("AgentReview", { revision: "--output=/tmp/x" })).text).toStartWith("ERR invalid_argument: Niepoprawna nazwa rewizji");
    expect((await fixture.call("AgentReview", { revision: "nonexistent" })).text).toStartWith("ERR git_failed");
    expect((await fixture.call("AgentReview", { number: 9 })).text).toStartWith("ERR agent_not_found");
    fixture.agents.records.set(5, { number: 5, active: false, directory: repository.main, worktree: null, branch: null, writeScope: [] });
    expect((await fixture.call("AgentReview", { number: 5 })).text).toStartWith("ERR no_worktree");
    expect((await fixture.call("AgentReview", { files: ["src/none.ts"] })).text).toStartWith("ERR not_found");
    expect((await fixture.call("AgentReview", { directory: "/" })).text).toStartWith("ERR not_repository");
    expect((await fixture.call("AgentReview", { directory: join(repository.main, "missing") })).text).toStartWith("ERR not_found");
    expect(fixture.agents.requests).toHaveLength(0);
  });

  test("pliki chronione nie trafiają do materiału, a sekrety w różnicy są maskowane", async () => {
    const secret = "gh" + "p_" + "Z9y8X7w6V5".repeat(3);
    repository.write(repository.main, ".env", "A=1\n");
    repository.write(repository.main, "src/alpha.ts", "export const key = \"" + secret + "\";\n");
    gitRun(repository.main, "add", "-A");
    await fixture.call("AgentReview", { staged: true, checklist: ["security"] });
    const material = readFileSync(join(fixture.harness.sessionDir, "native", "agents", "review", "review-1", "material.diff"), "utf8");
    expect(material).not.toContain(secret);
    expect(material).not.toContain(".env");
    expect(fixture.agents.requests[0]?.task).toContain("w materiale zamaskowano 1 wartości");
    gitRun(repository.main, "reset", "-q", "--hard");
    repository.write(repository.main, ".env", "A=2\n");
    expect((await fixture.call("AgentReview", {})).text).toBe("ERR nothing_to_review: Brak zmian do przeglądu: zmiany drzewa roboczego względem HEAD. Pominięto pliki chronione: 1.");
  });

  test("sterowanie Operatora: wielkość panelu, budżet, model i limit materiału", async () => {
    await fixture.close();
    fixture = createFixture({ cwd: repository.main, env: { DANACO_TOOLS_AGENTS_REVIEW_MAX_PANEL: "4", DANACO_TOOLS_AGENTS_REVIEW_BUDGET_USD: "2", DANACO_TOOLS_AGENTS_REVIEW_MODEL: "sonnet-5-5" } });
    changeAlpha();
    expect((await fixture.call("AgentReview", {})).text).toStartWith("ERR panel_too_large: Panel liczy 5 recenzentów, limit Operatora 4.");
    const event = await fixture.call("AgentReview", { checklist: ["security", "correctness"], panel_size: 2, budget_usd: 5, effort: "high", max_turns: 12 });
    expect(event.text).toStartWith("review-1 APPROVE ocena 100/100; ustalenia 0; recenzenci 4/4");
    expect(fixture.agents.requests).toHaveLength(4);
    expect(fixture.agents.requests[0]).toMatchObject({ model: "sonnet-5-5", effort: "high", maxTurns: 12, budgetUsd: 0.5, description: "przegląd review-1: security/1" });
    await fixture.call("AgentReview", { checklist: ["security"], budget_usd: 0.25, model: "opus-5-5" });
    expect(fixture.agents.requests.at(-1)).toMatchObject({ model: "opus-5-5", budgetUsd: 0.25 });
    await fixture.close();
    fixture = createFixture({ cwd: repository.main, env: { DANACO_TOOLS_AGENTS_REVIEW_MAX_DIFF_CHARS: "20" } });
    expect((await fixture.call("AgentReview", { budget_usd: 1 })).text).toStartWith("ERR too_large: Materiał ma");
  });

  test("brak interfejsu agents jest błędem przed zebraniem materiału", async () => {
    await fixture.close();
    fixture = createFixture({ cwd: repository.main, withoutAgents: true });
    expect((await fixture.call("AgentReview", {})).text).toStartWith("ERR service_missing");
  });
});

describe("AgentReview: scalanie raportów i odczyt werdyktu", () => {
  const reports = [
    { item: "security", reviewer: "A", result: { verdict: "concerns", summary: "s", findings: [{ severity: "high", file: "./src/db.ts", line: 40, title: "Zapytanie składane z wejścia użytkownika", detail: "łączenie napisów w wierszu 40", fix: "parametry zapytania" }] } },
    { item: "correctness", reviewer: "B", result: { verdict: "pass", findings: [{ severity: "medium", file: "src/db.ts", line: 42, title: "Zapytanie z wejścia użytkownika bez walidacji" }, { severity: "info", file: "", title: "Uwaga ogólna" }] } },
    { item: "coverage", result: { verdict: "pass", findings: [{ severity: "low", file: "src/api.ts", line: 7, title: "Brak testu limitu stron", detail: "ścieżka limit=0" }] } },
  ];

  test("combine scala gotowe raporty bez uruchamiania agentów", async () => {
    const event = await fixture.call("AgentReview", { action: "combine", reports });
    expect(event.text.split("\n")).toEqual([
      "review-1 REQUEST_CHANGES ocena 85/100; ustalenia 3 (wysoka 1, niska 1, informacja 1); recenzenci 3/3",
      "correctness 80 · security 80 · coverage 98",
      "1. [wysoka] security+correctness src/db.ts:40 Zapytanie składane z wejścia użytkownika — parametry zapytania (×2)",
      "2. [niska] coverage src/api.ts:7 Brak testu limitu stron",
      "3. [informacja] correctness Uwaga ogólna",
    ]);
    expect(fixture.agents.requests).toHaveLength(0);
  });

  test("show filtruje ustalenia i dołącza dowody, list wymienia przeglądy", async () => {
    await fixture.call("AgentReview", { action: "combine", reports });
    const filtered = await fixture.call("AgentReview", { action: "show", review_id: "review-1", min_severity: "low", item: "coverage", file: "api", detail: true });
    expect(filtered.text.split("\n").slice(2)).toEqual(["1. [niska] coverage src/api.ts:7 Brak testu limitu stron", "1. ścieżka limit=0"]);
    expect((await fixture.call("AgentReview", { action: "show", review_id: "review-1", min_severity: "high" })).text.split("\n")).toHaveLength(3);
    expect((await fixture.call("AgentReview", { action: "show", review_id: "review-9" })).text).toStartWith("ERR review_not_found");
    expect((await fixture.call("AgentReview", { action: "list" })).text).toBe("review-1 request_changes 85/100 ustaleń 3 — scalenie 3 raportów");
  });

  test("pusty wykaz i raport niezgodny ze schematem", async () => {
    expect((await fixture.call("AgentReview", { action: "list" })).text).toBe("Brak przeglądów w tej sesji.");
    const event = await fixture.call("AgentReview", { action: "combine", reports: [{ item: "naming", result: { verdict: "maybe", findings: [] } }] });
    expect(event.text.split("\n")).toEqual(["review-1 INCOMPLETE ocena 0/100; ustalenia 0; recenzenci 0/1", "BRAK OCENY naming raport 1: verdict: dozwolone: pass, concerns, fail"]);
  });

  test("długi werdykt zachowuje wiersz decyzji w części doręczonej i pełną treść w pliku sesji", async () => {
    const findings = Array.from({ length: 40 }, (_unused, index) => ({ severity: "low", file: "src/file" + String(index) + ".ts", line: index + 1, title: "Ustalenie numer " + String(index) + " dotyczące innego pliku" }));
    const event = await fixture.call("AgentReview", { action: "combine", reports: [{ item: "naming", result: { verdict: "concerns", findings } }] });
    expect(event.text).toStartWith("review-1 APPROVE_WITH_COMMENTS ocena 4/100; ustalenia 40 (niska 40)");
    expect(event.text).toMatch(/\[pominięto [0-9]+ zn\.; pełny wynik: \/.*work-[0-9]+\.txt\]$/);
    expect(readFileSync(event.resultPath, "utf8").split("\n")).toHaveLength(42);
    const short = await fixture.call("AgentReview", { action: "show", review_id: "review-1", max_chars: 120 });
    expect(short.text.split("\n")[0]?.length).toBeLessThanOrEqual(120);
  });
});
