// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { chmodSync, mkdirSync, readFileSync, readdirSync, readlinkSync, rmSync, rmdirSync, statSync, symlinkSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { connectTurnSignal } from "../index.ts";
import { createWorkspaceHarness, existsSync, planOf, pointOf, settled } from "./support.ts";
import type { WorkspaceHarness } from "./support.ts";

const TOOL = "SessionCheckpoint";
let harness: WorkspaceHarness;

afterEach(async () => {
  await harness.dispose();
});

/** Podgląd i wykonanie przywrócenia; zwraca tekst wyniku wykonania. */
async function restoreTo(id: string, extra: Record<string, unknown> = {}): Promise<string> {
  const preview = await harness.call(TOOL, { action: "restore", checkpoint_id: id, ...extra });
  const applied = await harness.call(TOOL, { action: "restore", plan_id: planOf(preview.text), ...(preview.text.includes("ALARM") ? { confirm_external: true } : {}) });
  return applied.text;
}

test("punkt automatyczny powstaje po każdej turze, a stan początkowy przed pierwszą", async () => {
  harness = createWorkspaceHarness();
  harness.put(0, "a.txt", "alfa\n");
  harness.put(0, "b.txt", "beta\n");
  const listeners: Array<(turn: { number: number }) => void> = [];
  const ids: Array<string | null> = [];
  const executor = {
    submit: (name: string, input: unknown, options?: { role?: "operator"; delivery?: "all" | "error" | "none" }) => {
      harness.clock.advance(1000);
      const receipt = harness.executor.submit(name, input, options);
      ids.push(receipt.id);
      return receipt;
    },
  };
  const disconnect = connectTurnSignal({ onTurnEnd: (listener) => (listeners.push(listener), () => void listeners.pop()) }, executor);
  expect((await settled(harness, ids[0] ?? null)).role).toBe("operator");
  harness.put(0, "a.txt", "alfa zmieniona\n");
  harness.put(0, "c.txt", "gamma\n");
  listeners[0]?.({ number: 1 });
  await settled(harness, ids[1] ?? null);
  rmSync(join(harness.roots[0] as string, "b.txt"));
  listeners[0]?.({ number: 2 });
  await settled(harness, ids[2] ?? null);
  disconnect();
  expect(listeners).toHaveLength(0);
  expect(harness.channel.of("result")).toHaveLength(0);
  const list = await harness.call(TOOL, { action: "list" });
  const lines = list.text.split("\n");
  expect(lines[0]).toStartWith("punktów 2: auto 2 | przypięte 0 | magazyn ");
  expect(lines[0]).toEndWith("| tryb turn");
  expect(lines[1]).toMatch(/^cp-2 tura 2 auto \d{4}-\d\d-\d\d \d\d:\d\d plików 3 \d+ B „tura 2”$/);
  expect(lines[2]).toMatch(/^cp-1 tura 1 auto .* plików 2 \d+ B „tura 1”$/);
  const show = await harness.call(TOOL, { action: "show", checkpoint_id: "cp-2" });
  expect(show.text).toContain("M " + join(harness.roots[0] as string, "a.txt"));
  expect(show.text).toContain("D " + join(harness.roots[0] as string, "b.txt"));
  expect(show.text).toContain("A " + join(harness.roots[0] as string, "c.txt"));
  const base = await harness.call(TOOL, { action: "show", checkpoint_id: "cp-0" });
  expect(base.text.split("\n")[0]).toMatch(/^cp-0 tura 0 początkowy .* „stan początkowy” \[przypięty\]$/);
});

