# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/lsp/src/danaco_lsp/tools.py
# Responsibility:   Narzędzia programu lsp.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Narzędzia programu lsp: Lsp i SearchCode (nazwy po zbudowaniu)."""
from __future__ import annotations

import os
import re
from typing import Any

from danaco_core import mcp_core as core
from danaco_core import mcp_guard, preview

from danaco_lsp import operations, pool, servers, symbols

LSP, SEARCH_CODE = "Lsp", "SearchCode"
COMMON = ["verbosity", "fields", "format", "meta", "save_to"]
READ_ONLY = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}
MATCH_MODES = ("substring", "prefix", "exact", "regex")
PREVIEW_FIRST = 5

LSP_DESCRIPTION = """Wykonuje operację serwera języka (LSP) na pliku kodu: definicja, referencje, hover, symbole dokumentu i obszaru roboczego, diagnostyka.

# Instrukcje
- operation: definition, references i hover wymagają file, line i column (numeracja od 1); document_symbols i diagnostics wymagają file; workspace_symbols wymaga query (file lub root wskazuje projekt).
- Serwer jest wybierany po rozszerzeniu pliku spośród dostępnych na hoście: Python (pyright-langserver, pylsp), TypeScript i JavaScript (typescript-language-server), Go (gopls), Rust (rust-analyzer), C i C++ (clangd). Procesy są współdzielone i wygaszane po bezczynności.
- Bez serwera języka wynik pochodzi z analizy lokalnej (pole analysis: ast, ctags, regex, index, text): symbole dokumentu i obszaru, definicja po nazwie, referencje jako wystąpienia słowa, składnia Pythona; diagnostyka innych języków jest niedostępna.
- Wynik zawiera listę pozycji (path, line, column, text) lub symboli (name, kind, container); limit ogranicza liczbę pozycji, timeout_s czas oczekiwania na serwer.

NIE należy używać do wyszukiwania symbolu po nazwie w całym repozytorium; służy do tego SearchCode. NIE należy używać do szukania tekstu; służy do tego SearchContent.

Przykład: operation „definition”, file „/danaco-nexus/danaco-projects/danaco-code-cli/danaco-code-mcp/repository/core/danaco_core/preview.py”, line 61, column 5."""
SEARCH_DESCRIPTION = """Wyszukuje definicje symboli (klasy, funkcje, metody, stałe, typy) w repozytorium po nazwie i zwraca plik, wiersz, rodzaj i kontener.

# Instrukcje
- query dopasowuje nazwę symbolu: match=substring (domyślnie, bez rozróżniania wielkości liter), prefix, exact albo regex; wyniki są uporządkowane od dokładnych trafień.
- path wskazuje katalog lub plik (domyślnie katalog roboczy serwera); kind zawęża rodzaj (class, function, method, variable, constant, interface, type, enum, module, struct, field); glob i language zawężają pliki.
- Indeks powstaje lokalnie: ast dla Pythona, ctags (gdy dostępny) albo wyrażenia regularne dla pozostałych języków. Przy podanym language i dostępnym serwerze języka zapytanie trafia najpierw do serwera (workspace/symbol); pole analysis podaje źródło wyniku.
- Katalogi .git, node_modules, __pycache__, venv oraz ścieżki chronione są pomijane; wynik trafia też do podglądu wyszukiwań operatora.

NIE należy używać do wyszukiwania tekstu w treści plików; służy do tego SearchContent. NIE należy używać do definicji w miejscu użycia ani do referencji; służy do tego Lsp.

Przykład: query „Server”, kind „class”, path „/danaco-nexus/danaco-projects/danaco-code-cli/danaco-code-mcp/repository/core”."""


def _relative(path: str, root: str) -> str:
    try:
        return os.path.relpath(path, root) if os.path.commonpath([root, path]) == root else path
    except ValueError:
        return path


def _hits(items: list[dict[str, Any]], root: str) -> dict[str, Any]:
    first = [f"{_relative(item['path'], root)}:{item.get('line', 1)}" for item in items[:PREVIEW_FIRST] if item.get("path")]
    return {"count": len(items), "first": first}


def _render_items(items: list[dict[str, Any]], root: str) -> str:
    lines = []
    for item in items:
        place = f"{_relative(item['path'], root)}:{item.get('line', 1)}" if item.get("path") else f"{item.get('line', 1)}"
        if "name" in item:
            container = f" ({item['container']})" if item.get("container") else ""
            lines.append(f"{place} {item['kind']} {item['name']}{container}")
        elif "severity" in item:
            lines.append(f"{item['line']}:{item['column']} {item['severity']} {item['message']}" + (f" [{item['code']}]" if item.get("code") else ""))
        else:
            lines.append(f"{place}:{item.get('column', 1)} {item.get('text', '')}".rstrip())
    return "\n".join(lines)


