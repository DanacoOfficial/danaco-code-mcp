# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/lsp/src/danaco_lsp/symbols.py
# Responsibility:   Lokalny indeks symboli bez serwera języka.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Lokalny indeks symboli bez serwera języka: `ast` dla Pythona, `ctags` (gdy dostępny) albo wyrażenia regularne dla pozostałych języków."""
from __future__ import annotations

import ast
import fnmatch
import json
import os
import re
import shutil
import subprocess
from typing import Any

from danaco_core import mcp_guard

from danaco_lsp import files, servers

SKIP_DIRECTORIES = frozenset({".git", ".hg", ".svn", "node_modules", "__pycache__", ".venv", "venv", ".tox", ".mypy_cache", ".pytest_cache",
                              "dist", "build", "target", ".worktrees", ".idea", ".vscode"})
MAX_FILE_BYTES = 1_000_000
MAX_FILES = 20000
CTAGS_TIMEOUT_S = 20
KINDS = ("class", "function", "method", "variable", "constant", "interface", "type", "enum", "module", "struct", "field")
KIND_ALIASES = {"member": "method", "func": "function", "def": "function", "var": "variable", "const": "constant", "namespace": "module",
                "package": "module", "typedef": "type", "trait": "interface", "macro": "constant", "property": "field"}
