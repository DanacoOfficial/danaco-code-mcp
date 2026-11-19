// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { checkNames } from "../../core/index.ts";
import { allowedPools, occupancyIndex, sectionBody, sectionNames } from "../catalog.ts";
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

test("wykaz podaje wiersz na pulę z zajętością i znacznikiem odczytu skilla", async () => {
  harness = createVmHarness();
  harness.client.on("strefy", { stdout: JSON.stringify([{ strefa: "linux", gniazda: 2, sesje: [{}], kolejka: [{}, {}] }]) });
  await harness.call("VmLinuxInfo");
  const plain = await harness.call("VmCatalog");
  expect(plain.text.split("\n")[1]).toBe("linux — Debian 13, gniazda 2, skill maszyna-linux (odczytany)");
  expect(harness.client.calls).toHaveLength(0);
  const result = await harness.call("VmCatalog", { occupancy: true });
  const lines = result.text.split("\n");
  expect(lines).toHaveLength(6);
  expect(lines[1]).toBe("linux — Debian 13, gniazda wolne 1/2, kolejka 2, skill maszyna-linux (odczytany)");
  expect(lines[2]).toBe("windows — Windows 11, gniazda 2, skill maszyna-windows");
  expect(lines[4]).toContain("grupa design-studio");
  expect(harness.client.calls[0]).toMatchObject({ pool: "", vmSession: "", operation: ["strefy"] });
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
  harness = createVmHarness({ env: { DANACO_TOOLS_VM_CATALOG_DIR: "/nie/ma" } });
  expect((await harness.call("VmCatalog")).text).toStartWith("ERR catalog_unavailable");
  expect((await harness.call("VmLinuxInfo")).text).toStartWith("ERR catalog_unavailable");
  await harness.executor.shutdown();
  harness.cleanup();
  const assignment = join(temporaryDirectory("danaco-vm-assign-"), "assignment.json");
  writeFileSync(assignment, JSON.stringify({ vms: { zones: ["Linux", "design-studio"] } }));
  harness = createVmHarness({ env: { DANACO_ASSIGNMENT: assignment } });
  const listing = await harness.call("VmCatalog");
  expect(listing.text).toContain("linux — ");
  expect(listing.text).not.toContain("windows");
  expect(listing.text).toContain("design-studio-3d");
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

test("pomoce wykazu: sekcje, zajętość, ustawienia", () => {
  expect(sectionNames("# A\n## B\ntekst\n## C\n")).toEqual(["B", "C"]);
  expect(sectionBody("## B\nx\n## C\ny", "c")).toBe("## C\ny");
  expect(sectionBody("## B\nx", "z")).toBeUndefined();
  expect(occupancyIndex({ strefy: { a: { strefa: "linux", gniazda: 3, sesje: [], kolejka: [] } } })).toEqual({ linux: { slots: 3, used: 0, queued: 0 } });
  expect(occupancyIndex(undefined)).toEqual({});
  const settings = readVmSettings({ DANACO_TOOLS_VM_MAX_SESSIONS: "2", DANACO_TOOLS_VM_START_QUEUE_S: "x", DANACO_TOOLS_VM_SKILL_GUARD: "off", DANACO_TOOLS_VM_CLIENT: "inny" });
  expect(settings.numbers.MAX_SESSIONS).toBe(2);
  expect(settings.numbers.START_QUEUE_S).toBe(21600);
  expect(settings.skillGuard).toBe(false);
  expect(settings.client).toBe("inny");
});

test("katalog zdalny: synchronizacja wymaga zgody, bez niej zostaje kopia", async () => {
  const cache = temporaryDirectory("danaco-vm-cache-");
  const asked: string[] = [];
  harness = createVmHarness({
    env: { DANACO_TOOLS_VM_CATALOG_DIR: "", DANACO_TOOLS_VM_CATALOG_MODE: "remote", XDG_CACHE_HOME: cache },
    overrides: {
      permission: async (request) => {
        asked.push(request.target ?? "");
        return { behavior: "deny" };
      },
    },
  });
  expect((await harness.call("VmCatalog")).text).toStartWith("ERR catalog_unavailable");
  expect(asked).toEqual(["danaco-nexus:/danaco-nexus/danaco-programs/catalog/"]);
  expect(existsSync(join(cache, "danaco-programs", "catalog"))).toBe(true);
});

test("katalog zdalny: udana synchronizacja zapisuje kopię i nie powtarza się przed upływem odstępu", async () => {
  const cache = temporaryDirectory("danaco-vm-cache-");
  const remote = temporaryDirectory("danaco-vm-remote-");
  writeTree(remote, { "vms.json": JSON.stringify({ vms: { linux: { system: "Debian 13", skill: "maszyna-linux", slots: 2 } } }), "skills/maszyna-linux/SKILL.md": "# Maszyna\n\n## Start\n\nTreść.\n" });
  const asked: string[] = [];
  harness = createVmHarness({
    env: {
      DANACO_TOOLS_VM_CATALOG_DIR: "",
      DANACO_TOOLS_VM_CATALOG_MODE: "remote",
      DANACO_TOOLS_VM_NEXUS_CATALOG: remote,
      XDG_CACHE_HOME: cache,
      PATH: join(import.meta.dir, "fixtures") + ":" + (process.env["PATH"] ?? ""),
    },
    overrides: {
      permission: async (request) => {
        asked.push(request.target ?? "");
        return { behavior: "allow" };
      },
    },
  });
  expect((await harness.call("VmCatalog")).text).toContain("linux — Debian 13, gniazda 2, skill maszyna-linux");
  const copy = join(cache, "danaco-programs", "catalog");
  expect(existsSync(join(copy, ".synced-vm"))).toBe(true);
  expect(readFileSync(join(copy, "skills", "maszyna-linux", "SKILL.md"), "utf8")).toContain("## Start");
  expect((await harness.call("VmLinuxInfo")).text).toContain("sekcje skilla (parametr section): Start");
  expect(asked).toEqual(["danaco-nexus:" + remote + "/"]);
});
