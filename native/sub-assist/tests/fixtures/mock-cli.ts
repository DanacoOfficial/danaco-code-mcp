#!/usr/bin/env bun
// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { writeFileSync } from "node:fs";

/** Mock Code CLI dla testów klienta bramy: zapisuje argumenty i wejście, wypisuje strumień `stream-json`. */
const argv = process.argv.slice(2);
const stdin = await Bun.stdin.text();
const record = process.env["MOCK_CLI_RECORD"];
if (record !== undefined) writeFileSync(record, JSON.stringify({ argv, stdin, tokens: process.env["DANACO_ENGINE_MAX_TOKENS"] ?? null }));

const mode = process.env["MOCK_CLI_MODE"] ?? "prompt";
const model = process.env["MOCK_CLI_MODEL"] ?? argv[argv.indexOf("--model") + 1] ?? "";
const print = (row: unknown): void => void process.stdout.write(JSON.stringify(row) + "\n");
const delta = (text: string): void => print({ type: "stream_event", event: { type: "content_block_delta", delta: { type: "text_delta", text } } });

function reply(text: string): void {
  const half = Math.ceil(text.length / 2);
  delta(text.slice(0, half));
  delta(text.slice(half));
  print({ type: "assistant", message: { model, content: [{ type: "text", text }] } });
  print({ type: "result", is_error: false, result: text });
}

if (mode === "limit") {
  print({ type: "result", is_error: true, result: "API Error: 429 rate_limit_error" });
  process.exit(1);
}
if (mode === "missing") {
  process.stderr.write("API Error: 404 not_found_error model: claude-haiku-5-5\n");
  process.exit(1);
}
if (mode === "empty") {
  print({ type: "result", is_error: false, result: "" });
  process.exit(0);
}
if (mode === "silent") process.exit(3);
if (mode === "check" && !stdin.includes("<wynik ")) reply('Sprawdzam.\n<wywolanie narzedzie="Stat">{"file_path": "/etc/hosts"}</wywolanie>');
else reply("<prompt>\nPopraw test harmonogramu.\n</prompt>");
