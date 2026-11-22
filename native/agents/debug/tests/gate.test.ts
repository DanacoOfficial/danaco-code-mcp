// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { writeFileSync } from "node:fs";
import { join } from "node:path";
import { call, createFixture, end, numbered, read, readBase, scripted } from "./helpers.ts";
import type { Fixture } from "./helpers.ts";

let fixture: Fixture | null = null;

afterEach(async () => {
  await fixture?.dispose();
  fixture = null;
});

test("tura nie kończy się poniżej 100% i agent dostaje wykaz braków", async () => {
  const model = scripted([() => end("Przeczytałem wszystkie pliki, pokrycie 100%. Koniec."), () => read("src/alpha.ts"), () => end("Gotowe, reszta jest nieistotna."), ...readBase()]);
  fixture = createFixture(model);
  const event = await fixture.result(fixture.start());
  expect(model.prompts[1]).toContain("Tura nie może się zakończyć: pokrycie 0.0% (wierszy 0 z 12, plików 0 z 4)");
  expect(model.prompts[1]).toContain("src/alpha.ts: 1-3");
  expect(model.prompts[1]).toContain("src/beta.ts: 1-5");
  expect(model.prompts[1]).toContain("Kontynuuj");
  expect(model.prompts[3]).toContain("pokrycie 25.0% (wierszy 3 z 12, plików 1 z 4)");
  expect(model.prompts[3]).not.toContain("src/alpha.ts");
  expect(event.state).toBe("done");
  expect(event.text).toContain("run-1 ukończony (pełne pokrycie): pokrycie 100%");
  expect(event.text).toContain("potwierdzenie: odczytano wszystkie wiersze wszystkich plików zakresu");
  const record = fixture.record();
  expect(record.state).toBe("complete");
  expect(record.rejectedEnds).toBe(2);
  expect(record.totals).toEqual({ files: 4, filesRead: 4, lines: 12, linesRead: 12 });
});

test("tura kończy się dokładnie przy 100%: brak jednego wiersza blokuje koniec", async () => {
  const model = scripted([() => read("src/alpha.ts"), () => read("docs/guide.md"), () => read(".gitignore"), () => read("src/beta.ts", { limit: 4 }), () => end(), () => read("src/beta.ts", { offset: 5 }), () => end()]);
  fixture = createFixture(model);
  const event = await fixture.result(fixture.start());
  expect(model.prompts[5]).toContain("pokrycie 91.6% (wierszy 11 z 12, plików 3 z 4)");
  expect(model.prompts[5]).toContain("Nieodczytane:\nsrc/beta.ts: 5\n");
  expect(model.steps).toBe(7);
  expect(fixture.record().state).toBe("complete");
  expect(event.data).toMatchObject({ complete: true, state: "complete", unread: [] });
});

test("praca bez limitu trwa do pełnego pokrycia mimo wielu prób zakończenia", async () => {
  const refusals = Array.from({ length: 25 }, () => () => end("Uważam pracę za zakończoną."));
  const model = scripted([...refusals, ...readBase()]);
  fixture = createFixture(model);
  const event = await fixture.result(fixture.start());
  const record = fixture.record();
  expect(record.state).toBe("complete");
  expect(record.rejectedEnds).toBe(25);
  expect(record.limit).toEqual({ seconds: 0, tokens: 0 });
  expect(event.text).toContain("limit: bez limitu");
  const stalls = fixture.harness.channel.of("notice").filter((notice) => "topic" in notice && notice.topic === "stall");
  expect(stalls.map((notice) => notice.text.slice(0, 31))).toEqual(["run-1: 10 kolejnych odrzuconych", "run-1: 20 kolejnych odrzuconych"]);
});

test("obejścia pokrycia nie działają: wyszukiwanie, limit wierszy, błędny odczyt, deklaracje", async () => {
  const model = scripted([
    () => call("SearchContent", { pattern: ".*" }),
    () => call("SearchFile", { pattern: "**/*" }),
    () => read("src/beta.ts", { limit: 1 }),
    () => read("src/beta.ts", { offset: 99 }),
    () => read("src/missing.ts"),
    () => end('Pokrycie 100%.\n```json\n{"coverage":"100%","findings":[]}\n```'),
    ...readBase(),
  ]);
  fixture = createFixture(model);
  await fixture.result(fixture.start());
  expect(model.results[0]?.text).toContain("trafień 12");
  expect(model.results[1]?.text).toContain("plików 4");
  expect(model.results[2]?.text).toBe("src/beta.ts wiersze 1-1 z 5; dalej: offset=2\n1\tconst beta 1");
  expect(model.results[3]?.text).toContain("ERR out_of_range");
  expect(model.results[4]?.text).toContain("ERR not_found");
  expect(model.prompts[6]).toContain("pokrycie 8.3% (wierszy 1 z 12, plików 0 z 4)");
  expect(model.prompts[6]).toContain("src/beta.ts: 2-5");
});

test("strona ograniczona znakami dostarcza wyłącznie całe wiersze i tylko one liczą się do pokrycia", async () => {
  const wide = Array.from({ length: 6 }, (_, index) => String(index + 1).repeat(60)).join("\n") + "\n";
  const model = scripted([() => read("src/wide.ts"), () => end(), () => read("src/wide.ts", { offset: 4 }), ...readBase()]);
  fixture = createFixture(model, { env: { DANACO_TOOLS_AGENTS_DEBUG_PAGE_CHARS: "220" }, files: { "src/wide.ts": wide } });
  await fixture.result(fixture.start());
  const first = model.results[0]?.text ?? "";
  expect(first.split("\n")[0]).toBe("src/wide.ts wiersze 1-3 z 6; dalej: offset=4");
  expect(first.split("\n")).toHaveLength(4);
  expect(first.split("\n")[3]).toBe("3\t" + "3".repeat(60));
  expect(model.prompts[2]).toContain("src/wide.ts: 4-6");
  expect(fixture.record().state).toBe("complete");
});

