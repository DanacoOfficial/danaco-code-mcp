// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { expect, spyOn, test } from "bun:test";
import type { ContextualService, EnvSource, ToolContext } from "../core/index.ts";
import { api as lspApi } from "../lsp/index.ts";
import { contextualServices } from "../services.ts";

interface WriteDiagnostics {
  diagnostics(path: string): Promise<unknown[]>;
}

function contextWith(env: EnvSource): ToolContext {
  return { env } as unknown as ToolContext;
}

test("kontrola po zapisie czeka na diagnostykę serwera języka tyle sekund, ile podaje DANACO_TOOLS_FILES_WRITE_DIAGNOSTICS_TIMEOUT_S", async () => {
  const limits: Array<number | undefined> = [];
  const spy = spyOn(lspApi, "diagnostics").mockImplementation(async (request) => {
    limits.push(request.timeout_s);
    return { path: request.file, analysis: "mock", items: [] };
  });
  try {
    const service = contextualServices()["lsp"] as ContextualService<WriteDiagnostics>;
    await service.bind(contextWith({})).diagnostics("/projekt/a.ts");
    await service.bind(contextWith({ DANACO_TOOLS_FILES_WRITE_DIAGNOSTICS_TIMEOUT_S: "2" })).diagnostics("/projekt/a.ts");
    await service.bind(contextWith({ DANACO_TOOLS_FILES_WRITE_DIAGNOSTICS_TIMEOUT_S: "0" })).diagnostics("/projekt/a.ts");
    expect(limits).toEqual([5, 2, 5]);
  } finally {
    spy.mockRestore();
  }
});
