# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/dependencies/jsdeps.py
# Responsibility:   JavaScript and TypeScript dependencies: package.json declarations, imports of the sources and the npm, pnpm and bun lock files.
# Dependencies:     services/git-test/src/danaco_git_test/techniques/dependencies/versions.py, services/git-test/src/danaco_git_test/techniques/findings.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Zależności JavaScript i TypeScript (npm, pnpm, bun): deklaracje package.json, importy `import`, `require` i `import()` oraz pliki blokady. Reguły: `dependencies.undeclared`,
`dependencies.unused` (pakiet wykonawczy bez użycia w żadnym pliku pakietu i w skryptach), `dependencies.range-conflict` (rozłączne zakresy w jednym package.json) i
`dependencies.lockfile-mismatch` (package-lock.json albo pnpm-lock.yaml z innym zakresem niż manifest albo bez pakietu)."""
from __future__ import annotations

import json
import os
import re

from danaco_git_test.techniques.compat import Finding

from . import versions

SOURCE = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".mts", ".cts", ".vue", ".svelte", ".astro")
BUILTINS = {"assert", "async_hooks", "buffer", "child_process", "cluster", "console", "constants", "crypto", "dgram", "diagnostics_channel", "dns", "domain", "events", "fs", "http", "http2",
            "https", "inspector", "module", "net", "os", "path", "perf_hooks", "process", "punycode", "querystring", "readline", "repl", "stream", "string_decoder", "sys", "timers", "tls",
            "trace_events", "tty", "url", "util", "v8", "vm", "wasi", "worker_threads", "zlib", "test", "bun", "deno"}
IMPORT = re.compile(r"""(?:\bfrom\s*|\bimport\s*\(?\s*|\brequire\s*\(\s*|\bimport\s+)["']([^"']+)["']""")
SECTIONS = ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies")


def package_name(spec: str) -> str:
    """Funkcja zwraca nazwę pakietu z ścieżki importu (na przykład ścieżka `@zakres/nazwa/ścieżka` daje `@zakres/nazwa`)."""
    parts = spec.split("/")
    return "/".join(parts[:2]) if spec.startswith("@") else parts[0]


def manifests(files: dict[str, str]) -> dict[str, dict]:
    """Funkcja zwraca zawartość każdego poprawnego package.json (ścieżka do słownika)."""
    result: dict[str, dict] = {}
    for path, text in files.items():
        if os.path.basename(path) == "package.json":
            try:
                data = json.loads(text)
            except ValueError:
                continue
            if isinstance(data, dict):
                result[path] = data
    return result


def line_of(text: str, name: str, section: str = "") -> int:
    """Funkcja zwraca numer wiersza klucza JSON o nazwie pakietu; z podaną sekcją szuka dopiero za wierszem jej nagłówka."""
    lines = text.splitlines()
    start = next((index for index, line in enumerate(lines) if section and f'"{section}"' in line), 0)
    for index in range(start, len(lines)):
        if f'"{name}"' in lines[index]:
            return index + 1
    return 1


def owner(path: str, roots: set[str]) -> str:
    """Funkcja zwraca katalog najbliższego package.json nad plikiem źródłowym albo pusty napis, gdy go nie ma."""
    folder = os.path.dirname(path)
    while True:
        if folder in roots:
            return folder
        if not folder:
            return "\0"
        folder = os.path.dirname(folder)


def analyze(files: dict[str, str], skip: set[str]) -> list[Finding]:
    """Funkcja zwraca ustalenia zależności JavaScript i TypeScript dla plików (ścieżka do treści)."""
    manifest = manifests(files)
    if not manifest:
        return []
    roots = {os.path.dirname(path) for path in manifest}
    own = {data.get("name") for data in manifest.values() if data.get("name")}
    aliases: set[str] = set()
    for path, text in files.items():
        if os.path.basename(path).startswith("tsconfig") and path.endswith(".json"):
            aliases.update(key.split("*")[0].rstrip("/") for key in re.findall(r'"([^"]+)"\s*:\s*\[', text) if "*" in key or key.startswith(("@", "~", "#")))
    found: list[Finding] = []
    used: dict[str, set[str]] = {root: set() for root in roots}
    for path in sorted(files):
        if not path.endswith(SOURCE):
            continue
        root = owner(path, roots)
        if root == "\0":
            continue
        declared: set[str] = set()
        folder = root
        while True:
            for section in SECTIONS:
                declared |= set(manifest.get(os.path.join(folder, "package.json"), {}).get(section, {}))
            if not folder:
                break
            folder = os.path.dirname(folder)
        for number, line in enumerate(files[path].splitlines(), 1):
            if line.lstrip().startswith(("//", "*", "/*")):
                continue
            for match in IMPORT.finditer(line):
                spec = match.group(1)
                if spec.startswith((".", "/", "node:", "#", "~", "@/", "data:", "http", "virtual:")) or any(char in spec for char in "${}() ") or ":" in spec or any(alias and spec.startswith(alias) for alias in aliases):
                    continue
                name = package_name(spec)
                used[root].add(name)
                if name.lower() in BUILTINS or name in declared or name in own or name in skip:
                    continue
                found.append(Finding("dependencies.undeclared", path, number, match.start(1) + 1, f"import pakietu {name}, którego package.json ({os.path.join(root, 'package.json')}) nie deklaruje; instalacja na czystym środowisku nie znajdzie modułu.",
                                     f"dodaj {name} do dependencies albo devDependencies", "dependencies", "typescript"))
    for path, data in sorted(manifest.items()):
        root, text = os.path.dirname(path), files[path]
        scripts = " ".join(str(value) for value in data.get("scripts", {}).values())
        corpus = "\n".join(content for name, content in files.items() if (not root or name.startswith(root + "/")) and name != path and not name.endswith(("lock.json", ".lock", "lock.yaml", "lock"))
                           and (name.endswith(SOURCE) or ".config." in name or os.path.basename(name).startswith((".", "tsconfig"))))
        for name, spec in data.get("dependencies", {}).items():
            if name in used[root] or name in skip or name.startswith("@types/") or name in scripts or name in corpus:
                continue
            found.append(Finding("dependencies.unused", path, line_of(text, name), 1, f"pakiet {name} jest zadeklarowany w dependencies, a żaden plik pakietu, skrypt ani konfiguracja go nie używa.", "usuń zależność z package.json", "dependencies", "typescript"))
        found += conflicts(path, text, data)
        found += lockfile(files, path, text, data)
    return found


def conflicts(path: str, text: str, data: dict) -> list[Finding]:
    """Funkcja zwraca ustalenia rozłącznych zakresów tego samego pakietu w różnych sekcjach jednego package.json."""
    found: list[Finding] = []
    seen: dict[str, tuple[str, str]] = {}
    for section in SECTIONS:
        for name, spec in data.get(section, {}).items():
            if name in seen and not versions.compatible(seen[name][1], str(spec), True):
                found.append(Finding("dependencies.range-conflict", path, line_of(text, name, section), 1, f"zakres {spec} pakietu {name} w {section} nie ma części wspólnej z zakresem {seen[name][1]} w {seen[name][0]}.", "ujednolić zakres pakietu w jednej sekcji", "dependencies", "typescript"))
            seen.setdefault(name, (section, str(spec)))
    return found


def lockfile(files: dict[str, str], path: str, text: str, data: dict) -> list[Finding]:
    """Funkcja porównuje package.json z package-lock.json i pnpm-lock.yaml w tym samym katalogu (pakiet bez wpisu albo z innym zakresem to niezgodność)."""
    folder = os.path.dirname(path)
    found: list[Finding] = []
    wanted = {name: str(spec) for section in SECTIONS for name, spec in data.get(section, {}).items() if not str(spec).startswith(("workspace:", "file:", "link:"))}
    lock = os.path.join(folder, "package-lock.json")
    if lock in files:
        try:
            root = json.loads(files[lock]).get("packages", {}).get("", {})
        except ValueError:
            root = {}
        locked: dict[str, str] = {}
        for section in SECTIONS:
            locked.update({key: str(value) for key, value in root.get(section, {}).items()})
        if root:
            for name, spec in wanted.items():
                if name not in locked or locked[name] != spec:
                    found.append(Finding("dependencies.lockfile-mismatch", path, line_of(text, name), 1, f"{lock} " + (f"nie zawiera pakietu {name}" if name not in locked else f"ma zakres {locked[name]} pakietu {name}, a package.json {spec}") + "; blokada jest nieaktualna.",
                                         f"uruchom `npm install` i zatwierdź {lock}", "dependencies", "typescript"))
    pnpm = os.path.join(folder, "pnpm-lock.yaml")
    if pnpm in files:
        locked = {}
        for match in re.finditer(r"^ {6}'?([^\s:']+)'?:\s*\n {8}specifier:\s*(\S+)", files[pnpm], re.MULTILINE):
            locked[match.group(1)] = match.group(2).strip("'\"")
        for name, spec in wanted.items():
            if name not in locked or locked[name] != spec:
                found.append(Finding("dependencies.lockfile-mismatch", path, line_of(text, name), 1, f"{pnpm} " + (f"nie zawiera pakietu {name}" if name not in locked else f"ma zakres {locked[name]} pakietu {name}, a package.json {spec}") + "; blokada jest nieaktualna.",
                                     f"uruchom `pnpm install` i zatwierdź {pnpm}", "dependencies", "typescript"))
    return found

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
