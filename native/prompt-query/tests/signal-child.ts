// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { createPromptRelease } from "../index.ts";

/** Proces pomocniczy testu: jeden sygnał końca tury dla sesji z argumentów, wynik w JSON. */
const [directory, turn] = process.argv.slice(2);
const outcome = await createPromptRelease({ env: { DANACO_SESSION: directory } }).turnEnded(turn === undefined ? {} : { turn_id: turn });
process.stdout.write(JSON.stringify(outcome));
