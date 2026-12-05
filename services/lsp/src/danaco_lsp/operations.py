# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/lsp/src/danaco_lsp/operations.py
# Responsibility:   Operacje narzędzia Lsp.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Operacje narzędzia Lsp: żądania do serwera języka z normalizacją wyników oraz rezerwa na analizie lokalnej (ast, ctags, regex)."""
from __future__ import annotations

import ast
import os
from typing import Any

from danaco_core import mcp_guard

from danaco_lsp import client, pool, servers, symbols

OPERATIONS = ("definition", "references", "hover", "document_symbols", "workspace_symbols", "diagnostics")
POSITION_OPERATIONS = ("definition", "references", "hover")
SYMBOL_KINDS = {1: "file", 2: "module", 3: "module", 4: "module", 5: "class", 6: "method", 7: "field", 8: "field", 9: "method", 10: "enum",
                11: "interface", 12: "function", 13: "variable", 14: "constant", 15: "variable", 16: "variable", 17: "variable",
                18: "variable", 19: "module", 20: "field", 21: "constant", 22: "field", 23: "struct", 24: "function", 25: "function",
                26: "type"}
SEVERITIES = {1: "error", 2: "warning", 3: "information", 4: "hint"}


class OperationError(Exception):
    """Wyjątek opisuje błąd operacji z kodem z zamkniętej listy rdzenia."""

    def __init__(self, code: str, message: str, hint: str = "") -> None:
        super().__init__(message)
        self.code, self.message, self.hint = code, message, hint


def to_lsp_column(text: str, column: int) -> int:
    """Zamienia kolumnę numerowaną od 1 (znaki) na przesunięcie LSP (jednostki UTF-16) od 0."""
    return len(text[:max(column - 1, 0)].encode("utf-16-le")) // 2


def from_lsp_column(text: str, units: int) -> int:
    """Zamienia przesunięcie LSP (UTF-16) od 0 na kolumnę numerowaną od 1 (znaki)."""
    count = 0
    for index, char in enumerate(text):
        if count >= units:
            return index + 1
        count += 2 if ord(char) > 0xFFFF else 1
    return len(text) + 1


def _line_of(path: str, number: int) -> str:
    """Wiersz pliku; pliki chronione politykę ścieżek dają pusty napis."""
    if mcp_guard.is_protected(path):
        return ""
    text = symbols.read_text(path) or ""
    lines = text.splitlines()
    return lines[number - 1] if 1 <= number <= len(lines) else ""


def _position(range_: dict[str, Any], key: str, path: str) -> tuple[int, int]:
    point = range_.get(key) or {}
    number = int(point.get("line", 0)) + 1
    return number, from_lsp_column(_line_of(path, number), int(point.get("character", 0)))


def normalize_locations(result: Any) -> list[dict[str, Any]]:
    """Location, Location[] i LocationLink[] na lista {path, line, column, end_line, end_column, text}."""
    if not result:
        return []
    items = result if isinstance(result, list) else [result]
    found = []
    for item in items:
        if not isinstance(item, dict):
            continue
        uri = item.get("targetUri") or item.get("uri") or ""
        range_ = item.get("targetSelectionRange") or item.get("range") or {}
        path = client.uri_to_path(uri)
        if mcp_guard.is_protected(path):
            continue
        line, column = _position(range_, "start", path)
        end_line, end_column = _position(range_, "end", path)
        found.append({"path": path, "line": line, "column": column, "end_line": end_line, "end_column": end_column,
                      "text": _line_of(path, line).strip()[:200]})
    return found


def hover_text(result: Any) -> str:
    """Hover (MarkupContent, MarkedString albo lista) na zwykły tekst."""
    contents = result.get("contents") if isinstance(result, dict) else None

    def flatten(value: Any) -> list[str]:
        if isinstance(value, str):
            return [value]
        if isinstance(value, dict):
            return [str(value.get("value", ""))]
        if isinstance(value, list):
            return [part for item in value for part in flatten(item)]
        return []

    return "\n\n".join(part.strip() for part in flatten(contents) if part.strip())


def normalize_symbols(result: Any, path: str) -> list[dict[str, Any]]:
    """Zamienia DocumentSymbol[] (hierarchia) albo SymbolInformation[]/WorkspaceSymbol[] na płaską listę symboli."""
    found: list[dict[str, Any]] = []

    def walk(items: list[Any], container: str) -> None:
        for item in items:
            if not isinstance(item, dict):
                continue
            kind = SYMBOL_KINDS.get(int(item.get("kind", 0)), "variable")
            if "location" in item or "selectionRange" not in item and "range" not in item:
                location = item.get("location") or {}
                item_path = client.uri_to_path(location.get("uri", "")) or path
                if mcp_guard.is_protected(item_path):
                    continue
                line, _ = _position(location.get("range") or {}, "start", item_path)
                end_line, _ = _position(location.get("range") or {}, "end", item_path)
                found.append(symbols._symbol(item.get("name", ""), kind, item_path, line, end_line, item.get("containerName", "")))
                continue
            range_ = item.get("selectionRange") or item.get("range") or {}
            line, _ = _position(range_, "start", path)
            end_line, _ = _position(item.get("range") or range_, "end", path)
            found.append(symbols._symbol(item.get("name", ""), kind, path, line, end_line, container, item.get("detail", "") or ""))
            walk(item.get("children") or [], f"{container}.{item.get('name', '')}" if container else item.get("name", ""))

    walk(result if isinstance(result, list) else [], "")
    return found


