// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { hostname } from "node:os";
import { join } from "node:path";
import { checkNames } from "../../core/index.ts";
import { allowedPools, catalogDir, environmentsOf, isLocal, occupancyIndex, sectionBody, sectionNames } from "../catalog.ts";
import { tools } from "../index.ts";
import { OPERATIONS, POOLS, toolName } from "../names.ts";
import { readVmSettings } from "../settings.ts";
import { loadState } from "../state.ts";
import { createVmHarness, temporaryDirectory, writeTree } from "./helpers.ts";
import type { VmHarness } from "./helpers.ts";

let harness: VmHarness;
afterEach(async () => {
  await harness?.executor.shutdown();
  harness?.cleanup();
});

test("rejestr zawiera wykaz i 42 narzędzia pul o poprawnych nazwach", () => {
  harness = createVmHarness();
  const names = tools.map((tool) => tool.name);
  expect(names).toHaveLength(43);
  expect(new Set(names).size).toBe(43);
  for (const pool of POOLS) for (const operation of OPERATIONS[pool]) expect(names).toContain(toolName(pool, operation));
  expect(names).toContain("VmDesignStudioRender");
  expect(checkNames({ vm: tools })).toEqual([]);
  for (const tool of tools) expect(JSON.stringify(tool.inputSchema)).not.toMatch(/wait_s|"job"/);
});

test("wykaz podaje wiersz na pulę z zajętością w każdej formie, znacznikiem odczytu skilla i stanem form", async () => {
  harness = createVmHarness();
  harness.local.on("pools", { stdout: JSON.stringify([{ strefa: "linux", gniazda: 2, sesje: [{}], kolejka: [{}, {}] }]) });
  harness.cloud.on("pools", { stdout: JSON.stringify({ strefy: [{ strefa: "linux", gniazda: 4, sesje: [], kolejka: [] }, { strefa: "windows", gniazda: 1, sesje: [{}], kolejka: [] }] }) });
  await harness.call("VmLinuxInfo");
  const plain = await harness.call("VmCatalog");
  expect(plain.text.split("\n")[1]).toBe("linux — Debian 13, gniazda 2, skill maszyna-linux (odczytany)");
  expect(plain.text.split("\n")[6]).toBe("formy linux: local dostępna (host stub-local); cloud dostępna (host stub-cloud)");
  expect(harness.local.requests).toHaveLength(0);
  const result = await harness.call("VmCatalog", { occupancy: true });
  const lines = result.text.split("\n");
  expect(lines).toHaveLength(10);
  expect(lines[1]).toBe("linux — Debian 13, gniazda wolne 1/2, kolejka 2 (local); wolne 4/4, kolejka 0 (cloud), skill maszyna-linux (odczytany)");
  expect(lines[2]).toBe("windows — Windows 11, gniazda wolne 0/1, kolejka 0 (cloud), skill maszyna-windows");
  expect(lines[4]).toContain("grupa design-studio");
  expect(lines.slice(6).map((line) => line.split(":")[0])).toEqual(["formy linux", "formy windows", "formy android", "formy design-studio"]);
  expect(harness.local.of("pools").map((request) => request.environment)).toEqual(["linux", "windows", "android", "design-studio"]);
  expect(harness.local.of("pools")[0]).toMatchObject({ vmSession: "", profile: "", operation: { op: "pools" } });
});

test("wykaz i opis puli podają powody niedostępności obu form; zajętość pomija formę niedostępną", async () => {
  harness = createVmHarness();
  harness.local.unavailable("brak /dev/kvm", "za mało pamięci: 2048 MB z 16384 MB");
  harness.cloud.unavailable("brak pliku tokenu");
  const result = await harness.call("VmCatalog", { occupancy: true });
  expect(result.text).toContain("formy linux: local niedostępna: brak /dev/kvm; za mało pamięci: 2048 MB z 16384 MB; cloud niedostępna: brak pliku tokenu");
  expect(harness.local.requests).toHaveLength(0);
  expect(harness.cloud.requests).toHaveLength(0);
  const described = await harness.call("VmCatalog", { pool: "design-studio", include_skill: false });
  expect(described.text.split("\n").at(-1)).toBe("formy design-studio: local niedostępna: brak /dev/kvm; za mało pamięci: 2048 MB z 16384 MB; cloud niedostępna: brak pliku tokenu");
  expect((described.data as { forms: unknown[] }).forms).toHaveLength(2);
});