_REGEX_RULES: dict[str, tuple[tuple[str, re.Pattern[str]], ...]] = {
    "javascript": (("class", re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:abstract\s+)?class\s+([A-Za-z_$][\w$]*)")),
                   ("function", re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s*\*?\s*([A-Za-z_$][\w$]*)")),
                   ("function", re.compile(r"^\s*(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?(?:\([^)]*\)|[A-Za-z_$][\w$]*)\s*=>")),
                   ("constant", re.compile(r"^\s*(?:export\s+)?const\s+([A-Z][A-Z0-9_]*)\s*="))),
    "typescript": (("interface", re.compile(r"^\s*(?:export\s+)?interface\s+([A-Za-z_$][\w$]*)")),
                   ("type", re.compile(r"^\s*(?:export\s+)?type\s+([A-Za-z_$][\w$]*)\s*[=<]")),
                   ("enum", re.compile(r"^\s*(?:export\s+)?(?:const\s+)?enum\s+([A-Za-z_$][\w$]*)"))),
    "go": (("function", re.compile(r"^func\s+(?:\([^)]*\)\s*)?([A-Za-z_]\w*)")),
           ("type", re.compile(r"^type\s+([A-Za-z_]\w*)\s+")),
           ("constant", re.compile(r"^(?:const|var)\s+([A-Za-z_]\w*)\b"))),
    "rust": (("function", re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?(?:const\s+)?(?:unsafe\s+)?fn\s+([A-Za-z_]\w*)")),
             ("struct", re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?struct\s+([A-Za-z_]\w*)")),
             ("enum", re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?enum\s+([A-Za-z_]\w*)")),
             ("interface", re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?trait\s+([A-Za-z_]\w*)")),
             ("module", re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?mod\s+([A-Za-z_]\w*)"))),
    "c": (("struct", re.compile(r"^\s*(?:typedef\s+)?struct\s+([A-Za-z_]\w*)")),
          ("function", re.compile(r"^[A-Za-z_][\w\s\*]*?\b([A-Za-z_]\w*)\s*\([^;]*\)\s*\{?\s*$")),
          ("constant", re.compile(r"^\s*#define\s+([A-Za-z_]\w*)"))),
}
_REGEX_RULES["typescript"] = _REGEX_RULES["javascript"] + _REGEX_RULES["typescript"]
_REGEX_RULES["cpp"] = _REGEX_RULES["c"] + (("class", re.compile(r"^\s*class\s+([A-Za-z_]\w*)")),)
_WORD = re.compile(r"[A-Za-z_$][\w$]*")


def normalize_kind(kind: str) -> str:
    text = (kind or "").strip().lower()
    return KIND_ALIASES.get(text, text)


def _symbol(name: str, kind: str, path: str, line: int, end_line: int = 0, container: str = "", detail: str = "") -> dict[str, Any]:
    return {"name": name, "kind": normalize_kind(kind), "path": path, "line": line, "end_line": end_line or line, "container": container,
            "detail": detail}


def python_symbols(path: str, text: str) -> list[dict[str, Any]]:
    """Symbole modułu Pythona: klasy, funkcje, metody i zmienne poziomu modułu oraz klasy; błąd składni daje pustą listę."""
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return []
    found: list[dict[str, Any]] = []

    def visit(body: list[ast.stmt], container: str, in_class: bool) -> None:
        for node in body:
            if isinstance(node, ast.ClassDef):
                found.append(_symbol(node.name, "class", path, node.lineno, node.end_lineno or node.lineno, container))
                visit(node.body, f"{container}.{node.name}" if container else node.name, True)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
                found.append(_symbol(node.name, "method" if in_class else "function", path, node.lineno, node.end_lineno or node.lineno,
                                     container, f"{prefix} {node.name}({_arguments(node)})"))
            elif isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                for target in targets:
                    if isinstance(target, ast.Name):
                        kind = "constant" if target.id.isupper() else "variable"
                        found.append(_symbol(target.id, "field" if in_class else kind, path, node.lineno, node.end_lineno or node.lineno, container))

    visit(tree.body, "", False)
    return found


def _arguments(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    names = [argument.arg for argument in [*node.args.posonlyargs, *node.args.args]]
    if node.args.vararg:
        names.append("*" + node.args.vararg.arg)
    names += [argument.arg for argument in node.args.kwonlyargs]
    if node.args.kwarg:
        names.append("**" + node.args.kwarg.arg)
    return ", ".join(names)


def regex_symbols(path: str, text: str, language: str) -> list[dict[str, Any]]:
    rules = _REGEX_RULES.get(language, ())
    found = []
    for number, line in enumerate(text.splitlines(), 1):
        for kind, pattern in rules:
            match = pattern.match(line)
            if match:
                found.append(_symbol(match.group(1), kind, path, number))
                break
    return found


def ctags_available() -> bool:
    return shutil.which("ctags") is not None


def ctags_symbols(paths: list[str]) -> list[dict[str, Any]]:
    """Symbole z `ctags --output-format=json` dla podanych plików; błąd narzędzia daje pustą listę."""
    if not paths or not ctags_available():
        return []
    try:
        done = subprocess.run(["ctags", "--output-format=json", "--fields=+nKSes", "--sort=no", "-f", "-", "-L", "-"], input="\n".join(paths),
                              capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=CTAGS_TIMEOUT_S, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return []
    found = []
    for line in done.stdout.splitlines():
        try:
            tag = json.loads(line)
        except ValueError:
            continue
        if tag.get("_type") != "tag" or not tag.get("name"):
            continue
        found.append(_symbol(tag["name"], str(tag.get("kind", "")), tag.get("path", ""), int(tag.get("line", 1)), int(tag.get("end", 0) or 0),
                             tag.get("scope", ""), (tag.get("signature") or "")))
    return found


def read_text(path: str) -> str | None:
    """Treść zwykłego pliku do `MAX_FILE_BYTES`; potoki, urządzenia i pliki zbyt duże dają None."""
    return files.read_text(path, MAX_FILE_BYTES)


def file_symbols(path: str, text: str | None = None) -> tuple[list[dict[str, Any]], str]:
    """Zwraca parę (symbole pliku, źródło analizy: ast, ctags, regex albo none)."""
    language = servers.language_for(path)
    content = read_text(path) if text is None else text
    if content is None:
        return [], "none"
    if language == "python":
        return python_symbols(path, content), "ast"
    tagged = ctags_symbols([path])
    if tagged:
        return tagged, "ctags"
    if language in _REGEX_RULES:
        return regex_symbols(path, content, language), "regex"
    return [], "none"


def iter_files(root: str, glob: str = "", language: str = "") -> list[str]:
    """Zwraca pliki źródłowe pod `root` (bez katalogów pomijanych i chronionych), najwyżej `MAX_FILES`."""
    if os.path.isfile(root):
        return [root]
    result: list[str] = []
    for current, directories, names in os.walk(root):
        directories[:] = sorted(item for item in directories if item not in SKIP_DIRECTORIES and not mcp_guard.is_protected(os.path.join(current, item)))
        for name in sorted(names):
            path = os.path.join(current, name)
            file_language = servers.language_for(path)
            if file_language is None or (language and file_language != language):
                continue
            if glob and not fnmatch.fnmatch(os.path.relpath(path, root), glob) and not fnmatch.fnmatch(name, glob):
                continue
            if not files.is_regular(path, MAX_FILE_BYTES) or mcp_guard.is_protected(path):
                continue
            result.append(path)
            if len(result) >= MAX_FILES:
                return result
    return result


def index(root: str, glob: str = "", language: str = "") -> tuple[list[dict[str, Any]], dict[str, int], bool]:
    """Wszystkie symbole pod `root`: (symbole, liczba plików według źródła analizy, czy ucięto liczbę plików)."""
    files = iter_files(root, glob, language)
    symbols: list[dict[str, Any]] = []
    sources: dict[str, int] = {}
    other: list[str] = []
    for path in files:
        if servers.language_for(path) == "python":
            text = read_text(path)
            if text is not None:
                symbols += python_symbols(path, text)
                sources["ast"] = sources.get("ast", 0) + 1
        else:
            other.append(path)
    tagged = ctags_symbols(other) if other and ctags_available() else []
    if tagged:
        symbols += tagged
        sources["ctags"] = len(other)
    else:
        for path in other:
            text = read_text(path)
            if text is not None:
                symbols += regex_symbols(path, text, servers.language_for(path) or "")
                sources["regex"] = sources.get("regex", 0) + 1
    return symbols, sources, len(files) >= MAX_FILES


def matches(name: str, query: str, mode: str) -> bool:
    if not query:
        return True
    if mode == "exact":
        return name == query
    if mode == "prefix":
        return name.lower().startswith(query.lower())
    if mode == "regex":
        return re.search(query, name) is not None
    return query.lower() in name.lower()


def search(root: str, query: str, *, kind: str = "", mode: str = "substring", glob: str = "", language: str = "", limit: int = 50
           ) -> dict[str, Any]:
    """Wyszukuje symbole po nazwie; wyniki uporządkowane: dokładne, prefiks, reszta, potem ścieżka i wiersz."""
    if mode == "regex":
        re.compile(query)
    wanted = normalize_kind(kind)
    symbols, sources, truncated = index(root, glob, language)
    hits = [item for item in symbols if matches(item["name"], query, mode) and (not wanted or item["kind"] == wanted)]
    lowered = query.lower()
    hits.sort(key=lambda item: (item["name"] != query, not item["name"].lower().startswith(lowered), item["path"], item["line"]))
    return {"symbols": hits[:limit], "total": len(hits), "truncated": len(hits) > limit, "sources": sources, "files_capped": truncated}


def word_at(text: str, line: int, column: int) -> str:
    """Zwraca identyfikator w wierszu (numeracja od 1) na pozycji kolumny albo bezpośrednio przed nią."""
    lines = text.splitlines()
    if not 1 <= line <= len(lines):
        return ""
    content = lines[line - 1]
    index_ = max(0, min(column - 1, len(content)))
    for match in _WORD.finditer(content):
        if match.start() <= index_ <= match.end():
            return match.group(0)
    return ""


def find_uses(root: str, word: str, *, glob: str = "", language: str = "", limit: int = 100) -> list[dict[str, Any]]:
    """Wystąpienia identyfikatora jako całego słowa (rezerwa dla `references`); każdy wynik to plik, wiersz, kolumna i tekst wiersza."""
    pattern = re.compile(rf"(?<![\w$]){re.escape(word)}(?![\w$])")
    uses: list[dict[str, Any]] = []
    for path in iter_files(root, glob, language):
        text = read_text(path)
        if text is None:
            continue
        for number, line in enumerate(text.splitlines(), 1):
            for match in pattern.finditer(line):
                uses.append({"path": path, "line": number, "column": match.start() + 1, "text": line.strip()[:200]})
                if len(uses) >= limit:
                    return uses
    return uses

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
