// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { expect, test } from "bun:test";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { Isolation, defineTool, hideArguments, isolatedCommand, systemProgram } from "../index.ts";
import type { SpawnOutcome } from "../index.ts";
import { createHarness } from "../testing.ts";

/** Narzędzie próbne: uruchamia polecenie z żądaniem izolacji i oddaje wynik procesu. */
const probe = defineTool<{ script: string }>({
  name: "TestIsolated",
  description: "Uruchamia skrypt powłoki w izolacji od katalogów stanu Operatora.",
  sideEffects: "exec",
  inputSchema: { type: "object", properties: { script: { type: "string", description: "Skrypt powłoki. Domyślnie brak (wymagany)." } }, required: ["script"], additionalProperties: false },
  run: async (input, context) => {
    const outcome: SpawnOutcome = await context.spawn({ argv: ["/bin/sh", "-c", input.script], isolate: true, captureChars: 2000 });
    return { text: outcome.stdout.trim(), data: { isolated: outcome.isolated, exitCode: outcome.exitCode, signal: outcome.signal, pid: outcome.pid } };
  },
});

test("polecenie izolacji: unshare zastępuje się poleceniem po przesłonięciu ścieżek, bwrap przesłania katalog i plik", () => {
  const harness = createHarness([]);
  try {
    const directory = join(harness.sessionDir, "stan");
    const file = join(harness.sessionDir, "plik.json");
    mkdirSync(directory);
    writeFileSync(file, "{}");
    const missing = join(harness.sessionDir, "brak");
    expect(hideArguments([directory, file, missing])).toEqual(["--tmpfs", directory, "--ro-bind", "/dev/null", file]);
    const unshare = isolatedCommand({ mechanism: "unshare", program: "unshare" }, [directory, file], ["echo", "x"]) as string[];
    expect(unshare.slice(0, 2)).toEqual([String(systemProgram("unshare")), "--user"]);
    expect(unshare).toContain("--mount");
    expect(unshare).toContain("--map-user=" + String(process.getuid?.()));
    expect(unshare.slice(-7)).toEqual([String(systemProgram("mount")), String(systemProgram("setpriv")), "2", directory, file, "echo", "x"]);
    expect(unshare.filter((part) => ["unshare", "mount", "setpriv"].includes(part))).toEqual([]);
    const bwrap = isolatedCommand({ mechanism: "bwrap", program: "/opt/bwrap" }, [directory, file], ["echo", "x"]);
    expect(bwrap).toEqual(["/opt/bwrap", "--dev-bind", "/", "/", "--tmpfs", directory, "--ro-bind", "/dev/null", file, "--", "echo", "x"]);
    expect(isolatedCommand({ mechanism: "unshare", program: "nie-ma-takiego-programu" }, [], ["echo"])).toBe("brak programu nie-ma-takiego-programu");
    expect(systemProgram("nie-ma-takiego-programu")).toBeNull();
  } finally {
    harness.cleanup();
  }
});

test("samosprawdzenie z programem, którego nie ma: izolacja niedostępna z przyczyną, polecenie bez zmian", async () => {
  const harness = createHarness([]);
  try {
    const isolation = new Isolation({ env: { DANACO_TOOLS_CORE_ISOLATION_PROGRAM: "/nie/ma/programu" }, hidden: () => [harness.sessionDir], probeDirectory: harness.sessionDir });
    expect(isolation.current()).toBeNull();
    const status = await isolation.ready();
    expect(status).toMatchObject({ state: "unavailable", mechanism: null, hidden: [] });
    expect(status.reason).toContain("unshare: ");
    expect(isolation.current()).toEqual(status);
    expect(isolation.wrap(["echo", "x"])).toEqual(["echo", "x"]);
    expect(await isolation.ready()).toBe(status);
  } finally {
    harness.cleanup();
  }
});

test("proces z żądaniem izolacji nie widzi i nie zmienia katalogów stanu Operatora; PID, kod wyjścia i sygnał pozostają procesu polecenia", async () => {
  const harness = createHarness([probe]);
  try {
    const status = await harness.executor.isolation.ready();
    const session = harness.executor.session;
    const secret = session.write("operator-results/tajne.txt", "treść Operatora");
    const visible = session.write("results/jawne.txt", "treść jawna");
    const call = async (script: string): Promise<{ text: string; data: { isolated: boolean; exitCode: number | null; signal: string | null; pid: number } }> => {
      const event = await harness.channel.result(harness.executor.submit("TestIsolated", { script }).id);
      return { text: event.text, data: event.data as { isolated: boolean; exitCode: number | null; signal: string | null; pid: number } };
    };
    const read = await call('cat "' + secret + '" 2>/dev/null; echo "kod=$?"; cat "' + visible + '"; echo; echo zmiana > "' + secret + '"; echo "pid=$$"');
    expect(read.text).toContain("treść jawna");
    expect(readFileSync(secret, "utf8")).toBe("treść Operatora");
    if (status.state !== "available") {
      expect(read.data.isolated).toBe(false);
      return;
    }
    expect(status.hidden).toEqual([session.path("seal"), session.path("operator-results")]);
    expect(read.data.isolated).toBe(true);
    expect(read.text).not.toContain("treść Operatora");
    expect(read.text).toContain("kod=1");
    if (status.mechanism === "unshare") {
      expect(read.text).toContain("pid=" + read.data.pid);
      const killed = await call("kill -KILL $$");
      expect(killed.data).toMatchObject({ exitCode: null, signal: "SIGKILL" });
    }
    expect((await call("exit 7")).data.exitCode).toBe(7);
    expect((await call('umount "' + session.path("operator-results") + '" 2>/dev/null; cat "' + secret + '" 2>/dev/null; echo "kod=$?"')).text).toBe("kod=1");
  } finally {
    await harness.executor.shutdown();
    harness.cleanup();
  }
});
