#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           tools/generate-files.py
# Responsibility:   Generates the derived files of the repository: .env.example from the variable registry and the program index in README.md.
# Dependencies:     packages/core/src/danaco_core/config.py, services/server/src/mcp_server.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Generator plików pochodnych repozytorium.

Plik `.env.example` powstaje z rejestru `VARIABLES` i słownika `EXTERNAL` modułu `danaco_core.config`. Indeks programów w `README.md`
(sekcja między znacznikami `program-index:start` i `program-index:end`) powstaje z rejestru programów serwera Danaco i z nagłówków
plików `README.md` składników bez narzędzi MCP.

Użycie: `python3 tools/generate-files.py [--check]`. Bez opcji program zapisuje nieaktualne pliki. Opcja `--check` niczego nie zapisuje
i wypisuje pliki niezgodne z wynikiem generatora. Kod wyjścia 0 oznacza pliki aktualne albo zapisane, 1 pliki nieaktualne w trybie
`--check`, 2 błędne wywołanie albo brak znaczników indeksu w `README.md`."""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "services" / "server" / "src"))

import mcp_server  # noqa: E402

ENV_EXAMPLE = ROOT / ".env.example"
README = ROOT / "README.md"
INDEX_START = "<!-- program-index:start: sekcję generuje tools/generate-files.py -->"
INDEX_END = "<!-- program-index:end -->"
#: Składniki katalogu `services/` bez narzędzi MCP; opis pochodzi z nagłówka pierwszego poziomu ich pliku `README.md`.
COMPONENTS = ("server", "remote", "git-test")
#: Narzędzia, które program rejestruje tylko przy określonym wyposażeniu hosta; indeks wymienia je osobno, bo generator ładuje programy
#: w środowisku bez katalogu programów i bez programów nurt oraz pwsh, żeby wynik nie zależał od hosta.
HOST_TOOLS = {
    "shell": ("`Nurt` (gdy dostępny jest program nurt), `PowerShell` (gdy dostępny jest program pwsh), "
              "`Bash` (tylko przy `DANACO_CODE_MCP_SHELL_BASH=1`)"),
    "programs": "`Programs<Kategoria>`: jedno narzędzie na kategorię katalogu programów hosta",
}
NOTICE = (
    "# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.\n"
    "# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl\n"
)
ENV_HEADER = NOTICE + """# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           .env.example
# Responsibility:   Pattern of the environment variables of the server: name, type, default value, allowed values and description.
# Dependencies:     packages/core/src/danaco_core/config.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl

