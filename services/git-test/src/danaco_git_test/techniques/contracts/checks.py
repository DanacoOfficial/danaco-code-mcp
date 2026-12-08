# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/contracts/checks.py
# Responsibility:   Compares OpenAPI and JSON Schema contracts with the implemented routes and the response codes of the sources.
# Dependencies:     services/git-test/src/danaco_git_test/techniques/contracts/settings.py, services/git-test/src/danaco_git_test/techniques/findings.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Zgodność kontraktów z implementacją. Kontrakt to plik OpenAPI (`openapi*.json|yaml`, `swagger*.json|yaml`) albo schemat JSON (`*.schema.json`). Reguły:
`contracts.route-missing` (operacja kontraktu bez trasy w kodzie), `contracts.route-undocumented` (trasa w kodzie bez operacji w kontrakcie), `contracts.required-unhandled`
(pole wymagane treści żądania, którego nie używa żaden plik kodu), `contracts.version-mismatch` (info.version różne od wersji projektu), `contracts.status-undeclared` (kod
odpowiedzi użyty w kodzie, a nieopisany w żadnej operacji) i `contracts.ref-unresolved` (odwołanie `$ref` bez celu). Trasy rozpoznaje dla FastAPI, Flask, Express, Go (chi, gin, net/http)."""
from __future__ import annotations

import json
import os
import re

from danaco_git_test.techniques.compat import Finding, read_text

from . import settings

METHODS = ("get", "post", "put", "patch", "delete", "head", "options")
CONTRACT_NAME = re.compile(r"^(?:openapi|swagger)[\w.-]*\.(?:json|ya?ml)$|^[\w.-]*\.(?:openapi|swagger)\.(?:json|ya?ml)$")
SOURCES = (".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".go", ".rs")
ROUTES = (
    (re.compile(r"@\w+\.(get|post|put|patch|delete|head|options)\(\s*[\"']([^\"']+)[\"']"), None),
    (re.compile(r"@\w+\.route\(\s*[\"']([^\"']+)[\"'](?:[^)]*methods\s*=\s*\[([^\]]*)\])?"), "flask"),
    (re.compile(r"\b(?:app|router|server|api|r|e|mux)\.(get|post|put|patch|delete|head|options)\(\s*[\"'`]([^\"'`]+)[\"'`]", re.IGNORECASE), None),
    (re.compile(r"\.(Get|Post|Put|Patch|Delete|GET|POST|PUT|PATCH|DELETE)\(\s*\"([^\"]+)\""), None),
    (re.compile(r"(?:HandleFunc|Handle)\(\s*\"(?:(GET|POST|PUT|PATCH|DELETE) )?(/[^\"]*)\""), "go"),
)
STATUS = (
    re.compile(r"status_code\s*=\s*(\d{3})"), re.compile(r"HTTPException\(\s*(\d{3})"), re.compile(r"\.status\(\s*(\d{3})\s*\)"), re.compile(r"WriteHeader\(\s*(\d{3})"),
)
GO_STATUS = {"StatusOK": 200, "StatusCreated": 201, "StatusNoContent": 204, "StatusBadRequest": 400, "StatusUnauthorized": 401, "StatusForbidden": 403, "StatusNotFound": 404,
             "StatusConflict": 409, "StatusUnprocessableEntity": 422, "StatusTooManyRequests": 429, "StatusInternalServerError": 500}
PARAMETER = re.compile(r"\{[^}]+\}|:\w+|<[^>]+>")


def normalize(path: str) -> str:
    """Funkcja zwraca ścieżkę trasy z parametrami zapisanymi jako `{}` i bez końcowego ukośnika."""
    return PARAMETER.sub("{}", path).rstrip("/") or "/"


def same_route(first: str, second: str) -> bool:
    """Funkcja zwraca prawdę, gdy dwie znormalizowane ścieżki są równe albo jedna jest zakończeniem drugiej (prefiks routera, bazowa ścieżka serwera)."""
    return first == second or first.endswith(second) and second != "/" or second.endswith(first) and first != "/"


def locate(text: str, keys: list[str]) -> int:
    """Funkcja zwraca numer wiersza ostatniego z kluczy znalezionych kolejno w tekście (JSON `\"klucz\"` albo YAML `klucz:`); 1, gdy nic nie znaleziono."""
    lines, start, found = text.splitlines(), 0, 1
    for key in keys:
        for index in range(start, len(lines)):
            if f'"{key}"' in lines[index] or re.match(rf"^\s*[\"']?{re.escape(key)}[\"']?\s*:", lines[index]):
                start, found = index, index + 1
                break
    return found


def load(path: str, text: str) -> dict | None:
    """Funkcja zwraca kontrakt jako słownik (JSON; YAML tylko, gdy dostępna biblioteka yaml); None, gdy nie da się go wczytać."""
    try:
        if path.endswith(".json"):
            return json.loads(text)
        import yaml  # noqa: PLC0415
        return yaml.safe_load(text)
    except (ValueError, ImportError, Exception):
        return None


def resolve(doc: dict, ref: str) -> dict | None:
    """Funkcja zwraca cel lokalnego odwołania `#/a/b/c` albo None."""
    node: object = doc
    for part in ref.lstrip("#/").split("/"):
        node = node.get(part.replace("~1", "/").replace("~0", "~")) if isinstance(node, dict) else None
        if node is None:
            return None
    return node if isinstance(node, dict) else None


def implementation_routes(files: dict[str, str]) -> list[tuple[str, str, str, int]]:
    """Funkcja zwraca trasy z kodu: metoda (wielkimi literami albo ANY), ścieżka znormalizowana, plik i wiersz."""
    found = []
    for path in sorted(files):
        if not path.endswith(SOURCES) or CONTRACT_NAME.match(os.path.basename(path)):
            continue
        for number, line in enumerate(files[path].splitlines(), 1):
            for pattern, kind in ROUTES:
                for match in pattern.finditer(line):
                    if kind == "flask":
                        methods = re.findall(r"[A-Za-z]+", match.group(2) or "GET")
                        found += [(item.upper(), normalize(match.group(1)), path, number) for item in methods]
                    elif kind == "go":
                        found.append(((match.group(1) or "ANY").upper(), normalize(match.group(2)), path, number))
                    else:
                        found.append((match.group(1).upper(), normalize(match.group(2)), path, number))
    return [item for item in dict.fromkeys(found) if item[1].startswith("/")]


def project_version(files: dict[str, str]) -> str:
    """Funkcja zwraca wersję projektu z pliku VERSION, package.json albo pyproject.toml w korzeniu; pusty napis, gdy jej nie ma."""
    if "VERSION" in files and files["VERSION"].strip():
        return files["VERSION"].strip()
    if "package.json" in files:
        match = re.search(r'"version"\s*:\s*"([^"]+)"', files["package.json"])
        if match:
            return match.group(1)
    if "pyproject.toml" in files:
        match = re.search(r'^version\s*=\s*"([^"]+)"', files["pyproject.toml"], re.MULTILINE)
        if match:
            return match.group(1)
    return ""


def used_status_codes(files: dict[str, str]) -> list[tuple[int, str, int]]:
    """Funkcja zwraca kody odpowiedzi użyte w kodzie: kod, plik i wiersz."""
    found = []
    for path in sorted(files):
        if not path.endswith(SOURCES) or os.path.basename(path).startswith("test_") or "/tests/" in path or path.endswith(("_test.go", ".test.ts", ".spec.ts")):
            continue
        for number, line in enumerate(files[path].splitlines(), 1):
            found += [(int(match.group(1)), path, number) for pattern in STATUS for match in pattern.finditer(line)]
            found += [(GO_STATUS[name], path, number) for name in re.findall(r"http\.(Status\w+)", line) if name in GO_STATUS]
    return found


def contract_findings(path: str, text: str, doc: dict, files: dict[str, str], routes: list, codes_declared: set[str]) -> list[Finding]:
    """Funkcja zwraca ustalenia jednego kontraktu OpenAPI względem implementacji."""
    found: list[Finding] = []
    version = str(doc.get("info", {}).get("version", ""))
    expected_version = project_version(files)
    if version and expected_version and version != expected_version:
        found.append(Finding("contracts.version-mismatch", path, locate(text, ["info", "version"]), 1, f"wersja kontraktu {version} różni się od wersji projektu {expected_version}; klienci i serwer opisują różne wydania.",
                             f"ustaw info.version na {expected_version}", "contracts", ""))
    body = "\n".join(content for name, content in files.items() if name.endswith(SOURCES) and not CONTRACT_NAME.match(os.path.basename(name)))
    for api_path, item in (doc.get("paths") or {}).items():
        for method in (key for key in item if key in METHODS):
            operation = item[method]
            if routes and not any(route_method in (method.upper(), "ANY") and same_route(route_path, normalize(api_path)) for route_method, route_path, _, _ in routes):
                found.append(Finding("contracts.route-missing", path, locate(text, ["paths", api_path, method]), 1, f"operacja {method.upper()} {api_path} jest w kontrakcie, a kod nie ma takiej trasy; klient dostanie 404 albo 405.",
                                     "zaimplementuj trasę albo usuń operację z kontraktu", "contracts", ""))
            for media in ((operation.get("requestBody") or {}).get("content") or {}).values():
                reference = (media.get("schema") or {}).get("$ref", "")
                schema = resolve(doc, reference) if reference else media.get("schema")
                for prop in (schema or {}).get("required", []) or []:
                    if not re.search(rf"\b{re.escape(prop)}\b", body):
                        found.append(Finding("contracts.required-unhandled", path, locate(text, [reference.split("/")[-1] if reference else api_path, "required", prop]), 1,
                                             f"pole wymagane {prop} treści żądania {method.upper()} {api_path} nie występuje w żadnym pliku kodu; implementacja go nie obsługuje.",
                                             f"obsłuż pole {prop} w handlerze albo usuń je z required", "contracts", ""))
    return found


def ref_findings(path: str, text: str, doc: dict, files: dict[str, str]) -> list[Finding]:
    """Funkcja zwraca odwołania `$ref` kontraktu albo schematu, których cel nie istnieje (lokalny wskaźnik albo plik względny)."""
    found = []
    for number, line in enumerate(text.splitlines(), 1):
        for ref in re.findall(r"[\"']?\$ref[\"']?\s*:\s*[\"']([^\"']+)[\"']", line):
            target, _, pointer = ref.partition("#")
            if target.startswith(("http://", "https://")):
                continue
            if target:
                other = os.path.normpath(os.path.join(os.path.dirname(path), target)).replace(os.sep, "/")
                if other not in files:
                    found.append(Finding("contracts.ref-unresolved", path, number, line.index(ref) + 1, f"odwołanie {ref} wskazuje plik, którego nie ma w repozytorium.", "popraw ścieżkę albo dodaj plik schematu", "contracts", ""))
                continue
            if pointer and resolve(doc, "#" + pointer) is None:
                found.append(Finding("contracts.ref-unresolved", path, number, line.index(ref) + 1, f"odwołanie {ref} nie ma celu w dokumencie.", "dodaj brakującą definicję albo popraw odwołanie", "contracts", ""))
    return found


def analyze_files(files: dict[str, str], config: dict) -> list[Finding]:
    """Funkcja zwraca ustalenia kontraktów dla plików (ścieżka do treści)."""
    found: list[Finding] = []
    routes = implementation_routes(files)
    documents = {}
    for path in sorted(files):
        name = os.path.basename(path)
        if CONTRACT_NAME.match(name) or name.endswith(".schema.json"):
            doc = load(path, files[path])
            if doc is None:
                if path.endswith(".json"):
                    found.append(Finding("contracts.ref-unresolved", path, 1, 1, "plik kontraktu nie jest poprawnym JSON; kontrola odwołań i tras jest niemożliwa.", "popraw składnię pliku", "contracts", ""))
                else:
                    found.append(Finding("environment.contracts-yaml", path, 1, 1, "kontrakt YAML wymaga biblioteki yaml; kontrola jest niesprawdzona."))
                continue
            documents[path] = doc
            found += ref_findings(path, files[path], doc, files)
    declared: set[str] = set()
    for doc in documents.values():
        for item in (doc.get("paths") or {}).values():
            for method in (key for key in item if key in METHODS):
                declared |= {str(code) for code in (item[method].get("responses") or {})}
    for path, doc in documents.items():
        if not CONTRACT_NAME.match(os.path.basename(path)) or "paths" not in doc:
            continue
        found += contract_findings(path, files[path], doc, files, routes, declared)
    openapi = {path: doc for path, doc in documents.items() if CONTRACT_NAME.match(os.path.basename(path)) and "paths" in doc}
    for method, route_path, route_file, number in routes:
        documented = any(method in (key.upper(), "ANY") and same_route(route_path, normalize(api)) for doc in openapi.values() for api, item in (doc.get("paths") or {}).items() for key in item if key in METHODS)
        if openapi and not documented:
            names = ", ".join(sorted(openapi)[:3]) + (f" i {len(openapi) - 3} kolejnych" if len(openapi) > 3 else "")
            found.append(Finding("contracts.route-undocumented", route_file, number, 1, f"trasa {method} {route_path} nie ma operacji w żadnym z kontraktów ({names}); klienci generowani z kontraktu jej nie znają.",
                                 "dopisz operację do kontraktu albo usuń trasę", "contracts", ""))
    if documents and declared and "default" not in declared:
        for code, path, number in used_status_codes(files):
            if str(code) not in declared and settings.check_status(config):
                found.append(Finding("contracts.status-undeclared", path, number, 1, f"kod odpowiedzi {code} jest użyty w kodzie, a żadna operacja kontraktu go nie opisuje; klient wygenerowany z kontraktu nie obsłuży tej odpowiedzi.",
                                     f"dopisz odpowiedź {code} do operacji w kontrakcie", "contracts", ""))
    return sorted(found, key=lambda item: (item.path, item.line, item.rule))


def analyze(root: str, names: list[str], config: dict, workdir: str) -> list[Finding]:
    """Funkcja czyta repozytorium i zwraca ustalenia kontraktów; nie zapisuje żadnego pliku."""
    files = {}
    for name in names:
        if (name.endswith(SOURCES + (".json", ".yaml", ".yml", ".toml")) or name == "VERSION") and "node_modules/" not in name and os.path.isfile(os.path.join(root, name)) and os.path.getsize(os.path.join(root, name)) <= settings.max_file_bytes(config):
            files[name] = read_text(os.path.join(root, name))
    return analyze_files(files, config)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
