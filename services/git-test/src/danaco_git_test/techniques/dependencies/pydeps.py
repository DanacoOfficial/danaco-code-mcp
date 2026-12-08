# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/dependencies/pydeps.py
# Responsibility:   Python dependencies: declarations of pyproject.toml and requirements files, imports of the sources and the uv or poetry lock file.
# Dependencies:     services/git-test/src/danaco_git_test/techniques/dependencies/versions.py, services/git-test/src/danaco_git_test/techniques/dependencies/settings.py, services/git-test/src/danaco_git_test/techniques/findings.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Zależności Pythona: deklaracje (pyproject.toml, requirements*.txt), importy plików .py i plik blokady (uv.lock, poetry.lock). Reguły: `dependencies.undeclared` (import pakietu
niezadeklarowanego), `dependencies.unused` (zadeklarowany pakiet wykonawczy, którego nic nie importuje), `dependencies.duplicate` (ten sam pakiet dwa razy w jednym pliku),
`dependencies.range-conflict` (rozłączne zakresy tego samego pakietu) i `dependencies.lockfile-mismatch` (blokada bez pakietu albo z wersją spoza zakresu manifestu)."""
from __future__ import annotations

import ast
import os
import re
import sys
import tomllib

from danaco_git_test.techniques.compat import Finding

from . import versions

ALIASES = {"yaml": "pyyaml", "PIL": "pillow", "cv2": "opencv-python", "sklearn": "scikit-learn", "bs4": "beautifulsoup4", "dateutil": "python-dateutil", "jwt": "pyjwt",
           "dotenv": "python-dotenv", "attr": "attrs", "git": "gitpython", "serial": "pyserial", "magic": "python-magic", "OpenSSL": "pyopenssl", "MySQLdb": "mysqlclient",
           "psycopg2": "psycopg2-binary", "fitz": "pymupdf", "docx": "python-docx", "pptx": "python-pptx", "jose": "python-jose", "multipart": "python-multipart",
           "skimage": "scikit-image", "google": "protobuf", "markdown_it": "markdown-it-py", "pkg_resources": "setuptools", "_pytest": "pytest"}
ENTRY = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*(?:\[[^\]]*\])?\s*(\(?[<>=!~][^;#]*)?")
RUNTIME_GROUPS = ("project", "requirements")


def norm(name: str) -> str:
    """Funkcja zwraca nazwę pakietu w postaci kanonicznej (małe litery, myślnik)."""
    return re.sub(r"[-_.]+", "-", name).lower()


class Declaration:
    """Klasa Declaration opisuje jedną deklarację pakietu: nazwa kanoniczna, zakres, plik, wiersz i grupa."""

    def __init__(self, name: str, spec: str, path: str, line: int, group: str) -> None:
        self.name, self.spec, self.path, self.line, self.group = norm(name), spec.strip().strip("()").strip(), path, line, group


def _line_of(lines: list[str], needle: str, cursor: int) -> tuple[int, int]:
    for index in range(cursor, len(lines)):
        if needle in lines[index]:
            return index + 1, index + 1
    for index, text in enumerate(lines):
        if needle in text:
            return index + 1, cursor
    return 1, cursor


def parse_pyproject(path: str, text: str) -> list[Declaration]:
    """Funkcja zwraca deklaracje z pyproject.toml (dependencies, optional-dependencies, dependency-groups, tool.uv.dev-dependencies); błędny TOML daje pustą listę."""
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        return []
    lines = text.splitlines()
    groups: list[tuple[str, list]] = [("project", data.get("project", {}).get("dependencies", []))]
    groups += [(f"extra:{name}", items) for name, items in data.get("project", {}).get("optional-dependencies", {}).items()]
    groups += [(f"group:{name}", [item for item in items if isinstance(item, str)]) for name, items in data.get("dependency-groups", {}).items()]
    groups.append(("group:dev", data.get("tool", {}).get("uv", {}).get("dev-dependencies", [])))
    found, cursor = [], 0
    for group, items in groups:
        for entry in items:
            match = ENTRY.match(entry)
            if match:
                line, cursor = _line_of(lines, entry, cursor)
                found.append(Declaration(match.group(1), match.group(2) or "", path, line, group))
    return found


def parse_requirements(path: str, text: str) -> list[Declaration]:
    """Funkcja zwraca deklaracje z pliku requirements; wiersze opcji, adresów i komentarzy są pomijane."""
    group = "group:dev" if re.search(r"dev|test|lint", os.path.basename(path)) else "requirements"
    found = []
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.split("#")[0].split(";")[0].strip()
        if not line or line.startswith(("-", "git+", "http", ".")):
            continue
        match = ENTRY.match(line)
        if match:
            found.append(Declaration(match.group(1), match.group(2) or "", path, number, group))
    return found


def declarations(files: dict[str, str]) -> list[Declaration]:
    """Funkcja zwraca wszystkie deklaracje Pythona repozytorium w kolejności plików."""
    found: list[Declaration] = []
    for path in sorted(files):
        name = os.path.basename(path)
        if name == "pyproject.toml":
            found += parse_pyproject(path, files[path])
        elif re.fullmatch(r"requirements[\w.-]*\.txt", name):
            found += parse_requirements(path, files[path])
    return found


def local_names(files: dict[str, str]) -> set[str]:
    """Funkcja zwraca nazwy modułów własnych repozytorium (pliki i katalogi na każdym poziomie ścieżek .py)."""
    names: set[str] = set()
    for path in files:
        if path.endswith(".py"):
            parts = path[:-3].split("/")
            names.update(parts)
    return names


def imports(path: str, text: str) -> list[tuple[str, int, int]]:
    """Funkcja zwraca importy bezwzględne pliku: moduł najwyższego poziomu, wiersz i kolumnę; import w bloku try z ImportError (opcjonalny) jest pomijany."""
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return []
    optional: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Try) and any(isinstance(h.type, ast.Name) and h.type.id in ("ImportError", "ModuleNotFoundError") or isinstance(h.type, ast.Tuple) for h in node.handlers):
            optional.update(child.lineno for child in ast.walk(ast.Module(body=node.body, type_ignores=[])) if isinstance(child, (ast.Import, ast.ImportFrom)))
    found = []
    for node in ast.walk(tree):
        if node.lineno in optional if isinstance(node, (ast.Import, ast.ImportFrom)) else False:
            continue
        if isinstance(node, ast.Import):
            found += [(item.name.split(".")[0], node.lineno, node.col_offset + 1) for item in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            found.append((node.module.split(".")[0], node.lineno, node.col_offset + 1))
    return found


def analyze(files: dict[str, str], skip: set[str]) -> list[Finding]:
    """Funkcja zwraca ustalenia zależności Pythona dla plików (ścieżka do treści); `skip` to pakiety pomijane."""
    declared = declarations(files)
    if not declared and not any(path.endswith(".py") for path in files):
        return []
    found: list[Finding] = []
    names = {item.name for item in declared}
    local = local_names(files)
    used: set[str] = set()
    for path in sorted(files):
        if not path.endswith(".py"):
            continue
        for module, line, column in imports(path, files[path]):
            used.add(norm(module))
            used.add(norm(ALIASES.get(module, module)))
            if module in sys.stdlib_module_names or module in local or module == "__future__" or norm(module) in skip:
                continue
            if norm(module) not in names and norm(ALIASES.get(module, module)) not in names and declared:
                found.append(Finding("dependencies.undeclared", path, line, column, f"import pakietu {module}, którego nie deklaruje żaden manifest (pyproject.toml, requirements); instalacja na czystym środowisku zakończy się ModuleNotFoundError.",
                                     f"dopisz {ALIASES.get(module, module)} do zależności projektu", "dependencies", "python"))
    seen: dict[tuple[str, str, str], Declaration] = {}
    for item in declared:
        key = (item.path, item.name, item.group)
        if key in seen:
            found.append(Finding("dependencies.duplicate", item.path, item.line, 1, f"pakiet {item.name} jest zadeklarowany drugi raz w tym samym pliku (pierwsza deklaracja w wierszu {seen[key].line}); instalator zastosuje oba zakresy.",
                                 "zostaw jedną deklarację z jednym zakresem", "dependencies", "python"))
        else:
            seen.setdefault(key, item)
        if item.group in RUNTIME_GROUPS and item.name not in used and item.name not in skip and not item.name.startswith(("types-", "typing-")) and any(path.endswith(".py") for path in files):
            found.append(Finding("dependencies.unused", item.path, item.line, 1, f"pakiet {item.name} jest zadeklarowany jako zależność wykonawcza, a żaden plik .py go nie importuje.",
                                 "usuń zależność albo przenieś ją do grupy dev, gdy jest używana jako program", "dependencies", "python"))
    by_name: dict[str, list[Declaration]] = {}
    for item in declared:
        if item.spec:
            by_name.setdefault(item.name, []).append(item)
    for name, items in by_name.items():
        for later in items[1:]:
            earlier = next((item for item in items if item is not later and not versions.compatible(item.spec, later.spec, False)), None)
            if earlier is not None and (earlier.path, earlier.line) != (later.path, later.line):
                found.append(Finding("dependencies.range-conflict", later.path, later.line, 1, f"zakres {later.spec} pakietu {name} nie ma części wspólnej z zakresem {earlier.spec} z {earlier.path}:{earlier.line}; żadna wersja nie spełni obu.",
                                     "ujednolić zakresy w jednym miejscu", "dependencies", "python"))
                break
    found += lockfile(files, declared)
    return found


def lock_versions(text: str) -> dict[str, str]:
    """Funkcja czyta pakiety i wersje z uv.lock albo poetry.lock (bloki `[[package]]` z polami name i version)."""
    result: dict[str, str] = {}
    for block in text.split("[[package]]")[1:]:
        name = re.search(r'^name\s*=\s*"([^"]+)"', block, re.MULTILINE)
        version = re.search(r'^version\s*=\s*"([^"]+)"', block, re.MULTILINE)
        if name and version:
            result[norm(name.group(1))] = version.group(1)
    return result


def lockfile(files: dict[str, str], declared: list[Declaration]) -> list[Finding]:
    """Funkcja porównuje deklaracje manifestu pyproject.toml z plikiem blokady w tym samym katalogu."""
    found: list[Finding] = []
    for item in declared:
        if not item.path.endswith("pyproject.toml"):
            continue
        folder = os.path.dirname(item.path)
        for lock_name in ("uv.lock", "poetry.lock"):
            lock_path = os.path.join(folder, lock_name)
            if lock_path not in files:
                continue
            locked = lock_versions(files[lock_path])
            if item.name not in locked:
                found.append(Finding("dependencies.lockfile-mismatch", item.path, item.line, 1, f"pakiet {item.name} jest w manifeście, a {lock_path} go nie zawiera; blokada jest nieaktualna.", f"uruchom `uv lock` (albo `poetry lock`) i zatwierdź {lock_path}", "dependencies", "python"))
            elif item.spec and not versions.satisfies(locked[item.name], item.spec, False):
                found.append(Finding("dependencies.lockfile-mismatch", item.path, item.line, 1, f"wersja {locked[item.name]} pakietu {item.name} w {lock_path} nie spełnia zakresu {item.spec} z manifestu.", f"uruchom `uv lock` (albo `poetry lock`) i zatwierdź {lock_path}", "dependencies", "python"))
    return found

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