test("opis puli zapisuje pełny opis ze skillem w pliku sesji i oznacza odczyt", async () => {
  harness = createVmHarness();
  const result = await harness.call("VmCatalog", { pool: "linux" });
  expect(result.text).toContain("linux — Debian 13: Opis maszyny");
  expect(result.text).toContain("limity: polecenie 2 h, wysyłka 2048 MB, wyniki 2048 MB");
  expect(result.text).toContain("role (gniazda×sesja/bezczynność): nexus 2×2 h/15 min; agent 1×1 h/90 s");
  expect(result.text).toContain("katalog pracy: /home/danaco/praca");
  expect(result.text).toContain("sekcje skilla (parametr section): Start i praca; Pułapki");
  const path = join(harness.sessionDir, "native", "vm", "pools", "linux.md");
  expect(result.text).toContain(path);
  expect(readFileSync(path, "utf8")).toContain("## Programy we wzorcu i braki — wzorzec");
  expect(readFileSync(path, "utf8")).toContain("Uwaga na dane.");
  expect(result.text.length).toBeLessThan(700);
});

test("section zwraca jedną sekcję skilla, a nieznana sekcja podaje wykaz", async () => {
  harness = createVmHarness();
  expect((await harness.call("VmCatalog", { pool: "linux", section: "pułapki" })).text).toBe("## Pułapki\n\nUwaga na dane.");
  const missing = await harness.call("VmLinuxInfo", { section: "nie ma" });
  expect(missing.text).toStartWith("ERR not_found");
  expect(missing.text).toContain("Start i praca; Pułapki");
  expect((await harness.call("VmCatalog", { section: "x" })).text).toStartWith("ERR invalid_argument");
});

test("pools opisuje kilka pul, a wspólna nazwa obejmuje pule grupy", async () => {
  harness = createVmHarness();
  const result = await harness.call("VmCatalog", { pools: ["windows", "design-studio"], include_skill: false });
  expect(result.text).toContain("windows — Windows 11");
  expect(result.text).toContain("design-studio-graphics — sandbox, profile grafika, strony");
  expect(result.text).toContain("design-studio-3d");
  expect(result.text).toContain("pominięty (include_skill=false)");
  expect(Object.keys(loadState({ session: { area: () => join(harness.sessionDir, "native", "vm") } } as never).skills)).toEqual([]);
  expect((await harness.call("VmCatalog", { pool: "solaris" })).text).toStartWith("ERR invalid_argument: Nieznana pula");
});

test("brak wykazu, brak skilla i przydział profilu", async () => {
  harness = createVmHarness({ env: { DANACO_VM_LOCAL_CATALOG_DIR: "/nie/ma" } });
  expect((await harness.call("VmCatalog")).text).toStartWith("ERR catalog_unavailable");
  expect((await harness.call("VmLinuxInfo")).text).toStartWith("katalog wzorców niedostępny: Wykaz maszyn ");
  await harness.executor.shutdown();
  harness.cleanup();
  const assignment = join(temporaryDirectory("danaco-vm-assign-"), "assignment.json");
  writeFileSync(assignment, JSON.stringify({ vms: { zones: ["Linux", "design-studio"] } }));
  harness = createVmHarness({ env: { DANACO_ASSIGNMENT: assignment } });
  const listing = await harness.call("VmCatalog");
  expect(listing.text).toContain("linux — ");
  expect(listing.text).not.toContain("windows");
  expect(listing.text).toContain("design-studio-3d");
  expect(listing.text).toContain("formy design-studio: ");
  expect((await harness.call("VmWindowsStatus")).text).toStartWith("ERR pool_not_assigned");
  expect((await harness.call("VmDesignStudioStatus")).isError).toBe(false);
  writeFileSync(join(harness.catalog, "skills", "maszyna-linux", "SKILL.md"), "");
  expect(existsSync(harness.catalog)).toBe(true);
});

