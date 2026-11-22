// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, beforeEach, expect, test } from "bun:test";
import { existsSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { gitignorePatterns, selectFiles, walkFiles } from "../files.ts";
import { createVmHarness, hostPath, temporaryDirectory, writeTree } from "./helpers.ts";
import type { VmHarness } from "./helpers.ts";

let harness: VmHarness;
let source: string;
let target: string;
beforeEach(() => {
  harness = createVmHarness();
  source = temporaryDirectory("danaco-vm-source-");
  target = temporaryDirectory("danaco-vm-target-");
  writeTree(source, { "a.txt": "alfa", "src/b.ts": "const b = 1;\n", "build/app.apk": "binarny", ".gitignore": "build/\n# komentarz\n!wyjatek\n/lokalny.txt\n", ".env": "SEKRET=1\n" });
});
afterEach(async () => {
  await harness.executor.shutdown();
  harness.cleanup();
});

/** Zawartość katalogu przekazanego backendowi w chwili wysyłki. */
function captureUploads(): string[][] {
  const seen: string[][] = [];
  harness.backend.on("upload", (request) => {
    seen.push(walkFiles(hostPath(request), 100));
    return { stdout: '{"plikow": 1}' };
  });
  return seen;
}

test("wysyłka: pierwsza pełna bez plików chronionych, kolejna tylko zmienione, potem bez zmian", async () => {
  const seen = captureUploads();
  const first = await harness.call("VmLinuxUpload", { source_dir: source });
  expect(first.text).toStartWith("wysłano 4 plików (");
  expect(first.text).toContain("chronione pominięte 1");
  expect(seen[0]).toEqual([".gitignore", "a.txt", "build/app.apk", "src/b.ts"]);
  const listing = /wykaz: (\S+)$/.exec(first.text)?.[1] ?? "";
  expect(listing).toStartWith(join(harness.sessionDir, "native", "vm", "uploads"));
  expect(readFileSync(listing, "utf8")).toContain("src/b.ts\t13");
  writeFileSync(join(source, "a.txt"), "zmiana");
  const second = await harness.call("VmLinuxUpload", { source_dir: source });
  expect(second.text).toStartWith("wysłano 1 plików (6 B) w 1.2 s; bez zmian 3, chronione pominięte 1");
  expect(seen[1]).toEqual(["a.txt"]);
  expect(harness.backend.of("upload")[1]?.operation.sourceDir).toStartWith(join(harness.sessionDir, "native", "vm", "staging"));
  expect(existsSync(harness.backend.of("upload")[1]?.operation.sourceDir ?? "")).toBe(false);
  const third = await harness.call("VmLinuxUpload", { source_dir: source });
  expect(third.text).toBe("bez zmian: 0 z 4 plików do wysłania");
  expect(harness.backend.of("upload")).toHaveLength(2);
});

test("wysyłka: include, exclude, gitignore, kopia lustrzana i błąd klienta", async () => {
  const seen = captureUploads();
  await harness.call("VmAndroidUpload", { source_dir: source, include: ["**/*.apk", "*.txt"], exclude: ["a.*"] });
  expect(seen[0]).toEqual(["build/app.apk"]);
  await harness.call("VmWindowsUpload", { source_dir: source, gitignore: true });
  expect(seen[1]).toEqual([".gitignore", "a.txt", "src/b.ts"]);
  await harness.call("VmWindowsUpload", { source_dir: source, gitignore: true, replace: true });
  expect(seen[2]).toEqual([".gitignore", "a.txt", "src/b.ts"]);
  expect(harness.backend.of("upload")[2]?.operation.replace).toBe(true);
  expect(harness.backend.of("upload")[1]?.operation.replace).toBe(false);
  harness.backend.on("upload", { code: 1, stderr: "danaco-vm: za duże" });
  const failed = await harness.call("VmDesignStudioUpload", { source_dir: source, profile: "web" });
  expect(failed.text).toBe("EXIT 1 1.2 s\ndanaco-vm: za duże");
  expect(harness.backend.of("upload").at(-1)).toMatchObject({ environment: "design-studio", profile: "web", timeoutS: 1800 });
  expect((await harness.call("VmLinuxUpload", { source_dir: join(source, ".env") })).text).toStartWith("ERR protected_path");
  expect((await harness.call("VmLinuxUpload", { source_dir: join(source, "nie-ma") })).text).toStartWith("ERR invalid_argument: Katalog do wysłania nie istnieje albo nie jest katalogiem");
  expect((await harness.call("VmLinuxUpload", { source_dir: source, vm_session: "zła sesja" })).state).toBe("rejected");
  expect((await harness.call("VmLinuxUpload", {})).state).toBe("rejected");
});

test("wysyłka: gitignore pomija katalog .git także bez pliku .gitignore", async () => {
  const seen = captureUploads();
  writeTree(target, { ".git/HEAD": "ref: refs/heads/main\n", ".git/config": "[core]\n", "a.txt": "alfa" });
  const linux = await harness.call("VmLinuxUpload", { source_dir: target, gitignore: true });
  expect(linux.text).toStartWith("wysłano 1 plików (");
  expect(seen[0]).toEqual(["a.txt"]);
  const android = await harness.call("VmAndroidUpload", { source_dir: target, gitignore: true });
  expect(android.text).toStartWith("wysłano 1 plików (");
  expect(seen[1]).toEqual(["a.txt"]);
});

test("wysyłka: limit liczby plików liczy pliki po wyborze include, exclude i gitignore", async () => {
  await harness.executor.shutdown();
  harness.cleanup();
  harness = createVmHarness({ env: { DANACO_TOOLS_VM_UPLOAD_MAX_FILES: "3" } });
  const seen = captureUploads();
  const root = temporaryDirectory("danaco-vm-limit-");
  writeTree(root, { "a/1.txt": "1", "a/2.txt": "2", "b/3.txt": "3", "b/4.txt": "4" });
  const narrowed = await harness.call("VmLinuxUpload", { source_dir: root, include: ["a/**"] });
  expect(narrowed.text).toStartWith("wysłano 2 plików (");
  expect(seen[0]).toEqual(["a/1.txt", "a/2.txt"]);
  const full = await harness.call("VmLinuxUpload", { source_dir: root, replace: true });
  expect(full.text).toStartWith("ERR too_many_files: Katalog " + root + " ma ponad 3 plików.");
  expect(full.text).toContain("include i exclude");
});

test("pomoce plików: wzorce gitignore, wybór i limit liczby plików", () => {
  expect(gitignorePatterns(target)).toEqual([".git/**", "**/.git/**"]);
  const patterns = gitignorePatterns(source);
  expect(patterns).toContain("**/build/**");
  expect(patterns).toContain("lokalny.txt");
  expect(selectFiles(["a", "b/c"], { include: ["b/**"], exclude: [] })).toEqual(["b/c"]);
  expect(() => walkFiles(source, 2)).toThrow("ponad 2 plików");
});

/** Backend pobrania zapisujący podane pliki w katalogu hosta z żądania. */
function serveDownload(files: Record<string, string>, response = "{}"): void {
  harness.backend.on("download", (request) => {
    writeTree(hostPath(request), files);
    return { stdout: response };
  });
}

test("pobranie: nowe pliki z rozmiarem i skrótem, pliki pominięte przez maszynę", async () => {
  serveDownload({ "out/raport.txt": "raport", "out/dane.json": "{}" }, '{"plikow": 2, "pominiete": ["wielki.iso"]}');
  const result = await harness.call("VmLinuxGet", { paths: ["out/*"], target_dir: target });
  const lines = result.text.split("\n");
  expect(lines[0]).toBe("pobrano 2 plików (8 B) do " + target + "; pominięte przez maszynę: wielki.iso");
  expect(lines[1]).toMatch(/^out\/dane\.json 2 B [0-9a-f]{12}$/);
  expect(readFileSync(join(target, "out/raport.txt"), "utf8")).toBe("raport");
  const operation = harness.backend.of("download")[0]?.operation;
  expect(operation?.paths).toEqual(["out/*"]);
  expect(operation?.targetDir).toStartWith(join(harness.sessionDir, "native", "vm", "incoming"));
  expect(existsSync(operation?.targetDir ?? "")).toBe(false);
});

test("pobranie: konflikt wstrzymuje zapis alarmem, replace nadpisuje z migawką", async () => {
  writeTree(target, { "out/raport.txt": "stara treść", "out/taki-sam.txt": "x" });
  serveDownload({ "out/raport.txt": "nowa treść", "out/taki-sam.txt": "x", "out/nowy.txt": "n", ".env": "A=1" });
  const blocked = await harness.call("VmLinuxGet", { paths: ["out"], target_dir: target });
  expect(blocked.text).toStartWith("!!! ALARM: pobranie nadpisałoby 1 plików o innej treści w " + target + "; zapis wstrzymany, nic nie zmieniono.\n- out/raport.txt (12 B)");
  expect(blocked.isError).toBe(true);
  expect(readFileSync(join(target, "out/raport.txt"), "utf8")).toBe("stara treść");
  expect(existsSync(join(target, "out/nowy.txt"))).toBe(false);
  const replaced = await harness.call("VmLinuxGet", { paths: ["out"], target_dir: target, replace: true });
  expect(replaced.text.split("\n")[0]).toBe("pobrano 2 plików (13 B) do " + target + "; nadpisano 1 (op-1), identyczne 1, chronione pominięte 1");
  expect(readFileSync(join(target, "out/raport.txt"), "utf8")).toBe("nowa treść");
  expect(existsSync(join(target, ".env"))).toBe(false);
  const snapshots = readdirSync(join(harness.sessionDir, "native", "safety", "operations", "op-1"));
  expect(snapshots.some((name) => name.startsWith("before-"))).toBe(true);
});

test("pobranie: newer_only pomija pliki niezmienione, błędy klienta i argumentów", async () => {
  serveDownload({ "a.txt": "1", "b.txt": "2" });
  await harness.call("VmLinuxGet", { paths: ["*.txt"], target_dir: target });
  serveDownload({ "a.txt": "1", "b.txt": "zmiana" });
  const again = await harness.call("VmLinuxGet", { paths: ["*.txt"], target_dir: target, newer_only: true, replace: true });
  expect(again.text.split("\n")[0]).toBe("pobrano 1 plików (6 B) do " + target + "; nadpisano 1 (op-1), bez zmian od poprzedniego pobrania 1");
  harness.backend.on("download", { code: 1, stderr: "danaco-vm: brak sesji" });
  expect((await harness.call("VmLinuxGet", { paths: ["x"], target_dir: target })).text).toBe("EXIT 1 1.2 s\ndanaco-vm: brak sesji");
  expect((await harness.call("VmLinuxGet", { paths: ["--do"], target_dir: target })).text).toStartWith("ERR invalid_argument: Pole paths");
  expect((await harness.call("VmLinuxGet", { paths: ["x"], target_dir: "/etc/danaco/secrets/x" })).text).toStartWith("ERR protected_path");
  expect((await harness.call("VmLinuxGet", { paths: [], target_dir: target })).state).toBe("rejected");
});

test("pobranie bez trafień: klient nie tworzy katalogu, wynik podaje 0 plików bez błędu", async () => {
  harness.backend.on("download", { stdout: '{"plikow": 0}' });
  const result = await harness.call("VmLinuxGet", { paths: ["brak/*.log"], target_dir: target });
  expect(result.text).toBe("pobrano 0 plików (0 B) do " + target);
  expect(result.isError).toBe(false);
  expect(result.data).toMatchObject({ target, files: [], operation: "" });
  const staging = harness.backend.of("download")[0]?.operation.targetDir ?? "";
  expect(staging).toStartWith(join(harness.sessionDir, "native", "vm", "incoming"));
  expect(existsSync(staging)).toBe(false);
  expect(readdirSync(target)).toEqual([]);
  const skipped = await harness.call("VmLinuxGet", { paths: ["wielki.iso"], target_dir: target });
  expect(skipped.text).toBe("pobrano 0 plików (0 B) do " + target);
});