test("przywrócenie odtwarza treść, pliki utworzone i usunięte oraz prawa i jest odwracalne", async () => {
  harness = createWorkspaceHarness();
  harness.put(0, "src/app.ts", "export const a = 1;\n");
  harness.put(0, "bin/run", "#!/bin/sh\necho ok\n", 0o755);
  harness.put(0, "docs/old.md", "stary\n");
  harness.put(0, "keep.txt", "bez zmian\n");
  const created = await harness.call(TOOL, { action: "create", label: "przed zmianą" });
  expect(created.text.split("\n")[0]).toMatch(/^cp-1 tura 1 ręczny .* „przed zmianą”: zmienione 0, utworzone 0, usunięte 0 \| od poprzedniego 0 \| magazyn \+0 B$/);
  const before = harness.snapshot();

  harness.put(0, "src/app.ts", "export const a = 2;\nexport const b = 3;\n");
  chmodSync(join(harness.roots[0] as string, "bin/run"), 0o644);
  rmSync(join(harness.roots[0] as string, "docs"), { recursive: true });
  harness.put(0, "new/deep/file.txt", "nowy\n");
  const changed = harness.snapshot();
  expect(changed).not.toEqual(before);

  const preview = await harness.call(TOOL, { action: "restore", checkpoint_id: "cp-1", max_chars: 4000 });
  const lines = preview.text.split("\n");
  expect(lines[0]).toStartWith("!!! ALARM: plików zmienionych po punkcie poza narzędziami sesji: 4");
  expect(lines[1]).toMatch(/^plan-1 przywrócenie cp-1 \(tura 1, „przed zmianą”\): zmienione 1, utworzone 1, usunięte 1, prawa 1$/);
  expect(lines[2]).toBe("wykonanie: SessionCheckpoint action=restore plan_id=plan-1 confirm_external=true");
  expect(preview.text).toContain("M " + join(harness.roots[0] as string, "src/app.ts"));
  expect(preview.text).toContain("A " + join(harness.roots[0] as string, "docs/old.md"));
  expect(preview.text).toContain("D " + join(harness.roots[0] as string, "new/deep/file.txt"));
  expect(preview.text).toContain("P " + join(harness.roots[0] as string, "bin/run"));
  expect(harness.snapshot()).toEqual(changed);

  const refused = await harness.call(TOOL, { action: "restore", plan_id: "plan-1" });
  expect(refused.isError).toBe(true);
  expect(refused.text).toStartWith("ERR external_changes");
  expect(harness.snapshot()).toEqual(changed);

  const applied = await harness.call(TOOL, { action: "restore", plan_id: "plan-1", confirm_external: true });
  expect(applied.isError).toBe(false);
  expect(applied.text.split("\n")[0]).toBe("przywrócono cp-1: zmienione 1, utworzone 1, usunięte 1, prawa 1 | zgodność pełna");
  expect(applied.text).toContain("cofnięcie: SessionCheckpoint action=restore checkpoint_id=cp-2 (punkt bezpieczeństwa)");
  expect(harness.snapshot()).toEqual(before);
  expect(statSync(join(harness.roots[0] as string, "bin/run")).mode & 0o777).toBe(0o755);
  expect(existsSync(join(harness.roots[0] as string, "new"))).toBe(false);

  const reused = await harness.call(TOOL, { action: "restore", plan_id: "plan-1", confirm_external: true });
  expect(reused.text).toStartWith("ERR plan_used");

  expect(await restoreTo("cp-2")).toContain("przywrócono cp-2: zmienione 1, utworzone 1, usunięte 1, prawa 1 | zgodność pełna");
  expect(harness.snapshot()).toEqual(changed);
});

test("plan traci ważność po zmianie pliku, a stan zgodny nie tworzy planu", async () => {
  harness = createWorkspaceHarness();
  const path = harness.put(0, "a.txt", "jeden\n");
  await harness.call(TOOL, { action: "create" });
  const same = await harness.call(TOOL, { action: "restore", checkpoint_id: "cp-1" });
  expect(same.text).toBe("bez zmian: stan bieżący jest zgodny z cp-1");
  writeFileSync(path, "dwa\n");
  const preview = await harness.call(TOOL, { action: "restore", checkpoint_id: "cp-1" });
  writeFileSync(path, "trzy\n");
  const stale = await harness.call(TOOL, { action: "restore", plan_id: planOf(preview.text), confirm_external: true });
  expect(stale.text).toStartWith("ERR plan_stale");
  expect(stale.text).toContain(path);
  expect(readFileSync(path, "utf8")).toBe("trzy\n");
});

