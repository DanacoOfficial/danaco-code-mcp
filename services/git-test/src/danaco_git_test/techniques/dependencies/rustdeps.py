# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/dependencies/rustdeps.py
# Responsibility:   Rust dependencies: Cargo.toml declarations, use statements of the sources and Cargo.lock.
# Dependencies:     services/git-test/src/danaco_git_test/techniques/findings.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Zależności Rust: deklaracje Cargo.toml, instrukcje `use` i `extern crate` plików .rs oraz Cargo.lock. Reguły: `dependencies.undeclared` (use skrzynki niezadeklarowanej),
`dependencies.unused` (skrzynka w [dependencies] bez użycia w źródłach) i `dependencies.lockfile-mismatch` (Cargo.lock bez skrzynki z manifestu)."""
from __future__ import annotations

import os
import re
import tomllib

from danaco_git_test.techniques.compat import Finding

BUILTIN = {"std", "core", "alloc", "crate", "self", "super", "proc_macro", "test"}
USE = re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?use\s+(?:::)?([a-z_][a-z0-9_]*)\b|^\s*(?:#\[macro_use\]\s*)?extern\s+crate\s+([a-z_][a-z0-9_]*)\b")
MOD = re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?mod\s+([a-z_][a-z0-9_]*)")


def crate_roots(files: dict[str, str]) -> dict[str, dict]:
    """Funkcja zwraca poprawne manifesty Cargo.toml (ścieżka do słownika TOML)."""
    result: dict[str, dict] = {}
    for path, text in files.items():
        if os.path.basename(path) == "Cargo.toml":
            try:
                result[path] = tomllib.loads(text)
            except tomllib.TOMLDecodeError:
                continue
    return result


def line_in_section(text: str, section: str, name: str) -> int:
    """Funkcja zwraca wiersz deklaracji skrzynki w sekcji manifestu (1, gdy nie znaleziono)."""
    inside = False
    for number, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if stripped.startswith("["):
            inside = stripped.strip("[]") == section or stripped == f"[{section}.{name}]"
            if stripped == f"[{section}.{name}]":
                return number
            continue
        if inside and re.match(rf'^"?{re.escape(name)}"?\s*(=|\.)', stripped):
            return number
    return 1


def analyze(files: dict[str, str], skip: set[str]) -> list[Finding]:
    """Funkcja zwraca ustalenia zależności Rust dla plików (ścieżka do treści); skrzynka obejmuje pliki .rs katalogu manifestu bez własnych manifestów podkatalogów."""
    found: list[Finding] = []
    manifests = crate_roots(files)
    folders = {os.path.dirname(path) for path in manifests}
    for path, data in sorted(manifests.items()):
        folder = os.path.dirname(path)
        runtime = {name.replace("-", "_"): name for name in data.get("dependencies", {})}
        everything = {name.replace("-", "_") for table in ("dependencies", "dev-dependencies", "build-dependencies") for name in data.get(table, {})}
        for table in ("dependencies", "dev-dependencies", "build-dependencies"):
            for name, value in data.get(table, {}).items():
                if isinstance(value, dict) and value.get("package"):
                    everything.add(name.replace("-", "_"))
        if "package" not in data and not everything:
            continue
        own = str(data.get("package", {}).get("name", "")).replace("-", "_")
        sources = {name: text for name, text in files.items() if name.endswith(".rs") and (not folder or name.startswith(folder + "/"))
                   and max((item for item in folders if not item or name.startswith(item + "/")), key=len, default="") == folder}
        modules = {match.group(1) for text in sources.values() for line in text.splitlines() for match in [MOD.match(line)] if match}
        used: set[str] = set()
        for source in sorted(sources):
            for number, line in enumerate(sources[source].splitlines(), 1):
                match = USE.match(line)
                crate = (match.group(1) or match.group(2)) if match else None
                if crate:
                    used.add(crate)
                    if crate in BUILTIN or crate in everything or crate in modules or crate == own or crate in skip or "workspace" in data and not own:
                        continue
                    found.append(Finding("dependencies.undeclared", source, number, line.index(crate) + 1, f"użycie skrzynki {crate}, której {path} nie deklaruje; `cargo build` zakończy się błędem nierozwiązanej skrzynki.", f"dodaj {crate} do [dependencies] w {path}", "dependencies", "rust"))
        text_all = "\n".join(sources.values())
        for normalized, name in runtime.items():
            if normalized not in used and normalized not in skip and name not in skip and not re.search(rf"\b{re.escape(normalized)}\b", text_all) and "build.rs" not in str(data.get("package", {}).get("build", "")):
                found.append(Finding("dependencies.unused", path, line_in_section(files[path], "dependencies", name), 1, f"skrzynka {name} jest zadeklarowana w [dependencies], a żaden plik .rs jej nie używa.", f"usuń {name} z manifestu (cargo machete potwierdza)", "dependencies", "rust"))
        lock = os.path.join(folder, "Cargo.lock")
        if lock in files:
            locked = set(re.findall(r'^name\s*=\s*"([^"]+)"', files[lock], re.MULTILINE))
            for table in ("dependencies", "dev-dependencies", "build-dependencies"):
                for name, value in data.get(table, {}).items():
                    real = value.get("package", name) if isinstance(value, dict) else name
                    if real not in locked and not (isinstance(value, dict) and value.get("path") and "version" not in value):
                        found.append(Finding("dependencies.lockfile-mismatch", path, line_in_section(files[path], table, name), 1, f"skrzynki {real} nie ma w {lock}; Cargo.lock jest nieaktualny i `cargo build --locked` zakończy się błędem.", f"uruchom `cargo update -w` i zatwierdź {lock}", "dependencies", "rust"))
    return found

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
