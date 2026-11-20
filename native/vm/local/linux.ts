// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { randomUUID } from "node:crypto";
import { join } from "node:path";
import type { VmResult } from "../backend.ts";
import { packDirectory, unpackArchive } from "../archive.ts";
import type { OperationOf } from "../requests.ts";
import { containerRunning, listContainers } from "./containers.ts";
import { ensureLinuxTemplate, templateState } from "./linux-template.ts";
import { linuxAllocation, qemuArguments, qemuImg, readLinuxSettings, templateDir } from "./linux-settings.ts";
import type { LinuxSettings } from "./linux-settings.ts";
import { activeSession, jsonResult, poolDescription, startMachine, stopMachine, waitUntil } from "./machine.ts";
import type { ActiveSession, SessionFile, SessionPlace } from "./machine.ts";
import { hostIdentity, kvmArguments, outcomeText, StackError } from "./runtime.ts";
import { argumentsOf, filled, readLocalSettings, settingsOf, transferLimits } from "./settings.ts";
import { receiveArchive, sendArchive, sshAnswers, sshRun, unixQuote } from "./ssh.ts";
import type { SshTarget } from "./ssh.ts";
import type { LocalContext, LocalStack } from "./stack.ts";

/** Znaki niedozwolone w ścieżce pobrania: ścieżka trafia do polecenia powłoki maszyny bez cudzysłowu, żeby działały wzorce. */
const UNSAFE_PATH = /[\x00-\x1f'"`$\\;&|<>]/;
const READY_TEXT = "gotowe";

function knownHosts(dir: string): string {
  return join(dir, "known_hosts");
}

function targetOf(local: LocalContext, linux: LinuxSettings, dir: string, file: SessionFile): SshTarget {
  const port = file.ports[String(linux.FORWARD_PORT)];
  if (port === undefined) throw new StackError("sesja nie publikuje portu SSH");
  return { host: settingsOf(local).BIND_ADDRESS, port, user: linux.USER, knownHosts: knownHosts(dir) };
}

function activeTarget(local: LocalContext, linux: LinuxSettings): { active: ActiveSession; target: SshTarget } {
  const active = activeSession(local);
  return { active, target: targetOf(local, linux, active.place.dir, active.file) };
}

async function checkedSsh(local: LocalContext, target: SshTarget, remote: string, what: string, timeoutMs?: number): Promise<string> {
  const outcome = await sshRun(local, target, remote, timeoutMs === undefined ? {} : { timeoutMs });
  if (outcome.exitCode !== 0 || outcome.timedOut) throw new StackError(what + ": " + outcomeText(outcome, settingsOf(local)));
  return outcome.stdout;
}

/** Gotowość po starcie: odpowiedź SSH, katalogi pracy i opis systemu w polach odpowiedzi startu maszyn Danaco. */
async function linuxReady(local: LocalContext, linux: LinuxSettings, place: SessionPlace, file: SessionFile): Promise<Record<string, unknown>> {
  const target = targetOf(local, linux, place.dir, file);
  local.call.progress("Start maszyny Linux");
  const ready = await waitUntil(local, {
    timeoutMs: linux.START_S * 1000,
    intervalMs: settingsOf(local).READY_INTERVAL_S * 1000,
    check: () => sshAnswers(local, target, "echo " + READY_TEXT, READY_TEXT),
    alive: () => containerRunning(local, place.name),
    stoppedText: "maszyna zakończyła pracę przy starcie",
  });
  if (!ready) throw new StackError("Linux nie odpowiedział w wyznaczonym czasie (" + linux.START_S + " s)");
  await checkedSsh(local, target, "mkdir -p " + unixQuote(linux.WORK_DIR) + " " + unixQuote(linux.PROGRAMS_DIR), "katalogi pracy");
  const described = (await sshRun(local, target, ". /etc/os-release; echo \"$PRETTY_NAME\"; nproc; free -g | awk '/Mem/{print $2}'")).stdout;
  const [system = null, vcpu = null, ram = null] = described.split("\n").map((line) => line.trim()).filter((line) => line !== "");
  const allocation = linuxAllocation(local, linux);
  return {
    start_s: Math.round((local.call.context.clock.now() - file.startedAt) / 100) / 10, tryb: "praca", gniazdo: file.slot, system, vcpu, ram_gb: ram,
    katalog_pracy: linux.WORK_DIR, programy: linux.PROGRAMS_DIR, przydzial: { vcpu: allocation.cpus, ram_mb: allocation.memoryMb },
  };
}

function linuxStart(local: LocalContext, linux: LinuxSettings): Promise<VmResult> {
  const template = templateDir(local);
  const forward = String(linux.FORWARD_PORT);
  return startMachine(local, {
    image: linux.IMAGE,
    ports: [forward],
    resolve: [forward],
    async prepare(place) {
      await ensureLinuxTemplate(local, linux);
      local.call.progress("Warstwa różnicowa nad wzorcem Debiana");
      const create = ["create", "-q", "-f", "qcow2", "-b", linux.TEMPLATE_MOUNT + "/" + linux.DISK_FILE, "-F", "qcow2", linux.SESSION_MOUNT + "/" + linux.DISK_FILE];
      await qemuImg(local, linux, [[template, linux.TEMPLATE_MOUNT, true], [place.dir, linux.SESSION_MOUNT, false]], create);
    },
    runArguments(place) {
      const network = ",hostfwd=tcp::" + linux.FORWARD_PORT + "-:" + linux.GUEST_SSH_PORT;
      return [
        "--user", hostIdentity(local.runtime, settingsOf(local)), ...kvmArguments(local.runtime, settingsOf(local)), ...argumentsOf(linux.RUN_ARGS),
        "-v", template + ":" + linux.TEMPLATE_MOUNT + ":ro", "-v", place.dir + ":" + linux.SESSION_MOUNT, "--entrypoint", linux.QEMU_PROGRAM, linux.IMAGE,
        ...qemuArguments(linux, linuxAllocation(local, linux), linux.SESSION_MOUNT + "/" + linux.DISK_FILE, network),
      ];
    },
    ready: (place, file) => linuxReady(local, linux, place, file),
  });
}

/** Bash w katalogu pracy z limitem; po przekroczeniu czasu cała grupa procesów polecenia w maszynie dostaje KILL. */
async function linuxExec(local: LocalContext, linux: LinuxSettings, operation: OperationOf<"exec">): Promise<VmResult> {
  if (operation.command.trim() === "" || operation.command.length > linux.COMMAND_MAX_CHARS) throw new StackError("polecenie musi mieć od 1 do " + linux.COMMAND_MAX_CHARS + " znaków");
  const { target } = activeTarget(local, linux);
  const pid = filled(linux.PID_FILE, { id: randomUUID() });
  const limit = Math.max(Math.floor(operation.commandTimeoutS), 1);
  const remote = "cd " + unixQuote(linux.WORK_DIR) + " && exec setsid bash -c 'echo $$ > " + pid + "; exec timeout -s KILL " + (limit + linux.KILL_MARGIN_S) + " bash -lc \"$0\"' " + unixQuote(operation.command) + " 2>&1";
  const outcome = await sshRun(local, target, remote, {
    timeoutMs: limit * 1000,
    onLine: (stream, line) => {
      if (stream === "stdout") local.call.output?.(line);
    },
  });
  if (!outcome.timedOut) return { code: outcome.exitCode ?? settingsOf(local).ERROR_CODE, stdout: outcome.stdout, stderr: outcome.stderr, timedOut: false, durationMs: 0 };
  await sshRun(local, target, "kill -KILL -\"$(cat " + pid + ")\" 2>/dev/null; rm -f " + pid + "; true", { signal: new AbortController().signal }).catch(() => undefined);
  return { code: local.call.settings.numbers.TIMEOUT_CODE, stdout: outcome.stdout, stderr: "przekroczony czas polecenia (" + limit + " s)", timedOut: true, durationMs: 0 };
}

async function linuxUpload(local: LocalContext, linux: LinuxSettings, operation: OperationOf<"upload">): Promise<VmResult> {
  const { target } = activeTarget(local, linux);
  const packed = await packDirectory(operation.sourceDir, transferLimits(settingsOf(local), "upload"));
  const work = unixQuote(linux.WORK_DIR);
  if (operation.replace) await checkedSsh(local, target, "find " + work + " -mindepth 1 -delete", "wyczyszczenie katalogu pracy");
  local.call.progress("Kopiowanie " + packed.files + " plików do " + linux.WORK_DIR);
  const outcome = await sendArchive(local, target, packed.bytes, "set -o pipefail; mkdir -p " + work + " && base64 -d | tar -xzf - --no-same-owner -C " + work, local.call.request.timeoutS * 1000);
  if (outcome.exitCode !== 0) throw new StackError("kopiowanie projektu do maszyny nie powiodło się: " + outcomeText(outcome, settingsOf(local)));
  return jsonResult({ plikow: packed.files, bajtow: packed.size, katalog_pracy: linux.WORK_DIR, zastapiono: operation.replace, pominiete: packed.skipped });
}

function checkDownloadPaths(local: LocalContext, linux: LinuxSettings, paths: readonly string[]): void {
  if (paths.length === 0 || paths.length > settingsOf(local).DOWNLOAD_MAX_PATHS) throw new StackError("podaj od 1 do " + settingsOf(local).DOWNLOAD_MAX_PATHS + " ścieżek wyników względem " + linux.WORK_DIR);
  for (const path of paths) {
    if (path.trim() === "" || path.startsWith("/") || path.split("/").includes("..") || UNSAFE_PATH.test(path)) throw new StackError("niedozwolona ścieżka wyników: " + JSON.stringify(path));
  }
}

/** Pliki katalogu pracy jako tar.gz (dowiązania rozwinięte) rozpakowane do `targetDir` z kontrolą archiwów maszyn Danaco. */
async function linuxDownload(local: LocalContext, linux: LinuxSettings, operation: OperationOf<"download">): Promise<VmResult> {
  checkDownloadPaths(local, linux, operation.paths);
  const { target } = activeTarget(local, linux);
  const found = operation.paths.map((path) => "$(ls -d " + path + " 2>/dev/null)").join(" ");
  const remote = "cd " + unixQuote(linux.WORK_DIR) + " && set -- " + found + "; [ $# -gt 0 ] || exit 3; set -o pipefail; tar --hard-dereference -chzf - \"$@\" | base64 -w 0";
  local.call.progress("Kopiowanie wyników z maszyny");
  const { outcome, data } = await receiveArchive(local, target, remote, local.call.request.timeoutS * 1000);
  if (outcome.exitCode === 3) throw new StackError("nie znaleziono żadnej ze wskazanych ścieżek w " + linux.WORK_DIR);
  if (outcome.exitCode !== 0 && outcome.exitCode !== 1) throw new StackError("kopiowanie wyników nie powiodło się: " + outcomeText(outcome, settingsOf(local)));
  const unpacked = await unpackArchive(data, operation.targetDir, transferLimits(settingsOf(local), "results"), true);
  return jsonResult({ plikow: unpacked.files, bajtow: unpacked.size, pominiete: [] });
}

async function linuxPool(local: LocalContext, linux: LinuxSettings): Promise<Record<string, unknown>> {
  return poolDescription(local, "linux", await listContainers(local, "linux"), { wzorzec: templateState(local, linux) });
}

async function linuxOperation(local: LocalContext, linux: LinuxSettings): Promise<VmResult> {
  const operation = local.call.request.operation;
  switch (operation.op) {
    case "pools":
      return jsonResult({ linux: await linuxPool(local, linux) });
    case "status":
      return jsonResult(await linuxPool(local, linux));
    case "start":
      return linuxStart(local, linux);
    case "stop":
      return stopMachine(local, linux.IMAGE);
    case "exec":
      return linuxExec(local, linux, operation);
    case "upload":
      return linuxUpload(local, linux, operation);
    case "download":
      return linuxDownload(local, linux, operation);
    default:
      throw new StackError("pula linux to maszyna bez ekranu i bez operacji " + operation.op + " — wyniki sprawdzaj poleceniem albo pobierz");
  }
}

const LINUX_STACK: LocalStack = {
  environment: "linux",
  requirements(env) {
    const linux = readLinuxSettings(env);
    const local = readLocalSettings(env);
    return { kvm: true, cpus: linux.MIN_CPUS, memoryMb: linux.MIN_MEMORY_MB, diskGb: linux.MIN_DISK_GB, programs: [local.SSH_PROGRAM, local.SSH_KEYGEN_PROGRAM] };
  },
  execute: (local) => linuxOperation(local, readLinuxSettings(local.call.context.env)),
};

export { LINUX_STACK, linuxExec, linuxUpload, linuxDownload, checkDownloadPaths };