def _emit(*args: Any, **fields: Any) -> None:
    """Zdarzenie podglądu operatora; wyjątek podglądu nie zmienia wyniku narzędzia."""
    try:
        preview.emit(*args, **fields)
    except Exception:  # noqa: BLE001 — podgląd jest dodatkiem; jego błąd (zapis, uprawnienia) nie może przerwać udanej operacji
        pass


def _int(arg: dict[str, Any], name: str, default: int, low: int, high: int) -> int:
    return core.integer_argument(arg, name, default, low, high)


def lsp_handler(arg: dict[str, Any], ctx: core.Context) -> core.ToolResult:
    name = core.choice_argument(arg, "operation", operations.OPERATIONS, "")
    if not name:
        raise core.ArgumentError("Pole operation jest wymagane.")
    try:
        result = operations.Operation(
            name, file=core.text_argument(arg, "file"), line=_int(arg, "line", 1, 1, 10**7), column=_int(arg, "column", 1, 1, 10**5),
            query=core.text_argument(arg, "query"), language=core.text_argument(arg, "language"), root=core.text_argument(arg, "root"),
            include_declaration=core.boolean_argument(arg, "include_declaration", True), limit=_int(arg, "limit", 100, 1, 500),
            timeout_s=float(core.number_argument(arg, "timeout_s", 20, 1, 120, integer=False))).run()
    except operations.OperationError as error:
        raise core.ToolError(error.code, error.message, error.hint) from None
    items = result.get("locations") or result.get("symbols") or result.get("diagnostics") or []
    root = result["root"]
    if name == "hover":
        text = result["hover"] or "Brak informacji hover."
    else:
        text = _render_items(items, root) or "Brak wyników."
    if result.get("warning"):
        text += f"\nostrzeżenie: {result['warning']}"
    target = result["file"] or root
    summary = f"{name}: {len(items)} wyników ({result['analysis']})" if name != "hover" else f"hover ({result['analysis']})"
    _emit("search", LSP, "ok", target, summary, hits=_hits(items, root), pattern=arg.get("query") or name, path=root,
                 analysis=result["analysis"])
    return core.ToolResult(data=result, text=text, digest=f"Lsp {name}: {summary}.", target=target, verbatim=[result.get("hover", "")])


def _server_search(path: str, query: str, language: str, kind: str, limit: int) -> list[dict[str, Any]] | None:
    """Zapytanie workspace/symbol do serwera języka; None, gdy serwera brak, zawiódł albo nic nie zwrócił."""
    if not language or servers.find_server(language) is None:
        return None
    root = path if os.path.isdir(path) else os.path.dirname(path)
    try:
        found = operations.Operation("workspace_symbols", query=query, language=language, root=root, limit=500).run()["symbols"]
    except operations.OperationError:
        return None
    wanted = symbols.normalize_kind(kind)
    filtered = [item for item in found if (not wanted or item["kind"] == wanted) and not mcp_guard.is_protected(item["path"])]
    return filtered[:limit] or None


def search_handler(arg: dict[str, Any], ctx: core.Context) -> core.ToolResult:
    query = core.text_argument(arg, "query", required=True, high=500)
    mode = core.choice_argument(arg, "match", MATCH_MODES, "substring")
    limit = _int(arg, "limit", 50, 1, 500)
    kind, language = core.text_argument(arg, "kind"), core.text_argument(arg, "language")
    if language and language not in servers.LANGUAGES:
        raise core.ToolError("invalid_argument", f"Nieznany język: {language}.", "Dostępne: " + ", ".join(servers.LANGUAGES) + ".")
    try:
        root = mcp_guard.check_path("read", core.text_argument(arg, "path") or os.getcwd(), tool=SEARCH_CODE)
    except mcp_guard.PolicyDenied as error:
        raise core.ToolError("protected_path", str(error)) from None
    if not os.path.exists(root):
        raise core.ToolError("not_found", f"Ścieżka nie istnieje: {root}.")
    base = root if os.path.isdir(root) else os.path.dirname(root)
    analysis, total, sources, truncated = "index", 0, {}, False
    hits = _server_search(root, query, language, kind, limit) if mode == "substring" else None
    if hits is not None:
        analysis, total = "lsp", len(hits)
    else:
        try:
            found = symbols.search(root, query, kind=kind, mode=mode, glob=core.text_argument(arg, "glob"), language=language, limit=limit)
        except re.error as error:
            raise core.ToolError("invalid_argument", f"Niepoprawne wyrażenie regularne: {error}.") from None
        hits, total, sources, truncated = found["symbols"], found["total"], found["sources"], found["files_capped"]
    data = {"symbols": hits, "count": len(hits), "total": total, "root": base, "analysis": analysis, "sources": sources}
    _emit("search", SEARCH_CODE, "ok", base, f"{total} symboli dla „{query}”", hits=_hits(hits, base), pattern=query, path=base,
                 analysis=analysis)
    text = _render_items(hits, base) or "Brak symboli."
    if total > len(hits):
        text += f"\n…pokazano {len(hits)} z {total}; zawęź query, kind lub path albo zwiększ limit."
    if truncated:
        text += f"\nostrzeżenie: przeszukano tylko {symbols.MAX_FILES} plików."
    return core.ToolResult(data=data, text=text, digest=f"SearchCode „{query}”: {total} symboli ({analysis}).", target=base)


