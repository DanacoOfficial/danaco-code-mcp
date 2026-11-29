// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { linkSync, lstatSync, mkdirSync, readdirSync, readFileSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { ArchiveError, archiveNames, copyLimited, copyTree, packToFile, relativeParts, unpackArchive, unpackFile } from "../archive.ts";
import { packBytes, removeTemporary, temporaryDirectory, writeTree } from "./helpers.ts";

const LIMITS = { maxBytes: 1024 * 1024, maxFiles: 100 };
const created: string[] = [];

function directory(prefix: string): string {
  const path = temporaryDirectory(prefix);
  created.push(path);
  return path;
}

afterEach(() => {
  for (const path of created.splice(0)) rmSync(path, { recursive: true, force: true });
  removeTemporary();
});

/** Wpis tar w formacie ustar z poprawną sumą kontrolną; typ `2` dostaje cel dowiązania. */
function tarEntry(name: string, type: string, content = ""): Uint8Array {
  const encoder = new TextEncoder();
  const data = encoder.encode(content);
  const header = new Uint8Array(512);
  const put = (text: string, offset: number): void => header.set(encoder.encode(text), offset);
  put(name, 0);
  put("0000644\0", 100);
  put("0000000\0", 108);
  put("0000000\0", 116);
  put(data.length.toString(8).padStart(11, "0") + "\0", 124);
  put("00000000000\0", 136);
  put("        ", 148);
  put(type, 156);
  if (type === "2" || type === "1") put("/etc/passwd", 157);
  put("ustar\0", 257);
  put("00", 263);
  put(header.reduce((total, byte) => total + byte, 0).toString(8).padStart(6, "0") + "\0 ", 148);
  const body = new Uint8Array(Math.ceil(data.length / 512) * 512);
  body.set(data);
  return new Uint8Array([...header, ...body]);
}

function tarOf(...entries: Uint8Array[]): Uint8Array<ArrayBuffer> {
  return new Uint8Array([...entries.flatMap((entry) => [...entry]), ...new Uint8Array(1024)]);
}

test("pakowanie i rozpakowanie: zwykłe pliki w obie strony, dowiązania pominięte, gzip i zwykły tar", async () => {
  const source = directory("danaco-vm-pack-");
  writeTree(source, { "a.txt": "alfa", "src/b/c.bin": new Uint8Array([0, 1, 2, 255]), "pusty.txt": "" });
  symlinkSync(join(source, "a.txt"), join(source, "dowiazanie.txt"));
  symlinkSync(join(source, "src"), join(source, "katalog-dowiazany"));
  const packed = await packBytes(source, LIMITS);
  expect(packed).toMatchObject({ files: 3, size: 8, skipped: ["dowiazanie.txt", "katalog-dowiazany"] });
  expect([...packed.data.subarray(0, 2)]).toEqual([0x1f, 0x8b]);
  const target = directory("danaco-vm-unpack-");
  expect(await unpackArchive(packed.data, target, LIMITS, false)).toEqual({ files: 3, size: 8 });
  expect(readFileSync(join(target, "a.txt"), "utf8")).toBe("alfa");
  expect([...readFileSync(join(target, "src/b/c.bin"))]).toEqual([0, 1, 2, 255]);
  const plain = await packBytes(source, LIMITS, false);
  expect([...plain.data.subarray(0, 2)]).not.toEqual([0x1f, 0x8b]);
  const second = directory("danaco-vm-unpack-");
  expect((await unpackArchive(plain.data, second, LIMITS, false)).files).toBe(3);
});

test("pakowanie: limity bajtów i liczby plików", async () => {
  const source = directory("danaco-vm-pack-");
  writeTree(source, { "a.txt": "1234", "b.txt": "5678" });
  await expect(packBytes(source, { maxBytes: 7, maxFiles: 10 })).rejects.toThrow("pliki przekraczają limit 0 MB");
  await expect(packBytes(source, { maxBytes: 100, maxFiles: 1 })).rejects.toThrow("za dużo plików (ponad 1)");
});