test("zmiana wykonana narzędziem sesji nie budzi alarmu, zmiana z zewnątrz jest oznaczona w punkcie", async () => {
  harness = createWorkspaceHarness();
  const inside = harness.put(0, "inside.txt", "a\n");
  const outside = harness.put(0, "outside.txt", "a\n");
  await harness.call(TOOL, { action: "create" });
  harness.clock.advance(1000);
  harness.safety().changes.begin({ summary: "zmiana narzędziem", tool: "Edit" }).write(inside, "b\n").commit();
  writeFileSync(outside, "b\n");
  const second = await harness.call(TOOL, { action: "create", label: "po zmianach" });
  expect(second.text).toContain("zmienione poza narzędziami sesji 1: " + outside);
  expect(second.text).not.toContain(inside + ",");
  const preview = await harness.call(TOOL, { action: "restore", checkpoint_id: "cp-1", paths: [inside] });
  expect(preview.text).not.toContain("ALARM");
  expect(preview.text.split("\n")[1]).toBe("wykonanie: SessionCheckpoint action=restore plan_id=plan-1");
  const applied = await harness.call(TOOL, { action: "restore", plan_id: "plan-1" });
  expect(applied.text).toContain("zgodność pełna");
  expect(readFileSync(inside, "utf8")).toBe("a\n");
  expect(readFileSync(outside, "utf8")).toBe("b\n");
  const alarm = await harness.call(TOOL, { action: "restore", checkpoint_id: "cp-1" });
  expect(alarm.text).toContain("! M " + outside);
});

test("punkt obejmuje wiele korzeni, a przywrócenie można zawęzić do wybranych plików", async () => {
  harness = createWorkspaceHarness({ rootCount: 2 });
  const first = harness.put(0, "one.txt", "1\n");
  const second = harness.put(1, "lib/two.txt", "2\n");
  await harness.call(TOOL, { action: "create", label: "dwa korzenie" });
  writeFileSync(first, "1 zmienione\n");
  writeFileSync(second, "2 zmienione\n");
  const extra = harness.put(1, "lib/extra.txt", "nowy\n");
  const diff = await harness.call(TOOL, { action: "diff", checkpoint_id: "cp-1" });
  expect(diff.text.split("\n")[0]).toBe("cp-1 → stan bieżący: zmienione 2, utworzone 1, usunięte 0");
  expect(diff.text.split("\n").slice(1).sort()).toEqual(["M +1 −1 " + first, "A +1 −0 " + extra, "M +1 −1 " + second].sort());
  expect(await restoreTo("cp-1", { paths: [join(harness.roots[1] as string, "lib")] })).toContain("zmienione 1, utworzone 0, usunięte 1 | zgodność pełna");
  expect(readFileSync(second, "utf8")).toBe("2\n");
  expect(existsSync(extra)).toBe(false);
  expect(readFileSync(first, "utf8")).toBe("1 zmienione\n");
  expect(await restoreTo("cp-1")).toContain("zmienione 1, utworzone 0, usunięte 0 | zgodność pełna");
  expect(readFileSync(first, "utf8")).toBe("1\n");
  const points = await harness.call(TOOL, { action: "show", checkpoint_id: "cp-1" });
  expect(points.text).toContain("korzenie: " + [...harness.roots].sort().join(", "));
});

test("limit liczby usuwa najstarsze punkty automatyczne, ręczne i przypięte zostają", async () => {
  harness = createWorkspaceHarness({ env: { DANACO_TOOLS_SESSION_CHECKPOINT_MAX_POINTS: "4" } });
  const path = harness.put(0, "a.txt", "0\n");
  await harness.call(TOOL, { action: "create", label: "ręczny" });
  for (let turn = 1; turn <= 5; turn += 1) {
    writeFileSync(path, String(turn) + " " + "x".repeat(turn) + "\n");
    const event = await harness.operator(TOOL, { action: "create", automatic: true, turn });
    if (turn === 1) await harness.call(TOOL, { action: "pin", checkpoint_id: pointOf(event.text) });
    if (turn === 4) expect(event.text).toContain("usunięto najstarsze punkty automatyczne: cp-3");
    if (turn === 5) expect(event.text).toContain("usunięto najstarsze punkty automatyczne: cp-4");
  }
  const list = await harness.call(TOOL, { action: "list" });
  expect(list.text.split("\n").slice(1).map(pointOf)).toEqual(["cp-6", "cp-5", "cp-2", "cp-1"]);
  expect(list.text).toContain("cp-2 tura 1 auto");
  expect(list.text).toContain("[przypięty]");
  const gone = await harness.call(TOOL, { action: "show", checkpoint_id: "cp-3" });
  expect(gone.text).toStartWith("ERR not_found");
});

