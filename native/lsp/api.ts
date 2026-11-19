// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0
import type { ToolContext } from "../core/index.ts";
import { fileDiagnostics } from "./diagnose.ts";
import type { Diagnostic, FileDiagnostics } from "./diagnose.ts";
import { collectReferences } from "./navigate.ts";
import { planRename } from "./rename.ts";
import type { FileEdits, RenamePlan, TextEdit } from "./rename.ts";
import type { CodeSymbol } from "./symbols.ts";
import { LspRuntime, Workbench, matchesSelector, resolveTarget } from "./workbench.ts";
import type { Position } from "./workbench.ts";

/** Nazwa interfejsu w `services` wykonawcy. */
const LSP_SERVICE = "lsp";

/** Wskazanie symbolu: nazwa albo plik z wierszem i kolumną od 1. */
interface SymbolRequest {
  symbol?: string | undefined;
  file?: string | undefined;
  line?: number | undefined;
  column?: number | undefined;
  root?: string | undefined;
  language?: string | undefined;
  timeout_s?: number | undefined;
}

interface ReferencesResult {
  symbol: string;
  root: string;
  analysis: string;
  positions: Position[];
}

interface DiagnosticsRequest {
  file: string;
  /** Treść do sprawdzenia zamiast treści z dysku (kontrola przed zapisem). */
  text?: string | undefined;
  root?: string | undefined;
  timeout_s?: number | undefined;
}

/** Wąski interfejs programu `lsp` dla innych programów; żadna metoda nie zapisuje plików projektu. */
interface LspApi {
  references(request: SymbolRequest & { include_declaration?: boolean | undefined }, context: ToolContext): Promise<ReferencesResult>;
  rename(request: SymbolRequest & { new_name: string }, context: ToolContext): Promise<RenamePlan>;
  diagnostics(request: DiagnosticsRequest, context: ToolContext): Promise<FileDiagnostics>;
  definitions(request: { symbol: string; file?: string | undefined; root?: string | undefined }, context: ToolContext): Promise<CodeSymbol[]>;
  shutdown(): number;
}

function createLspApi(runtime: LspRuntime): LspApi {
  return {
    async references(request, context) {
      const bench = new Workbench(runtime, context, request.timeout_s);
      const target = await resolveTarget(bench, request);
      const found = await collectReferences(bench, target, request.include_declaration !== false);
      return { symbol: target.word, root: target.root, analysis: found.analysis, positions: found.positions };
    },
    async rename(request, context) {
      const bench = new Workbench(runtime, context, request.timeout_s);
      return planRename(bench, await resolveTarget(bench, request), request.new_name);
    },
    async diagnostics(request, context) {
      const bench = new Workbench(runtime, context, request.timeout_s);
      const root = request.root === undefined ? undefined : bench.resolvePath(request.root);
      return fileDiagnostics(bench, bench.resolvePath(request.file), request.text, root);
    },
    async definitions(request, context) {
      const bench = new Workbench(runtime, context);
      const pool = request.file === undefined ? (await bench.index(bench.resolvePath(request.root ?? context.cwd))).symbols : bench.symbols(bench.resolvePath(request.file));
      return pool.filter((symbol) => matchesSelector(symbol, request.symbol));
    },
    shutdown: () => runtime.shutdown(),
  };
}

export { LSP_SERVICE, createLspApi };
export type { LspApi, SymbolRequest, ReferencesResult, DiagnosticsRequest, RenamePlan, FileEdits, TextEdit, FileDiagnostics, Diagnostic, Position, CodeSymbol };
