// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { readFileSync } from "node:fs";
import { join } from "node:path";
import { ToolError } from "../core/index.ts";

const SYSTEM_FILE = "prompts/system.md";
const SKILL_FILE = "skills/prompt-assist/SKILL.md";

interface Instructions {
  system: string;
  skill: string;
}

function readPart(directory: string, relative: string): string {
  const path = join(directory, relative);
  let text: string;
  try {
    text = readFileSync(path, "utf8");
  } catch {
    throw new ToolError("instructions_missing", "Brak pliku sterującego asystentem: " + path + ".");
  }
  if (text.trim() === "") throw new ToolError("instructions_missing", "Plik sterujący asystentem jest pusty: " + path + ".");
  return text.trim();
}

/** Treści sterujące czytane z plików przy każdym żądaniu. */
function loadInstructions(directory: string = import.meta.dir): Instructions {
  return { system: readPart(directory, SYSTEM_FILE), skill: readPart(directory, SKILL_FILE) };
}

export { SYSTEM_FILE, SKILL_FILE, loadInstructions };
export type { Instructions };