test("pliki przydziału: warianty sekcji vms", () => {
  const directory = temporaryDirectory("danaco-vm-assign-");
  const write = (content: string): Record<string, string> => {
    const path = join(directory, "a" + content.length + ".json");
    writeFileSync(path, content);
    return { DANACO_ASSIGNMENT: path };
  };
  const pools = ["linux", "windows"];
  expect(allowedPools({}, pools)).toEqual(pools);
  expect(allowedPools({ DANACO_ASSIGNMENT: join(directory, "brak.json") }, pools)).toEqual([]);
  expect(allowedPools(write("[]"), pools)).toEqual([]);
  expect(allowedPools(write("{}"), pools)).toEqual(pools);
  expect(allowedPools(write('{"vms": 5}'), pools)).toEqual([]);
  expect(allowedPools(write('{"vms": {"all": "tak"}}'), pools)).toEqual([]);
  expect(allowedPools(write('{"vms": {"all": true}}'), pools)).toEqual(pools);
  expect(allowedPools(write('{"vms": {"zones": ["grupa"]}}'), pools, { grupa: ["windows"] })).toEqual(["windows"]);
});

test("pomoce wykazu: sekcje, zajętość, ustawienia gałęzi wspólnej i lokalnej", () => {
  expect(sectionNames("# A\n## B\ntekst\n## C\n")).toEqual(["B", "C"]);
  expect(sectionBody("## B\nx\n## C\ny", "c")).toBe("## C\ny");
  expect(sectionBody("## B\nx", "z")).toBeUndefined();
  expect(occupancyIndex({ strefy: { a: { strefa: "linux", gniazda: 3, sesje: [], kolejka: [] } } })).toEqual({ linux: { slots: 3, used: 0, queued: 0 } });
  expect(occupancyIndex(undefined)).toEqual({});
  expect(environmentsOf(["design-studio-3d", "linux", "solaris"])).toEqual(["linux", "design-studio"]);
  const settings = readVmSettings({
    DANACO_TOOLS_VM_MAX_SESSIONS: "2",
    DANACO_TOOLS_VM_START_QUEUE_S: "x",
    DANACO_TOOLS_VM_SKILL_GUARD: "off",
    DANACO_TOOLS_VM_FORM_DEFAULT: "Cloud",
    DANACO_TOOLS_VM_UNAVAILABLE_CODE: "75",
    DANACO_VM_LOCAL_CATALOG_HOST: "katalog.example",
    DANACO_VM_LOCAL_CATALOG_SYNC_INTERVAL_S: "-5",
  });
  expect(settings.numbers.MAX_SESSIONS).toBe(2);
  expect(settings.numbers.START_QUEUE_S).toBe(21600);
  expect(settings.numbers.UNAVAILABLE_CODE).toBe(75);
  expect(settings.skillGuard).toBe(false);
  expect(settings.formDefault).toBe("cloud");
  expect(settings.sessionsFile).toBe("sessions.json");
  expect(settings.catalog.CATALOG_HOST).toBe("katalog.example");
  expect(settings.catalog.CATALOG_DIR).toBe("/danaco-nexus/danaco-programs/catalog");
  expect(settings.catalog.CATALOG_SYNC_INTERVAL_S).toBe(600);
  expect(readVmSettings({ DANACO_TOOLS_VM_SKILL_GUARD: "może" }).skillGuard).toBe(true);
});

test("katalog spoza hosta: kopia wymaga zgody, bez niej katalogu brak", async () => {
  const cache = temporaryDirectory("danaco-vm-cache-");
  const asked: string[] = [];
  harness = createVmHarness({
    env: { DANACO_VM_LOCAL_CATALOG_DIR: "/katalog-zdalny-testu", DANACO_VM_LOCAL_CATALOG_HOST: "katalog.example", XDG_CACHE_HOME: cache },
    overrides: {
      permission: async (request) => {
        asked.push(request.target ?? "");
        return { behavior: "deny" };
      },
    },
  });
  expect((await harness.call("VmCatalog")).text).toStartWith("ERR catalog_unavailable");
  expect(asked).toEqual(["katalog.example:/katalog-zdalny-testu/"]);
  expect(existsSync(join(cache, "danaco-programs", "catalog"))).toBe(true);
});

