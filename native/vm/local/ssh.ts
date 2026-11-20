// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { chmodSync, existsSync, mkdirSync, readFileSync, statSync } from "node:fs";
import { hostname } from "node:os";
import { dirname, join } from "node:path";
import type { SpawnOutcome } from "../../core/index.ts";
import { findProgram, outcomeText, StackError } from "./runtime.ts";
import { filled, settingsOf, signalOf, storageRoot } from "./settings.ts";
import type { LocalContext } from "./stack.ts";

const KEY_MODE = 0o600;
const KEY_DIRECTORY_MODE = 0o700;

/** Maszyna osiągana przez SSH: port hosta, konto w maszynie i plik znanych kluczy sesji. */
interface SshTarget {
  host: string;
  port: number;
  user: string;
  knownHosts: string;
}

interface SshOptions {
  timeoutMs?: number;
  stdin?: string;
  onLine?: (stream: "stdout" | "stderr", line: string) => void;
  signal?: AbortSignal;
}

interface ReceivedArchive {
  outcome: SpawnOutcome;
  data: Uint8Array;
}

/** Klucz ed25519 hosta Code CLI, którym host loguje się do maszyn formy lokalnej. */
function keyFile(local: LocalContext): string {
  return join(storageRoot(local.call.context.env, settingsOf(local)), settingsOf(local).SSH_KEY_FILE);
}

function unixQuote(value: string): string {
  return "'" + value.replaceAll("'", "'\\''") + "'";
}

function powershellQuote(value: string): string {
  return "'" + value.replaceAll("'", "''") + "'";
}

function programPath(local: LocalContext, name: string): string {
  return local.host.programs[name] ?? findProgram(local.call.context.env, name) ?? name;
}

/** Tworzy klucz przy pierwszym użyciu; plik klucza prywatnego ma zawsze prawa 0600, bo inaczej SSH go odrzuca. */
async function ensureSshKey(local: LocalContext): Promise<string> {
  const file = keyFile(local);
  if (!existsSync(file)) {
    mkdirSync(dirname(file), { recursive: true, mode: KEY_DIRECTORY_MODE });
    const comment = filled(settingsOf(local).SSH_KEY_COMMENT, { host: hostname() });
    const outcome = await local.call.context.spawn({
      argv: [programPath(local, settingsOf(local).SSH_KEYGEN_PROGRAM), "-q", "-t", "ed25519", "-N", "", "-C", comment, "-f", file],
      timeoutMs: settingsOf(local).COMMAND_TIMEOUT_S * 1000,
      signal: signalOf(local),
    });
    if (!existsSync(file) || !existsSync(file + ".pub")) throw new StackError("utworzenie klucza SSH hosta: " + outcomeText(outcome, settingsOf(local)));
  }
  if ((statSync(file).mode & 0o777) !== KEY_MODE) chmodSync(file, KEY_MODE);
  return readFileSync(file + ".pub", "utf8").trim();
}

function sshArguments(local: LocalContext, target: SshTarget, remote: string): string[] {
  const settings = settingsOf(local);
  return [
    programPath(local, settings.SSH_PROGRAM), "-T", "-i", keyFile(local), "-p", String(target.port),
    "-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes", "-o", "StrictHostKeyChecking=accept-new", "-o", "UserKnownHostsFile=" + target.knownHosts,
    "-o", "ConnectTimeout=" + settings.SSH_CONNECT_TIMEOUT_S, "-o", "ServerAliveInterval=" + settings.SSH_ALIVE_INTERVAL_S, "-o", "LogLevel=ERROR",
    target.user + "@" + target.host, remote,
  ];
}

/** Polecenie w maszynie z limitem czasu; wyjście trafia też wierszami do `onLine`. */
function sshRun(local: LocalContext, target: SshTarget, remote: string, options: SshOptions = {}): Promise<SpawnOutcome> {
  return local.call.context.spawn({
    argv: sshArguments(local, target, remote),
    timeoutMs: options.timeoutMs ?? settingsOf(local).COMMAND_TIMEOUT_S * 1000,
    signal: options.signal ?? signalOf(local),
    captureChars: local.call.settings.numbers.CAPTURE_CHARS,
    ...(options.stdin === undefined ? {} : { stdin: options.stdin }),
    ...(options.onLine === undefined ? {} : { onLine: options.onLine }),
  });
}

/** Próba gotowości: polecenie odpowiada oczekiwanym tekstem w czasie `SSH_PROBE_TIMEOUT_S`. */
async function sshAnswers(local: LocalContext, target: SshTarget, remote: string, expected: string): Promise<boolean> {
  const outcome = await sshRun(local, target, remote, { timeoutMs: settingsOf(local).SSH_PROBE_TIMEOUT_S * 1000 });
  return outcome.exitCode === 0 && outcome.stdout.includes(expected);
}

/**
 * Wysyła archiwum tar.gz na wejście polecenia w maszynie. Wejście procesu potomnego jest tekstem, więc archiwum
 * idzie w Base64, a `remote` zaczyna się od dekodera maszyny.
 */
function sendArchive(local: LocalContext, target: SshTarget, archive: Uint8Array, remote: string, timeoutMs: number): Promise<SpawnOutcome> {
  return sshRun(local, target, remote, { timeoutMs, stdin: Buffer.from(archive).toString("base64") });
}

/** Odbiera archiwum wypisane przez polecenie w Base64; pełne wyjście czyta z pliku procesu w katalogu sesji. */
async function receiveArchive(local: LocalContext, target: SshTarget, remote: string, timeoutMs: number): Promise<ReceivedArchive> {
  const outcome = await sshRun(local, target, remote, { timeoutMs });
  const text = outcome.stdoutPath !== "" && existsSync(outcome.stdoutPath) ? readFileSync(outcome.stdoutPath, "utf8") : outcome.stdout;
  return { outcome, data: new Uint8Array(Buffer.from(text.trim(), "base64")) };
}

export { KEY_MODE, keyFile, unixQuote, powershellQuote, programPath, ensureSshKey, sshArguments, sshRun, sshAnswers, sendArchive, receiveArchive };
export type { SshTarget, SshOptions, ReceivedArchive };
