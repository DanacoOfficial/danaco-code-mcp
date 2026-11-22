#!/usr/bin/env bun
// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

const TOOLS = ["Read", "Bash", "Jobs", "Broken"];
const POLLS_BEFORE_DONE = 2;

let polls = 0;

function reply(id: unknown, result: unknown): void {
  process.stdout.write(JSON.stringify({ jsonrpc: "2.0", id, result }) + "\n");
}

function textResult(text: string, isError = false): unknown {
  return { content: [{ type: "text", text }, { type: "resource_link", uri: "file:///fake", name: "fake" }], isError };
}

function callTool(name: string, input: Record<string, unknown>): unknown {
  if (name === "Read") return textResult("treść " + String(input["file_path"]));
  if (name === "Bash") return textResult(input["background"] === true ? "JOB job-1" : "OK " + String(input["command"]));
  if (name === "Broken") return textResult("ERR sample", true);
  polls += 1;
  return textResult(polls < POLLS_BEFORE_DONE ? "RUN job-1 - 0s" : "DONE job-1 0 0s\nkoniec");
}

function handle(message: Record<string, unknown>): void {
  const params = (message["params"] ?? {}) as Record<string, unknown>;
  if (message["method"] === "initialize") reply(message["id"], { protocolVersion: "2025-06-18", capabilities: {}, serverInfo: { name: "fake", version: "0" } });
  else if (message["method"] === "tools/list") reply(message["id"], { tools: TOOLS.map((name) => ({ name, inputSchema: { type: "object" } })) });
  else if (message["method"] === "tools/call" && params["name"] === "Crash") process.exit(3);
  else if (message["method"] === "tools/call") reply(message["id"], callTool(String(params["name"]), (params["arguments"] ?? {}) as Record<string, unknown>));
}

let buffer = "";
process.stdin.setEncoding("utf8");
process.stdin.on("data", (chunk: string) => {
  buffer += chunk;
  for (let end = buffer.indexOf("\n"); end >= 0; end = buffer.indexOf("\n")) {
    const line = buffer.slice(0, end);
    buffer = buffer.slice(end + 1);
    if (line.trim() !== "") handle(JSON.parse(line) as Record<string, unknown>);
  }
});
process.stdin.on("end", () => process.exit(0));
