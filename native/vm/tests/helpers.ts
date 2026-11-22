// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import type { ToolContext } from "../../core/index.ts";
import { packToFile } from "../archive.ts";
import type { ArchiveLimits, PackResult } from "../archive.ts";
import { createHarness } from "../../core/testing.ts";
import type { HarnessOptions, TestHarness } from "../../core/testing.ts";
import type { BackendCall, FormCapability, VmBackend, VmForm, VmResult } from "../backend.ts";
import { tools } from "../index.ts";
import type { Pool } from "../names.ts";
import { encodePng } from "../png.ts";
import type { OperationName, OperationOf, VmRequest } from "../requests.ts";

type Reply = Partial<VmResult> | ((request: VmRequest, call: BackendCall) => Partial<VmResult> | Promise<Partial<VmResult>>);
type RequestOf<N extends OperationName> = VmRequest & { operation: OperationOf<N> };

/** Backend zastępczy formy: zapisuje żądania i sprawdzenia zdolności, odpowiada według rodzaju operacji. */
class StubBackend implements VmBackend {
  readonly form: VmForm;
  readonly requests: VmRequest[] = [];
  readonly probes: Pool[] = [];
  available = true;
  reasons: string[] = [];
  details: Record<string, string> = {};
  readonly #replies = new Map<OperationName, Reply>();

  constructor(form: VmForm) {
    this.form = form;
    this.details = { host: "stub-" + form };
  }

  on(operation: OperationName, reply: Reply): this {
    this.#replies.set(operation, reply);
    return this;
  }

  /** Forma niedostępna z podanymi powodami. */
  unavailable(...reasons: string[]): this {
    this.available = false;
    this.reasons = reasons;
    return this;
  }

  of<N extends OperationName>(operation: N): RequestOf<N>[] {
    return this.requests.filter((request): request is RequestOf<N> => request.operation.op === operation);
  }

  async capability(environment: Pool, _context: ToolContext): Promise<FormCapability> {
    this.probes.push(environment);
    return { form: this.form, environment, available: this.available, reasons: this.available ? [] : this.reasons, details: this.available ? this.details : {} };
  }

  async execute(call: BackendCall): Promise<VmResult> {
    this.requests.push(call.request);
    const reply = this.#replies.get(call.request.operation.op);
    const partial = typeof reply === "function" ? await reply(call.request, call) : (reply ?? {});
    return { code: 0, stdout: "", stderr: "", timedOut: false, durationMs: 1200, ...partial };
  }
}

/** Ścieżka hosta żądania: `targetDir` pobrania i odbioru renderu, `targetFile` zrzutu i arkusza, `sourceDir` wysyłki. */
function hostPath(request: VmRequest): string {
  const operation = request.operation;
  if (operation.op === "render") return operation.render.mode === "fetch" ? operation.render.targetDir : "";
  if ("targetDir" in operation) return operation.targetDir;
  if ("targetFile" in operation) return operation.targetFile;
  return "sourceDir" in operation ? operation.sourceDir : "";
}

function commandOf(request: VmRequest): string {
  return request.operation.op === "exec" ? request.operation.command : "";
}

/** Katalogi tymczasowe utworzone przez testy; usuwa je `cleanup` wykonawcy testowego albo `removeTemporary` w plikach testów bez wykonawcy. */
const created: string[] = [];

function temporaryDirectory(prefix: string): string {
  const directory = mkdtempSync(join(process.env["TMPDIR"] ?? tmpdir(), prefix));
  created.push(directory);
  return directory;
}

function removeTemporary(): void {
  for (const directory of created.splice(0)) rmSync(directory, { recursive: true, force: true });
}

/** Archiwum katalogu w pamięci testu: pakowanie do pliku w katalogu tymczasowym i odczyt bajtów. */
async function packBytes(source: string, limits: ArchiveLimits, compress = true): Promise<PackResult & { data: Uint8Array }> {
  const packed = await packToFile(source, join(temporaryDirectory("danaco-vm-packed-"), "archiwum.tar.gz"), limits, compress);
  return { ...packed, data: new Uint8Array(readFileSync(packed.path)) };
}

function writeTree(root: string, files: Record<string, string | Uint8Array>): void {
  for (const [path, content] of Object.entries(files)) {
    mkdirSync(dirname(join(root, path)), { recursive: true });
    writeFileSync(join(root, path), content);
  }
}

const SKILL = "# Maszyna\n\nWstęp.\n\n## Start i praca\n\nNajpierw start.\n\n## Pułapki\n\nUwaga na dane.\n";
const FIXTURES = join(import.meta.dir, "fixtures");