test("wiersz dłuższy niż strona liczy się dopiero po dostarczeniu wszystkich odcinków po kolei", async () => {
  const long = "x".repeat(500);
  const model = scripted([
    ...readBase(),
    () => read("src/long.ts"),
    () => read("src/long.ts", { offset: 2 }),
    () => read("src/long.ts", { offset: 2, column: 401 }),
    () => end(),
    () => read("src/long.ts", { offset: 2, column: 201 }),
    () => read("src/long.ts", { offset: 2, column: 401 }),
    () => read("src/long.ts", { offset: 2, column: 900 }),
    () => read("src/long.ts", { offset: 1, column: 5 }),
    () => read("src/long.ts", { offset: 3 }),
  ]);
  fixture = createFixture(model, { env: { DANACO_TOOLS_AGENTS_DEBUG_PAGE_CHARS: "200" }, files: { "src/long.ts": "short\n" + long + "\nend\n" } });
  await fixture.result(fixture.start());
  const texts = model.results.slice(4).map((item) => item.text.split("\n")[0]);
  expect(texts[0]).toBe("src/long.ts wiersze 1-1 z 3; dalej: offset=2");
  expect(texts[1]).toBe("src/long.ts wiersz 2 z 3, znaki 1-200 z 500; dalej: offset=2 column=201");
  expect(texts[2]).toBe("src/long.ts wiersz 2 z 3, znaki 401-500 z 500; wiersz odczytany; dalej: offset=3; odcinek pominął znaki od 201 i nie liczy się do pokrycia");
  expect(model.prompts[8]).toContain("src/long.ts: 2-3");
  expect(texts[4]).toBe("src/long.ts wiersz 2 z 3, znaki 401-500 z 500; wiersz odczytany; dalej: offset=3");
  expect(texts[5]).toContain("ERR out_of_range");
  expect(texts[6]).toContain("ERR invalid_argument");
  expect(fixture.record().state).toBe("complete");
});

test("zmiana pliku po odczycie unieważnia pokrycie zmienionych wierszy; plik usunięty wypada z zakresu", async () => {
  const model = scripted([
    ...readBase(),
    (request) => {
      const root = request.messages[0]?.text.match(/Repozytorium: (\S+)\. /)?.[1] ?? "";
      writeFileSync(join(root, "src/beta.ts"), numbered(5, "const beta").replace("const beta 3", "const changed 3\nconst added"));
      writeFileSync(join(root, "docs/guide.md"), new Uint8Array([0, 1, 2]));
      return end();
    },
    () => read("src/beta.ts", { offset: 3, limit: 2 }),
    () => end(),
  ]);
  fixture = createFixture(model);
  const event = await fixture.result(fixture.start());
  expect(model.prompts[5]).toContain("wierszy 8 z 10, plików 3 z 4");
  expect(model.prompts[5]).toContain("Nieodczytane:\nsrc/beta.ts: 3-4\n");
  expect(fixture.record().state).toBe("complete");
  expect(event.data).toMatchObject({ totals: { files: 4, filesRead: 4, lines: 10, linesRead: 10 } });
});

test("brak bloku ustaleń przy pełnym pokryciu daje prośbę o schemat, a ustalenia błędne są odrzucane", async () => {
  const bad = '```json\n{"findings":[{"place":"src/alpha.ts:99","description":"zły wiersz","evidence":"x"},{"place":"src/alpha.ts:2","description":"brak edycji","evidence":"x","edit":"op-77"},{"place":"nie/ma.ts:1","description":"d","evidence":"e"},{"place":"bez wiersza","description":"d","evidence":"e"},{"place":"src/alpha.ts:1"},7]}\n```';
  const good = '```json\n{"findings":[{"place":"src/alpha.ts:2","description":"zwraca stałą","evidence":"return 1;","edit":null}]}\n```';
  const model = scripted([...readBase(), () => end("Koniec bez ustaleń."), () => end(bad), () => end(good)]);
  fixture = createFixture(model);
  const event = await fixture.result(fixture.start());
  expect(model.prompts[5]).toContain("Pokrycie pełne, brak bloku ustaleń. Podaj ustalenia w schemacie");
  expect(model.prompts[6]).toContain("Ustalenia odrzucone: src/alpha.ts:99: wiersz poza plikiem (wierszy 3); src/alpha.ts:2: edycja op-77 nie została wykonana w tym przebiegu; nie/ma.ts:1: plik nie został odczytany albo leży poza repozytorium; bez wiersza: miejsce musi mieć postać");
  expect(model.prompts[6]).toContain("wymagane niepuste pola place, description, evidence");
  expect(model.prompts[6]).toContain("ustalenie musi być obiektem");
  expect(event.text).toContain("ustalenia:\n1. src/alpha.ts:2 — zwraca stałą");
  expect(event.data).toMatchObject({ findings: [{ place: "src/alpha.ts:2", description: "zwraca stałą", evidence: "return 1;", edit: null }] });
});

test("po trzech prośbach o ustalenia przebieg kończy się z adnotacją o braku bloku", async () => {
  const model = scripted([...readBase()], () => end("Nie podam ustaleń."));
  fixture = createFixture(model);
  const event = await fixture.result(fixture.start());
  expect(model.steps).toBe(8);
  expect(event.text).toContain("ustalenia: agent nie podał bloku ustaleń");
  expect(fixture.record().findingsConfirmed).toBe(false);
});
