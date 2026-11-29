// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { spawn } from "node:child_process";
import type { ChildProcess } from "node:child_process";
import { chmodSync, mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { deflateSync } from "node:zlib";

const VM_CLIENT_NAME = "danaco-vm";
const VM_POOLS = ["linux", "windows", "android", "design-studio"];
const SCREEN_WIDTH = 320;
const SCREEN_HEIGHT = 240;
const WEB_START_TIMEOUT_MS = 10_000;
const PNG_SIGNATURE = [137, 80, 78, 71, 13, 10, 26, 10];

/** Zamiennik klienta maszyn: stałe odpowiedzi w układzie klienta, bez maszyny i bez gniazda puli. */
const VM_CLIENT = String.raw`#!/bin/sh
here='@DIR@'
echo "$*" >> "$here/calls.log"
if [ "$1" = "--zadanie" ]; then shift 2; fi
if [ "$1" = "strefy" ]; then cat "$here/pools.json"; exit 0; fi
pool=$1
operation=$2
shift 2
case "$operation" in
  stan) cat "$here/status-$pool.json" ;;
  start) printf 'kolejka: wolne gniazdo 1 z 2\nstart maszyny %s z czystego wzorca\nmaszyna gotowa\n' "$pool" ;;
  stop) echo "sesja zatrzymana, dane maszyny usuniete" ;;
  shell | ssh)
    case "$1" in
      "find . -type f"*) printf 'wynik.txt\t6\n' ;;
      Get-ChildItem*) printf '.\\wynik.txt\t6\n' ;;
      *) echo "bench" ;;
    esac ;;
  pobierz)
    while [ $# -gt 1 ] && [ "$1" != "--do" ]; do shift; done
    mkdir -p "$2" && printf 'bench\n' > "$2/wynik.txt"
    echo "pobrano 1 plik (6 B) do $2" ;;
  przeslij) echo "przeslano katalog $1" ;;
  ekran) cat "$here/screen.png" > "$1" && echo "zrzut zapisany: $1" ;;
  vnc | dotknij | przesun | pisz | klawisz) echo "wykonano: $operation $*" ;;
  instaluj) echo "Success: zainstalowano $1" ;;
  uruchom) echo "Starting: Intent { cmp=$1 }" ;;
  ui) cat "$here/ui.json" ;;
  logcat) cat "$here/logcat.txt" ;;
  renderuj) cat "$here/renders.json" ;;
  arkusz)
    if [ "$1" = "--do" ]; then cat "$here/screen.png" > "$2"; fi
    cat "$here/sheet.json" ;;
  podglad) cat "$here/preview.json" ;;
  zmien-profil) echo "profil zmieniony na $1" ;;
  *) echo "nieznana operacja: $operation" >&2; exit 2 ;;
esac
`;

function pretty(value: unknown): string {
  return JSON.stringify(value, null, 2) + "\n";
}

/** Stan puli w układzie klienta maszyn: dwa gniazda, bez sesji i bez kolejki. */
function poolState(pool: string): Record<string, unknown> {
  return {
    strefa: pool,
    katalog: "/danaco-nexus/danaco-vm/" + pool,
    wolumen_gb: 29.4,
    wolne_gb: 24.6,
    gniazda: 2,
    profile: [],
    sesje: [],
    sesja: null,
    kolejka: [],
    maszyna: "zatrzymana",
    wzorzec: { jest: true, rozmiar_gb: 4.44, zbudowany: "2026-10-02 16:43", system: "wzorzec pomiaru" },
    warstwy_sesji_gb: 0,
    migawki: [],
    maszyny: { "1": "zatrzymana", "2": "zatrzymana" },
  };
}

function uiTree(): Record<string, unknown> {
  const labels = ["Zaloguj", "Anuluj", "Ustawienia", "Pomoc", "Dalej", "Wstecz"];
  return {
    elementy: labels.map((label, index) => ({ tekst: label, id: "pl.danaco.bench:id/przycisk_" + String(index), klikalny: true, srodek: [160, 200 + index * 120], klasa: "android.widget.Button" })),
  };
}

function logcat(): string {
  const lines = Array.from({ length: 30 }, (_unused, index) => "11-19 12:00:" + String(index).padStart(2, "0") + ".000  1234  1234 W BenchTag: ostrzezenie probne " + String(index % 5));
  return lines.join("\n") + "\n";
}

function pngChunk(type: string, data: Uint8Array): Buffer {
  const body = Buffer.concat([Buffer.from(type, "latin1"), data]);
  const frame = Buffer.alloc(body.length + 8);
  frame.writeUInt32BE(data.length, 0);
  body.copy(frame, 4);
  frame.writeUInt32BE(Number(Bun.hash.crc32(body)), body.length + 4);
  return frame;
}

/** Obraz PNG RGBA 8-bitowy bez przeplotu: białe tło i prostokąt innej barwy. */
function screenImage(): Buffer {
  const stride = SCREEN_WIDTH * 4 + 1;
  const raw = Buffer.alloc(stride * SCREEN_HEIGHT, 255);
  for (let row = 0; row < SCREEN_HEIGHT; row += 1) {
    raw[row * stride] = 0;
    if (row < 40 || row >= 80) continue;
    for (let column = 40; column < 120; column += 1) raw.set([200, 0, 0, 255], row * stride + 1 + column * 4);
  }
  const header = Buffer.alloc(13);
  header.writeUInt32BE(SCREEN_WIDTH, 0);
  header.writeUInt32BE(SCREEN_HEIGHT, 4);
  header.set([8, 6, 0, 0, 0], 8);
  return Buffer.concat([Buffer.from(PNG_SIGNATURE), pngChunk("IHDR", header), pngChunk("IDAT", deflateSync(raw)), pngChunk("IEND", new Uint8Array(0))]);
}

/** Zapisuje zamiennik klienta maszyn z plikami odpowiedzi; zwraca katalog do dopisania na początku `PATH`. */
function writeVmClient(directory: string): string {
  mkdirSync(directory, { recursive: true });
  const files: Record<string, string | Buffer> = {
    "pools.json": pretty(Object.fromEntries(VM_POOLS.map((pool) => [pool, poolState(pool)]))),
    "ui.json": pretty(uiTree()),
    "logcat.txt": logcat(),
    "renders.json": pretty({ rendery: [], obciazenie: { trwa: 0, w_kolejce: 0, rownolegle: 1 } }),
    "sheet.json": pretty({ arkusz_id: "bench-0001", ocena: { kontrast: "ok", siatka: "ok" }, profil: "grafika", zmieniony: "2026-11-19 12:00:00" }),
    "preview.json": pretty({ tunel: "ssh -N -L 6080:127.0.0.1:6080 danaco-nexus", adres: "http://127.0.0.1:6080/vnc.html", profil: "grafika" }),
    "screen.png": screenImage(),
  };
  for (const pool of VM_POOLS) files["status-" + pool + ".json"] = pretty(poolState(pool));
  for (const [name, content] of Object.entries(files)) writeFileSync(join(directory, name), content);
  const client = join(directory, VM_CLIENT_NAME);
  writeFileSync(client, VM_CLIENT.replace("@DIR@", directory));
  chmodSync(client, 0o755);
  return directory;
}

interface WebServer {
  /** Adres bazowy serwera, bez ukośnika na końcu. */
  url: string;
  close(): Promise<void>;
}

function stopProcess(child: ChildProcess): Promise<void> {
  if (child.exitCode !== null || child.signalCode !== null) return Promise.resolve();
  return new Promise((resolve) => {
    child.once("exit", () => resolve());
    child.kill("SIGTERM");
  });
}

/** Uruchamia lokalny serwer stron próbnych w osobnym procesie; null, gdy serwer nie poda portu w limicie czasu. */
function startWebServer(env: Record<string, string | undefined>): Promise<WebServer | null> {
  const child = spawn(process.execPath, [join(import.meta.dir, "web-server.ts")], { env: env as NodeJS.ProcessEnv, stdio: ["ignore", "pipe", "ignore"] });
  return new Promise((resolve) => {
    let output = "";
    const fail = (): void => {
      clearTimeout(timer);
      void stopProcess(child).then(() => resolve(null));
    };
    const timer = setTimeout(fail, WEB_START_TIMEOUT_MS);
    child.once("error", fail);
    child.once("exit", fail);
    child.stdout?.setEncoding("utf8");
    child.stdout?.on("data", (chunk: string) => {
      output += chunk;
      const found = /^port (\d+)$/m.exec(output);
      if (found === null) return;
      clearTimeout(timer);
      child.removeListener("exit", fail);
      resolve({ url: "http://127.0.0.1:" + String(found[1]), close: () => stopProcess(child) });
    });
  });
}

export { writeVmClient, startWebServer, screenImage, VM_CLIENT_NAME, VM_POOLS, SCREEN_WIDTH, SCREEN_HEIGHT };
export type { WebServer };
