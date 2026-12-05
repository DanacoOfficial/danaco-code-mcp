// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
//
// Module:           services/remote/tests/code_cli_client_flow.ts
// Responsibility:   Implements code_cli_client_flow.
// Dependencies:     none
// Author:           Danaco Official
// Version:          1.0.0, 2026-12-05
// License:          see the LICENSE file or https://www.danaco-group.pl
// Skrypt testowy: wykonuje klienta przekazywania plików i opakowanie ProgramsRun z repozytorium Code CLI względem usługi zdalnej.
// Argumenty: repozytorium Code CLI, adres punktu MCP, adres punktu plików, token, katalog roboczy, polecenie, pliki wejściowe (po przecinku).
// Wynik: jeden wiersz JSON na standardowym wyjściu z tekstem, danymi i znacznikiem błędu wywołania.

const [engine, mcpUrl, filesUrl, token, cwd, command, inputs] = process.argv.slice(2) as [string, string, string, string, string, string, string];
const { runWithFiles } = await import(`${engine}/src/programs/danaco-run.ts`);
const { createTransferClient } = await import(`${engine}/src/programs/danaco-transfer.ts`);
const { markdown, viewModel } = await import(`${engine}/src/view/index.ts`);

const credential = { getToken: async () => token, invalidate: () => undefined };
const client = createTransferClient(filesUrl, credential);

async function rpc(method: string, params: Record<string, unknown>, id: number): Promise<Record<string, any>> {
  const response = await fetch(mcpUrl, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "application/json, text/event-stream", Authorization: `Bearer ${token}` },
    body: JSON.stringify({ jsonrpc: "2.0", id, method, params }),
  });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return (await response.json()) as Record<string, any>;
}

await rpc("initialize", { protocolVersion: "2025-06-18", capabilities: {}, clientInfo: { name: "test", version: "1" } }, 1).catch(() => undefined);

const call = async (args: Record<string, unknown>) => {
  const reply = await rpc("tools/call", { name: "ProgramsRun", arguments: args }, 2);
  const result = reply["result"] as { content: { text: string }[]; isError?: boolean; structuredContent?: unknown };
  const text = result.content.map((block) => block.text).join("\n");
  return { view: viewModel(markdown(text)), text, isError: result.isError === true, ...(result.structuredContent !== undefined ? { data: result.structuredContent } : {}) };
};

const context = { cwd, env: {}, signal: new AbortController().signal } as any;
const files = inputs === "" ? [] : inputs.split(",");
const result = await runWithFiles({ command, files }, context, client, call as any);
console.log(JSON.stringify({ text: result.text, isError: result.isError === true, data: result.data ?? null }));

// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// Support: support@danaco-group.pl
