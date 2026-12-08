#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/rules_graph.py
# Responsibility:   Import graph of the repository: import cycles and the dependency rules between apps, services, packages and contracts.
# Dependencies:     services/git-test/src/danaco_git_test/techniques/findings.py, services/git-test/src/danaco_git_test/techniques/rules_source.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Graf importów repozytorium dla Pythona (drzewo składni), TypeScriptu i JavaScriptu (importy względne) oraz Go (pakiety modułu z `go.mod`). Z grafu wynikają reguły:
cykle importów (`structure.import-cycle`, miejsce: pierwszy import cyklu) i kierunki zależności ze standardu składników (`structure.dependency-direction`): aplikacja
importuje tylko pakiety i kontrakty, usługa pakiety, kontrakty i bazy danych, pakiet pakiety i kontrakty, kontrakty nic."""
from __future__ import annotations

import ast
import os
import re

from danaco_git_test.techniques.compat import Finding, read_text
from danaco_git_test.techniques.rules_source import language_of, position

SCRIPT_IMPORT = re.compile(r"""(?:\bimport|\bexport)\s+(?:type\s+)?(?:[^'"`;]*?\s+from\s+)?(?P<q>['"])(?P<spec>[^'"\n]+)(?P=q)|\brequire\(\s*(?P<r>['"])(?P<req>[^'"\n]+)(?P=r)\s*\)|\bimport\(\s*(?P<d>['"])(?P<dyn>[^'"\n]+)(?P=d)\s*\)""")
GO_IMPORT_BLOCK = re.compile(r"\bimport\s*\((?P<body>[^)]*)\)")
GO_IMPORT_SINGLE = re.compile(r'^\s*import\s+(?:[\w.]+\s+)?"(?P<spec>[^"]+)"', re.MULTILINE)
GO_QUOTED = re.compile(r'^\s*(?:[\w.]+\s+)?"(?P<spec>[^"]+)"', re.MULTILINE)
SCRIPT_EXTENSIONS = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".mts", ".cts")
ALLOWED_TARGETS = {"apps": {"packages", "contracts"}, "services": {"packages", "contracts", "databases"}, "packages": {"packages", "contracts"}, "contracts": set()}


def component_of(path: str) -> tuple[str, str] | None:
    """Zwraca rodzaj i nazwę składnika ścieżki (apps/x, services/x, packages/x, contracts, databases) albo None dla ścieżki poza składnikami."""
    parts = path.split("/")
    if parts[0] in ("apps", "services", "packages") and len(parts) > 2:
        return parts[0], f"{parts[0]}/{parts[1]}"
    if parts[0] in ("contracts", "databases"):
        return parts[0], parts[0]
    return None


def python_modules(files: list[str]) -> dict[str, list[str]]:
    """Zwraca indeks nazw modułów Pythona (każdy sufiks ścieżki jako nazwa z kropkami) na pliki repozytorium."""
    index: dict[str, list[str]] = {}
    for name in files:
        if not name.endswith(".py"):
            continue
        parts = name[:-3].split("/")
        if parts[-1] == "__init__":
            parts = parts[:-1]
        for start in range(len(parts)):
            index.setdefault(".".join(parts[start:]), []).append(name)
    return index


def _closest(candidates: list[str], importer: str) -> str | None:
    """Wybiera z kandydatów plik o najdłuższym wspólnym katalogu z importującym."""
    def shared(candidate: str) -> int:
        return len(os.path.commonpath([os.path.dirname(candidate) or ".", os.path.dirname(importer) or "."]).split("/"))
    return max(candidates, key=shared) if candidates else None


def python_edges(root: str, files: list[str]) -> list[tuple[str, str, int, int]]:
    """Zwraca krawędzie importów Pythona między plikami repozytorium: importujący, importowany, wiersz i kolumna instrukcji."""
    index = python_modules(files)
    edges = []
    for name in files:
        if not name.endswith(".py"):
            continue
        try:
            tree = ast.parse(read_text(os.path.join(root, name)))
        except (SyntaxError, ValueError):
            continue
        for node in ast.walk(tree):
            names = _python_import_names(node, name)
            for module in names:
                target = _closest(index.get(module, []), name)
                if target and target != name:
                    edges.append((name, target, node.lineno, node.col_offset + 1))
    return edges


def _python_import_names(node: ast.AST, importer: str) -> list[str]:
    """Zwraca pełne nazwy modułów importowanych przez instrukcję (z uwzględnieniem importów względnych i podmodułów)."""
    if isinstance(node, ast.Import):
        return [item.name for item in node.names]
    if not isinstance(node, ast.ImportFrom):
        return []
    base = node.module or ""
    if node.level:
        package = importer.split("/")[:-1]
        package = package[: len(package) - (node.level - 1)] if node.level > 1 else package
        base = ".".join(package + ([node.module] if node.module else []))
    return [base] + [f"{base}.{item.name}" for item in node.names]


def script_edges(root: str, files: list[str]) -> list[tuple[str, str, int, int]]:
    """Zwraca krawędzie importów względnych TypeScriptu i JavaScriptu między plikami repozytorium."""
    known = set(files)
    edges = []
    for name in files:
        if not name.endswith(SCRIPT_EXTENSIONS):
            continue
        text = read_text(os.path.join(root, name))
        for found in SCRIPT_IMPORT.finditer(text):
            spec = found.group("spec") or found.group("req") or found.group("dyn")
            if not spec.startswith("."):
                continue
            base = os.path.normpath(os.path.join(os.path.dirname(name), spec)).replace(os.sep, "/")
            target = _script_target(base, known)
            if target and target != name:
                line, column = position(text, found.start())
                edges.append((name, target, line, column))
    return edges


def _script_target(base: str, known: set[str]) -> str | None:
    """Rozwiązuje ścieżkę importu do pliku: z rozszerzeniem, z zamianą .js na .ts albo plik index katalogu."""
    stem = re.sub(r"\.(?:js|jsx|mjs|cjs)$", "", base)
    for candidate in [base] + [stem + ext for ext in SCRIPT_EXTENSIONS] + [f"{base}/index{ext}" for ext in SCRIPT_EXTENSIONS]:
        if candidate in known:
            return candidate
    return None


def go_edges(root: str, files: list[str]) -> list[tuple[str, str, int, int]]:
    """Zwraca krawędzie importów Go między katalogami pakietów modułu (węzeł to katalog pakietu; plik źródłowy wskazuje importujący)."""
    modules = {}
    for name in files:
        if os.path.basename(name) == "go.mod":
            match = re.search(r"^module\s+(\S+)", read_text(os.path.join(root, name)), re.MULTILINE)
            if match:
                modules[os.path.dirname(name)] = match.group(1)
    edges = []
    for name in files:
        if not name.endswith(".go") or name.endswith("_test.go"):
            continue
        text = read_text(os.path.join(root, name))
        specs = [(found.start("spec"), found.group("spec")) for found in GO_IMPORT_SINGLE.finditer(text)]
        for block in GO_IMPORT_BLOCK.finditer(text):
            specs += [(block.start("body") + inner.start("spec"), inner.group("spec")) for inner in GO_QUOTED.finditer(block.group("body"))]
        for offset, spec in specs:
            for directory, module in modules.items():
                if spec == module or spec.startswith(module + "/"):
                    target = os.path.join(directory, spec[len(module) + 1:]).replace(os.sep, "/").strip("/")
                    line, column = position(text, offset)
                    edges.append((name, target + "/", line, column))
    return edges


def dependency_findings(edges: list[tuple[str, str, int, int]]) -> list[Finding]:
    """Zwraca naruszenia kierunków zależności między składnikami według standardu (import w obrębie jednego składnika jest dozwolony)."""
    found = []
    for source, target, line, column in edges:
        origin, destination = component_of(source), component_of(target)
        if origin is None or destination is None or origin[1] == destination[1] or origin[0] not in ALLOWED_TARGETS:
            continue
        if destination[0] not in ALLOWED_TARGETS[origin[0]]:
            allowed = ", ".join(sorted(ALLOWED_TARGETS[origin[0]])) or "brak zależności"
            found.append(Finding("structure.dependency-direction", source, line, column, f"{origin[1]} importuje {destination[1]} ({target.rstrip('/')})",
                                 f"Składnik {origin[0]} zależy tylko od: {allowed}; komunikacja między składnikami przechodzi przez typy z contracts/.", "rules", language_of(source) or ""))
    return found


def strongly_connected(nodes: set[str], edges: dict[str, set[str]]) -> list[list[str]]:
    """Zwraca silnie spójne składowe grafu o więcej niż jednym węźle (algorytm Tarjana bez rekurencji)."""
    index: dict[str, int] = {}
    low: dict[str, int] = {}
    stack: list[str] = []
    on_stack: set[str] = set()
    result: list[list[str]] = []
    counter = 0
    for start in sorted(nodes):
        if start in index:
            continue
        work = [(start, iter(sorted(edges.get(start, ()))))]
        index[start] = low[start] = counter
        counter += 1
        stack.append(start)
        on_stack.add(start)
        while work:
            node, children = work[-1]
            advanced = False
            for child in children:
                if child not in index:
                    index[child] = low[child] = counter
                    counter += 1
                    stack.append(child)
                    on_stack.add(child)
                    work.append((child, iter(sorted(edges.get(child, ())))))
                    advanced = True
                    break
                if child in on_stack:
                    low[node] = min(low[node], index[child])
            if advanced:
                continue
            work.pop()
            if work:
                low[work[-1][0]] = min(low[work[-1][0]], low[node])
            if low[node] == index[node]:
                component = []
                while True:
                    member = stack.pop()
                    on_stack.discard(member)
                    component.append(member)
                    if member == node:
                        break
                if len(component) > 1:
                    result.append(sorted(component))
    return result


def cycle_findings(edges: list[tuple[str, str, int, int]]) -> list[Finding]:
    """Zwraca po jednym ustaleniu dla każdego cyklu importów: w pierwszym pliku cyklu, w miejscu importu prowadzącego dalej po cyklu."""
    graph: dict[str, set[str]] = {}
    for source, target, _, _ in edges:
        graph.setdefault(source, set()).add(target)
        graph.setdefault(target, set())
    found = []
    for component in strongly_connected(set(graph), graph):
        members = set(component)
        place = next(item for item in sorted(edges) if item[0] in members and item[1] in members)
        names = " → ".join(component + [component[0]])
        found.append(Finding("structure.import-cycle", place[0], place[2], place[3], f"cykl importów: {names}", "Przenieś wspólny kod do osobnego modułu albo odwróć zależność; cykle są niedozwolone.", "rules", language_of(place[0]) or ""))
    return found


def graph_findings(root: str, files: list[str], config: dict) -> list[Finding]:
    """Zwraca ustalenia grafu importów: cykle i kierunki zależności, z pominięciem plików testowych jako źródeł zależności."""
    edges = python_edges(root, files) + script_edges(root, files) + go_edges(root, files)
    code_edges = [edge for edge in edges if not edge[0].startswith("tests/") and "/tests/" not in edge[0] and not edge[0].endswith(("_test.go", ".test.ts", ".spec.ts", ".test.tsx"))]
    file_edges = [edge for edge in code_edges if not edge[1].endswith("/")]
    return cycle_findings(file_edges) + dependency_findings(code_edges)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