def tool_definitions() -> dict[str, core.ToolSpec]:
    location = {"type": "object", "properties": {"path": {"type": "string"}, "line": {"type": "integer"}, "column": {"type": "integer"},
                                                 "text": {"type": "string"}}}
    return {
        LSP: core.ToolSpec(LSP, lsp_handler, "Serwer języka (LSP)", LSP_DESCRIPTION, {
            "operation": {"type": "string", "enum": list(operations.OPERATIONS), "description": "Operacja serwera języka. Domyślnie brak (wymagane)."},
            "file": {"type": "string", "description": "Plik kodu (wymagany poza workspace_symbols). Domyślnie brak."},
            "line": {"type": "integer", "minimum": 1, "description": "Wiersz od 1 (definition, references, hover). Domyślnie 1."},
            "column": {"type": "integer", "minimum": 1, "description": "Kolumna od 1 (definition, references, hover). Domyślnie 1."},
            "query": {"type": "string", "description": "Fragment nazwy symbolu (workspace_symbols). Domyślnie brak."},
            "language": {"type": "string", "enum": list(servers.LANGUAGES), "description": "Język wymuszony zamiast wykrytego po rozszerzeniu. Domyślnie wykrywany."},
            "root": {"type": "string", "description": "Korzeń projektu. Domyślnie najbliższy katalog ze znacznikiem projektu."},
            "include_declaration": {"type": "boolean", "description": "Referencje razem z deklaracją. Domyślnie true."},
            "limit": {"type": "integer", "minimum": 1, "maximum": 500, "description": "Najwyżej tyle pozycji w wyniku. Domyślnie 100."},
            "timeout_s": {"type": "number", "minimum": 1, "maximum": 120, "description": "Czas oczekiwania na serwer w sekundach. Domyślnie 20."}},
            ["operation"], dict(READ_ONLY), {"operation": {"type": "string"}, "analysis": {"type": "string"}, "server": {"type": "string"},
                                              "language": {"type": "string"}, "file": {"type": "string"}, "root": {"type": "string"},
                                              "locations": {"type": "array", "items": location}, "symbols": {"type": "array"},
                                              "diagnostics": {"type": "array"}, "hover": {"type": "string"}, "count": {"type": "integer"},
                                              "total": {"type": "integer"}, "warning": {"type": "string"}, "word": {"type": "string"}},
            "read", common=COMMON, target=lambda a: str(a.get("file") or a.get("query") or "-"), mask_output=True),
        SEARCH_CODE: core.ToolSpec(SEARCH_CODE, search_handler, "Wyszukiwanie symboli w kodzie", SEARCH_DESCRIPTION, {
            "query": {"type": "string", "description": "Nazwa lub fragment nazwy symbolu. Domyślnie brak (wymagane)."},
            "path": {"type": "string", "description": "Katalog lub plik do przeszukania. Domyślnie katalog roboczy serwera."},
            "kind": {"type": "string", "description": "Rodzaj symbolu: class, function, method, variable, constant, interface, type, enum, module, struct, field. Domyślnie wszystkie."},
            "match": {"type": "string", "enum": list(MATCH_MODES), "description": "Dopasowanie nazwy: substring, prefix, exact albo regex. Domyślnie substring."},
            "glob": {"type": "string", "description": "Wzorzec plików, np. *.py. Domyślnie wszystkie pliki źródłowe."},
            "language": {"type": "string", "description": "Język (python, typescript, javascript, go, rust, c, cpp); z serwerem języka zapytanie trafia do niego. Domyślnie wszystkie."},
            "limit": {"type": "integer", "minimum": 1, "maximum": 500, "description": "Najwyżej tyle symboli w wyniku. Domyślnie 50."}},
            ["query"], dict(READ_ONLY), {"symbols": {"type": "array", "items": {"type": "object"}}, "count": {"type": "integer"},
                                         "total": {"type": "integer"}, "root": {"type": "string"}, "analysis": {"type": "string"},
                                         "sources": {"type": "object"}}, "read", common=COMMON,
            target=lambda a: str(a.get("query") or "-"), mask_output=True),
    }


def instructions() -> str:
    ready = [f"{language} ({server})" for language, server in servers.availability().items() if server]
    present = ", ".join(ready) if ready else "brak serwerów języków na hoście (działa analiza lokalna)"
    return ("Inteligencja kodu Danaco: Lsp wykonuje operacje serwerów języków (definicja, referencje, hover, symbole, diagnostyka), "
            f"SearchCode wyszukuje definicje symboli po nazwie. Serwery dostępne na hoście: {present}. "
            "Bez serwera działa analiza lokalna (ast, ctags, wyrażenia regularne).")


def register_state() -> None:
    import atexit
    atexit.register(pool.POOL.shutdown)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