test("limit rozmiaru usuwa treść najstarszych punktów automatycznych z magazynu", async () => {
  harness = createWorkspaceHarness({ env: { DANACO_TOOLS_SESSION_CHECKPOINT_MAX_SIZE_MB: "0.003" } });
  const path = harness.put(0, "a.bin", "0".repeat(1000));
  for (let turn = 1; turn <= 4; turn += 1) {
    writeFileSync(path, String(turn).repeat(1000));
    await harness.operator(TOOL, { action: "create", automatic: true, turn });
  }
  const list = await harness.call(TOOL, { action: "list" });
  expect(list.text.split("\n")[0]).toContain("magazyn 2.9 kB z 3.1 kB");
  expect(list.text.split("\n").slice(1).map(pointOf)).toEqual(["cp-4", "cp-3"]);
  expect(await restoreTo("cp-3")).toContain("zgodność pełna");
  expect(readFileSync(path, "utf8")).toBe("3".repeat(1000));
});

test("punkt automatyczny i zmiana ustawień wymagają roli Operatora, tryb steruje tworzeniem", async () => {
  harness = createWorkspaceHarness({ env: { DANACO_TOOLS_SESSION_CHECKPOINT_MODE: "manual" } });
  harness.put(0, "a.txt", "a\n");
  const forged = await harness.call(TOOL, { action: "create", automatic: true, turn: 1 });
  expect(forged.text).toStartWith("ERR operator_required");
  const denied = await harness.call(TOOL, { action: "settings", mode: "turn" });
  expect(denied.text).toStartWith("ERR operator_required");
  const shown = await harness.call(TOOL, { action: "settings" });
  expect(shown.text.split("\n")[0]).toBe("tryb manual (zmienna; turn | manual | off) | limit punktów 100 | limit magazynu 2048.0 MB | plik do 16.0 MB | plików do 50000");
  expect(shown.text).toContain("korzenie: " + (harness.roots[0] as string));

  harness.clock.advance(1000);
  const skipped = harness.executor.submit(TOOL, { action: "create", automatic: true, turn: 1 }, { role: "operator" });
  expect((await settled(harness, skipped.id)).delivered).toBe(false);
  expect((await harness.call(TOOL, { action: "list" })).text).toStartWith("punktów 0 |");
  expect((await harness.call(TOOL, { action: "create" })).text).toStartWith("cp-1 tura 1 ręczny");

  const switched = await harness.operator(TOOL, { action: "settings", mode: "off", max_points: 7, max_size_mb: 5 });
  expect(switched.text.split("\n")[0]).toStartWith("tryb off (przełącznik; turn | manual | off) | limit punktów 7 | limit magazynu 5.0 MB");
  const off = await harness.call(TOOL, { action: "create" });
  expect(off.text).toStartWith("ERR checkpoint_disabled");
  await harness.operator(TOOL, { action: "settings", mode: "turn" });
  expect((await harness.operator(TOOL, { action: "create", automatic: true, turn: 1 })).text).toStartWith("cp-2 tura 1 auto");
});

test("diff między punktami podaje zestawienie, pliki i różnice treści", async () => {
  harness = createWorkspaceHarness();
  const path = harness.put(0, "a.txt", "pierwszy\ndrugi\n");
  harness.put(0, "blob.bin", "a\u0000b");
  await harness.call(TOOL, { action: "create" });
  writeFileSync(path, "pierwszy\ntrzeci\n");
  harness.put(0, "blob.bin", "a\u0000c");
  await harness.call(TOOL, { action: "create" });
  const plain = await harness.call(TOOL, { action: "diff", checkpoint_id: "cp-1", against: "cp-2" });
  expect(plain.text.split("\n")).toEqual(["cp-1 → cp-2: zmienione 2, utworzone 0, usunięte 0", "M +1 −1 " + path, "M " + join(harness.roots[0] as string, "blob.bin")]);
  const patch = await harness.call(TOOL, { action: "diff", checkpoint_id: "cp-2", against: "cp-1", paths: [path], patch: true, max_chars: 5000 });
  expect(patch.text).toContain("-trzeci");
  expect(patch.text).toContain("+drugi");
  expect(patch.text).not.toContain("blob.bin");
});

