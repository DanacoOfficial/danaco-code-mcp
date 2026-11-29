#!/usr/bin/env bun
// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { PDFiumLibrary } from "@hyzyla/pdfium";
import * as C from "node-av-lgpl/constants";
import { Codec, CodecContext, FormatContext, Frame, Log, Packet, Rational, SoftwareScaleContext } from "node-av-lgpl/lib";
import { encodeWav, resample } from "../../audio.ts";
import { sharedBackends } from "../../backends/index.ts";
import type { Bitmap, Pcm } from "../../backends/types.ts";
import { phonemize } from "../../phonemes.ts";
import { readMediaSettings } from "../../settings.ts";

/** Tekst obrazu próbnego: polskie znaki diakrytyczne i liczba. */
const IMAGE_LINES = ["Zażółć gęślą jaźń", "Faktura numer 2026"];
const SPEECH_TEXT = "Dzień dobry. To jest próba rozpoznawania mowy w języku polskim.";
const FONT_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf";
const GLYPHS: Record<string, string> = { ą: "aogonek", ć: "cacute", ę: "eogonek", ł: "lslash", ń: "nacute", ó: "oacute", ś: "sacute", ź: "zacute", ż: "zdotaccent" };
const MONO = { nbChannels: 1, order: C.AV_CHANNEL_ORDER_NATIVE, mask: C.AV_CH_LAYOUT_MONO };
const VIDEO = { width: 640, height: 240, fps: 5 };

/** Dokument PDF z jedną stroną tekstu i osadzonym krojem o stałej szerokości znaku. */
function textPdf(lines: string[], font: Uint8Array): Uint8Array {
  const letters = Object.keys(GLYPHS);
  const encoded = (line: string): string => [...line].map((letter) => (letters.includes(letter) ? "\\" + (128 + letters.indexOf(letter)).toString(8) : letter)).join("");
  const content = "BT /F1 30 Tf 20 85 Td 44 TL " + lines.map((line) => "(" + encoded(line) + ") Tj T*").join(" ") + " ET";
  const widths = Array.from({ length: 224 }, () => 602).join(" ");
  const bodies: Array<string | Uint8Array> = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
    "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 360 130] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
    "<< /Length " + content.length + " >>\nstream\n" + content + "\nendstream",
    "<< /Type /Font /Subtype /TrueType /BaseFont /DejaVuSansMono /FirstChar 32 /LastChar 255 /Widths [" + widths + "] /FontDescriptor 6 0 R /Encoding << /Type /Encoding /BaseEncoding /WinAnsiEncoding /Differences [128 " + letters.map((letter) => "/" + GLYPHS[letter]).join(" ") + "] >> >>",
    "<< /Type /FontDescriptor /FontName /DejaVuSansMono /Flags 32 /FontBBox [-558 -375 718 1042] /ItalicAngle 0 /Ascent 928 /Descent -236 /CapHeight 729 /StemV 80 /FontFile2 7 0 R >>",
    font,
  ];
  const chunks: Uint8Array[] = [];
  const offsets: number[] = [];
  let length = 0;
  const push = (part: string | Uint8Array): void => {
    const bytes = typeof part === "string" ? new TextEncoder().encode(part) : part;
    chunks.push(bytes);
    length += bytes.length;
  };
  push("%PDF-1.4\n");
  bodies.forEach((body, index) => {
    offsets.push(length);
    push(index + 1 + " 0 obj\n");
    if (typeof body === "string") push(body);
    else {
      push("<< /Length " + body.length + " /Length1 " + body.length + " >>\nstream\n");
      push(body);
      push("\nendstream");
    }
    push("\nendobj\n");
  });
  const start = length;
  push("xref\n0 " + (bodies.length + 1) + "\n0000000000 65535 f \n" + offsets.map((offset) => String(offset).padStart(10, "0") + " 00000 n \n").join(""));
  push("trailer\n<< /Size " + (bodies.length + 1) + " /Root 1 0 R >>\nstartxref\n" + start + "\n%%EOF\n");
  return Buffer.concat(chunks);
}

async function renderText(): Promise<Bitmap> {
  const library = await PDFiumLibrary.init();
  const document = await library.loadDocument(textPdf(IMAGE_LINES, readFileSync(FONT_PATH)));
  const image = await document.getPage(0).render({ scale: 2, render: "bitmap" });
  document.destroy();
  library.destroy();
  return { width: image.width, height: image.height, rgba: image.data };
}

function rgbaFrame(bitmap: Bitmap): Frame {
  const frame = new Frame();
  frame.alloc();
  frame.format = C.AV_PIX_FMT_RGBA;
  frame.width = bitmap.width;
  frame.height = bitmap.height;
  frame.getBuffer(1);
  frame.fromBuffer(Buffer.from(bitmap.rgba));
  return frame;
}

async function scaled(source: Frame, width: number, height: number, format: number): Promise<Frame> {
  const scaler = new SoftwareScaleContext();
  scaler.getContext(source.width, source.height, source.format as never, width, height, format as never, C.SWS_BILINEAR);
  const target = new Frame();
  target.alloc();
  target.format = format as never;
  target.width = width;
  target.height = height;
  target.getBuffer(0);
  await scaler.scaleFrame(target, source);
  scaler.freeContext();
  return target;
}