test("rozpakowanie odrzuca całe archiwum z dowiązaniem, plikiem specjalnym albo ścieżką poza katalog", async () => {
  const target = directory("danaco-vm-unpack-");
  const regular = tarEntry("ok.txt", "0", "dobry");
  await expect(unpackArchive(tarOf(regular, tarEntry("link", "2")), target, LIMITS, false)).rejects.toThrow('archiwum zawiera dowiązanie albo plik specjalny: "link"');
  await expect(unpackArchive(Bun.gzipSync(tarOf(regular, tarEntry("twardy", "1"))), target, LIMITS, false)).rejects.toThrow("twardy");
  await expect(unpackArchive(tarOf(regular, tarEntry("fifo", "6")), target, LIMITS, false)).rejects.toThrow("fifo");
  await expect(unpackArchive(tarOf(regular, tarEntry("../poza.txt", "0", "x")), target, LIMITS, false)).rejects.toThrow("ścieżka nie może wychodzić poza katalog");
  expect(() => readFileSync(join(target, "ok.txt"))).toThrow();
  await expect(unpackArchive(new TextEncoder().encode("to nie jest archiwum"), target, LIMITS, false)).rejects.toBeInstanceOf(ArchiveError);
});

test("rozpakowanie: limity, dowiązanie na ścieżce i zastępowanie wyłącznie zwykłych plików", async () => {
  const archive = tarOf(tarEntry("a.txt", "0", "nowa"), tarEntry("d/b.txt", "0", "bbb"));
  const target = directory("danaco-vm-unpack-");
  await expect(unpackArchive(archive, target, { maxBytes: 5, maxFiles: 10 }, false)).rejects.toThrow("archiwum przekracza limit 0 MB");
  await expect(unpackArchive(archive, target, { maxBytes: 100, maxFiles: 1 }, false)).rejects.toThrow("za dużo plików w archiwum (ponad 1)");
  writeFileSync(join(target, "a.txt"), "stara");
  await expect(unpackArchive(archive, target, LIMITS, false)).rejects.toThrow();
  const outside = join(directory("danaco-vm-outside-"), "chroniony.txt");
  writeFileSync(outside, "poza");
  rmSync(join(target, "a.txt"));
  linkSync(outside, join(target, "a.txt"));
  rmSync(join(target, "d"), { recursive: true, force: true });
  expect(await unpackArchive(archive, target, LIMITS, true)).toEqual({ files: 2, size: 7 });
  expect(readFileSync(join(target, "a.txt"), "utf8")).toBe("nowa");
  expect(readFileSync(outside, "utf8")).toBe("poza");
  const linked = directory("danaco-vm-unpack-");
  mkdirSync(join(linked, "prawdziwy"));
  symlinkSync(join(linked, "prawdziwy"), join(linked, "d"));
  await expect(unpackArchive(archive, linked, LIMITS, true)).rejects.toThrow("dowiązanie na ścieżce");
});

test("ścieżki względne: korzeń, dysk, wyjście poza katalog i nazwy niedozwolone w Windows", () => {
  expect(relativeParts("./a\\b/./c.txt")).toEqual(["a", "b", "c.txt"]);
  for (const bad of ["", "/etc/passwd", "C:plik", "a/../../b", "a/b:c", "a/nazwa.", "a/spacja /b", "x".repeat(201)]) expect(() => relativeParts(bad)).toThrow(ArchiveError);
});

test("rozpakowanie odrzuca ścieżkę bezwzględną, dyskową, wyjście poza katalog i znaki niedozwolone, zanim zapisze jakikolwiek plik", async () => {
  const refused = ["/bezwzgledna.txt", "C:/dysk.txt", "a/../../poza.txt", "..", "zly?.txt", "zly|.txt", "zly<.txt", 'zly".txt', "tab\tulator.txt", "kropka./a.txt", "spacja /a.txt"];
  for (const name of refused) {
    const target = directory("danaco-vm-unpack-");
    await expect(unpackArchive(tarOf(tarEntry("ok.txt", "0", "x"), tarEntry(name, "0", "y")), target, LIMITS, false)).rejects.toBeInstanceOf(ArchiveError);
    expect({ name, files: readdirSync(target) }).toEqual({ name, files: [] });
  }
});

