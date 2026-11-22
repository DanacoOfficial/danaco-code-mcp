// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { createHash } from "node:crypto";
import { chmodSync, copyFileSync, existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { defineTool } from "../../core/index.ts";
import type { EnvSource, PermissionDecision } from "../../core/index.ts";
import { createHarness } from "../../core/testing.ts";
import type { TestHarness } from "../../core/testing.ts";
import type { FormCapability, VmResult } from "../backend.ts";
import { createLocalBackend } from "../local/backend.ts";
import type { LocalStacks } from "../local/backend.ts";
import type { Pool } from "../names.ts";
import type { VmOperation, VmRequest } from "../requests.ts";
import { readVmSettings } from "../settings.ts";
import { FIXTURES, temporaryDirectory } from "./helpers.ts";

const SUBSTITUTES = ["docker", "podman", "ssh", "scp", "ssh-keygen", "qemu-img"] as const;

/** Wynik backendu z notatkami postępu i wierszami wyjścia polecenia. */
interface Reply extends VmResult {
  progress: string[];
  output: string[];
}

interface CallOptions {
  vmSession?: string;
  profile?: string;
  timeoutS?: number;
}

interface LocalHarness {
  harness: TestHarness;
  root: string;
  storage: string;
  kvm: string;
  run(environment: Pool, operation: VmOperation, options?: CallOptions): Promise<Reply>;
  capability(environment: Pool): Promise<FormCapability>;
  calls(): { kind: string; args: string[] }[];
  scripts(): { port: number; user: string; script: string }[];
  mark(name: string, content?: string): void;
  /** Nazwa kontenera formy lokalnej: `danaco-vm-<środowisko>-<skrót katalogu stanu>-<końcówka>`. */
  name(environment: Pool, suffix: string): string;
  /** Katalog roboczy testu pod korzeniem wykonawcy, usuwany razem z nim. */
  directory(name: string): string;
  close(): Promise<void>;
}

interface LocalHarnessOptions {
  env?: EnvSource;
  stacks?: LocalStacks;
  programs?: readonly string[];
  permission?: (target: string) => PermissionDecision;
}

function jsonLines<T>(path: string): T[] {
  if (!existsSync(path)) return [];
  return readFileSync(path, "utf8")
    .split("\n")
    .filter((line) => line !== "")
    .map((line) => JSON.parse(line) as T);
}

/**
 * Wykonawca z narzędziem testowym wywołującym backend formy lokalnej z prawdziwym kontekstem (procesy przez
 * `context.spawn`) i programami zastępczymi docker, podman, ssh, scp, ssh-keygen i qemu-img na początku `PATH`.
 */
function localHarness(options: LocalHarnessOptions = {}): LocalHarness {
  const root = temporaryDirectory("danaco-vm-local-");
  const bin = join(root, "bin");
  mkdirSync(bin);
  for (const name of options.programs ?? SUBSTITUTES) {
    copyFileSync(join(FIXTURES, name === "podman" ? "docker" : name), join(bin, name));
    chmodSync(join(bin, name), 0o755);
  }
  const storage = join(root, "storage");
  const kvm = join(root, "kvm");
  writeFileSync(kvm, "", { mode: 0o660 });
  const env: EnvSource = {
    PATH: bin + ":" + dirname(process.execPath),
    DANACO_TEST_VM_ROOT: root,
    DANACO_VM_LOCAL_STORAGE_DIR: storage,
    DANACO_VM_LOCAL_KVM_DEVICE: kvm,
    DANACO_VM_LOCAL_READY_INTERVAL_S: "0.01",
    DANACO_VM_LOCAL_LINUX_TEMPLATE_POLL_S: "0.01",
    DANACO_VM_LOCAL_WINDOWS_TEMPLATE_POLL_S: "0.01",
    DANACO_VM_LOCAL_LINUX_MIN_CPUS: "1",
    DANACO_VM_LOCAL_LINUX_MIN_MEMORY_MB: "1",
    DANACO_VM_LOCAL_LINUX_MIN_DISK_GB: "0",
    DANACO_VM_LOCAL_WINDOWS_MIN_CPUS: "1",
    DANACO_VM_LOCAL_WINDOWS_MIN_MEMORY_MB: "1",
    DANACO_VM_LOCAL_WINDOWS_MIN_DISK_GB: "0",
    DANACO_TOOLS_CORE_RESULT_LIMIT: "100000",
    ...options.env,
  };
  const backend = createLocalBackend(options.stacks);
  const probe = defineTool({
    name: "VmLocalProbe",
    description: "Wywołuje backend formy lokalnej z żądaniem testu albo sprawdza zdolność środowiska.",
    sideEffects: "exec",
    inputSchema: {
      type: "object",
      properties: {
        request: { type: "object", description: "Żądanie backendu. Domyślnie brak." },
        environment: { type: "string", description: "Środowisko sprawdzenia zdolności. Domyślnie brak." },
      },
      additionalProperties: false,
    },
    async run(input, context) {
      const settings = readVmSettings(context.env);
      if (input["request"] === undefined) return { text: "ok", data: await backend.capability(input["environment"] as Pool, context, settings) };
      const progress: string[] = [];
      const output: string[] = [];
      const result = await backend.execute({ request: input["request"] as VmRequest, context, settings, progress: (text) => progress.push(text), output: (line) => output.push(line) });
      return { text: "ok", data: { ...result, progress, output } };
    },
  });
  const decide = options.permission;
  const harness = createHarness([probe], {
    program: "vm",
    env,
    ...(decide === undefined ? {} : { overrides: { permission: async (request) => decide(String(request.target ?? "")) } }),
  });
  const submit = async (input: Record<string, unknown>): Promise<unknown> => (await harness.channel.result(harness.executor.submit("VmLocalProbe", input).id)).data;
  return {
    harness,
    root,
    storage,
    kvm,
    run: async (environment, operation, call = {}) => {
      const request: VmRequest = { environment, vmSession: call.vmSession ?? "s1", profile: call.profile ?? "", timeoutS: call.timeoutS ?? 600, operation };
      return (await submit({ request })) as Reply;
    },
    capability: async (environment) => (await submit({ environment })) as FormCapability,
    calls: () => jsonLines(join(root, "calls.jsonl")),
    scripts: () => jsonLines(join(root, "ssh.jsonl")),
    mark: (name, content = "") => writeFileSync(join(root, name), content),
    name: (environment, suffix) => "danaco-vm-" + environment + "-" + createHash("sha256").update(join(storage, environment)).digest("hex").slice(0, 8) + "-" + suffix,
    directory: (name) => {
      mkdirSync(join(root, "work", name), { recursive: true });
      return join(root, "work", name);
    },
    close: async () => {
      await harness.executor.shutdown();
      harness.cleanup();
      rmSync(root, { recursive: true, force: true });
    },
  };
}

/** Odpowiedź JSON operacji jako obiekt. */
function responseOf(reply: VmResult): Record<string, unknown> {
  return JSON.parse(reply.stdout) as Record<string, unknown>;
}

export { SUBSTITUTES, localHarness, responseOf };
export type { LocalHarness, Reply };
