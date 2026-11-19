// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { createHash } from "node:crypto";
import { join } from "node:path";
import { ToolError } from "../core/index.ts";
import type { ToolContext } from "../core/index.ts";
import type { WebSettings } from "./config.ts";
import type { WebResponse } from "./http.ts";
import type { RenderLimits } from "./render.ts";
import { WebError } from "./url.ts";

/** Obszar programu w katalogu sesji. */
const AREA = "web";

/** Parametry adresów służące wyłącznie śledzeniu; usuwane z adresów wyników. */
const TRACKING = /^(utm_[a-z_]+|fbclid|gclid|dclid|msclkid|yclid|igshid|mc_cid|mc_eid|_hsenc|_hsmi|srsltid|ref_src|ref_url)$/i;

function renderLimits(settings: WebSettings): RenderLimits {
  return {
    parse: { maxDepth: settings.HTML_MAX_DEPTH, maxNodes: settings.HTML_MAX_NODES, alternatesMax: settings.META_ALTERNATES_MAX, closeLookback: settings.HTML_CLOSE_LOOKBACK },
    main: { mainMinChars: settings.MAIN_MIN_CHARS, articleMinChars: settings.ARTICLE_MIN_CHARS, boilerShare: settings.MAIN_BOILER_SHARE, dominantShare: settings.MAIN_DOMINANT_SHARE, linkWeight: settings.MAIN_LINK_WEIGHT },
    select: { findMaxLength: settings.FIND_MAX_LENGTH, matchMaxChars: settings.MATCH_MAX_CHARS, jsonPrettyMax: settings.JSON_PRETTY_MAX, sectionHintHeadings: settings.SECTION_HINT_HEADINGS, sectionHintChars: settings.SECTION_HINT_CHARS },
    tables: { cellMax: settings.TABLE_CELL_MAX, headingMax: settings.TABLE_HEADING_MAX, colspanMax: settings.TABLE_COLSPAN_MAX },
    charsetSniffBytes: settings.CHARSET_SNIFF_BYTES,
    classifySniffBytes: settings.CLASSIFY_SNIFF_BYTES,
    metaAlternatesShown: settings.META_ALTERNATES_SHOWN,
    outlineHeadingsMax: settings.OUTLINE_HEADINGS_MAX,
    outlineStartChars: settings.OUTLINE_START_CHARS,
    outlineFirstMinChars: settings.OUTLINE_FIRST_MIN_CHARS,
  };
}

/** Katalog pamięci podręcznej pobrań: zawsze w obszarze programu w katalogu sesji. */
function cacheDirectory(context: ToolContext): string {
  return join(context.session.area(AREA), "cache");
}

/** Limit znaków wyniku tego wywołania: `max_chars` w granicach Operatora albo limit domyślny. */
function resultLimit(args: Record<string, unknown>, context: ToolContext): number {
  const own = args["max_chars"];
  if (typeof own !== "number" || !Number.isFinite(own) || own < 0) return context.settings.resultLimit;
  return Math.min(Math.trunc(own), context.settings.resultLimitMax);
}

function etagOf(text: string, length: number): string {
  return createHash("sha256").update(text, "utf-8").digest("hex").slice(0, Math.max(4, Math.min(64, length)));
}

/** Ucina tekst do limitu na końcu wiersza, o ile wypada on w drugiej połowie fragmentu. */
function cutText(text: string, limit: number): string {
  if (text.length <= limit) return text;
  const newline = text.lastIndexOf("\n", limit);
  return text.slice(0, newline >= limit / 2 ? newline : limit);
}

/** Adres z dopisanym schematem https, gdy agent podał sam host ze ścieżką. */
function withScheme(address: string): string {
  const text = address.trim();
  return /^[a-z][a-z0-9+.-]*:/i.test(text) || text === "" ? text : "https://" + text;
}

/** Adres bez parametrów śledzących i bez fragmentu. */
function cleanAddress(address: string): string {
  try {
    const url = new URL(address);
    for (const name of [...url.searchParams.keys()]) if (TRACKING.test(name)) url.searchParams.delete(name);
    url.hash = "";
    return url.href;
  } catch {
    return address;
  }
}

/** Zapis skrócony adresu: bez `https://` i końcowego ukośnika; Fetch przyjmuje go bez zmian. */
function shortAddress(address: string): string {
  return address.replace(/^https:\/\//i, "").replace(/\/$/, "");
}

function toToolError(error: WebError): ToolError {
  return new ToolError(error.code, error.message, error.hint);
}

function asToolError(failure: unknown): unknown {
  return failure instanceof WebError ? toToolError(failure) : failure;
}

/** Błąd narzędzia dla odpowiedzi HTTP >= 400; `undefined` dla pozostałych. */
function httpError(resp: WebResponse): ToolError | undefined {
  const status = resp.status;
  if (status < 400) return undefined;
  const reason = ("HTTP " + status + " " + resp.reason).trim() + ".";
  if (status === 404 || status === 410) return new ToolError("not_found", reason, "Sprawdź adres.");
  if (status === 408 || status === 504 || status === 524) return new ToolError("timeout", reason, "Ponów później.");
  if (status === 429 || status === 503) return new ToolError("limit", reason, "Serwer ogranicza liczbę żądań; ponów później.");
  if (status === 401 || status === 403) return new ToolError("permission", reason, "Serwer odmawia dostępu; narzędzie nie wysyła poświadczeń.");
  return new ToolError(status >= 500 ? "network" : "invalid_argument", reason, "Status i nagłówki: result_format=headers.");
}

/** Pyta bramkę uprawnień o zgodę na żądanie sieciowe; brak zgody to błąd permission. */
async function requireNetwork(context: ToolContext, tool: string, input: Record<string, unknown>, target: string): Promise<void> {
  const decision = await context.permission({ tool, sideEffects: "network", input, target });
  if (decision.behavior === "allow") return;
  const reason = decision.reason ?? (decision.behavior === "ask" ? "Operator nie zatwierdził żądania sieciowego" : "żądanie sieciowe zostało odrzucone");
  throw new ToolError("permission", "Brak zgody dla " + tool + ": " + reason + ".", "Zgodę na dostęp do sieci wydaje Operator.");
}

export { AREA, renderLimits, cacheDirectory, resultLimit, etagOf, cutText, withScheme, cleanAddress, shortAddress, toToolError, asToolError, httpError, requireNetwork };
