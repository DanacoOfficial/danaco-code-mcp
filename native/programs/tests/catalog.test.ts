// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterAll, beforeAll, expect, test } from "bun:test";
import { mkdtempSync, rmSync, utimesSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { loadAssignment, outsideAssignment } from "../assignment.ts";
import { commandPrograms, missingCards } from "../cards.ts";
import { Catalog, openCatalog } from "../catalog.ts";
import { readProgramsSettings } from "../settings.ts";
import type { ProgramsSettings } from "../settings.ts";
import { makeCatalog } from "./helpers.ts";

let root = "";
let catalogDir = "";

function settings(extra: Record<string, string> = {}): ProgramsSettings {
  return readProgramsSettings({ DANACO_CATALOG: catalogDir, DANACO_PROGRAMS_MODE: "local", DANACO_TOOLS_PROGRAMS_SUBCATEGORIES_FILE: join(root, "subcategories.json"), ...extra }, join(root, "area"));
}

function assignmentFile(name: string, content: string): string {
  const path = join(root, name);
  writeFileSync(path, content);
  return path;
}

beforeAll(() => {
  root = mkdtempSync(join(process.env["TMPDIR"] ?? tmpdir(), "danaco-native-programs-catalog-"));
  catalogDir = makeCatalog(root);
});

afterAll(() => rmSync(root, { recursive: true, force: true }));

test("indeks czyta rejestr, wrappery, skille i kategorie", () => {
  const catalog = new Catalog(settings());
  expect([...catalog.entries.keys()].sort()).toEqual(["cat", "ffx", "gitx", "kompilator", "shot", "tajny"]);
  expect(catalog.resolveName("ffx9")).toBe("ffx");
  expect(catalog.resolveName("ffxprobe")).toBe("ffx");
  expect(catalog.resolveName("sierota")).toBe("sierota");
  expect(catalog.entrySkill("ffx")).toBe("ffx");
  expect(catalog.entrySkill("shot")).toBeNull();
  expect(catalog.skills.has("pusty")).toBe(false);
  expect(catalog.categories.get("video")).toEqual({ description: "Kodowanie, montaż i animacja wideo. Dalsza część opisu.", count: 3 });
  expect(catalog.categoryName("VIDEO")).toBe("video");
  expect(catalog.categoryName("brak")).toBeNull();
  expect(catalog.describeSkill("ffx")).toBe("Kodowanie wideo AV1 i montaż materiału filmowego.");
  expect(catalog.describeSkill("gitx")).toBe("");
  expect(catalog.describeSkill("nieznany")).toBe("");
  expect(catalog.subcategories.get("video")?.length).toBe(2);
  expect(catalog.subcategories.has("code")).toBe(false);
});

test("wyszukiwanie punktuje nazwę i pola wpisu, a skille samodzielne dołącza bez kategorii", () => {
  const catalog = new Catalog(settings());
  expect(catalog.search("ffx", null, 5)[0]?.name).toBe("ffx");
  expect(catalog.search("kodowanie av1", null, 5)[0]?.name).toBe("ffx");
  expect(catalog.search("raportow", null, 5).map((hit) => [hit.name, hit.kind])).toEqual([["poradnik", "skill"]]);
  expect(catalog.search("raportow", "video", 5)).toEqual([]);
  expect(catalog.search("program", "code", 5).map((hit) => hit.name)).toEqual(["gitx", "kompilator"]);
  expect(catalog.search("", null, 5)).toEqual([]);
});

test("pole Kiedy nie używać obniża pozycję i wskazuje zamiennik", () => {
  const catalog = new Catalog(settings());
  const hits = catalog.search("zrzut ekranu", null, 5);
  expect(hits[0]?.name).toBe("shot");
  expect(hits.find((hit) => hit.name === "ffx")?.instead).toBe("shot");
  expect(catalog.search("napisy mowy", null, 5).find((hit) => hit.name === "ffx")?.instead).toBe("whisperx");
  expect(catalog.search("ffx zrzut", null, 5).find((hit) => hit.name === "ffx")?.instead).toBe("");
});

test("przydział ogranicza katalog i ukrywa skille programów spoza przydziału", () => {
  const file = assignmentFile("przydzial.json", JSON.stringify({ categories: ["Video"], programs: ["gitx"], vms: { zones: ["biurko"] } }));
  const catalog = new Catalog(settings({ DANACO_ASSIGNMENT: file }));
  expect([...catalog.entries.keys()].sort()).toEqual(["cat", "ffx", "gitx", "shot"]);
  expect(catalog.fullEntries.has("tajny")).toBe(true);
  expect([...catalog.categories.keys()].sort()).toEqual(["code", "video"]);
  expect(catalog.skillVisible("tajny")).toBe(false);
  expect(catalog.skillVisible("vm-linux")).toBe(false);
  expect(catalog.skillVisible("vm-windows")).toBe(true);
  expect(catalog.skillVisible("ffx")).toBe(true);
  const categories = new Map([...catalog.fullEntries.values()].map((entry) => [entry.name, entry.category]));
  expect(outsideAssignment(catalog.assignment, "/opt/bin/tajny --x | ffx9 && kompilator", categories, catalog.aliases)).toEqual(["kompilator", "tajny"]);
  expect(outsideAssignment(loadAssignment(""), "tajny", categories, catalog.aliases)).toEqual([]);
});

test("przydział maszyn: brak sekcji, wszystkie pule, żadna pula, plik nieczytelny", () => {
  const hidden = (content: string): string[] => [...new Catalog(settings({ DANACO_ASSIGNMENT: assignmentFile("maszyny.json", content) })).machineHidden].sort();
  expect(hidden(JSON.stringify({ all: true }))).toEqual([]);
  expect(hidden(JSON.stringify({ all: true, vms: { all: true } }))).toEqual([]);
  expect(hidden(JSON.stringify({ all: true, vms: { zones: [] } }))).toEqual(["maszyny", "vm-linux", "vm-windows"]);
  expect(hidden(JSON.stringify({ all: true, vms: "błąd" }))).toEqual(["maszyny", "vm-linux", "vm-windows"]);
  expect(hidden("{ zepsuty")).toEqual(["maszyny", "vm-linux", "vm-windows"]);
});

test("plik przydziału z błędem zamyka katalog i podaje przyczynę", () => {
  expect(loadAssignment(join(root, "nie-ma.json")).error).toContain("nie da się odczytać");
  expect(loadAssignment(assignmentFile("a1.json", "[]")).error).toContain("nie jest obiektem");
  expect(loadAssignment(assignmentFile("a2.json", '{"all":"tak"}')).error).toContain("`all`");
  expect(loadAssignment(assignmentFile("a3.json", '{"categories":"video"}')).error).toContain("`categories`");
  expect(loadAssignment(assignmentFile("a4.json", '{"programs":[1]}')).error).toContain("`programs`");
  expect(new Catalog(settings({ DANACO_ASSIGNMENT: assignmentFile("a5.json", "[]") })).entries.size).toBe(0);
});

test("indeks pozostaje w pamięci do zmiany plików katalogu", () => {
  const first = openCatalog(settings());
  expect(openCatalog(settings())).toBe(first);
  const later = new Date(Date.now() + 5000);
  utimesSync(join(catalogDir, "categories.json"), later, later);
  expect(openCatalog(settings())).not.toBe(first);
});

test("programy polecenia są rozpoznawane na pozycji polecenia", () => {
  const catalog = new Catalog(settings());
  expect(commandPrograms(catalog, "X=1 sudo ffx9 -i 'cat shot' && echo shot | timeout 30 /opt/bin/shot; nice -n 5 gitx")).toEqual(["ffx", "gitx", "shot"]);
  expect(commandPrograms(catalog, 'echo "gitx" $(cat plik)')).toEqual(["cat"]);
  expect(missingCards(catalog, "cat a | ffx | shot", { shot: { at: 1, etag: "x" } })).toEqual(["ffx"]);
});

test("ustawienia: tryb zdalny trzyma kopię katalogu w obszarze sesji", () => {
  const remote = readProgramsSettings({ DANACO_PROGRAMS_MODE: "remote", DANACO_TOOLS_PROGRAMS_CARD_GATE: "WARN", DANACO_TOOLS_PROGRAMS_RUN_PARALLEL: "3", DANACO_TOOLS_PROGRAMS_LINE_CHARS: "x" }, "/sesja/programs");
  expect(remote.catalog).toBe("/sesja/programs/catalog");
  expect([remote.remote, remote.cardGate, remote.runParallel, remote.lineChars, remote.nexus]).toEqual([true, "warn", 3, 90, "danaco-nexus"]);
  const byHost = readProgramsSettings({ DANACO_NEXUS_HOST: "host-którego-nie-ma" }, "/sesja/programs");
  expect(byHost.remote).toBe(true);
  expect(readProgramsSettings({ DANACO_PROGRAMS_MODE: "local" }, "/a").catalog).toBe("/danaco-nexus/danaco-programs/catalog");
});
