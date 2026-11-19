// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { spawn } from "node:child_process";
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

/**
 * Uruchamia proces potomny w osobnej grupie; zatrzymanie zadania i limit czasu kończą całą grupę
 * (TERM, po czasie karencji KILL). Wyjście trafia w całości do plików w katalogu sesji.
 */
function runProcess(request: SpawnRequest, host: ProcessHost): Promise<SpawnOutcome> {
  const program = request.argv[0];
  if (program === undefined || program === "") return Promise.reject(new ToolError("invalid_argument", "argv: wymagany program"));
  if (host.signal.aborted || request.signal?.aborted === true) return Promise.reject(new ToolError("stopped", "Zadanie zostało zatrzymane przed uruchomieniem procesu."));
  const base = WORK_DIRECTORY + "/" + host.workId + "." + host.sequence;
  const onLine = request.onLine;
  const stdout = new StreamSink(host.store.target(base + ".stdout"), request.captureChars ?? DEFAULT_CAPTURE_CHARS, onLine && ((line) => onLine("stdout", line)));
  const stderr = new StreamSink(host.store.target(base + ".stderr"), request.captureChars ?? DEFAULT_CAPTURE_CHARS, onLine && ((line) => onLine("stderr", line)));
  const started = host.clock.monotonicNow();

  return new Promise((resolve, reject) => {
    const child = spawn(program, request.argv.slice(1), {
      cwd: request.cwd ?? host.cwd,
      env: childEnvironment(host.env, request.env),
      detached: true,
      stdio: [request.stdin === undefined ? "ignore" : "pipe", "pipe", "pipe"],
    });
    const flags = { timedOut: false, stopped: false };
    const cancels: Array<() => void> = [];
    const terminate = (): void => {
      if (child.pid === undefined) return;
      const pid = child.pid;
      killGroup(pid, "SIGTERM");
      cancels.push(host.clock.setTimeout(() => killGroup(pid, "SIGKILL"), host.graceMs, { unref: true }));
    };
    const onAbort = (): void => {
      flags.stopped = true;
      terminate();
    };
    let released = false;
    const release = (): void => {
      if (released) return;
      released = true;
      host.signal.removeEventListener("abort", onAbort);
      request.signal?.removeEventListener("abort", onAbort);
      for (const cancel of cancels) cancel();
      stdout.close();
      stderr.close();
    };
    host.signal.addEventListener("abort", onAbort, { once: true });
    request.signal?.addEventListener("abort", onAbort, { once: true });
    if (request.timeoutMs !== undefined)
      cancels.push(
        host.clock.setTimeout(
          () => {
            flags.timedOut = true;
            terminate();
          },
          request.timeoutMs,
          { unref: true },
        ),
      );
    if (child.pid !== undefined) host.onPid(child.pid);
    child.stdout?.on("data", (chunk: Buffer) => stdout.write(chunk));
    child.stderr?.on("data", (chunk: Buffer) => stderr.write(chunk));
    if (request.stdin !== undefined) child.stdin?.end(request.stdin);
    child.on("error", (failure) => {
      release();
      reject(new ToolError("spawn_failed", "Nie udało się uruchomić " + program + ": " + failure.message));
    });
    child.on("close", (exitCode, signal) => {
      release();
      resolve({
        pid: child.pid ?? 0,
        exitCode,
        signal,
        ...flags,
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

export { childEnvironment, runProcess };
export type { ProcessHost };
