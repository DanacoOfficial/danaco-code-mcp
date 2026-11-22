// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, beforeEach, expect, test } from "bun:test";
import { mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { USAGE, main, parse } from "../cli.ts";
import type { CliIo } from "../cli.ts";

let session: string;
let root: string;
let out: string[];
let err: string[];

function temporary(prefix: string): string {
  return realpathSync(mkdtempSync(join(process.env["TMPDIR"] ?? tmpdir(), prefix)));
}

function io(interactive = true): CliIo {
  return { env: { DANACO_SESSION: session }, cwd: root, interactive, out: (text) => void out.push(text), err: (text) => void err.push(text) };
}

beforeEach(() => {
  session = temporary("danaco-native-cli-session-");
  root = temporary("danaco-native-cli-root-");
  out = [];
  err = [];
});

afterEach(() => {
  rmSync(session, { recursive: true, force: true });
  rmSync(root, { recursive: true, force: true });
});

test("polecenie konsolowe tworzy punkt, przywraca go w dwóch krokach i cofa turę z rolą Operatora", async () => {
  const path = join(root, "a.txt");
  writeFileSync(path, "jeden\n");
  expect(await main(["checkpoint", "create", "automatic=true", "turn=0"], io())).toBe(0);
  writeFileSync(path, "dwa\n");
  expect(await main(["checkpoint", "create", "automatic=true", "turn=1"], io())).toBe(0);
  expect(out[1]).toStartWith("cp-1 tura 1 auto");
  writeFileSync(path, "trzy\n");
  expect(await main(["--session", session, "checkpoint", "restore", "checkpoint_id=cp-1"], { ...io(), env: {} })).toBe(0);
  expect(out[2]).toContain("plan-1 przywrócenie cp-1");
  expect(await main(["checkpoint", "restore", "plan_id=plan-1", "confirm_external=true"], io())).toBe(0);
  expect(readFileSync(path, "utf8")).toBe("dwa\n");
  expect(await main(["rewind", "retry", "hint=inne podejście"], io())).toBe(0);
  expect(out[4]).toContain("cofnięcie tury 1 do cp-0");
  expect(await main(["rewind", "retry", "plan_id=plan-2", "confirm_external=true"], io())).toBe(0);
  expect(out[5]).toContain("wiadomość do ponownego wysłania:\nWskazówka Operatora do ponownego wykonania: inne podejście");
  expect(readFileSync(path, "utf8")).toBe("jeden\n");
  expect(await main(["rewind"], io())).toBe(0);
  expect(out[6]).toStartWith("tur 0 | prób zachowanych 1 | rozmowa niepodłączona");
  expect(err).toEqual([]);
});

test("polecenie konsolowe odmawia bez terminala Operatora i zgłasza błędy użycia", async () => {
  expect(await main(["checkpoint", "list"], io(false))).toBe(1);
  expect(err[0]).toStartWith("ERR operator_required");
  expect(await main(["--help"], io(false))).toBe(0);
  expect(out[0]).toBe(USAGE);
  expect(await main(["inne"], io())).toBe(2);
  expect(await main(["--session"], io())).toBe(2);
  expect(await main(["checkpoint", "list", "bez-wartości"], io())).toBe(2);
  expect(await main(["checkpoint", "list", "limit=0"], io())).toBe(1);
  expect(err.at(-1)).toStartWith("ERR invalid_argument");
  expect(await main(["checkpoint", "show", "checkpoint_id=cp-9"], io())).toBe(1);
  expect(err.at(-1)).toStartWith("ERR not_found");
  expect(parse(["rewind", "change", "turn=2", "message=nowa treść"]).input).toEqual({ action: "change", turn: 2, message: "nowa treść" });
});