test("rozpakowanie: ukośnik wsteczny jest separatorem katalogów jak w archives.py, a ./ i // są pomijane", async () => {
  const target = directory("danaco-vm-unpack-");
  expect(await unpackArchive(tarOf(tarEntry("katalog\\plik.txt", "0", "w"), tarEntry("./a//b.txt", "0", "b")), target, LIMITS, false)).toEqual({ files: 2, size: 2 });
  expect(readFileSync(join(target, "katalog", "plik.txt"), "utf8")).toBe("w");
  expect(readFileSync(join(target, "a", "b.txt"), "utf8")).toBe("b");
});

test("zastępowanie obejmuje wyłącznie zwykłe pliki: dowiązanie i katalog w miejscu pliku zostają, cel dowiązania bez zmian", async () => {
  const outside = join(directory("danaco-vm-outside-"), "cel.txt");
  writeFileSync(outside, "poza");
  const target = directory("danaco-vm-unpack-");
  symlinkSync(outside, join(target, "a.txt"));
  await expect(unpackArchive(tarOf(tarEntry("a.txt", "0", "nowa")), target, LIMITS, true)).rejects.toThrow();
  expect(readFileSync(outside, "utf8")).toBe("poza");
  expect(lstatSync(join(target, "a.txt")).isSymbolicLink()).toBe(true);
  mkdirSync(join(target, "katalog"));
  await expect(unpackArchive(tarOf(tarEntry("katalog", "0", "x")), target, LIMITS, true)).rejects.toThrow();
  expect(lstatSync(join(target, "katalog")).isDirectory()).toBe(true);
  writeFileSync(join(target, "b.txt"), "stara");
  await expect(unpackArchive(tarOf(tarEntry("b.txt", "0", "nowa")), target, LIMITS, false)).rejects.toThrow();
  expect(readFileSync(join(target, "b.txt"), "utf8")).toBe("stara");
  expect(await unpackArchive(tarOf(tarEntry("b.txt", "0", "nowa")), target, LIMITS, true)).toEqual({ files: 1, size: 4 });
  expect(readFileSync(join(target, "b.txt"), "utf8")).toBe("nowa");
  expect(readdirSync(target).sort()).toEqual(["a.txt", "b.txt", "katalog"]);
});

test("limity równe rozmiarowi i liczbie plików przepuszczają archiwum w obie strony", async () => {
  const source = directory("danaco-vm-pack-");
  writeTree(source, { "a.txt": "1234", "b.txt": "56" });
  const exact = { maxBytes: 6, maxFiles: 2 };
  const packed = await packBytes(source, exact);
  expect(packed).toMatchObject({ files: 2, size: 6, skipped: [] });
  expect(await unpackArchive(packed.data, directory("danaco-vm-unpack-"), exact, false)).toEqual({ files: 2, size: 6 });
});

test("pakowanie pomija gniazdo uniksowe jako plik specjalny", async () => {
  const source = directory("danaco-vm-pack-");
  writeTree(source, { "a.txt": "alfa" });
  const server = Bun.listen({ unix: join(source, "gniazdo.sock"), socket: { data: () => undefined } });
  try {
    expect(await packBytes(source, LIMITS)).toMatchObject({ files: 1, size: 4, skipped: ["gniazdo.sock"] });
  } finally {
    server.stop(true);
  }
});

test("archiwum w pliku: długa nazwa przez rekord PAX, wykaz nazw i rozpakowanie strumieniowe z pliku", async () => {
  const long = "katalog-" + "d".repeat(90) + "/" + "plik-" + "n".repeat(90) + ".txt";
  const source = directory("danaco-vm-pack-");
  writeTree(source, { [long]: "długi", "krotki.txt": "k" });
  const file = join(directory("danaco-vm-file-"), "a.tar.gz");
  const packed = await packToFile(source, file, LIMITS);
  expect(packed).toMatchObject({ path: file, files: 2, size: 7, skipped: [] });
  expect(packed.bytes).toBe(readFileSync(file).byteLength);
  expect(lstatSync(file).mode & 0o777).toBe(0o600);
  await expect(packToFile(source, file, LIMITS)).rejects.toThrow();
  expect(await archiveNames(file, LIMITS)).toEqual([long, "krotki.txt"]);
  const target = directory("danaco-vm-unpack-");
  expect(await unpackFile(file, target, LIMITS, false)).toEqual({ files: 2, size: 7 });
  expect(readFileSync(join(target, long), "utf8")).toBe("długi");
});

