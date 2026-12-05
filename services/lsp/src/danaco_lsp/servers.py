# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/lsp/src/danaco_lsp/servers.py
# Responsibility:   Wykaz języków, rozszerzeń i serwerów LSP; wybór serwera dostępnego na hoście (`command -v`).
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Wykaz języków, rozszerzeń i serwerów LSP; wybór serwera dostępnego na hoście (`command -v`)."""
from __future__ import annotations

import os
import shutil

from danaco_core import mcp_environment

SERVERS_VARIABLE = "DANACO_CODE_MCP_LSP_SERVERS"

#: Słownik przypisuje językowi parę (rozszerzenia, kandydaci poleceń serwera w kolejności preferencji).
LANGUAGES: dict[str, tuple[tuple[str, ...], tuple[tuple[str, ...], ...]]] = {
    "python": ((".py", ".pyi"), (("pyright-langserver", "--stdio"), ("pylsp",), ("jedi-language-server",))),
    "typescript": ((".ts", ".tsx", ".mts", ".cts"), (("typescript-language-server", "--stdio"),)),
    "javascript": ((".js", ".jsx", ".mjs", ".cjs"), (("typescript-language-server", "--stdio"),)),
    "go": ((".go",), (("gopls",),)),
    "rust": ((".rs",), (("rust-analyzer",),)),
    "c": ((".c", ".h"), (("clangd",),)),
    "cpp": ((".cc", ".cpp", ".cxx", ".hpp", ".hh", ".hxx"), (("clangd",),)),
}
LANGUAGE_IDS = {".tsx": "typescriptreact", ".jsx": "javascriptreact", ".h": "c", ".hh": "cpp", ".hxx": "cpp"}
ROOT_MARKERS = ("pyproject.toml", "setup.py", "package.json", "tsconfig.json", "go.mod", "Cargo.toml", "compile_commands.json", ".git")
EXTENSIONS = {extension: name for name, (extensions, _) in LANGUAGES.items() for extension in extensions}


def language_for(path: str) -> str | None:
    return EXTENSIONS.get(os.path.splitext(path)[1].lower())


def language_id(path: str, language: str) -> str:
    return LANGUAGE_IDS.get(os.path.splitext(path)[1].lower(), language)


def servers_enabled() -> bool:
    """Zmienna `…_TOOLS_LSP_SERVERS=off` wyłącza uruchamianie serwerów języków (zostaje analiza lokalna)."""
    return str(mcp_environment.env_get(SERVERS_VARIABLE, "auto")).strip().lower() != "off"


def find_server(language: str) -> tuple[str, ...] | None:
    """Zwraca pierwszy dostępny na hoście serwer języka (polecenie z argumentami) albo None."""
    if not servers_enabled() or language not in LANGUAGES:
        return None
    for command in LANGUAGES[language][1]:
        found = shutil.which(command[0])
        if found:
            return (found, *command[1:])
    return None


def availability() -> dict[str, str]:
    """Zwraca słownik, który przypisuje językowi nazwę dostępnego serwera (pusty napis, gdy brak)."""
    return {name: (os.path.basename(command[0]) if (command := find_server(name)) else "") for name in LANGUAGES}


def project_root(path: str) -> str:
    """Zwraca korzeń projektu: najbliższy katalog nadrzędny ze znacznikiem projektu, a bez niego katalog pliku."""
    directory = path if os.path.isdir(path) else os.path.dirname(path)
    current = directory
    while True:
        if any(os.path.exists(os.path.join(current, marker)) for marker in ROOT_MARKERS):
            return current
        parent = os.path.dirname(current)
        if parent == current:
            return directory
        current = parent

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
