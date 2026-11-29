// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { writeFileSync } from "node:fs";
import { join } from "node:path";

/** Mock Code CLI do testów: czyta zadanie ze stdin i emituje strumień zdarzeń sterowany dyrektywami `FAKE:`. */
const prompt = await Bun.stdin.text();
const args = process.argv.slice(2);
const resumeIndex = args.indexOf("--resume");
const sessionIndex = args.indexOf("--session-id");
const session = resumeIndex >= 0 ? String(args[resumeIndex + 1]) : String(args[sessionIndex + 1]);

function emit(event: Record<string, unknown>): void {
  process.stdout.write(JSON.stringify(event) + "\n");
}

function directive(name: string): string | null {
  const match = new RegExp("FAKE:" + name + "(?:=(\\S+))?").exec(prompt);
  return match === null ? null : (match[1] ?? "");
}

function resultText(): string {
  const lastLine = prompt.trim().split("\n").at(-1) ?? "";
  if (directive("sections") !== null)
    return "Wstęp agenta.\nPODSUMOWANIE: Zrobiono trzy rzeczy.\nZMIANY: a.ts, b.ts\nTESTY: 12 zaliczonych\nPYTANIA: Czy scalić gałąź?";
  if (directive("json") !== null) return "PODSUMOWANIE: gotowe\n```json\n{\"ok\": true, \"count\": 2}\n```";
  if (directive("badjson") !== null) return "PODSUMOWANIE: gotowe\n```json\n{\"ok\": \"tak\"}\n```";
  if (directive("long") !== null) return "x".repeat(1500);
  return (resumeIndex >= 0 ? "resume" : "new") + " " + lastLine + " args=" + args.join(" ") + " env=" + String(process.env["DANACO_SUBAGENT"]) + ":" + String(process.env["DANACO_AGENT_NUMBER"]) + ":" + String(process.env["FAKE_PASSED"]) + " sub=" + String(process.env["DANACO_SUBAGENT_NUMBER"]) + " scope=" + String(process.env["DANACO_WRITE_SCOPE"]);
}

emit({ type: "system", subtype: "init", session_id: session });
emit({ type: "assistant", message: { content: [{ type: "tool_use", name: "Bash", input: { command: "ls -la" } }, { type: "text", text: "Sprawdzam katalog" }] } });

const written = directive("write");
if (written !== null) writeFileSync(join(process.cwd(), written), "zmiana agenta\n");

if (directive("crash") !== null) {
  process.stderr.write("fatal: brak konfiguracji\n");
  process.exit(3);
}

const midCost = directive("midcost");
if (midCost !== null) emit({ type: "assistant", total_cost_usd: Number(midCost), message: { content: [{ type: "text", text: "Drogi krok" }] } });

if (directive("hang") !== null || midCost !== null) {
  await new Promise(() => setInterval(() => undefined, 1000));
}

const failed = directive("error") !== null;
emit({ type: "result", subtype: failed ? "error_during_execution" : "success", is_error: failed, result: failed ? "Nie udało się wykonać zadania" : resultText(), total_cost_usd: Number(directive("cost") ?? "0.25"), num_turns: 3, session_id: session });
