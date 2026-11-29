// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterAll, expect, test } from "bun:test";
import { existsSync } from "node:fs";
import { join } from "node:path";
import { defineTool } from "../../core/index.ts";
import type { ToolContext } from "../../core/index.ts";
import { createHarness } from "../../core/testing.ts";
import { service, tools } from "../index.ts";
import { parseNumstat, splitPatch } from "../patch.ts";
import { ensureFooter, isSensitive } from "../policy.ts";
import { readGitSettings } from "../settings.ts";
import { parseStatus } from "../status.ts";
import { dataOf, makeRepo, removeCreated, setup, sh, temporaryDirectory, write } from "./helpers.ts";

afterAll(removeCreated);

test("ustawienia Operatora: wartości domyślne i zmienne środowiska", () => {
  const defaults = readGitSettings({});
  expect(defaults.protectedBranches).toEqual(["main", "master", "release/*"]);
  expect(defaults.timeoutMs).toBe(30_000);
  expect(defaults.conventionalCommits).toBe(true);
  const custom = readGitSettings({ DANACO_TOOLS_GIT_PROTECTED_BRANCHES: "prod, stable/*", DANACO_TOOLS_GIT_TIMEOUT_S: "5", DANACO_TOOLS_GIT_CONVENTIONAL_COMMITS: "0", DANACO_TOOLS_GIT_WRITE_SCOPE: "src:docs", DANACO_TOOLS_GIT_SUBJECT_MAX: "zły" });
  expect(custom.protectedBranches).toEqual(["prod", "stable/*"]);
  expect(custom.timeoutMs).toBe(5000);
  expect(custom.conventionalCommits).toBe(false);
  expect(custom.writeScope).toEqual(["src", "docs"]);
  expect(custom.subjectMax).toBe(72);
});

test("polityka: pliki z poświadczeniami i stopka autorstwa", () => {
  expect(isSensitive("deploy/.env.production")).toBe(true);
  expect(isSensitive("keys/id_rsa")).toBe(true);
  expect(isSensitive("keys/id_rsa.pub")).toBe(false);
  expect(isSensitive(".env.example")).toBe(false);
  expect(isSensitive("src/environment.ts")).toBe(false);
  const plain = ensureFooter("feat(a): temat");
  expect(plain).toMatch(/^feat\(a\): temat\n\nCo-Authored-By: Danaco Agent /);
  expect(ensureFooter(plain)).toBe(plain);
});

test("parsery: zmiana nazwy w numstat, stan z nagłówkami i różnica nowego pliku", () => {
  const files = parseNumstat("1\t2\tzwykły.txt\0" + "0\t0\t\0stary.txt\0nowy.txt\0" + "-\t-\tobraz.png\0");
  expect(files.map((file) => [file.path, file.from, file.status, file.binary, file.added])).toEqual([["zwykły.txt", "", "M", false, 1], ["nowy.txt", "stary.txt", "R", false, 0], ["obraz.png", "", "M", true, 0]]);
  const status = parseStatus(["# branch.oid (initial)", "# branch.head (detached)", "# branch.upstream origin/x", "# branch.ab +3 -4", "? plik ze spacją.txt", ""].join("\0"));
  expect([status.oid, status.branch, status.upstream, status.ahead, status.behind]).toEqual(["", "", "origin/x", 3, 4]);
  expect(status.untracked).toEqual(["plik ze spacją.txt"]);
  const [created, deleted] = splitPatch(["diff --git a/n.txt b/n.txt", "new file mode 100644", "--- /dev/null", "+++ b/n.txt", "@@ -0,0 +1 @@", "+a", "diff --git a/u.txt b/u.txt", "deleted file mode 100644", "--- a/u.txt", "+++ /dev/null", "@@ -1 +0,0 @@", "-b", ""].join("\n"));
  expect([created?.status, created?.path, created?.added]).toEqual(["A", "n.txt", 1]);
  expect([deleted?.status, deleted?.path, deleted?.removed]).toEqual(["D", "u.txt", 1]);
});

test("odczyt nie uruchamia filtrów ani haków z konfiguracji repozytorium", async () => {
  const fixture = setup({ "a.txt": "a\n", ".gitattributes": "*.txt filter=obcy\n" });
  const marker = join(temporaryDirectory("danaco-git-marker-"), "uruchomiono");
  sh(fixture.repo, "config", "filter.obcy.clean", "sh -c 'touch " + marker + "; cat'");
  sh(fixture.repo, "config", "core.fsmonitor", "touch " + marker);
  write(fixture.repo, "a.txt", "b\n");
  expect((await fixture.call("GitStatus", { stat: true })).text).toContain("robocze 1");
  expect((await fixture.call("GitDiff")).text).toContain("+b");
  expect((await fixture.call("GitReview", { checks: ["style"] })).isError).toBe(false);
  expect((await fixture.call("GitCheckpoint", { action: "create" })).isError).toBe(false);
  expect(existsSync(marker)).toBe(false);
  await fixture.close();
});

test("usługa git: punkt kontrolny, zestawienie zmian i rewizje sesji", async () => {
  const repo = makeRepo({ "a.txt": "a\n" });
  const empty = makeRepo({});
  const probe = defineTool<Record<string, unknown>>({
    name: "GitStatus",
    description: "Sonda usługi git.",
    sideEffects: "write",
    inputSchema: { type: "object", properties: {}, additionalProperties: false },
    async run(_input, context: ToolContext) {
      const checkpoint = await service.checkpoint(context, repo, "z usługi");
      return { text: checkpoint.id, data: { stat: await service.changeStat(context, repo), initial: await service.changeStat(context, empty), commits: service.commits(context) } };
    },
  });
  write(repo, "a.txt", "a\nb\n");
  const harness = createHarness([probe], { program: "git" });
  const receipt = harness.executor.submit("GitStatus", {});
  const event = await harness.channel.result(receipt.id);
  expect(event.text).toBe("cp-1");
  expect(dataOf(event)).toEqual({ stat: { files: 1, added: 1, removed: 0 }, initial: { files: 0, added: 0, removed: 0 }, commits: [] });
  await harness.executor.shutdown();
  harness.cleanup();
});

test("rejestr: dziewięć narzędzi rodziny Git z poleceniami", () => {
  expect(tools.map((tool) => tool.name)).toEqual(["GitStatus", "GitDiff", "GitLog", "GitShow", "GitBranch", "GitCommit", "GitCheckpoint", "GitStage", "GitReview"]);
  const commands = Object.fromEntries(tools.filter((tool) => tool.commands !== undefined).map((tool) => [tool.name, Object.keys(tool.commands?.entries ?? {})]));
  expect(commands).toEqual({
    GitBranch: ["list", "create", "switch", "delete", "rename", "worktree_add", "worktree_list", "worktree_remove", "trash_list", "trash_purge"],
    GitCheckpoint: ["create", "list", "compare", "restore", "delete"],
    GitStage: ["list", "add", "unstage", "stash_push", "stash_list", "stash_apply", "stash_drop", "restore"],
  });
});