# Wzór zmiennych środowiska serwera MCP Danaco, bez wartości. Plik generuje `python3 tools/generate-files.py` z rejestru `VARIABLES`
# modułu `packages/core/src/danaco_core/config.py`; zmian dokonuje się w rejestrze, a nie w tym pliku.
# Każda zmienna serwera ma postać DANACO_CODE_MCP_<OBSZAR>_<PARAMETR>. Zmienna nieustawiona przyjmuje wartość domyślną.
# Wartości sekretów nie są przechowywane w repozytorium.
# Przełączniki obszaru `<OBSZAR>_ENABLED`, `<OBSZAR>_TOOLS_FILTER_ENABLED` i `<OBSZAR>_TOOLS_ALLOWED` włączają obszar, filtr narzędzi
# i listę dozwolonych narzędzi. Obszary: {areas}.
# Ustawienia usługi zdalnej mają postać DANACO_CODE_MCP_REMOTE_<POLE>; opisuje je dokument docs/architecture/remote-configuration.md.
"""
FOOTER = NOTICE + "# Support: support@danaco-group.pl\n"


def sentence(text: str) -> str:
    """Zwraca opis jako zdanie: pierwsza litera wielka, kropka na końcu."""
    text = text.strip().rstrip(";,")
    if text and text[0].islower():
        text = text[0].upper() + text[1:]
    return text if text.endswith((".", "?", "!")) else text + "."


def shown_default(value: object) -> str:
    """Zwraca wartość domyślną w zapisie pliku zmiennych: `1` i `0` dla przełączników, listę po przecinku, `brak` dla wartości nieustalonej."""
    if value is None:
        return "brak"
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, (list, tuple)):
        return ",".join(str(item) for item in value) or "pusta lista"
    if value == "":
        return "pusty tekst"
    return str(value)


def env_example() -> str:
    """Zwraca treść pliku `.env.example` wyznaczoną z rejestru zmiennych."""
    from danaco_core import config
    areas = ", ".join(area for area in config.AREAS if area != "REMOTE")
    lines = [ENV_HEADER.format(areas=areas), "# --- Zmienne serwera ---"]
    for variable in sorted(config.VARIABLES, key=lambda item: item.name):
        facts = [f"Rodzaj: {variable.kind}.", f"Wartość domyślna: {shown_default(variable.default)}."]
        if variable.choices:
            facts.append(f"Dopuszczalne wartości: {', '.join(variable.choices)}.")
        if variable.minimum is not None:
            minimum = int(variable.minimum) if float(variable.minimum).is_integer() else variable.minimum
            facts.append(f"Najmniejsza wartość: {minimum}.")
        if variable.required:
            facts.append("Zmienna wymagana.")
        lines += [f"# {sentence(variable.description)} {' '.join(facts)}", f"{variable.name}="]
    lines += ["", "# --- Zmienne platformy: ustawia je launcher Danaco Code CLI albo system; serwer tylko je czyta ---"]
    for name in sorted(config.EXTERNAL):
        lines += [f"# {sentence(config.EXTERNAL[name])}", f"{name}="]
    return "\n".join(lines) + "\n\n" + FOOTER


def readme_title(directory: str) -> str:
    """Zwraca tekst nagłówka pierwszego poziomu pliku `services/<katalog>/README.md`."""
    for line in (ROOT / "services" / directory / "README.md").read_text(encoding="utf-8").splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    raise SystemExit(f"services/{directory}/README.md: brak nagłówka pierwszego poziomu")


def neutral_host(scratch: str) -> None:
    """Ustawia środowisko procesu bez wyposażenia hosta: nieistniejący katalog programów i katalog, pusta ścieżka programów, brak przydziału."""
    mcp_server.setup_path()
    from danaco_core import config
    for name, value in {"DANACO_CODE_MCP_PROGRAMS_ROOT": f"{scratch}/programs", "DANACO_CODE_MCP_CATALOG": f"{scratch}/programs/catalog",
                        "XDG_CACHE_HOME": f"{scratch}/cache", "PATH": f"{scratch}/bin"}.items():
        config.put(name, value)
    for name in ("DANACO_CODE_MCP_ASSIGNMENT", "DANACO_CODE_MCP_NEXUS_HOST", "DANACO_CODE_MCP_PROGRAMS_MODE",
                 "DANACO_CODE_MCP_SHELL_NURT_PATH", "DANACO_CODE_MCP_SHELL_POWERSHELL_PATH", "DANACO_CODE_MCP_SHELL_BASH"):
        config.remove(name)


def program_index() -> str:
    """Zwraca sekcję indeksu programów: tabelę programów z narzędziami MCP i tabelę pozostałych składników katalogu `services/`."""
    mcp_server.load_programs()
    from danaco_core import registry
    rows = ["| Katalog | Program | Liczba narzędzi stałych | Narzędzia stałe | Narzędzia zależne od hosta |", "|---|---|---|---|---|"]
    total = 0
    programs = registry.programs(enabled_only=False)
    for program in programs:
        names = program.tool_names()
        total += len(names)
        tools = ", ".join(f"`{name}`" for name in names)
        rows.append(f"| `services/{program.key}/` | {program.title} | {len(names)} | {tools} | {HOST_TOOLS.get(program.key, '—')} |")
    summary = (f"Serwer `Danaco` udostępnia {total} narzędzi stałych w {len(programs)} programach; pełna nazwa narzędzia w sesji ma postać "
               "`mcp__Danaco__<Narzędzie>`. Narzędzia zależne od hosta program rejestruje tylko przy wskazanym wyposażeniu hosta.")
    parts = [INDEX_START, "", summary, "", *rows,
             "", "| Katalog | Składnik bez narzędzi MCP |", "|---|---|"]
    parts += [f"| `services/{directory}/` | {readme_title(directory)} |" for directory in COMPONENTS]
    return "\n".join([*parts, "", INDEX_END])


def readme() -> str:
    """Zwraca treść `README.md` z aktualną sekcją indeksu programów."""
    text = README.read_text(encoding="utf-8")
    start, end = text.find(INDEX_START), text.find(INDEX_END)
    if start < 0 or end < start:
        print("README.md: brak znaczników indeksu programów", file=sys.stderr)
        raise SystemExit(2)
    return text[:start] + program_index() + text[end + len(INDEX_END):]


def main(argv: list[str]) -> int:
    """Zapisuje albo sprawdza pliki pochodne; zwraca kod wyjścia."""
    if any(argument != "--check" for argument in argv):
        print("użycie: python3 tools/generate-files.py [--check]", file=sys.stderr)
        return 2
    check = "--check" in argv
    scratch = tempfile.TemporaryDirectory(prefix="danaco-generate-")
    neutral_host(scratch.name)
    stale = []
    for path, content in ((ENV_EXAMPLE, env_example()), (README, readme())):
        current = path.read_text(encoding="utf-8") if path.exists() else ""
        if current == content:
            continue
        stale.append(path.relative_to(ROOT).as_posix())
        if not check:
            path.write_text(content, encoding="utf-8")
    scratch.cleanup()
    if check and stale:
        print("Pliki nieaktualne względem generatora (uruchom python3 tools/generate-files.py): " + ", ".join(stale), file=sys.stderr)
        return 1
    print(("Zapisano: " + ", ".join(stale)) if stale else "Pliki pochodne są aktualne.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
