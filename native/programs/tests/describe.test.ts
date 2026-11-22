// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterAll, beforeAll, expect, test } from "bun:test";
import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { programsHarness } from "./helpers.ts";
import type { ProgramsHarness } from "./helpers.ts";

let harness: ProgramsHarness;

beforeAll(() => {
  harness = programsHarness();
});

afterAll(() => harness.close());

function marks(): Record<string, { etag: string }> {
  return JSON.parse(readFileSync(join(harness.sessionDir, "native", "programs", "cards.json"), "utf8")) as Record<string, { etag: string }>;
}

test("ProgramsDescribe zaczyna od karty skróconej, potem spis sekcji, reszta karty i skill", async () => {
  const event = await harness.call("ProgramsDescribe", { name: "ffx", max_chars: 5000 });
  const lines = event.text.split("\n");
  expect(lines[0]).toMatch(/^ffx \[video\] 9\.1 \/opt\/bin\/ffx etag=[0-9a-f]{8}$/);
  expect(lines.slice(1, 5)).toEqual(["Wywołanie (przykład): ffx -i wejście.mov wyjście.mkv", "Pułapki:", "- Bez -y pyta o nadpisanie.", "- Render liczy na CPU."]);
  expect(lines[5]).toBe("Skill " + join(harness.catalog, "skills", "ffx", "SKILL.md") + " (183 zn.) sekcje: Kodowanie AV1 | Napisy");
  expect(event.text).toContain("\n\nDo czego: kodowanie wideo.\nKiedy używać: kodowanie av1.\nKiedy nie używać: zrzut ekranu strony — shot.\nTest działania: ffx -version.\nPowiązane programy: shot.\n--- SKILL ffx ---\n# ffx");
  expect(event.text).not.toContain("Pełna instrukcja");
  expect(event.text).not.toContain("description:");
  expect(event.text).toEndWith("Materiały dodatkowe (" + join(harness.catalog, "skills", "ffx", "references") + "): kodeki.md");
  expect(marks()["ffx"]?.etag).toBe(lines[0]?.slice(-8) ?? "");
});

test("domyślny limit 1000 znaków zachowuje kartę skróconą i podaje plik pełnego wyniku", async () => {
  writeFileSync(join(harness.catalog, "skills", "gitx", "SKILL.md"), "# gitx\n\n" + "Długi akapit skilla. ".repeat(200));
  const event = await harness.call("ProgramsDescribe", { name: "gitx" });
  expect(event.text.split("\n")[0]).toStartWith("gitx [code] /opt/bin/gitx etag=");
  expect(event.text).toContain("Wywołanie: gitx --help");
  expect(event.omitted).toBeGreaterThan(0);
  expect(event.text).toContain("pełny wynik: " + join(harness.sessionDir, "native", "results"));
  expect(readFileSync(event.resultPath, "utf8")).toContain("Opis bez etykiet programu gitx.");
});

