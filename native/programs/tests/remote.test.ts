// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterAll, beforeAll, expect, test } from "bun:test";
import { existsSync, readFileSync, readdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { executable, programsHarness } from "./helpers.ts";
import type { ProgramsHarness } from "./helpers.ts";

const FAKE_SSH = ['#!/bin/bash', 'while [ "$1" = "-o" ]; do shift 2; done', 'if [ "$1" = "martwy-host" ]; then echo "ssh: brak połączenia" >&2; exit 255; fi', "shift", 'exec bash -c "$1"', ""].join("\n");
const FAKE_RSYNC = [
  "#!/bin/bash",
  'if [ -e "$FAKE_RSYNC_FAIL" ]; then echo "rsync: awaria próbna" >&2; exit 23; fi',
  "paths=()",
  'while [ $# -gt 0 ]; do case "$1" in -e) shift 2;; -*) shift;; *) paths+=("${1#*:}"); shift;; esac; done',
  'target="${paths[-1]}"',
  "unset 'paths[-1]'",
  'for source in "${paths[@]}"; do if [[ "$source" == */ ]]; then cp -a "$source." "$target"; else cp -a "$source" "$target"; fi; done',
  "",
].join("\n");

let source: ProgramsHarness;
let remote: ProgramsHarness;
let failMark = "";

beforeAll(() => {
  source = programsHarness();
  const bin = join(source.root, "bin");
  executable(bin, "ssh", FAKE_SSH);
  executable(bin, "rsync", FAKE_RSYNC);
  failMark = join(source.root, "rsync-awaria");
  remote = programsHarness({
    DANACO_CATALOG: undefined,
    DANACO_PROGRAMS_MODE: "remote",
    DANACO_NEXUS_HOST: "nexus-próbny",
    DANACO_TOOLS_PROGRAMS_NEXUS_CATALOG: source.catalog,
    DANACO_EXCHANGE_DIR: join(source.root, "wymiana"),
    DANACO_TOOLS_PROGRAMS_CARD_GATE: "off",
    DANACO_TOOLS_PROGRAMS_SYNC_INTERVAL_S: "0",
    DANACO_TOOLS_PROGRAMS_SYNC_RETRY_S: "0",
    FAKE_RSYNC_FAIL: failMark,
    PATH: bin + ":" + (process.env["PATH"] ?? ""),
  });
});

afterAll(async () => {
  await remote.close();
  await source.close();
});

test("tryb zdalny kopiuje katalog do obszaru sesji i wyszukuje w kopii", async () => {
  const event = await remote.call("SearchPrograms", { query: "kodowanie av1" });
  expect(event.text).toStartWith("ffx [video][karta] — ");
  expect(existsSync(join(remote.sessionDir, "native", "programs", "catalog", "registry", "video.json"))).toBe(true);
  expect(existsSync(join(remote.sessionDir, "native", "programs", "catalog", ".synced"))).toBe(true);
});

test("nieudane odświeżenie katalogu daje ostrzeżenie, a kopia działa dalej", async () => {
  writeFileSync(failMark, "");
  try {
    const event = await remote.call("ProgramsCatalog", {});
    expect(event.text.split("\n")[0]).toBe("(uwaga: nie udało się odświeżyć katalogu z nexus-próbny: rsync: awaria próbna)");
    expect(event.text).toContain("video (3) — ");
  } finally {
    writeFileSync(failMark, "");
    (await import("node:fs")).rmSync(failMark);
  }
  expect((await remote.call("ProgramsCatalog", {})).text).toStartWith("video (3) — ");
});

test("ProgramsRun w trybie zdalnym wysyła pliki, wykonuje polecenie i pobiera wyniki", async () => {
  const file = join(source.root, "wejście.txt");
  writeFileSync(file, "dane");
  const directory = join(source.root, "wyniki-zdalne");
  const event = await remote.call("ProgramsRun", { command: 'tr a-z A-Z < "$INPUT_DIR/wejście.txt" > wynik.txt; echo zdalnie', files: [file], results_dir: directory });
  expect(event.text).toMatch(/^EXIT 0 · \d+,\d s · 1 plik 4 B → /);
  expect(event.text).toEndWith("wynik.txt 4 B\nzdalnie");
  expect(readFileSync(join(directory, "wynik.txt"), "utf8")).toBe("DANE");
  const exchange = join(source.root, "wymiana");
  const account = readdirSync(exchange)[0] ?? "";
  const host = readdirSync(join(exchange, account))[0] ?? "";
  expect(readdirSync(join(exchange, account, host))).toEqual([]);
});

test("ponad pięć plików jest wysyłanych pojedynczo; błąd pobrania zostawia katalog roboczy", async () => {
  const files = [1, 2, 3, 4, 5, 6].map((number) => {
    const path = join(source.root, "p" + String(number) + ".txt");
    writeFileSync(path, String(number));
    return path;
  });
  const directory = join(source.root, "wyniki-zdalne-2");
  const event = await remote.call("ProgramsRun", { command: 'cat "$INPUT_DIR"/p*.txt > suma.txt; touch "' + failMark + '"', files, results_dir: directory, intended: [failMark] });
  (await import("node:fs")).rmSync(failMark, { force: true });
  expect(event.isError).toBe(true);
  expect(event.text).toContain("UWAGA: pobranie wyników nie powiodło się (rsync: awaria próbna); katalog roboczy zostaje: " + join(source.root, "wymiana"));
  const work = /katalog roboczy zostaje: (\S+)/.exec(event.text)?.[1] ?? "";
  expect(readFileSync(join(work, "output", "suma.txt"), "utf8")).toBe("123456");
});

test("błąd wysyłki plików i brak połączenia kończą wywołanie przed uruchomieniem polecenia", async () => {
  const file = join(source.root, "wejście.txt");
  writeFileSync(failMark, "");
  const failed = await remote.call("ProgramsRun", { command: "true", files: [file] });
  (await import("node:fs")).rmSync(failMark, { force: true });
  expect(failed.text).toContain("ERR stage_failed: Wysyłanie plików na nexus-próbny nie powiodło się: rsync: awaria próbna");
  const dead = programsHarness({ DANACO_CATALOG: source.catalog, DANACO_PROGRAMS_MODE: "remote", DANACO_NEXUS_HOST: "martwy-host", DANACO_TOOLS_PROGRAMS_CARD_GATE: "off", DANACO_TOOLS_PROGRAMS_SYNC_INTERVAL_S: "100000", PATH: join(source.root, "bin") + ":" + (process.env["PATH"] ?? "") });
  try {
    writeFileSync(join(source.catalog, ".synced"), "");
    const event = await dead.call("ProgramsRun", { command: "true" });
    expect(event.text).toBe("ERR nexus_unreachable: Nie można połączyć się z martwy-host. Sprawdź klucz techniczny konta i konfigurację ssh.");
  } finally {
    await dead.close();
  }
});