test("pin, label i remove w dwóch krokach; punkt przypięty i stan początkowy są chronione", async () => {
  harness = createWorkspaceHarness();
  const path = harness.put(0, "a.txt", "a\n");
  await harness.call(TOOL, { action: "create", pinned: true });
  writeFileSync(path, "b\n");
  await harness.call(TOOL, { action: "create" });
  expect((await harness.call(TOOL, { action: "label", checkpoint_id: "cp-2", label: "nowa nazwa" })).text).toContain("„nowa nazwa”");
  expect((await harness.call(TOOL, { action: "remove", checkpoint_ids: ["cp-1"] })).text).toStartWith("ERR pinned");
  expect((await harness.call(TOOL, { action: "remove", checkpoint_ids: ["cp-0"] })).text).toStartWith("ERR invalid_argument");
  expect((await harness.call(TOOL, { action: "remove" })).text).toStartWith("ERR invalid_argument");
  expect((await harness.call(TOOL, { action: "pin", checkpoint_id: "cp-0" })).text).toStartWith("ERR invalid_argument");
  expect((await harness.call(TOOL, { action: "pin", checkpoint_id: "cp-1", pinned: false })).text).not.toContain("[przypięty]");
  const preview = await harness.call(TOOL, { action: "remove", checkpoint_ids: ["cp-1", "cp-2"] });
  expect(preview.text.split("\n")[0]).toBe("plan-1 usunięcie punktów: 2 (usunięcia nie da się cofnąć narzędziem)");
  expect((await harness.call(TOOL, { action: "list" })).text).toStartWith("punktów 2:");
  const removed = await harness.call(TOOL, { action: "remove", plan_id: "plan-1" });
  expect(removed.text).toMatch(/^usunięto cp-1, cp-2 \| magazyn 2 B$/);
  expect((await harness.call(TOOL, {})).text).toStartWith("punktów 0 |");
});

test("plik chroniony i plik ponad limit rozmiaru nie trafiają do magazynu", async () => {
  harness = createWorkspaceHarness({ env: { DANACO_TOOLS_SESSION_CHECKPOINT_FILE_MAX_MB: "0.0001", DANACO_TOOLS_SESSION_CHECKPOINT_EXCLUDE: "skip" } });
  harness.put(0, ".env", "KLUCZ=1\n");
  harness.put(0, "skip/x.txt", "pomijany\n");
  harness.put(0, ".git/config", "repo\n");
  const large = harness.put(0, "large.txt", "d".repeat(500));
  const small = harness.put(0, "small.txt", "m\n");
  const created = await harness.call(TOOL, { action: "create" });
  expect(created.text).toContain("pominięte: chronione 1, ponad limit rozmiaru 1");
  writeFileSync(large, "e".repeat(600));
  writeFileSync(small, "n\n");
  harness.put(0, ".env", "KLUCZ=2\n");
  harness.put(0, "skip/x.txt", "inny\n");
  const preview = await harness.call(TOOL, { action: "restore", checkpoint_id: "cp-1" });
  expect(preview.text).toContain("zmienione 1, utworzone 0, usunięte 0, nieodtwarzalne 1");
  expect(preview.text).toContain("? " + large + " — treść poza magazynem (plik ponad limit rozmiaru)");
  expect(preview.text).not.toContain(".env");
  const applied = await harness.call(TOOL, { action: "restore", plan_id: planOf(preview.text), confirm_external: true });
  expect(applied.text).toContain("nieodtwarzalne 1 | zgodność plików objętych punktem pełna | poza punktem (stan nieodtwarzany): wykluczone nazwy 1 (");
  expect(applied.text.split("\n")[0]).toEndWith("), chronione 1");
  expect(readFileSync(small, "utf8")).toBe("m\n");
  expect(readFileSync(large, "utf8")).toBe("e".repeat(600));
  expect(readFileSync(join(harness.roots[0] as string, ".env"), "utf8")).toBe("KLUCZ=2\n");
});

