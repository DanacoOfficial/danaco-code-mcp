// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { spawn } from "node:child_process";
import type { ChildProcess } from "node:child_process";
import { closeSync, openSync, writeSync } from "node:fs";
import { StringDecoder } from "node:string_decoder";
import type { Clock } from "./clock.ts";
import { ToolError } from "./contract.ts";
import type { SpawnOutcome, SpawnRequest } from "./contract.ts";
import type { SessionStore } from "./session.ts";
import type { EnvSource } from "./settings.ts";
import { WORK_DIRECTORY } from "./work.ts";

const DEFAULT_CAPTURE_CHARS = 100_000;
const BLOCKED_FRAGMENTS = ["TOKEN", "SECRET", "PASSWORD", "PASSWD", "CREDENTIAL", "API_KEY", "APIKEY", "PRIVATE_KEY", "AUTH"];

interface ProcessHost {
  store: SessionStore;
  clock: Clock;
  signal: AbortSignal;
  workId: string;
  env: EnvSource;
  cwd: string;
  graceMs: number;
  sequence: number;
  onPid(pid: number): void;
  onExit?(exitCode: number | null, signal: string | null): void;
}

/** Środowisko procesu potomnego bez zmiennych o nazwach wskazujących poświadczenia. */
function childEnvironment(base: EnvSource, extra: EnvSource = {}): Record<string, string> {
  const result: Record<string, string> = {};
  for (const [name, value] of Object.entries(base)) {
    if (value === undefined || BLOCKED_FRAGMENTS.some((fragment) => name.toUpperCase().includes(fragment))) continue;
    result[name] = value;
  }
  for (const [name, value] of Object.entries(extra)) if (value !== undefined) result[name] = value;
  return result;
}

function killGroup(pid: number, signal: NodeJS.Signals): void {
  try {
    process.kill(-pid, signal);
  } catch {
    return;
  }
}

/** Odbiornik jednego strumienia: pełny zapis do pliku sesji, początek w pamięci, wiersze do wywołania zwrotnego. */
class StreamSink {
  readonly path: string;
  text = "";
  chars = 0;
  readonly #descriptor: number;
  readonly #decoder = new StringDecoder("utf8");
  readonly #capture: number;
  readonly #onLine: ((line: string) => void) | undefined;
  #pending = "";

  constructor(path: string, capture: number, onLine?: (line: string) => void) {
    this.path = path;
    this.#capture = capture;
    this.#onLine = onLine;
    this.#descriptor = openSync(path, "w", 0o600);
  }

