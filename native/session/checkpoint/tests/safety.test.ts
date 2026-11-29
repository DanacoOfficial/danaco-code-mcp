// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { createHash } from "node:crypto";
import { mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { createWorkspaceHarness, existsSync, planOf } from "./support.ts";
import type { WorkspaceHarness } from "./support.ts";

const TOOL = "SessionCheckpoint";
let harness: WorkspaceHarness;

afterEach(async () => {
  await harness.dispose();
});

test("wywołanie wraca przed wynikiem, a wynik ponad limit zachowuje wiersz planu i wskazuje plik sesji", async () => {
  harness = createWorkspaceHarness();
  for (let index = 0; index < 40; index += 1) harness.put(0, "dir/file-" + String(index).padStart(2, "0") + ".txt", "a\n");
  const receipt = harness.executor.submit(TOOL, { action: "create" });
  expect(receipt.accepted).toBe(true);
  expect(["running", "queued"]).toContain(receipt.state);
  expect(harness.channel.of("result")).toHaveLength(0);
  await harness.channel.result(receipt.id);
  for (let index = 0; index < 40; index += 1) harness.put(0, "dir/file-" + String(index).padStart(2, "0") + ".txt", "b\n");
  const preview = await harness.call(TOOL, { action: "restore", checkpoint_id: "cp-1" });
  expect(preview.text.split("\n")[1]).toStartWith("plan-1 przywrócenie cp-1 (tura 1, „punkt ręczny”): zmienione 40, utworzone 0, usunięte 0");
  expect(preview.text).toMatch(/\[pominięto [0-9]+ zn\.; pełny wynik: \/.*work-\d+\.txt\]$/);
  expect(preview.omitted).toBeGreaterThan(0);
  expect(readFileSync(preview.resultPath, "utf8").split("\n")).toHaveLength(43);
});

test("przywrócenie działa na warstwie bezpieczeństwa: usunięcia w koszu sesji, operacje w dzienniku", async () => {
  harness = createWorkspaceHarness();
  const kept = harness.put(0, "a.txt", "a\n");
  await harness.call(TOOL, { action: "create" });
  writeFileSync(kept, "zmieniony\n");
  const extra = harness.put(0, "extra.txt", "do kosza\n");
  const preview = await harness.call(TOOL, { action: "restore", checkpoint_id: "cp-1" });
  const applied = await harness.call(TOOL, { action: "restore", plan_id: planOf(preview.text), confirm_external: true });
  expect(applied.text.split("\n")[2]).toBe("operacje: op-1, op-2");
  expect(existsSync(extra)).toBe(false);
  const operations = harness.safety().changes.list();
  expect(operations.map((record) => [record.id, record.tool, record.files.map((file) => file.action)])).toEqual([
    ["op-2", TOOL, ["modify"]],
    ["op-1", TOOL, ["delete"]],
  ]);
  expect(readFileSync(operations[1]?.files[0]?.trash ?? "", "utf8")).toBe("do kosza\n");
  expect(readFileSync(operations[0]?.files[0]?.snapshot ?? "", "utf8")).toBe("zmieniony\n");
});

test("uszkodzona treść w magazynie przerywa przywrócenie i wycofuje usunięcia", async () => {
  harness = createWorkspaceHarness();
  const path = harness.put(0, "a.txt", "oryginał\n");
  await harness.call(TOOL, { action: "create" });
  writeFileSync(path, "zmieniony\n");
  const extra = harness.put(0, "extra.txt", "nowy\n");
  const hash = createHash("sha256").update("oryginał\n").digest("hex");
  writeFileSync(join(harness.sessionDir, "native/session/checkpoint/blobs", hash.slice(0, 2), hash), "podmieniona treść");
  const preview = await harness.call(TOOL, { action: "restore", checkpoint_id: "cp-1" });
  const failed = await harness.call(TOOL, { action: "restore", plan_id: planOf(preview.text), confirm_external: true });
  expect(failed.text).toStartWith("ERR content_missing");
  expect(readFileSync(path, "utf8")).toBe("zmieniony\n");
  expect(readFileSync(extra, "utf8")).toBe("nowy\n");
});

test("odmowa bramki uprawnień zostawia pliki i plan bez zmian", async () => {
  let allow = false;
  harness = createWorkspaceHarness({ overrides: { permission: async () => ({ behavior: allow ? "allow" : "deny" }) } });
  const path = harness.put(0, "a.txt", "a\n");
  await harness.call(TOOL, { action: "create" });
  writeFileSync(path, "b\n");
  const preview = await harness.call(TOOL, { action: "restore", checkpoint_id: "cp-1" });
  const denied = await harness.call(TOOL, { action: "restore", plan_id: planOf(preview.text), confirm_external: true });
  expect(denied.text).toStartWith("ERR permission_denied");
  expect(readFileSync(path, "utf8")).toBe("b\n");
  allow = true;
  expect((await harness.call(TOOL, { action: "restore", plan_id: planOf(preview.text), confirm_external: true })).text).toContain("zgodność pełna");
  expect(readFileSync(path, "utf8")).toBe("a\n");
});

test("katalog usunięty narzędziem sesji nie jest zmianą zewnętrzną, wnętrze .git i wykluczenia są pomijane", async () => {
  harness = createWorkspaceHarness();
  const root = harness.roots[0] as string;
  harness.put(0, "gone/one.txt", "1\n");
  harness.put(0, "gone/two.txt", "2\n");
  harness.put(0, ".git/config", "repo\n");
  harness.put(0, "node_modules/pkg/index.js", "x\n");
  await harness.call(TOOL, { action: "create" });
  harness.clock.advance(1000);
  harness.safety().changes.begin({ summary: "usunięcie katalogu", tool: "Delete" }).remove(join(root, "gone")).commit();
  harness.put(0, ".git/config", "repo zmienione\n");
  harness.put(0, "node_modules/pkg/index.js", "y\n");
  const second = await harness.call(TOOL, { action: "create" });
  expect(second.text.split("\n").slice(1)).toEqual(["pominięte: chronione 0, ponad limit rozmiaru 0, wykluczone nazwy 1"]);
  expect(second.text).toContain("zmienione 0, utworzone 0, usunięte 2 | od poprzedniego 2");
  const preview = await harness.call(TOOL, { action: "restore", checkpoint_id: "cp-1" });
  expect(preview.text).not.toContain("ALARM");
  await harness.call(TOOL, { action: "restore", plan_id: planOf(preview.text) });
  expect(readdirSync(join(root, "gone")).sort()).toEqual(["one.txt", "two.txt"]);
  expect(readFileSync(join(root, ".git/config"), "utf8")).toBe("repo zmienione\n");
  expect(readFileSync(join(root, "node_modules/pkg/index.js"), "utf8")).toBe("y\n");
});

test("korzenie ze zmiennej i z katalogu roboczego: bez powtórzeń, bez zagnieżdżonych, brak korzenia jest błędem", async () => {
  harness = createWorkspaceHarness({ services: { workspace: undefined } });
  const root = harness.roots[0] as string;
  mkdirSync(join(root, "inner"));
  harness.put(0, "inner/a.txt", "a\n");
  expect((await harness.call(TOOL, { action: "settings" })).text).toContain("korzenie: " + harness.sessionDir);
  await harness.dispose();

  harness = createWorkspaceHarness({ rootCount: 2, services: { workspace: undefined } });
  const [first, second] = harness.roots as [string, string];
  mkdirSync(join(first, "inner"));
  harness.env["DANACO_TOOLS_SESSION_CHECKPOINT_ROOTS"] = [first, join(first, "inner"), second, second, join(second, "brak")].join(":");
  expect((await harness.call(TOOL, { action: "settings" })).text).toContain("korzenie: " + [first, second].sort().join(", "));
  rmSync(first, { recursive: true });
  rmSync(second, { recursive: true });
  expect((await harness.call(TOOL, { action: "create" })).text).toStartWith("ERR workspace_missing");
});