test("dowiązanie symboliczne i zmiana rodzaju wpisu są odtwarzane", async () => {
  harness = createWorkspaceHarness();
  const root = harness.roots[0] as string;
  harness.put(0, "target.txt", "cel\n");
  symlinkSync("target.txt", join(root, "link"));
  harness.put(0, "plain", "plik\n");
  await harness.call(TOOL, { action: "create" });
  rmSync(join(root, "link"));
  writeFileSync(join(root, "link"), "teraz plik\n");
  rmSync(join(root, "plain"));
  symlinkSync("target.txt", join(root, "plain"));
  expect(await restoreTo("cp-1")).toContain("zgodność pełna");
  expect(readlinkSync(join(root, "link"))).toBe("target.txt");
  expect(readFileSync(join(root, "plain"), "utf8")).toBe("plik\n");
  expect(statSync(join(root, "target.txt")).isFile()).toBe(true);
});

test("korzeń ponad limit liczby plików nie tworzy punktu", async () => {
  harness = createWorkspaceHarness({ env: { DANACO_TOOLS_SESSION_CHECKPOINT_MAX_FILES: "2" } });
  for (const name of ["a", "b", "c"]) harness.put(0, name + ".txt", name);
  const refused = await harness.call(TOOL, { action: "create" });
  expect(refused.text).toStartWith("ERR too_many_files");
  expect((await harness.call(TOOL, { action: "show" })).text).toStartWith("ERR not_found");
});

test("przywrócenie odtwarza puste katalogi i zgłasza stan poza punktem zamiast zgodności pełnej", async () => {
  harness = createWorkspaceHarness();
  const root = harness.roots[0] as string;
  harness.put(0, "src/a.ts", "a1\n");
  harness.put(0, "build/gen.ts", "g1\n");
  harness.put(0, "src/target/x.ts", "x1\n");
  mkdirSync(join(root, "emptydir"));
  await harness.operator(TOOL, { action: "create", automatic: true, turn: 0 });
  const created = await harness.call(TOOL, { action: "create", label: "p1" });
  expect(created.text).toContain("pominięte: chronione 0, ponad limit rozmiaru 0, wykluczone nazwy 2");
  harness.put(0, "src/a.ts", "a2\n");
  harness.put(0, "build/gen.ts", "g2\n");
  harness.put(0, "src/target/x.ts", "x2\n");
  rmdirSync(join(root, "emptydir"));
  mkdirSync(join(root, "newempty/deep"), { recursive: true });

  const preview = await harness.call(TOOL, { action: "restore", checkpoint_id: "cp-1", max_chars: 4000 });
  const outside = "poza punktem (stan nieodtwarzany): wykluczone nazwy 2 (" + join(root, "build") + ", " + join(root, "src/target") + ")";
  expect(preview.text).toContain("zmienione 1, utworzone 0, usunięte 0, puste katalogi: utworzone 1, usunięte 1");
  expect(preview.text.split("\n")).toContain(outside);
  expect(preview.text.split("\n")).toContain("A " + join(root, "emptydir") + "/ (pusty katalog)");
  expect(preview.text.split("\n")).toContain("D " + join(root, "newempty/deep") + "/ (pusty katalog)");
  const applied = await harness.call(TOOL, { action: "restore", plan_id: planOf(preview.text), confirm_external: true });
  expect(applied.text.split("\n")[0]).toBe("przywrócono cp-1: zmienione 1, utworzone 0, usunięte 0, puste katalogi: utworzone 1, usunięte 1 | zgodność plików objętych punktem pełna | " + outside);
  expect(applied.text).not.toContain("| zgodność pełna");
  expect(readFileSync(join(root, "src/a.ts"), "utf8")).toBe("a1\n");
  expect(readFileSync(join(root, "build/gen.ts"), "utf8")).toBe("g2\n");
  expect(statSync(join(root, "emptydir")).isDirectory()).toBe(true);
  expect(readdirSync(join(root, "emptydir"))).toEqual([]);
  expect(existsSync(join(root, "newempty"))).toBe(false);

  expect(await restoreTo("cp-2")).toContain("puste katalogi: utworzone 1, usunięte 1 | zgodność plików objętych punktem pełna");
  expect(existsSync(join(root, "emptydir"))).toBe(false);
  expect(readdirSync(join(root, "newempty/deep"))).toEqual([]);
  expect(readFileSync(join(root, "src/a.ts"), "utf8")).toBe("a2\n");
});
