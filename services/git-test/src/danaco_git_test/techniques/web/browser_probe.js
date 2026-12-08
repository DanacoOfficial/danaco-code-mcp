// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
//
// Module:           services/git-test/src/danaco_git_test/techniques/web/browser_probe.js
// Responsibility:   Headless Chromium probe: visits routes, collects console errors, exceptions, failed requests, broken images and fonts, form labels, axe violations and screenshots.
// Dependencies:     playwright (global module via NODE_PATH), axe-core (path from the configuration)
// Author:           Danaco Official
// Version:          1.0.0
// License:          see the LICENSE file or https://www.danaco-group.pl
"use strict";
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
const http = require("http");

// Tryb zdalny: serwer plików statycznych z katalogu config.serveDir na 127.0.0.1, bo przeglądarka zdalnego hosta nie dosięga serwera lokalnego.
function serve(directory) {
  const server = http.createServer((request, response) => {
    const name = decodeURIComponent(request.url.split("?")[0]);
    let target = path.join(directory, path.normalize(name));
    if (fs.existsSync(target) && fs.statSync(target).isDirectory()) target = path.join(target, "index.html");
    if (!target.startsWith(path.resolve(directory)) || !fs.existsSync(target)) { response.statusCode = 404; response.end("nie znaleziono"); return; }
    response.end(fs.readFileSync(target));
  });
  return new Promise((resolve) => server.listen(0, "127.0.0.1", () => resolve(server)));
}

const LABEL_SCRIPT = () => {
  const skipped = new Set(["hidden", "submit", "button", "reset", "image"]);
  const result = [];
  for (const el of document.querySelectorAll("input, select, textarea")) {
    if (el.tagName === "INPUT" && skipped.has((el.getAttribute("type") || "text").toLowerCase())) continue;
    const named = el.getAttribute("aria-label") || el.getAttribute("aria-labelledby") || el.getAttribute("title");
    const byFor = el.id && document.querySelector(`label[for="${CSS.escape(el.id)}"]`);
    if (named || byFor || el.closest("label")) continue;
    result.push({ html: el.outerHTML.slice(0, 200), tag: el.tagName.toLowerCase(), name: el.getAttribute("name") || "", id: el.id || "" });
  }
  return result;
};

const MEDIA_SCRIPT = () => ({
  images: [...document.images].filter((img) => img.complete && img.naturalWidth === 0 && (img.currentSrc || img.src)).map((img) => ({ src: img.getAttribute("src") || "", html: img.outerHTML.slice(0, 200) })),
  fonts: [...document.fonts].filter((face) => face.status === "error").map((face) => face.family.replace(/["']/g, "")),
});

const DIFF_SCRIPT = async ([first, second]) => {
  const load = (data) => new Promise((resolve, reject) => { const image = new Image(); image.onload = () => resolve(image); image.onerror = reject; image.src = `data:image/png;base64,${data}`; });
  const [a, b] = await Promise.all([load(first), load(second)]);
  if (a.width !== b.width || a.height !== b.height) return { ratio: 1, sizeChanged: true };
  const draw = (image) => { const canvas = document.createElement("canvas"); canvas.width = image.width; canvas.height = image.height; const context = canvas.getContext("2d"); context.drawImage(image, 0, 0); return context.getImageData(0, 0, image.width, image.height).data; };
  const x = draw(a), y = draw(b);
  let different = 0;
  for (let i = 0; i < x.length; i += 4) if (Math.abs(x[i] - y[i]) + Math.abs(x[i + 1] - y[i + 1]) + Math.abs(x[i + 2] - y[i + 2]) > 48) different++;
  return { ratio: different / (x.length / 4), sizeChanged: false };
};

function slug(route) {
  return route.replace(/^\/+/, "").replace(/[^A-Za-z0-9]+/g, "-").replace(/^-+|-+$/g, "") || "index";
}

async function visit(browser, config, route) {
  const context = await browser.newContext({ viewport: { width: config.width || 1280, height: config.height || 800 } });
  const page = await context.newPage();
  const record = { route, console: [], exceptions: [], failed: [], http: [], images: [], fonts: [], labels: [], axe: [], visual: null };
  page.on("console", (message) => { if (message.type() === "error") record.console.push({ text: message.text(), ...message.location() }); });
  page.on("pageerror", (error) => record.exceptions.push({ text: String(error.message || error), stack: String(error.stack || "") }));
  page.on("requestfailed", (request) => record.failed.push({ url: request.url(), error: (request.failure() || {}).errorText || "", type: request.resourceType() }));
  page.on("response", (response) => { if (response.status() >= 400) record.http.push({ url: response.url(), status: response.status(), type: response.request().resourceType() }); });
  await page.goto(config.baseUrl + route, { waitUntil: "networkidle", timeout: (config.timeout || 30) * 1000 });
  await page.waitForTimeout(config.settle || 150);
  const media = await page.evaluate(MEDIA_SCRIPT);
  record.images = media.images;
  record.fonts = media.fonts;
  record.labels = await page.evaluate(LABEL_SCRIPT);
  if ((config.axePath || config.axeInline) && config.axe !== false) {
    await page.addScriptTag(config.axePath ? { path: config.axePath } : { content: require("axe-core").source });
    const outcome = await page.evaluate((tags) => axe.run(document, { runOnly: { type: "tag", values: tags } }), config.tags || ["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"]);
    record.axe = outcome.violations.map((v) => ({ id: v.id, impact: v.impact, help: v.help, url: v.helpUrl, nodes: v.nodes.map((n) => ({ target: n.target.join(" "), html: n.html.slice(0, 200) })) }));
  }
  if (config.shotsDir) {
    fs.mkdirSync(config.shotsDir, { recursive: true });
    const shot = await page.screenshot({ fullPage: true });
    fs.writeFileSync(path.join(config.shotsDir, slug(route) + ".png"), shot);
    const previous = config.baselineDir && path.join(config.baselineDir, slug(route) + ".png");
    if (previous && fs.existsSync(previous)) {
      const diff = await page.evaluate(DIFF_SCRIPT, [shot.toString("base64"), fs.readFileSync(previous).toString("base64")]);
      record.visual = { ...diff, baseline: previous };
    }
  }
  await context.close();
  return record;
}

async function main() {
  const config = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
  let server = null;
  if (config.serveDir) {
    server = await serve(path.resolve(config.serveDir));
    config.baseUrl = "http://127.0.0.1:" + server.address().port;
  }
  const options = { headless: true, args: ["--no-sandbox"] };
  const browser = await chromium.launch(options);
  const records = [];
  try {
    for (const route of config.routes) {
      try { records.push(await visit(browser, config, route)); }
      catch (error) { records.push({ route, navigation: String(error.message || error) }); }
    }
  } finally { await browser.close(); if (server) server.close(); }
  fs.writeFileSync(config.resultPath, JSON.stringify({ records }));
}

main().catch((error) => { console.error(String(error && error.stack || error)); process.exit(3); });

// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// Support: support@danaco-group.pl