async function encodePng(bitmap: Bitmap): Promise<Uint8Array> {
  const codec = Codec.findEncoderByName("png" as never)!;
  const gray = await scaled(rgbaFrame(bitmap), bitmap.width, bitmap.height, C.AV_PIX_FMT_GRAY8);
  const encoder = new CodecContext();
  encoder.allocContext3(codec);
  encoder.width = bitmap.width;
  encoder.height = bitmap.height;
  encoder.pixelFormat = C.AV_PIX_FMT_GRAY8;
  encoder.timeBase = new Rational(1, 25);
  await encoder.open2(codec, null);
  gray.pts = 0n;
  await encoder.sendFrame(gray);
  await encoder.sendFrame(null);
  const packet = new Packet();
  packet.alloc();
  await encoder.receivePacket(packet);
  return new Uint8Array(packet.data!);
}

async function synthesize(): Promise<Pcm> {
  const voice = await sharedBackends(readMediaSettings(process.env)).voice();
  return voice.synthesize({ sentences: phonemize(SPEECH_TEXT), voice: "gosia", rate: 1 });
}

/** Film MP4: nieruchomy obraz z tekstem (kodek MPEG-4) i ścieżka mowy (AAC). */
async function writeVideo(path: string, bitmap: Bitmap, speech: Pcm): Promise<void> {
  const output = new FormatContext();
  output.allocOutputContext2(null, "mp4", path);
  const videoCodec = Codec.findEncoderByName("mpeg4" as never)!;
  const video = new CodecContext();
  video.allocContext3(videoCodec);
  Object.assign(video, { width: VIDEO.width, height: VIDEO.height, pixelFormat: C.AV_PIX_FMT_YUV420P, gopSize: VIDEO.fps, bitRate: 600_000n });
  video.timeBase = new Rational(1, VIDEO.fps);
  video.framerate = new Rational(VIDEO.fps, 1);
  video.setFlags(C.AV_CODEC_FLAG_GLOBAL_HEADER);
  await video.open2(videoCodec, null);
  const videoStream = output.newStream(null);
  videoStream.codecpar.fromContext(video);
  videoStream.timeBase = video.timeBase;
  const audioCodec = Codec.findEncoderByName("aac" as never)!;
  const audio = new CodecContext();
  audio.allocContext3(audioCodec);
  Object.assign(audio, { sampleRate: speech.rate, sampleFormat: C.AV_SAMPLE_FMT_FLTP, channelLayout: MONO, bitRate: 64_000n });
  audio.timeBase = new Rational(1, speech.rate);
  audio.setFlags(C.AV_CODEC_FLAG_GLOBAL_HEADER);
  await audio.open2(audioCodec, null);
  const audioStream = output.newStream(null);
  audioStream.codecpar.fromContext(audio);
  audioStream.timeBase = audio.timeBase;
  await output.openOutput();
  await output.writeHeader(null);
  const packet = new Packet();
  packet.alloc();
  const drain = async (encoder: CodecContext, index: number): Promise<void> => {
    while ((await encoder.receivePacket(packet)) >= 0) {
      packet.streamIndex = index;
      packet.rescaleTs(encoder.timeBase, output.streams[index]!.timeBase);
      await output.interleavedWriteFrame(packet);
      packet.unref();
    }
  };
  const picture = await scaled(rgbaFrame(bitmap), VIDEO.width, VIDEO.height, C.AV_PIX_FMT_YUV420P);
  const frames = Math.ceil((speech.samples.length / speech.rate) * VIDEO.fps);
  for (let index = 0; index < frames; index += 1) {
    picture.pts = BigInt(index);
    await video.sendFrame(picture);
    await drain(video, 0);
  }
  await video.sendFrame(null);
  await drain(video, 0);
  const size = audio.frameSize;
  for (let offset = 0; offset + size <= speech.samples.length; offset += size) {
    const frame = new Frame();
    frame.alloc();
    Object.assign(frame, { format: C.AV_SAMPLE_FMT_FLTP, nbSamples: size, sampleRate: speech.rate, channelLayout: MONO });
    frame.getBuffer(0);
    frame.fromBuffer(Buffer.from(speech.samples.buffer, speech.samples.byteOffset + offset * 4, size * 4));
    frame.pts = BigInt(offset);
    await audio.sendFrame(frame);
    await drain(audio, 1);
    frame.free();
  }
  await audio.sendFrame(null);
  await drain(audio, 1);
  await output.writeTrailer();
  await output.closeOutput();
}

/** Tworzy pliki próbne testów: obraz z tekstem, nagranie mowy i film. */
async function main(directory: string): Promise<void> {
  Log.setLevel(C.AV_LOG_QUIET);
  const bitmap = await renderText();
  writeFileSync(join(directory, "tekst.png"), await encodePng(bitmap));
  const speech = await synthesize();
  writeFileSync(join(directory, "mowa.wav"), encodeWav(resample(speech, 16_000)));
  await writeVideo(join(directory, "film.mp4"), bitmap, speech);
}

if (import.meta.main) await main(import.meta.dir);

export { IMAGE_LINES, SPEECH_TEXT, textPdf };
