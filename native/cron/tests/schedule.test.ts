// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { expect, test } from "bun:test";
import { formatMoment, nextAfter, parseMoment, parseSchedule } from "../schedule.ts";
import { readCronSettings } from "../settings.ts";

process.env["TZ"] = "UTC";

const NOW = Date.UTC(2027, 0, 15, 8, 0, 0);

function next(text: string, after = NOW): string {
  return new Date(nextAfter(parseSchedule(text, 30), after)).toISOString().slice(0, 16);
}

test("interwał przyjmuje zapisy every, co i sam czas", () => {
  expect(parseSchedule("every 10m", 30)).toMatchObject({ text: "every 10m", intervalS: 600 });
  expect(parseSchedule("30s", 30)).toMatchObject({ text: "every 30s", intervalS: 30 });
  expect(parseSchedule("co 2H", 30).intervalS).toBe(7200);
  expect(parseSchedule(" 1d ", 30).intervalS).toBe(86400);
  expect(nextAfter(parseSchedule("every 10m", 30), NOW)).toBe(NOW + 600_000);
});

test("interwał poza granicami jest odrzucany", () => {
  expect(() => parseSchedule("10s", 30)).toThrow("Najkrótszy interwał to 30 s.");
  expect(() => parseSchedule("400d", 30)).toThrow("366 dni");
});

test("wyrażenie cron: gwiazdka, krok, zakres, lista i nazwy", () => {
  expect(next("*/15 * * * *")).toBe("2027-01-15T08:15");
  expect(next("5/20 * * * *")).toBe("2027-01-15T08:05");
  expect(next("0 9-17/4 * * *")).toBe("2027-01-15T09:00");
  expect(next("30 6,18 * * *")).toBe("2027-01-15T18:30");
  expect(next("0 9 * * mon")).toBe("2027-01-18T09:00");
  expect(next("0 0 1 feb *")).toBe("2027-02-01T00:00");
  expect(next("0 0 * * 7")).toBe("2027-01-17T00:00");
});

test("dzień miesiąca i dzień tygodnia łączą się alternatywą, gdy oba są podane", () => {
  expect(next("0 0 20 * mon")).toBe("2027-01-18T00:00");
  expect(next("0 0 20 * *")).toBe("2027-01-20T00:00");
});

test("termin jest ściśle późniejszy od chwili odniesienia", () => {
  expect(next("0 8 * * *")).toBe("2027-01-16T08:00");
});

test("niepoprawne wyrażenia cron są odrzucane z opisem", () => {
  expect(() => parseSchedule("* * * *", 30)).toThrow("pięcioma polami");
  expect(() => parseSchedule("61 * * * *", 30)).toThrow("poza zakresem");
  expect(() => parseSchedule("x * * * *", 30)).toThrow("Niepoprawna wartość");
  expect(() => parseSchedule("*/0 * * * *", 30)).toThrow("krok");
  expect(() => parseSchedule("10-5 * * * *", 30)).toThrow("koniec przed początkiem");
  expect(() => next("0 0 31 2 *")).toThrow("pięciu lat");
});

test("chwila: czas względny, data ISO i sama data", () => {
  expect(parseMoment("2h", NOW, "expires")).toBe(NOW + 7_200_000);
  expect(parseMoment("+30m", NOW, "at")).toBe(NOW + 1_800_000);
  expect(parseMoment("2027-01-15T09:30", NOW, "at")).toBe(Date.UTC(2027, 0, 15, 9, 30));
  expect(parseMoment("2027-01-15 09:30:15", NOW, "at")).toBe(Date.UTC(2027, 0, 15, 9, 30, 15));
  expect(parseMoment("2027-01-15T10:00:00+01:00", NOW, "at")).toBe(Date.UTC(2027, 0, 15, 9, 0));
  expect(parseMoment("2027-01-16", NOW, "at")).toBe(Date.UTC(2027, 0, 16));
});

test("chwila miniona, zerowa albo nieczytelna jest odrzucana", () => {
  expect(() => parseMoment("2027-01-15T07:00", NOW, "at")).toThrow("już minęła");
  expect(() => parseMoment("0m", NOW, "at")).toThrow("czasu dodatniego");
  expect(() => parseMoment("jutro", NOW, "expires")).toThrow("Parametr expires przyjmuje");
});

test("czas w wyniku: godzina dla bieżącej doby, data dla innej", () => {
  expect(formatMoment(NOW + 600_000, NOW)).toBe("08:10");
  expect(formatMoment(NOW + 30_000, NOW)).toBe("08:00:30");
  expect(formatMoment(NOW + 86_400_000, NOW)).toBe("2027-01-16 08:00");
  expect(formatMoment(null, NOW)).toBe("—");
});

test("ustawienia Operatora: wartości domyślne, odczyt i granice", () => {
  expect(readCronSettings({})).toEqual({ maxActive: 50, minIntervalS: 30, maxRuntimeS: 86400, timeoutS: 900, misfireS: 120, historyKeep: 20, retryS: 60, consentEachRun: false });
  const custom = readCronSettings({ DANACO_TOOLS_CRON_MAX_ACTIVE: "3", DANACO_TOOLS_CRON_MIN_INTERVAL_S: "5", DANACO_TOOLS_CRON_MAX_RUNTIME_S: "60", DANACO_TOOLS_CRON_TIMEOUT_S: "600", DANACO_TOOLS_CRON_MISFIRE_S: "abc" });
  expect(custom).toMatchObject({ maxActive: 3, minIntervalS: 5, maxRuntimeS: 60, timeoutS: 60, misfireS: 120 });
  expect(readCronSettings({ DANACO_TOOLS_CRON_MAX_ACTIVE: "0" }).maxActive).toBe(1);
  expect(readCronSettings({ DANACO_TOOLS_CRON_RETRY_S: "15", DANACO_TOOLS_CRON_CONSENT_EACH_RUN: "true" })).toMatchObject({ retryS: 15, consentEachRun: true });
});