test("katalog spoza hosta: udana kopia trafia do CATALOG_CACHE_DIR i nie powtarza się przed upływem odstępu", async () => {
  const cache = temporaryDirectory("danaco-vm-cache-");
  const root = temporaryDirectory("danaco-vm-remote-");
  writeTree(join(root, "katalog"), { "vms.json": JSON.stringify({ vms: { linux: { system: "Debian 13", skill: "maszyna-linux", slots: 2 } } }), "skills/maszyna-linux/SKILL.md": "# Maszyna\n\n## Start\n\nTreść.\n" });
  const asked: string[] = [];
  harness = createVmHarness({
    env: { DANACO_VM_LOCAL_CATALOG_DIR: "/katalog", DANACO_VM_LOCAL_CATALOG_CACHE_DIR: cache, DANACO_TEST_CATALOG_ROOT: root },
    overrides: {
      permission: async (request) => {
        asked.push(request.target ?? "");
        return { behavior: "allow" };
      },
    },
  });
  expect((await harness.call("VmCatalog")).text).toContain("linux — Debian 13, gniazda 2, skill maszyna-linux");
  expect(existsSync(join(cache, ".synced-vm"))).toBe(true);
  expect(readFileSync(join(cache, "skills", "maszyna-linux", "SKILL.md"), "utf8")).toContain("## Start");
  expect((await harness.call("VmLinuxInfo")).text).toContain("sekcje skilla (parametr section): Start");
  expect(asked).toEqual(["danaco-nexus:/katalog/"]);
});

test("katalog wzorców: o odczycie wprost decyduje obecność vms.json, nie nazwa hosta Code CLI", async () => {
  const asked: string[] = [];
  harness = createVmHarness({
    env: { DANACO_VM_LOCAL_CATALOG_HOST: "inny-host.example", HOSTNAME: "inny-host.example" },
    overrides: {
      permission: async (request) => {
        asked.push(request.target ?? "");
        return { behavior: "deny" };
      },
    },
  });
  const settings = readVmSettings({ DANACO_VM_LOCAL_CATALOG_DIR: harness.catalog, DANACO_VM_LOCAL_CATALOG_HOST: "inny-host.example" });
  expect(isLocal(settings)).toBe(true);
  expect(catalogDir(settings, {})).toBe(harness.catalog);
  expect((await harness.call("VmCatalog")).text).toContain("linux — Debian 13, gniazda 2, skill maszyna-linux");
  expect(asked).toEqual([]);
  await harness.executor.shutdown();
  harness.cleanup();
  const empty = temporaryDirectory("danaco-vm-empty-");
  const cache = temporaryDirectory("danaco-vm-cache-");
  harness = createVmHarness({
    env: { DANACO_VM_LOCAL_CATALOG_DIR: empty, DANACO_VM_LOCAL_CATALOG_HOST: hostname(), DANACO_VM_LOCAL_CATALOG_CACHE_DIR: cache, HOSTNAME: hostname() },
    overrides: {
      permission: async (request) => {
        asked.push(request.target ?? "");
        return { behavior: "deny" };
      },
    },
  });
  expect(isLocal(readVmSettings({ DANACO_VM_LOCAL_CATALOG_DIR: empty, DANACO_VM_LOCAL_CATALOG_HOST: hostname() }))).toBe(false);
  expect(catalogDir(readVmSettings({ DANACO_VM_LOCAL_CATALOG_DIR: empty, DANACO_VM_LOCAL_CATALOG_CACHE_DIR: cache }), {})).toBe(cache);
  expect((await harness.call("VmCatalog")).text).toStartWith("ERR catalog_unavailable: Wykaz maszyn " + join(cache, "vms.json"));
  expect(asked).toEqual([hostname() + ":" + empty + "/"]);
});