test("wrapper, karta opcjonalna, sam skill i include_skill=false", async () => {
  const wrapper = await harness.call("ProgramsDescribe", { name: "ffx9", include_skill: false });
  expect(wrapper.text.split("\n")[0]).toBe("„ffx9” to wrapper programu ffx.");
  expect(wrapper.text).not.toContain("--- SKILL");
  expect(wrapper.text).not.toContain("Skill /");
  const optional = await harness.call("ProgramsDescribe", { name: "cat" });
  expect(optional.text.split("\n")[0]).toStartWith("cat [video] [karta opcjonalna] /opt/bin/cat etag=");
  const skill = await harness.call("ProgramsDescribe", { name: "poradnik" });
  expect(skill.text).toMatch(/^poradnik \[skill\] etag=[0-9a-f]{8}\nSkill .*SKILL\.md \(23 zn\.\) sekcje: Zasady\n\n--- SKILL poradnik ---\n## Zasady\n\nPisz krótko\.$/);
});

test("names: karty skrócone wszystkich programów przed szczegółami; nieznana nazwa nie psuje wyniku", async () => {
  const event = await harness.call("ProgramsDescribe", { names: ["shot", "kompilator", "szot"], max_chars: 4000 });
  expect(event.isError).toBe(false);
  const text = event.text;
  expect(text.indexOf("kompilator [code]")).toBeLessThan(text.indexOf("# shot\nDo czego: opis programu shot."));
  expect(text).toContain("Nie znam „szot”. Podobne: shot.");
  expect(Object.keys(marks())).toContain("kompilator");
  expect(Object.keys(marks())).not.toContain("szot");
});

test("section i query zwracają fragmenty skilla albo karty", async () => {
  const section = await harness.call("ProgramsDescribe", { name: "ffx", section: "napisy" });
  expect(section.text).toBe("ffx › Napisy\n## Napisy\n\nNapisy SRT dodaje filtr subtitles.");
  const card = await harness.call("ProgramsDescribe", { name: "ffx", section: "Pułapki" });
  expect(card.text).toBe("ffx › Pułapki\nPułapki:\n- Bez -y pyta o nadpisanie.\n- Render liczy na CPU.");
  const query = await harness.call("ProgramsDescribe", { name: "ffx", query: "libsvtav1 crf" });
  expect(query.text).toStartWith("ffx › Kodowanie AV1\n## Kodowanie AV1");
  expect(query.text).toContain("## to nie jest nagłówek");
  const missing = await harness.call("ProgramsDescribe", { name: "ffx", section: "nie ma" });
  expect(missing.isError).toBe(true);
  expect(missing.text).toStartWith("ffx: brak sekcji „nie ma”. Sekcje: Kodowanie AV1 | Napisy | Do czego");
  const nothing = await harness.call("ProgramsDescribe", { name: "ffx", query: "zupełnie-nic" });
  expect(nothing.text).toStartWith("ffx: brak fragmentów pasujących do „zupełnie-nic”.");
});

test("unchanged_since potwierdza brak zmian bez treści", async () => {
  const first = await harness.call("ProgramsDescribe", { name: "shot" });
  const etag = /etag=([0-9a-f]{8})/.exec(first.text)?.[1] ?? "";
  const same = await harness.call("ProgramsDescribe", { name: "shot", unchanged_since: etag });
  expect(same.text).toBe("= shot bez zmian etag=" + etag);
  const other = await harness.call("ProgramsDescribe", { name: "shot", unchanged_since: "00000000" });
  expect(other.text).toStartWith("shot [video] /opt/bin/shot etag=" + etag);
});

test("nieznana nazwa i brak nazwy", async () => {
  const unknown = await harness.call("ProgramsDescribe", { name: "kompilatory" });
  expect(unknown.isError).toBe(true);
  expect(unknown.text).toBe("Nie znam „kompilatory”. Podobne: kompilator.");
  expect((await harness.call("ProgramsDescribe", { name: "qqqqqqqqqqqq" })).text).toBe("Nie znam „qqqqqqqqqqqq”. Podobne: brak.");
  expect((await harness.call("ProgramsDescribe", {})).text).toBe("ERR invalid_argument: Brak nazwy programu. Podaj name albo names.");
});

test("skill maszyny spoza przydziału nie jest zwracany", async () => {
  const file = join(harness.root, "przydzial.json");
  writeFileSync(file, JSON.stringify({ all: true, vms: { zones: ["linux"] } }));
  const limited = programsHarness({ DANACO_CATALOG: harness.catalog, DANACO_ASSIGNMENT: file });
  try {
    expect((await limited.call("ProgramsDescribe", { name: "vm-windows" })).isError).toBe(true);
    expect((await limited.call("ProgramsDescribe", { name: "vm-linux" })).text).toStartWith("vm-linux [skill] etag=");
  } finally {
    await limited.close();
  }
});
