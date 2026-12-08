# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/languages/ecosystems.py
# Responsibility:   Detection of the languages of a repository by manifests and extensions and an explicit error for every missing tool or suite.
# Dependencies:     services/git-test/src/danaco_git_test/techniques/compat.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Wykrywanie ekosystemów repozytorium po manifestach i rozszerzeniach oraz kontrola zestawów narzędzi. Dla każdego wykrytego języka reguła `ecosystem.tool-missing`
zgłasza każdy brakujący program jako błąd z instrukcją instalacji, a reguła `ecosystem.no-suite` zgłasza język rozpoznany po rozszerzeniu, dla którego weryfikacja
nie ma zestawu. Brak narzędzia nigdy nie jest cichym pominięciem: ustalenie ma miejsce (plik z dowodem obecności języka), wyjaśnienie i oczekiwaną czynność."""
from __future__ import annotations

import os
import subprocess
import time

from danaco_git_test.settings import PREFIX
from danaco_git_test.techniques.compat import TOOLING_PREFIXES, Finding, Step, ToolFailure
from danaco_git_test.techniques.languages import provider, suites

#: Zestawy narzędzi wymagane dla każdego ekosystemu (programy z katalogu programów serwera; `android-sdk` to katalog SDK ze zmiennej środowiska).
ECOSYSTEMS: dict[str, dict] = {
    "python": {"extensions": (".py",), "manifests": ("pyproject.toml", "requirements.txt", "setup.py"), "tools": ("ruff", "mypy")},
    "typescript": {"extensions": (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".mts", ".cts"), "manifests": ("package.json", "tsconfig.json"), "tools": ("tsc", "oxlint")},
    "go": {"extensions": (".go",), "manifests": ("go.mod",), "tools": ("go", "staticcheck")},
    "rust": {"extensions": (".rs",), "manifests": ("Cargo.toml",), "tools": ("cargo", "cargo-clippy")},
    "kotlin": {"extensions": (".kt", ".kts"), "manifests": (), "tools": ("kotlinc", "detekt", "ktlint")},
    "java": {"extensions": (".java",), "manifests": ("pom.xml",), "tools": ("javac", "gradle")},
    "csharp": {"extensions": (".cs",), "manifests": (), "tools": ("dotnet",)},
    "shell": {"extensions": (".sh", ".bash"), "manifests": (), "tools": ("shellcheck",)},
    "sql": {"extensions": (".sql",), "manifests": (), "tools": ("sqlfluff", "squawk")},
    "android": {"extensions": (), "manifests": ("AndroidManifest.xml",), "tools": ("gradle", "adb", "android-sdk")},
    "windows": {"extensions": (), "manifests": ("tauri.conf.json",), "tools": ("cargo", "node")},
}
#: Języki rozpoznawane po rozszerzeniu, dla których weryfikacja nie ma zestawu; ich obecność wymaga jawnej decyzji w `ecosystems.accepted`.
UNSUPPORTED_LANGUAGES = {".rb": "ruby", ".php": "php", ".swift": "swift", ".dart": "dart", ".lua": "lua", ".c": "c", ".cpp": "c++", ".scala": "scala", ".pl": "perl"}
INSTALL_HINTS = {"android-sdk": f"ustaw zmienną {provider.ANDROID_SDK_VARIABLE} na katalog Android SDK albo udostępnij go przez dostawcę programów (platform-tools i build-tools)"}
EXCLUDED = ("/corpus/", "/node_modules/", "/vendor/", "/third_party/", "/target/", "/.venv/", "/dist/", "/build/")


def is_excluded(name: str) -> bool:
    """Funkcja zwraca prawdę dla ścieżki spoza kodu projektu: korpus błędów, zależności i wyniki budowy."""
    padded = "/" + name
    return name.startswith(TOOLING_PREFIXES) or any(part in padded for part in EXCLUDED)


def tracked(root: str) -> list[str]:
    """Funkcja zwraca pliki śledzone przez git i nowe nieignorowane, bez ścieżek spoza kodu projektu."""
    done = subprocess.run(["git", "-C", root, "ls-files", "-z", "--cached", "--others", "--exclude-standard"], capture_output=True, text=True, check=False)
    return [name for name in done.stdout.split("\0") if name and not is_excluded(name)]


def detect(files: list[str]) -> dict[str, list[str]]:
    """Funkcja zwraca ekosystemy obecne w plikach (słownik nazwy na pliki będące dowodem obecności, w którym manifesty są przed źródłami) w stałej kolejności."""
    found: dict[str, list[str]] = {}
    for name, spec in ECOSYSTEMS.items():
        manifests = [item for item in files if os.path.basename(item) in spec["manifests"] or (name == "csharp" and item.endswith(".csproj"))]
        sources = [item for item in files if spec["extensions"] and item.endswith(spec["extensions"])]
        evidence = manifests + sources
        if evidence:
            found[name] = evidence
    return found


def tool_available(name: str, available: set[str] | None) -> bool:
    """Funkcja zwraca prawdę, gdy program (albo katalog Android SDK) jest dostępny; zbiór `available` zastępuje PATH w testach."""
    if available is not None:
        return name in available
    return provider.available(name)


def missing_tool_findings(found: dict[str, list[str]], available: set[str] | None) -> list[Finding]:
    """Funkcja zwraca ustalenie `ecosystem.tool-missing` dla każdego brakującego programu wykrytego ekosystemu, z miejscem w pliku będącym dowodem."""
    findings = []
    for name, evidence in found.items():
        for tool in ECOSYSTEMS[name]["tools"]:
            if tool_available(tool, available):
                continue
            hint = INSTALL_HINTS.get(tool, f"udostępnij program {tool} przez dostawcę programów albo dodaj jego katalog do zmiennej {PREFIX}PROGRAMS_DIR")
            findings.append(Finding("ecosystem.tool-missing", evidence[0], 1, 0, f"wykryto język {name}, a brakuje narzędzia {tool}: zestaw weryfikacji jest niesprawdzony.", hint, "ecosystems", name))
    return findings


def unsupported_findings(files: list[str], config: dict) -> list[Finding]:
    """Funkcja zwraca ustalenie `ecosystem.no-suite` dla każdego języka rozpoznanego po rozszerzeniu, który nie ma zestawu i nie jest jawnie zaakceptowany w `ecosystems.accepted`."""
    accepted = set(config.get("ecosystems", {}).get("accepted", []))
    first: dict[str, str] = {}
    for item in files:
        language = UNSUPPORTED_LANGUAGES.get(os.path.splitext(item)[1])
        if language and language not in accepted:
            first.setdefault(language, item)
    return [Finding("ecosystem.no-suite", path, 1, 0, f"wykryto język {language}, dla którego weryfikacja nie ma zestawu: kod nie jest sprawdzany.",
                    f"dodaj zestaw języka {language} albo zapisz decyzję w .github/git-test.json: ecosystems.accepted = [\"{language}\"]", "ecosystems", language)
            for language, path in sorted(first.items())]


def check(files: list[str], config: dict, available: set[str] | None = None) -> list[Finding]:
    """Funkcja zwraca wszystkie ustalenia wykrywania ekosystemów dla listy plików, posortowane po miejscu i regule."""
    found = detect(files)
    findings = missing_tool_findings(found, available) + unsupported_findings(files, config)
    return sorted(findings, key=lambda item: (item.path, item.rule, item.ecosystem))


def run(root: str, config: dict, files: list[str] | None = None) -> list[Step]:
    """Funkcja wykonuje wykrywanie ekosystemów repozytorium i zwraca jeden krok weryfikacji (niepowodzenie przy każdym ustaleniu)."""
    started = time.perf_counter()
    names = tracked(root) if files is None else [item for item in files if not is_excluded(item)]
    try:
        findings = check(names, config)
    except ToolFailure as error:
        return [Step("ecosystems", "ekosystemy: wykrywanie i zestawy narzędzi", "fail", time.perf_counter() - started, [f"dostawca programów: {error}"])]
    findings = sorted(findings + suites.analyze_files(root, names), key=lambda item: (item.path, item.line, item.rule))
    detected = ", ".join(detect(names)) or "brak"
    detail = [item.render() for item in findings] + [f"wykryte ekosystemy: {detected}"]
    return [Step("ecosystems", "ekosystemy: wykrywanie i zestawy narzędzi", "fail" if findings else "ok", time.perf_counter() - started, detail, findings)]

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