function machine(system: string, skill: string): Record<string, unknown> {
  return {
    system,
    description: "Opis maszyny " + system + " do budowy i testów.",
    skill,
    slots: 2,
    resources: { cpu: "8", ram: "16G" },
    limits: { command_max_s: 7200, upload_max_mb: 2048, results_max_mb: 2048, reserve: 0 },
    role_limits: { nexus: { slots_max: 2, session_max_s: 7200, idle_s: 900 }, agent: { slots_max: 1, session_max_s: 3600, idle_s: 90 } },
    permissions: "administrator",
    template: { header: "wzorzec", tools: "git, bun; brak: docker" },
  };
}

/** Tworzy katalog programów z wykazem maszyn i skillami; zwraca jego ścieżkę. */
function createCatalog(): string {
  const root = temporaryDirectory("danaco-vm-catalog-");
  const vms = {
    command: "danaco-vm",
    common_skill: "maszyny-wirtualne",
    queue: ["nexus", "agent"],
    vms: {
      linux: machine("Debian 13", "maszyna-linux"),
      windows: machine("Windows 11", "maszyna-windows"),
      android: machine("Android 15", "android-emulator"),
      "design-studio-graphics": { ...machine("sandbox", "vm-design-studio"), profiles: ["grafika", "strony"] },
      "design-studio-3d": { ...machine("sandbox", "vm-design-studio"), profiles: ["3d"] },
    },
    groups: { "design-studio": ["design-studio-graphics", "design-studio-3d"] },
  };
  writeTree(root, { "vms.json": JSON.stringify(vms) });
  for (const skill of ["maszyna-linux", "maszyna-windows", "android-emulator", "vm-design-studio"]) writeTree(root, { ["skills/" + skill + "/SKILL.md"]: SKILL });
  return root;
}

interface VmHarness extends TestHarness {
  local: StubBackend;
  cloud: StubBackend;
  /** Backend formy wybieranej domyślnie (`auto` przy dostępnej formie lokalnej). */
  backend: StubBackend;
  catalog: string;
  /** Wywołuje narzędzie i zwraca treść zdarzenia wyniku. */
  call(tool: string, input?: Record<string, unknown>): Promise<{ text: string; isError: boolean; data: unknown; state: string }>;
}

/** Adresy czterech chmur na nieistniejącym gnieździe w `$TMPDIR`: wbudowany backend chmury nie sięga w testach gniazda usługi maszyn. */
function closedClouds(): Record<string, string> {
  const socket = "unix://" + join(temporaryDirectory("danaco-vm-cloud-"), "brak.sock");
  return Object.fromEntries(["LINUX", "WINDOWS", "ANDROID", "DESIGN_STUDIO"].map((name) => ["DANACO_VM_CLOUD_" + name + "_ENDPOINT", socket]));
}

/** Wykonawca z narzędziami programu, backendami zastępczymi obu form i katalogiem wzorców w katalogu tymczasowym. */
function createVmHarness(options: HarnessOptions = {}): VmHarness {
  const local = new StubBackend("local");
  const cloud = new StubBackend("cloud");
  const catalog = createCatalog();
  const harness = createHarness(tools, {
    ...options,
    program: "vm",
    env: {
      ...closedClouds(),
      DANACO_VM_LOCAL_CATALOG_DIR: catalog,
      DANACO_VM_LOCAL_CATALOG_SYNC_PROGRAM: join(FIXTURES, "rsync"),
      XDG_CACHE_HOME: temporaryDirectory("danaco-vm-cache-"),
      DANACO_CODE_CLI_SESSION_ID: "abcd1234-0000-0000-0000-000000000000",
      DANACO_TOOLS_CORE_RESULT_LIMIT: "20000",
      ...options.env,
    },
    services: { vm_backends: { local, cloud }, ...options.services },
  });
  return {
    ...harness,
    local,
    cloud,
    backend: local,
    catalog,
    cleanup() {
      harness.cleanup();
      removeTemporary();
    },
    async call(tool, input = {}) {
      const receipt = harness.executor.submit(tool, input);
      if (!receipt.accepted) return { text: receipt.text, isError: true, data: null, state: "rejected" };
      const event = await harness.channel.result(receipt.id);
      return { text: event.text, isError: event.isError, data: event.data, state: event.state };
    },
  };
}

/** Obraz PNG o jednolitym tle z opcjonalnym prostokątem innej barwy. */
function samplePng(width: number, height: number, mark?: { x: number; y: number; width: number; height: number }): Uint8Array {
  const pixels = new Uint8Array(width * height * 4).fill(255);
  if (mark !== undefined) {
    for (let row = mark.y; row < mark.y + mark.height; row += 1) for (let column = mark.x; column < mark.x + mark.width; column += 1) pixels.set([200, 0, 0, 255], (row * width + column) * 4);
  }
  return encodePng({ width, height, pixels });
}

export { StubBackend, FIXTURES, hostPath, commandOf, temporaryDirectory, removeTemporary, packBytes, writeTree, createCatalog, createVmHarness, samplePng, SKILL };
export type { VmHarness, RequestOf };
