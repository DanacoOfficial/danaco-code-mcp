// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { expect, test } from "bun:test";
import { listArchive, listTar, listZip } from "../archive.ts";
import { formatBytes, safeName } from "../common.ts";
import { decode, detect, refineZip } from "../detect.ts";
import { bytes, makeTar, makeZip } from "./helpers.ts";

function ascii(text: string, pad = 0): Uint8Array {
  const encoded = new TextEncoder().encode(text);
  const data = new Uint8Array(encoded.length + pad);
  data.set(encoded);
  return data;
}

function riff(kind: string): Uint8Array {
  return ascii("RIFF\u0001\u0001\u0001\u0001" + kind, 8);
}

function boxed(brand: string): Uint8Array {
  return ascii("\u0001\u0001\u0001\u0018ftyp" + brand, 8);
}

test("sygnatury formatów binarnych", () => {
  const cases: [Uint8Array, string, string][] = [
    [bytes("ffd8ffe0", 8), "image", "jpeg"],
    [ascii("GIF89a", 8), "image", "gif"],
    [ascii("%PDF-1.7\n", 8), "document", "pdf"],
    [bytes("d0cf11e0a1b11ae1", 8), "document", "ole"],
    [bytes("fd377a585a00", 8), "archive", "xz"],
    [bytes("377abcaf271c", 8), "archive", "7z"],
    [bytes("526172211a07", 8), "archive", "rar"],
    [bytes("0061736d01000000"), "executable", "wasm"],
    [bytes("cffaedfe", 8), "executable", "macho"],
    [ascii("ID3\u0004", 8), "audio", "mp3"],
    [ascii("fLaC", 8), "audio", "flac"],
    [ascii("OggS", 8), "audio", "ogg"],
    [bytes("1a45dfa3", 8), "video", "matroska"],
    [ascii("SQLite format 3\u0000", 8), "data", "sqlite"],
    [ascii("wOF2", 8), "font", "woff2"],
    [riff("WAVE"), "audio", "wav"],
    [riff("AVI "), "video", "avi"],
    [riff("WEBP"), "image", "webp"],
    [boxed("isom"), "video", "mp4"],
    [boxed("avif"), "image", "avif"],
    [boxed("M4A "), "audio", "m4a"],
    [boxed("qt  "), "video", "mov"],
    [bytes("4d5a9000", 60), "executable", "pe"],
    [bytes("424d0000ff00", 20), "image", "bmp"],
    [bytes("00000100", 20), "image", "ico"],
    [bytes("00ff10fe", 20), "binary", "binary"],
    [new Uint8Array(0), "data", "empty"],
  ];
  for (const [data, category, format] of cases) expect([detect(data).category, detect(data).format]).toEqual([category, format]);
  expect(detect(riff("XXXX")).format).toBe("binary");
});

test("treść tekstowa: tekst zaczynający się od liter sygnatury słabej pozostaje tekstem", () => {
  expect(detect(ascii("MZ to zwykła notatka")).format).toBe("plain");
  expect(detect(ascii("BM")).category).toBe("text");
  expect(detect(ascii('{"a": 1}')).format).toBe("json");
  expect(detect(ascii("{niepoprawny")).format).toBe("plain");
  expect(detect(ascii("<?xml version='1.0'?><a/>")).format).toBe("xml");
  expect(detect(ascii("<?xml version='1.0'?><svg/>")).format).toBe("svg");
  expect(detect(ascii("<!DOCTYPE html><html></html>")).format).toBe("html");
  expect(detect(ascii("{\\rtf1 tekst}")).text).toBe(true);
  const wide = new Uint8Array([0xff, 0xfe, 0x5a, 0x00, 0x61, 0x00]);
  expect(detect(wide).category).toBe("text");
  expect(decode(wide)).toBe("Za");
  expect(decode(new Uint8Array([0xfe, 0xff, 0x00, 0x5a]))).toBe("Z");
  expect(detect(new Uint8Array([0x61, 0xc3, 0x28, 0x62])).category).toBe("binary");
  const long = new TextEncoder().encode("ż".repeat(5000));
  expect(detect(long).format).toBe("plain");
});

test("rodzaj pakietu ZIP wynika ze spisu treści", () => {
  expect(refineZip(["xl/workbook.xml"])?.format).toBe("xlsx");
  expect(refineZip(["ppt/slides/slide1.xml"])?.format).toBe("pptx");
  expect(refineZip(["mimetype", "META-INF/container.xml"])?.format).toBe("epub");
  expect(refineZip(["mimetype", "content.xml"])?.format).toBe("odf");
  expect(refineZip(["AndroidManifest.xml", "classes.dex"])?.format).toBe("apk");
  expect(refineZip(["a.txt"])).toBeNull();
});

test("spis archiwum: treść uszkodzona i format bez spisu dają brak wyniku", () => {
  expect(listZip(bytes("504b0304", 40))).toBeNull();
  expect(listTar(new Uint8Array(1024))).toBeNull();
  expect(listArchive("gzip", bytes("1f8b", 10))).toBeNull();
  expect(listArchive("zip", new Uint8Array(4))).toBeNull();
  const zip = makeZip([["a.txt", "abc"]]);
  zip.set([0xff, 0xff, 0xff, 0xff], zip.length - 6);
  expect(listZip(zip)).toBeNull();
  const broken = makeTar([["a.txt", "abc"]]);
  broken.set(new TextEncoder().encode("zzzzzzzzzzz"), 124);
  expect(listTar(broken)).toBeNull();
  const prefixed = makeTar([["plik.txt", "abc"]]);
  prefixed.set(new TextEncoder().encode("katalog"), 345);
  expect(listTar(prefixed)?.entries[0]).toEqual({ name: "katalog/plik.txt", size: 3 });
});

test("pomoce: rozmiar i nazwa bezpieczna", () => {
  expect([formatBytes(12), formatBytes(2048), formatBytes(5 * 1024 * 1024), formatBytes(3 * 1024 * 1024 * 1024)]).toEqual(["12 B", "2.0 KB", "5.0 MB", "3.00 GB"]);
  expect(safeName("../../etc/passwd")).toBe("passwd");
  expect(safeName("C:\\Users\\a\\raport.pdf")).toBe("raport.pdf");
  expect(safeName(".ukryty")).toBe("ukryty");
  expect(safeName("..")).toBe("plik");
  expect(safeName("a\u0007b.txt")).toBe("ab.txt");
});
