// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { MODELS, VERDICT_OK, guardFixture } from "./guard-helpers.ts";
import type { GuardFixture } from "./guard-helpers.ts";

let current: GuardFixture | null = null;

afterEach(async () => {
  await current?.close();
  current = null;
});

test("wywołanie narzędzia zgłoszone przez model asystenta ma upoważnienie assistant z nazwą asystenta, nigdy rolę Operatora", async () => {
  const f = guardFixture({ env: { DANACO_TOOLS_SUB_ASSIST_SUBVER_MODE: "on_demand", DANACO_TOOLS_SUB_ASSIST_SUBCOR_MODE: "on_demand" } });
  current = f;
  f.model.script(MODELS.subcor, { tool_calls: [{ id: "call-1", name: "PromptQuery", input: { action: "add", target: "pozycja" } }] }, VERDICT_OK);
  f.model.script(MODELS.subver, { tool_calls: [{ id: "call-2", name: "GitStatus", input: {} }] }, VERDICT_OK);
  expect((await f.operator("subcor", { action: "assess" })).isError).toBe(false);
  expect((await f.operator("subver", { action: "assess" })).isError).toBe(false);
  expect(f.calls.map((call) => call.name)).toEqual(["PromptQuery", "GitStatus"]);
  const works = f.executor.works();
  const queued = works.find((work) => work.tool === "PromptQuery");
  const checked = works.find((work) => work.tool === "GitStatus");
  expect(queued).toMatchObject({ role: "assistant", actor: "SubcorAssist" });
  expect(checked).toMatchObject({ role: "assistant", actor: "SubverAssist" });
  expect(works.filter((work) => work.role === "operator").map((work) => work.tool).sort()).toEqual(["SubcorAssist", "SubverAssist"]);
  const accepted = f.audit().filter((row) => row["event"] === "accept" && row["tool"] === "PromptQuery");
  expect(accepted.map((row) => row["role"])).toEqual(["assistant"]);
  expect(f.leaked.filter((event) => event.tool === "PromptQuery" || event.tool === "GitStatus")).toEqual([]);
});
