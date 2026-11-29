// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { describe, expect, test } from "bun:test";
import { ITEM_WEIGHTS } from "../checklist.ts";
import { buildVerdict, jsonFromText, mergeFindings, parseReport, sameFinding, verdictText } from "../verdict.ts";
import type { Finding } from "../verdict.ts";

const OPTIONS = { weights: ITEM_WEIGHTS, blockOn: "high" as const, minScore: 0 };

function finding(patch: Partial<Finding>): Finding {
  return { severity: "medium", file: "src/a.ts", line: 10, title: "Brak walidacji długości wejścia", detail: "", fix: "", confidence: 0.8, ...patch };
}

describe("werdykt przeglądu", () => {
  test("wyszukuje obiekt JSON w tekście i pomija treść nieparsowalną", () => {
    expect(jsonFromText("wstęp {\"verdict\":\"pass\",\"findings\":[]} koniec")).toEqual({ verdict: "pass", findings: [] });
    expect(jsonFromText("```json\n{zły}\n```\nbez obiektu")).toBeNull();
    expect(jsonFromText("brak klamer")).toBeNull();
  });

  test("to samo ustalenie: ten sam wiersz albo bliski wiersz z podobnym tytułem", () => {
    expect(sameFinding(finding({}), finding({ title: "Zupełnie inny opis" }))).toBe(true);
    expect(sameFinding(finding({}), finding({ line: 12, title: "Brak walidacji długości danych wejścia" }))).toBe(true);
    expect(sameFinding(finding({}), finding({ line: 12, title: "Nazwa myląca" }))).toBe(false);
    expect(sameFinding(finding({}), finding({ line: 90 }))).toBe(false);
    expect(sameFinding(finding({}), finding({ file: "src/b.ts" }))).toBe(false);
    expect(sameFinding(finding({ line: 0 }), finding({ line: 0 }))).toBe(true);
    expect(sameFinding(finding({ line: 0, title: "!!" }), finding({ line: 0, title: "??" }))).toBe(false);
  });

  test("łączenie zachowuje najwyższą wagę, najdłuższy dowód, pierwszą naprawę i znany wiersz", () => {
    const reports = [
      parseReport({ item: "correctness", reviewer: "A", result: { verdict: "concerns", findings: [{ severity: "low", file: "src/a.ts", line: 0, title: "Brak walidacji długości wejścia", detail: "krótki" }] } }),
      parseReport({ item: "security", reviewer: "B", result: { verdict: "concerns", findings: [{ severity: "high", file: "src/a.ts", line: 14, title: "Brak walidacji długości wejścia użytkownika", detail: "dłuższy dowód z kodu", fix: "limit 255", confidence: 1 }] } }),
      parseReport({ item: "security", reviewer: "C", result: { verdict: "pass", findings: [{ severity: "high", file: "src/a.ts", line: 14, title: "Brak walidacji długości wejścia" }] } }),
    ];
    const merged = mergeFindings(reports);
    expect(merged).toHaveLength(1);
    expect(merged[0]).toMatchObject({ severity: "high", line: 14, detail: "dłuższy dowód z kodu", fix: "limit 255", confidence: 1, reporters: 3, items: ["correctness", "security"], weight: 30 });
    const verdict = buildVerdict(reports, OPTIONS);
    expect(verdict.decision).toBe("request_changes");
    expect(verdict.itemScores).toEqual({ correctness: 70, security: 70 });
    expect(verdictText("review-9", verdict).split("\n")[0]).toBe("review-9 REQUEST_CHANGES ocena 70/100; ustalenia 1 (wysoka 1); recenzenci 3/3");
  });

  test("ustalenie krytyczne o niskiej pewności nie odrzuca zmiany, lecz wymusza poprawki", () => {
    const report = parseReport({ item: "security", reviewer: "A", result: { verdict: "concerns", findings: [{ severity: "critical", title: "Możliwy wyciek", confidence: 0.3 }] } });
    expect(buildVerdict([report], OPTIONS).decision).toBe("request_changes");
  });

  test("raport z awarią i raport bez recenzentów", () => {
    const failed = parseReport({ item: "naming", reviewer: "A", result: null, failure: "przerwano", costUsd: 0.2 });
    expect(failed).toMatchObject({ state: "failed", reason: "przerwano", costUsd: 0.2 });
    const verdict = buildVerdict([], OPTIONS);
    expect(verdict).toMatchObject({ decision: "approve", score: 0, reviewers: { total: 0, ok: 0 } });
  });
});
