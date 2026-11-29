// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { chmodSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import type { EnvSource, ResultEvent } from "../../core/index.ts";
import { createHarness } from "../../core/testing.ts";
import type { HarnessOptions, TestHarness } from "../../core/testing.ts";
import { tools } from "../index.ts";

const SKILL_FFX = [
  "---",
  "name: ffx",
  'description: "Kodowanie wideo AV1 i montaż materiału filmowego."',
  "---",
  "",
  "# ffx",
  "",
  "Wstęp do skilla.",
  "",
  "## Kodowanie AV1",
  "",
  "Użyj -c:v libsvtav1 z parametrem crf.",
  "",
  "```bash",
  "## to nie jest nagłówek",
  "ffx -i a.mov b.mkv",
  "```",
  "",
  "## Napisy",
  "",
  "Napisy SRT dodaje filtr subtitles.",
  "",
].join("\n");

function program(name: string, extra: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    command: name,
    path: "/opt/bin/" + name,
    purpose: "Program " + name + " do zadań testowych.",
    short_description: "Krótki opis programu " + name + ".",
    when_to_use: ["zadanie " + name],
    invocation: name + " --help",
    detailed_description: "Do czego: opis programu " + name + ".\nWywołanie (przykład): " + name + " --wersja\nPułapki:\n- pułapka programu " + name + ".\nPełna instrukcja: skill " + name,
    ...extra,
  };
}

/** Buduje mały katalog programów w katalogu tymczasowym: dwie kategorie, wrappery, skille i maszyny. */
function makeCatalog(root: string): string {
  const catalog = join(root, "catalog");
  mkdirSync(join(catalog, "registry"), { recursive: true });
  const video = {
    category: "video",
    tools: [
      program("ffx", {
        version: "9.1",
        verified: "2026-10-10",
        skill: "ffx",
        aliases: ["ffx9"],
        purpose: "Kodowanie wideo AV1 i HEVC, montaż, napisy oraz zrzut klatki.",
        when_to_use: ["kodowanie av1", "montaż wideo"],
        when_not_to_use: ["zrzut ekranu strony — shot", "napisy z mowy — whisperx."],
        detailed_description: "Do czego: kodowanie wideo.\nKiedy używać: kodowanie av1.\nKiedy nie używać: zrzut ekranu strony — shot.\nWywołanie (przykład): ffx -i wejście.mov wyjście.mkv\nTest działania: ffx -version.\nPułapki:\n- Bez -y pyta o nadpisanie.\n- Render liczy na CPU.\nPowiązane programy: shot.\nPełna instrukcja: skill ffx",
      }),
      program("shot", { purpose: "Zrzut ekranu strony w przeglądarce bez okna.", when_to_use: ["zrzut ekranu strony"] }),
      program("cat", { skill_optional: true, purpose: "Wypisuje pliki." }),
      { path: "/opt/bin/bezimienny" },
    ],
  };
  const code = { tools: [program("gitx", { category: "code", skill: "gitx", detailed_description: "Opis bez etykiet programu gitx." }), program("kompilator", { category: "code" }), program("tajny", { category: "security" })] };
  writeFileSync(join(catalog, "registry", "video.json"), JSON.stringify(video));
  writeFileSync(join(catalog, "registry", "code.json"), JSON.stringify(code));
  writeFileSync(join(catalog, "registry", "zepsuty.json"), "{ to nie jest JSON");
  writeFileSync(join(catalog, "categories.json"), JSON.stringify({ video: "Kodowanie, montaż i animacja wideo. Dalsza część opisu.", code: "Programowanie i budowa aplikacji.", security: "Bezpieczeństwo." }));
  writeFileSync(join(catalog, "aliases.json"), JSON.stringify({ aliases: { ffxprobe: { alias_of: "ffx" }, sierota: { alias_of: "nieistniejący" } } }));
  writeFileSync(join(catalog, "vms.json"), JSON.stringify({ common_skill: "maszyny", vms: { windows: { skill: "vm-windows" }, linux: { skill: "vm-linux" } }, groups: { biurko: ["windows"] } }));
  const skills: Record<string, string> = {
    ffx: SKILL_FFX,
    gitx: "# gitx\n\nSkill bez nagłówka danych.\n",
    poradnik: "---\ndescription: Poradnik pisania raportów po polsku.\n---\n\n## Zasady\n\nPisz krótko.\n",
    "vm-windows": "---\ndescription: Maszyna Windows.\n---\ntreść\n",
    "vm-linux": "---\ndescription: Maszyna Linux.\n---\ntreść\n",
    maszyny: "---\ndescription: Maszyny wirtualne.\n---\ntreść\n",
    tajny: "---\ndescription: Skill programu tajnego.\n---\ntreść\n",
  };
  for (const [name, text] of Object.entries(skills)) {
    mkdirSync(join(catalog, "skills", name), { recursive: true });
    writeFileSync(join(catalog, "skills", name, "SKILL.md"), text);
  }
  mkdirSync(join(catalog, "skills", "ffx", "references"));
  writeFileSync(join(catalog, "skills", "ffx", "references", "kodeki.md"), "kodeki");
  mkdirSync(join(catalog, "skills", "pusty"));
  writeFileSync(join(root, "subcategories.json"), JSON.stringify({ video: [{ key: "video-kodowanie", tool: "DanacoVideoEncoding", description: "Kodowanie i transkodowanie.", programs: ["ffx", "nieobecny"] }, { key: "video-pusta", tool: "DanacoVideoEmpty", description: "Bez programów.", programs: ["nieobecny"] }], code: "błędny wpis" }));
  return catalog;
}

interface ProgramsHarness extends TestHarness {
  root: string;
  catalog: string;
  call(tool: string, input: Record<string, unknown>): Promise<ResultEvent>;
  close(): Promise<void>;
}

/** Harness programu z katalogiem próbnym; `env` nadpisuje ustawienia, `options` trafia do rdzenia. */
function programsHarness(env: EnvSource = {}, options: HarnessOptions = {}): ProgramsHarness {
  const root = mkdtempSync(join(process.env["TMPDIR"] ?? tmpdir(), "danaco-native-programs-"));
  const catalog = makeCatalog(root);
  const base: EnvSource = { DANACO_CATALOG: catalog, DANACO_PROGRAMS_MODE: "local", DANACO_TOOLS_PROGRAMS_SUBCATEGORIES_FILE: join(root, "subcategories.json"), DANACO_TOOLS_PROGRAMS_RUN_LOGIN: "0", ...env };
  const harness = createHarness(tools, { program: "programs", ...options, env: base });
  return {
    ...harness,
    root,
    catalog,
    async call(tool, input) {
      const receipt = harness.executor.submit(tool, input);
      if (!receipt.accepted || receipt.id === null) throw new Error(receipt.text);
      return harness.channel.result(receipt.id);
    },
    async close() {
      await harness.executor.shutdown();
      harness.cleanup();
      rmSync(root, { recursive: true, force: true });
    },
  };
}

/** Zapisuje plik wykonywalny w katalogu próbnym; służy za zamiennik ssh i rsync w testach trybu zdalnego. */
function executable(directory: string, name: string, script: string): string {
  mkdirSync(directory, { recursive: true });
  const path = join(directory, name);
  writeFileSync(path, script);
  chmodSync(path, 0o755);
  return path;
}

export { makeCatalog, programsHarness, executable };
export type { ProgramsHarness };