test("bomba gzip: limit sumy rozmiarów z nagłówków zatrzymuje rozpakowanie przed zapisem pliku", async () => {
  const source = directory("danaco-vm-pack-");
  writeTree(source, { "zera.bin": new Uint8Array(8 * 1024 * 1024), "b.txt": "b" });
  const file = join(directory("danaco-vm-file-"), "bomba.tar.gz");
  const packed = await packToFile(source, file, { maxBytes: 64 * 1024 * 1024, maxFiles: 10 });
  expect(packed.bytes).toBeLessThan(64 * 1024);
  const target = directory("danaco-vm-unpack-");
  await expect(unpackFile(file, target, { maxBytes: 1024 * 1024, maxFiles: 10 }, false)).rejects.toThrow("archiwum przekracza limit 1 MB");
  expect(readdirSync(target)).toEqual([]);
});

test("archiwum urwane i z błędną sumą kontrolną nagłówka jest odrzucane bez zapisu", async () => {
  const whole = tarOf(tarEntry("a.txt", "0", "alfa".repeat(300)));
  const target = directory("danaco-vm-unpack-");
  await expect(unpackArchive(whole.subarray(0, 700), target, LIMITS, false)).rejects.toThrow("urwane dane archiwum");
  const damaged = new Uint8Array(whole);
  damaged[0] = "b".charCodeAt(0);
  await expect(unpackArchive(damaged, target, LIMITS, false)).rejects.toThrow("uszkodzony nagłówek archiwum");
  expect(readdirSync(target)).toEqual([]);
});

test("kopia drzewa: zwykłe pliki z limitami i zastępowaniem, dowiązania pominięte, nazwa niedozwolona przed zapisem", () => {
  const source = directory("danaco-vm-copy-");
  writeTree(source, { "a.txt": "alfa", "d/b.txt": "beta" });
  symlinkSync(join(source, "a.txt"), join(source, "link.txt"));
  const target = directory("danaco-vm-copy-target-");
  writeFileSync(join(target, "a.txt"), "stara");
  expect(() => copyTree(source, target, LIMITS, false)).toThrow();
  expect(copyTree(source, target, LIMITS, true)).toEqual({ files: 2, size: 8, skipped: ["link.txt"] });
  expect(readFileSync(join(target, "a.txt"), "utf8")).toBe("alfa");
  expect(() => copyTree(source, directory("danaco-vm-copy-target-"), { maxBytes: 7, maxFiles: 10 }, false)).toThrow("pliki przekraczają limit 0 MB");
  writeTree(source, { "zly?.txt": "x" });
  const clean = directory("danaco-vm-copy-target-");
  expect(() => copyTree(source, clean, LIMITS, false)).toThrow(ArchiveError);
  expect(readdirSync(clean)).toEqual([]);
});

test("kopia pliku maszyny: limit bajtów, odmowa dowiązania i prawa 0600", () => {
  const source = directory("danaco-vm-limited-");
  writeTree(source, { "wynik.bin": new Uint8Array(2048) });
  symlinkSync(join(source, "wynik.bin"), join(source, "link.bin"));
  const target = directory("danaco-vm-limited-target-");
  expect(copyLimited(join(source, "wynik.bin"), join(target, "kopia.bin"), 2048)).toBe(2048);
  expect(lstatSync(join(target, "kopia.bin")).mode & 0o777).toBe(0o600);
  expect(() => copyLimited(join(source, "wynik.bin"), join(target, "duza.bin"), 1024)).toThrow("plik przekracza limit");
  expect(() => copyLimited(join(source, "link.bin"), join(target, "link.bin"), 4096)).toThrow();
  expect(readdirSync(target)).toEqual(["kopia.bin"]);
});
