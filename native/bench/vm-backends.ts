// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { appendFileSync, copyFileSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import type { BackendCall, OperationName, OperationOf, VmBackend, VmBackends, VmForm, VmOperation, VmResult } from "../vm/index.ts";

const CALLS_LOG = "calls.log";
const RESULT_FILE = "wynik.txt";
const RESULT_TEXT = "bench\n";
const SCREEN_FILE = "screen.png";

interface Files {
  directory: string;
  environment: string;
  read(name: string): string;
}

type Handlers = { [N in OperationName]: (operation: OperationOf<N>, files: Files) => string };

function commandOutput(command: string): string {
  if (command.startsWith("find . -type f")) return RESULT_FILE + "\t6\n";
  if (command.startsWith("Get-ChildItem")) return ".\\" + RESULT_FILE + "\t6\n";
  return RESULT_TEXT;
}

function download(targetDir: string): string {
  mkdirSync(targetDir, { recursive: true });
  writeFileSync(join(targetDir, RESULT_FILE), RESULT_TEXT);
  return "pobrano 1 plik (6 B) do " + targetDir + "\n";
}

function sheet(targetFile: string, files: Files): string {
  if (targetFile !== "") copyFileSync(join(files.directory, SCREEN_FILE), targetFile);
  return files.read("sheet.json");
}

/** Odpowiedzi w układzie zamiennika procesowego strony MCP, z tych samych plików odpowiedzi (`local.ts`, `writeVmClient`). */
const HANDLERS: Handlers = {
  pools: (_operation, files) => files.read("pools.json"),
  status: (_operation, files) => files.read("status-" + files.environment + ".json"),
  start: (_operation, files) => "kolejka: wolne gniazdo 1 z 2\nstart maszyny " + files.environment + " z czystego wzorca\nmaszyna gotowa\n",
  stop: () => "sesja zatrzymana, dane maszyny usuniete\n",
  exec: (operation) => commandOutput(operation.command),
  upload: (operation) => "przeslano katalog " + operation.sourceDir + "\n",
  download: (operation) => download(operation.targetDir),
  screenshot: (operation, files) => {
    copyFileSync(join(files.directory, SCREEN_FILE), operation.targetFile);
    return "zrzut zapisany: " + operation.targetFile + "\n";
  },
  pointer: (operation) => "wykonano: " + operation.actions.length + " akcji\n",
  touch: (operation) => "wykonano: " + operation.action.action + "\n",
  install: (operation) => "Success: zainstalowano " + operation.file + "\n",
  launch: (operation) => "Starting: Intent { cmp=" + operation.packageName + " }\n",
  ui: (_operation, files) => files.read("ui.json"),
  logcat: (_operation, files) => files.read("logcat.txt"),
  render: (_operation, files) => files.read("renders.json"),
  sheet: (operation, files) => sheet(operation.targetFile, files),
  preview: (_operation, files) => files.read("preview.json"),
  profile: (operation) => "profil zmieniony na " + operation.next + "\n",
};

function answer(call: BackendCall, directory: string): string {
  const files: Files = { directory, environment: call.request.environment, read: (name) => readFileSync(join(directory, name), "utf8") };
  const handler = HANDLERS[call.request.operation.op] as (operation: VmOperation, files: Files) => string;
  return handler(call.request.operation, files);
}

/** Backend pomiaru: forma zawsze dostępna, każde wykonanie dopisuje wiersz do `calls.log` jak zamiennik procesowy. */
function benchBackend(form: VmForm, directory: string): VmBackend {
  return {
    form,
    capability: async (environment) => ({ form, environment, available: true, reasons: [], details: { pomiar: directory } }),
    async execute(call): Promise<VmResult> {
      appendFileSync(join(directory, CALLS_LOG), call.request.environment + " " + call.request.operation.op + "\n");
      const started = performance.now();
      const stdout = answer(call, directory);
      return { code: 0, stdout, stderr: "", timedOut: false, durationMs: performance.now() - started };
    },
  };
}

/** Backendy obu form strony natywnej pomiaru, odpowiadające z katalogu zamiennika klienta maszyn. */
function benchVmBackends(directory: string): VmBackends {
  return { local: benchBackend("local", directory), cloud: benchBackend("cloud", directory) };
}

export { benchVmBackends };