def normalize_diagnostics(items: list[dict[str, Any]], path: str) -> list[dict[str, Any]]:
    found = []
    for item in items:
        line, column = _position(item.get("range") or {}, "start", path)
        code = item.get("code", "")
        found.append({"line": line, "column": column, "severity": SEVERITIES.get(int(item.get("severity", 1) or 1), "error"),
                      "message": str(item.get("message", "")).strip()[:500], "source": item.get("source", ""), "code": str(code) if code != "" else ""})
    return found


class Operation:
    """Klasa realizuje jedno wywołanie narzędzia Lsp: rozwiązanie pliku i języka, wybór źródła wyniku (serwer albo analiza lokalna), wynik znormalizowany."""

    def __init__(self, name: str, file: str = "", line: int = 1, column: int = 1, query: str = "", language: str = "", root: str = "",
                 include_declaration: bool = True, limit: int = 100, timeout_s: float = 20.0, lsp_pool: pool.Pool | None = None) -> None:
        self.name, self.line, self.column, self.query = name, line, column, query
        self.include_declaration, self.limit, self.timeout_s = include_declaration, limit, timeout_s
        self.pool = lsp_pool or pool.POOL
        self.warning = ""
        self.file = self._resolve_file(file) if file else ""
        self.language = language or (servers.language_for(self.file) if self.file else "") or ""
        if self.file and not self.language:
            raise OperationError("invalid_argument", f"Nieobsługiwane rozszerzenie pliku: {os.path.splitext(self.file)[1] or '(brak)'}.",
                                 "Obsługiwane: " + ", ".join(sorted(servers.EXTENSIONS)) + ".")
        if self.language and self.language not in servers.LANGUAGES:
            raise OperationError("invalid_argument", f"Nieznany język: {self.language}.", "Dostępne: " + ", ".join(servers.LANGUAGES) + ".")
        self.root = self._resolve_root(root)

    @staticmethod
    def _check(path: str) -> str:
        try:
            return mcp_guard.check_path("read", path, tool="Lsp")
        except mcp_guard.PolicyDenied as error:
            raise OperationError("protected_path", str(error)) from None

    def _resolve_file(self, file: str) -> str:
        real = self._check(file)
        if not os.path.isfile(real):
            raise OperationError("not_found", f"Plik nie istnieje: {real}.")
        return real

    def _resolve_root(self, root: str) -> str:
        if root:
            real = self._check(root)
            if not os.path.isdir(real):
                raise OperationError("not_found", f"Katalog nie istnieje: {real}.")
            return real
        if self.file:
            return self._check(servers.project_root(self.file))
        return self._check(os.getcwd())

    # Poniżej leży wykonanie operacji.
    def run(self) -> dict[str, Any]:
        if self.name not in OPERATIONS:
            raise OperationError("invalid_argument", f"Nieznana operacja: {self.name}.", "Dostępne: " + ", ".join(OPERATIONS) + ".")
        if self.name != "workspace_symbols" and not self.file:
            raise OperationError("invalid_argument", f"Operacja {self.name} wymaga pola file.")
        if self.name == "workspace_symbols" and not self.query:
            raise OperationError("invalid_argument", "Operacja workspace_symbols wymaga pola query.")
        analysis, server, payload = self._through_server()
        if payload is None:
            analysis, payload = self._fallback()
        result = {"operation": self.name, "analysis": analysis, "server": server if analysis == "lsp" else "", "language": self.language,
                  "file": self.file, "root": self.root, **payload}
        if self.warning:
            result["warning"] = self.warning
        return result

    def _through_server(self) -> tuple[str, str, dict[str, Any] | None]:
        if not self.language or servers.find_server(self.language) is None:
            return "", "", None
        try:
            connection = self.pool.acquire(self.language, self.root)
            return "lsp", connection.name, self._ask(connection)
        except client.LspError as error:
            if error.code == "invalid_argument":
                raise OperationError("invalid_argument", str(error)) from None
            self.warning = f"Serwer języka niedostępny ({error}); użyto analizy lokalnej."
            return "", "", None

    def _ask(self, connection: client.LspClient) -> dict[str, Any]:
        timeout = self.timeout_s
        if self.name == "workspace_symbols":
            found = normalize_symbols(connection.request("workspace/symbol", {"query": self.query}, timeout), self.file)
            return self._limited("symbols", found)
        uri = connection.sync_document(self.file, servers.language_id(self.file, self.language))
        if self.name == "diagnostics":
            return self._limited("diagnostics", normalize_diagnostics(connection.diagnostics(uri, timeout), self.file))
        if self.name == "document_symbols":
            return self._limited("symbols", normalize_symbols(connection.request("textDocument/documentSymbol", {"textDocument": {"uri": uri}}, timeout),
                                                              self.file))
        lsp_position = {"line": max(self.line - 1, 0), "character": to_lsp_column(_line_of(self.file, self.line), self.column)}
        params: dict[str, Any] = {"textDocument": {"uri": uri}, "position": lsp_position}
        if self.name == "hover":
            if self._definition_is_protected(connection, params):
                return {"hover": ""}
            return {"hover": hover_text(connection.request("textDocument/hover", params, timeout))}
        if self.name == "references":
            params["context"] = {"includeDeclaration": self.include_declaration}
            return self._limited("locations", normalize_locations(connection.request("textDocument/references", params, timeout)))
        return self._limited("locations", normalize_locations(connection.request("textDocument/definition", params, timeout)))

    def _definition_is_protected(self, connection: client.LspClient, params: dict[str, Any]) -> bool:
        """Czy definicja symbolu leży w pliku chronionym (wtedy typ z hover ujawniałby jego treść); serwer bez definicji nie jest sprawdzany."""
        if not connection.capabilities.get("definitionProvider"):
            return False
        result = connection.request("textDocument/definition", params, self.timeout_s)
        for item in result if isinstance(result, list) else [result]:
            if isinstance(item, dict) and mcp_guard.is_protected(client.uri_to_path(item.get("targetUri") or item.get("uri") or "")):
                return True
        return False

    def _limited(self, key: str, items: list[dict[str, Any]]) -> dict[str, Any]:
        return {key: items[:self.limit], "count": min(len(items), self.limit), "total": len(items)}

    # Poniżej leży rezerwa bez serwera języka.
    def _fallback(self) -> tuple[str, dict[str, Any]]:
        if self.name == "workspace_symbols":
            found = symbols.search(self.root, self.query, language=self.language if self.language in servers.LANGUAGES else "", limit=self.limit)
            return "index", {"symbols": found["symbols"], "count": len(found["symbols"]), "total": found["total"]}
        text = symbols.read_text(self.file)
        if text is None:
            raise OperationError("too_large", f"Plik jest nieczytelny albo większy niż {symbols.MAX_FILE_BYTES} bajtów.")
        if self.name == "document_symbols":
            found_symbols, source = symbols.file_symbols(self.file, text)
            return source, self._limited("symbols", found_symbols)
        if self.name == "diagnostics":
            return self._syntax_diagnostics(text)
        word = symbols.word_at(text, self.line, self.column)
        if not word:
            raise OperationError("no_match", f"W wierszu {self.line}, kolumnie {self.column} nie ma identyfikatora.")
        if self.name == "references":
            uses = symbols.find_uses(self.root, word, language=self.language, limit=self.limit)
            return "text", {"locations": uses, "count": len(uses), "total": len(uses), "word": word}
        definitions = symbols.search(self.root, word, mode="exact", language=self.language, limit=self.limit)["symbols"]
        if not definitions:
            raise OperationError("not_found", f"Nie znaleziono definicji {word} w indeksie lokalnym.",
                                 "Brak serwera języka; użyj SearchContent albo SearchCode.")
        if self.name == "hover":
            first = definitions[0]
            description = f"{first['kind']} {first['detail'] or first['name']} — {first['path']}:{first['line']}"
            return "index", {"hover": description, "word": word}
        locations = [{"path": item["path"], "line": item["line"], "column": 1, "end_line": item["end_line"], "end_column": 1,
                      "text": _line_of(item["path"], item["line"]).strip()[:200]} for item in definitions]
        return "index", {"locations": locations, "count": len(locations), "total": len(locations), "word": word}

    def _syntax_diagnostics(self, text: str) -> tuple[str, dict[str, Any]]:
        if self.language != "python":
            raise OperationError("not_found", f"Brak serwera języka dla {self.language or 'tego pliku'}; diagnostyka niedostępna.",
                                 "Uruchom kompilator lub linter przez Nurt: run [\"program\", \"argument\"].")
        try:
            ast.parse(text)
            return "ast", {"diagnostics": [], "count": 0, "total": 0}
        except SyntaxError as error:
            item = {"line": error.lineno or 1, "column": error.offset or 1, "severity": "error", "message": error.msg, "source": "ast", "code": ""}
            return "ast", {"diagnostics": [item], "count": 1, "total": 1}

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
