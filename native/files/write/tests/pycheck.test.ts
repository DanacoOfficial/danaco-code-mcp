// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, describe, expect, test } from "bun:test";
import { SERVICE_NAME } from "../pycheck.ts";
import { createBench } from "./helpers.ts";
import type { Bench } from "./helpers.ts";

const NOTEBOOK = JSON.stringify({ cells: [{ cell_type: "code", id: "calc", metadata: {}, execution_count: null, outputs: [], source: ["value = 1"] }], metadata: {}, nbformat: 4, nbformat_minor: 5 }, null, 1) + "\n";

let bench: Bench;

function services(): Array<{ name: string; state: string; pid: number }> {
  return bench.harness.executor.services().filter((record) => record.name === SERVICE_NAME);
}

afterEach(async () => {
  await bench.cleanup();
});

describe("kontrola składni Pythona w trwałym procesie usługowym sesji", () => {
  test("kolejne zmiany korzystają z jednego procesu, a błąd składni jest odrzucany z miejscem", async () => {
    bench = createBench();
    const path = bench.file("n.ipynb", NOTEBOOK);
    const first = await bench.call("NotebookEdit", { action: "replace", file_path: path, index: 0, source: "value = 2" });
    expect(first.text).toStartWith("OK " + path);
    const started = services();
    expect(started.length).toBe(1);
    expect(started[0]?.state).toBe("running");
    const bad = await bench.call("NotebookEdit", { action: "replace", file_path: path, index: 0, source: "def broken(:\n    pass" });
    expect(bad.text).toStartWith("ODRZUCONO przed zapisem");
    expect(bad.text).toContain("komórka 0 wiersz 1");
    const second = await bench.call("NotebookEdit", { action: "replace", file_path: path, index: 0, source: "value = 3" });
    expect(second.text).toStartWith("OK " + path);
    expect(services().map((record) => record.pid)).toEqual([started[0]?.pid ?? -1]);
  });

  test("plik .py: błąd składni wycofuje zapis także przez proces usługowy", async () => {
    bench = createBench();
    const path = bench.file("m.py", "def alpha():\n    return 1\n");
    const bad = await bench.call("Edit", { file_path: path, old_string: "return 1", new_string: "return (1" });
    expect(bad.text).toMatch(/^WYCOFANO op-\d+/);
    expect(bad.text).toContain(path + ":");
    expect(bench.read("m.py")).toBe("def alpha():\n    return 1\n");
    const good = await bench.call("Edit", { file_path: path, old_string: "return 1", new_string: "return 2" });
    expect(good.text).toStartWith("OK " + path);
    expect(services().length).toBe(1);
  });

  test("Operator wyłącza proces usługowy; kontrola działa wtedy przez pojedyncze uruchomienie", async () => {
    bench = createBench({ env: { DANACO_TOOLS_FILES_WRITE_PYTHON_SERVICE: "0" } });
    const path = bench.file("n.ipynb", NOTEBOOK);
    const bad = await bench.call("NotebookEdit", { action: "replace", file_path: path, index: 0, source: "def broken(:\n    pass" });
    expect(bad.text).toStartWith("ODRZUCONO przed zapisem");
    expect(services().length).toBe(0);
  });

  test("zatrzymanie procesu usługowego nie psuje kontroli: następna zmiana uruchamia go ponownie albo sprawdza bezpośrednio", async () => {
    bench = createBench();
    const path = bench.file("n.ipynb", NOTEBOOK);
    await bench.call("NotebookEdit", { action: "replace", file_path: path, index: 0, source: "value = 2" });
    expect(bench.harness.executor.stopService(SERVICE_NAME, "test")).toBe(true);
    const bad = await bench.call("NotebookEdit", { action: "replace", file_path: path, index: 0, source: "def broken(:\n    pass" });
    expect(bad.text).toStartWith("ODRZUCONO przed zapisem");
    const good = await bench.call("NotebookEdit", { action: "replace", file_path: path, index: 0, source: "value = 4" });
    expect(good.text).toStartWith("OK " + path);
  });
});