  write(chunk: Buffer): void {
    writeSync(this.#descriptor, chunk);
    this.#accept(this.#decoder.write(chunk));
  }

  close(): void {
    this.#accept(this.#decoder.end());
    if (this.#pending !== "") this.#onLine?.(this.#pending);
    closeSync(this.#descriptor);
  }

  #accept(text: string): void {
    this.chars += text.length;
    if (this.text.length < this.#capture) this.text += text.slice(0, this.#capture - this.text.length);
    if (this.#onLine === undefined) return;
    const lines = (this.#pending + text).split("\n");
    this.#pending = lines.pop() ?? "";
    for (const line of lines) this.#onLine(line);
  }
}

/** Nadzór procesu zadania: zatrzymanie sygnałem zadania albo żądania, limit czasu, zwolnienie zasobów. */
class Supervision {
  readonly flags = { timedOut: false, stopped: false };
  readonly #host: ProcessHost;
  readonly #request: SpawnRequest;
  readonly #pid: number | undefined;
  readonly #cancels: Array<() => void> = [];
  #released = false;

  constructor(host: ProcessHost, request: SpawnRequest, pid: number | undefined) {
    this.#host = host;
    this.#request = request;
    this.#pid = pid;
    host.signal.addEventListener("abort", this.#onAbort, { once: true });
    request.signal?.addEventListener("abort", this.#onAbort, { once: true });
    if (request.timeoutMs !== undefined) this.#cancels.push(host.clock.setTimeout(this.#onTimeout, request.timeoutMs, { unref: true }));
  }

  /** Zwalnia nasłuchy i odliczania; `false` oznacza, że zwolnienie już nastąpiło. */
  release(): boolean {
    if (this.#released) return false;
    this.#released = true;
    this.#host.signal.removeEventListener("abort", this.#onAbort);
    this.#request.signal?.removeEventListener("abort", this.#onAbort);
    for (const cancel of this.#cancels) cancel();
    return true;
  }

  readonly #onAbort = (): void => {
    this.flags.stopped = true;
    this.#terminate();
  };

  readonly #onTimeout = (): void => {
    this.flags.timedOut = true;
    this.#terminate();
  };

  #terminate(): void {
    const pid = this.#pid;
    if (pid === undefined) return;
    killGroup(pid, "SIGTERM");
    this.#cancels.push(this.#host.clock.setTimeout(() => killGroup(pid, "SIGKILL"), this.#host.graceMs, { unref: true }));
  }
}

/** Podaje wejście procesu: jednorazowo z `stdin` albo uchwytem `onStart` otwartym do końca procesu. */
function feedInput(child: ChildProcess, request: SpawnRequest): void {
  const input = child.stdin;
  if (input === null) return;
  input.on("error", () => undefined);
  if (request.onStart === undefined || child.pid === undefined) {
    input.end(request.stdin ?? "");
    return;
  }
  if (request.stdin !== undefined) input.write(request.stdin);
  request.onStart({
    pid: child.pid,
    write: (text) => {
      if (!input.writable) return false;
      input.write(text);
      return true;
    },
    end: () => {
      if (input.writable) input.end();
    },
  });
}

function openSinks(request: SpawnRequest, host: ProcessHost): { stdout: StreamSink; stderr: StreamSink } {
  const base = WORK_DIRECTORY + "/" + host.workId + "." + host.sequence;
  const capture = request.captureChars ?? DEFAULT_CAPTURE_CHARS;
  const onLine = request.onLine;
  return {
    stdout: new StreamSink(host.store.target(base + ".stdout"), capture, onLine && ((line) => onLine("stdout", line))),
    stderr: new StreamSink(host.store.target(base + ".stderr"), capture, onLine && ((line) => onLine("stderr", line))),
  };
}

/**
 * Uruchamia proces potomny w osobnej grupie; zatrzymanie zadania i limit czasu kończą całą grupę
 * (TERM, po czasie karencji KILL). Wyjście trafia w całości do plików w katalogu sesji.
 */
function runProcess(request: SpawnRequest, host: ProcessHost): Promise<SpawnOutcome> {
  const program = request.argv[0];
  if (program === undefined || program === "") return Promise.reject(new ToolError("invalid_argument", "argv: wymagany program"));
  if (host.signal.aborted || request.signal?.aborted === true) return Promise.reject(new ToolError("stopped", "Zadanie zostało zatrzymane przed uruchomieniem procesu."));
  const { stdout, stderr } = openSinks(request, host);
  const started = host.clock.monotonicNow();
  const piped = request.stdin !== undefined || request.onStart !== undefined;

  return new Promise((resolve, reject) => {
    const child = spawn(program, request.argv.slice(1), {
      cwd: request.cwd ?? host.cwd,
      env: childEnvironment(host.env, request.env),
      detached: true,
      stdio: [piped ? "pipe" : "ignore", "pipe", "pipe"],
    });
    const supervision = new Supervision(host, request, child.pid);
    const release = (): void => {
      if (!supervision.release()) return;
      stdout.close();
      stderr.close();
    };
    if (child.pid !== undefined) host.onPid(child.pid);
    child.stdout?.on("data", (chunk: Buffer) => stdout.write(chunk));
    child.stderr?.on("data", (chunk: Buffer) => stderr.write(chunk));
    feedInput(child, request);
    child.on("error", (failure) => {
      release();
      reject(new ToolError("spawn_failed", "Nie udało się uruchomić " + program + ": " + failure.message));
    });
    child.on("close", (exitCode, signal) => {
      release();
      host.onExit?.(exitCode, signal);
      resolve({
        pid: child.pid ?? 0,
        exitCode,
        signal,
        ...supervision.flags,
        stdout: stdout.text,
        stderr: stderr.text,
        stdoutPath: stdout.path,
        stderrPath: stderr.path,
        stdoutChars: stdout.chars,
        stderrChars: stderr.chars,
        durationMs: host.clock.monotonicNow() - started,
      });
    });
  });
}

export { childEnvironment, killGroup, runProcess };
export type { ProcessHost };
