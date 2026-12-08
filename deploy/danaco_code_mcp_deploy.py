#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           deploy/danaco_code_mcp_deploy.py
# Responsibility:   Wdrożenie konfiguracji serwera MCP `Danaco` z wydania produkcyjnego w miejsce serwerów `danaco-*-mcp`.
# Dependencies:     deploy/releases.py, deploy/deploy_tables.py, deploy/deploy_backup.py
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Konfiguracja serwera MCP `Danaco` w miejsce serwerów `danaco-*-mcp` (także `danaco-agents-mcp`: narzędzia Agent*), zawsze z wydania produkcyjnego.

Kod serwera nie jest kopiowany z drzewa roboczego: wydanie buduje i przenosi przez staging na produkcję `deploy/releases.py`
(`build`, `stage`, `promote`), a dowiązanie instalacji `INSTALL_DIRECTORY` wskazuje
`environments/production/danaco-code-mcp` katalogu projektu. Ten skrypt dopasowuje do serwera z produkcji konfiguracje: wrapper,
`servers.tsv`, wpis launchera, pliki `tools.json` profili z nazwami `mcp__Danaco__…` i pozycjami startowymi grup oraz dopasowania hooków.

Tryb domyślny `--check` niczego nie zapisuje: wypisuje plan zmian i kończy się kodem 1, gdy cokolwiek wymaga zmiany. `--apply` wykonuje zmiany
i wymaga konta root w sesji uwierzytelnionej przez Danaco Official oraz istniejącego wydania produkcyjnego. Po `--apply` należy wykonać
`danaco-code-cli-admin render`; nowe sesje dostają serwer `Danaco`, trwające sesje zostają przy dotychczasowych serwerach do ponownego uruchomienia.
"""
from __future__ import annotations

import argparse
import difflib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import deploy_backup  # Moduły wdrożenia leżą w tym samym katalogu co skrypt.
import releases
from deploy_tables import (AGENT_NAMES, AGENTS_SERVER, CATEGORY_NAMES, CONFIG_PATCHES, DUPLICATE_BUILTINS, ELEMENT, ENTRYPOINT, FIXED_NAMES,
                           GROUP_ENTRIES, GROUPS_VARIABLE, HOOK_ROOTS, INSTALL_DIRECTORY, KEPT_SERVERS, LAUNCHER, LEGACY_DIRECTORY, LEGACY_NAME,
                           NATIVE_BASH_OFF, NEW_PREFIX, NEW_TOOLS, OPTIONAL_FRAGMENTS, POOL_NAMES, PRIVILEGED_NEW_TOOLS, REPLACED_SERVERS, REPOSITORY,
                           TOOLS_FILES_ROOTS, WRAPPER_NAME)

PRODUCTION_LINK = releases.Project(releases.PROJECT).link("production", ELEMENT)


def build_part(word: str) -> str:
    """Zwraca człon nazwy narzędzia zapisany wielką literą (człon zaczynający się cyfrą pozostaje bez zmian)."""
    return word if word[:1].isdigit() else word[:1].upper() + word[1:]


def new_name(legacy: str) -> str | None:
    """Pełna nazwa po wdrożeniu albo None (serwer albo narzędzie pozostaje bez zmian)."""
    match = LEGACY_NAME.match(legacy)
    if not match or match["server"] in KEPT_SERVERS or match["server"] not in REPLACED_SERVERS:
        return None
    server, tool = match["server"], match["tool"]
    if server == AGENTS_SERVER:
        return NEW_PREFIX + AGENT_NAMES[tool] if tool in AGENT_NAMES else None
    if server in POOL_NAMES:
        return NEW_PREFIX + "Vm" + POOL_NAMES[server] + build_part(tool)
    if tool in FIXED_NAMES:
        return NEW_PREFIX + FIXED_NAMES[tool]
    if tool.startswith("danaco_programs_"):
        category = tool.removeprefix("danaco_programs_")
        return NEW_PREFIX + "Programs" + CATEGORY_NAMES.get(category, build_part(category))
    raise ValueError(f"Brak reguły nazwy dla {legacy}")


def server_environment() -> dict[str, str]:
    """Zwraca środowisko procesu serwera użytego do kontroli nazw: środowisko skryptu wdrożenia z wyłączonymi grupami (jedyny odczyt środowiska w skrypcie)."""
    return {**os.environ, GROUPS_VARIABLE: "0"}


def served_names() -> set[str]:
    """Zwraca nazwy `tools/list` serwera Danaco z wydania produkcyjnego.

    Przed pierwszym wydaniem źródłem jest to repozytorium, wyłącznie do planu `--check`; `DANACO_CODE_MCP_CORE_GROUPS=0` daje pełną listę narzędzi razem z pozycjami grup."""
    source = PRODUCTION_LINK if PRODUCTION_LINK.is_dir() else REPOSITORY
    request = "\n".join(json.dumps(item) for item in ({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
                                                    {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})) + "\n"
    completed = subprocess.run([sys.executable, "-B", str(source / ENTRYPOINT)], input=request, capture_output=True,
                               text=True, timeout=120, check=False, env=server_environment())
    for line in completed.stdout.splitlines():
        try:
            message = json.loads(line)
        except ValueError:
            continue  # Wiersz spoza protokołu (komunikat programu) nie przerywa wdrożenia.
        if isinstance(message, dict) and message.get("id") == 2:
            return {NEW_PREFIX + tool["name"] for tool in message["result"]["tools"]}
    raise RuntimeError("Serwer Danaco nie zwrócił tools/list: " + completed.stderr[-500:])


def subcategory_entries() -> dict[str, tuple[str, ...]]:
    """Zwraca pozycje podkategorii katalogu (`programs/danaco_programs/subcategories.json`) przypisane do narzędzia kategorii nadrzędnej."""
    try:
        data = json.loads((REPOSITORY / "services" / "programs" / "src" / "danaco_programs" / "subcategories.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    tools = {"3d": "Programs3d", "danaco": "ProgramsOwn"}
    return {item["tool"]: (tools.get(key, "Programs" + build_part(key)),) for key, items in data.items() for item in items}


def group_entries(names: list[str], served: set[str]) -> list[str]:
    """Pozycje startowe `mcp__Danaco__Danaco…` grup, z których profil ma co najmniej jednego członka (tylko pozycje wystawiane)."""
    short = {name.removeprefix(NEW_PREFIX) for name in names if isinstance(name, str) and name.startswith(NEW_PREFIX)}
    found: list[str] = []
    for entry, members in {**GROUP_ENTRIES, **subcategory_entries()}.items():
        if NEW_PREFIX + entry not in served:
            continue
        if any(name.startswith(member[:-1]) if member.endswith("*") else name == member for member in members for name in short):
            found.append(NEW_PREFIX + entry)
    return found


def replaced_names(path: Path, names: list, served: set[str], missing: list[str]) -> list[str]:
    """Zwraca nazwy profilu z nazwami serwerów zastąpionych zamienionymi na `mcp__Danaco__…`; nazwy bez odpowiednika w `served` trafiają do `missing`."""
    result: list[str] = []
    for name in names:
        target = new_name(name) if isinstance(name, str) else None
        if target is None:
            result.append(name)
            continue
        if target not in served:
            missing.append(f"{path}: {name} → {target}")
        result.append(target)
    return result


def add_new_tools(result: list[str], served: set[str]) -> None:
    """Dopisuje do `result` narzędzia nowe profilom z dotychczasowym odpowiednikiem; narzędzia uprzywilejowane tylko profilom z równoważnym uprawnieniem."""
    for base, extra in NEW_TOOLS.items():
        if NEW_PREFIX + base not in result:
            continue
        for item in extra:
            required = PRIVILEGED_NEW_TOOLS.get(item)
            if required and not any(NEW_PREFIX + name in result for name in required):
                continue
            if NEW_PREFIX + item in served and NEW_PREFIX + item not in result:
                result.append(NEW_PREFIX + item)


def adjust_builtin(data: dict) -> None:
    """Usuwa z listy `builtin` profilu narzędzia zastąpione odpowiednikami serwera Danaco: powłokę Bash i duplikaty z `DUPLICATE_BUILTINS`."""
    builtin = data.get("builtin")
    if NATIVE_BASH_OFF and isinstance(builtin, list) and NEW_PREFIX + "Bash" in data["mcp"] and "Bash" in builtin:
        data["builtin"] = [name for name in builtin if name != "Bash"]  # Powłokę daje Bash serwera Danaco.
    builtin = data.get("builtin")
    if isinstance(builtin, list):  # Narzędzie wbudowane z odpowiednikiem w profilu: odpowiednik serwera Danaco zastępuje je.
        data["builtin"] = [name for name in builtin if NEW_PREFIX + DUPLICATE_BUILTINS.get(name, "\0") not in data["mcp"]]


def rewrite_tools_file(path: Path, served: set[str], missing: list[str]) -> tuple[str, str]:
    """Zwraca dotychczasową i nową treść pliku tools.json.

    Nazwy serwerów zastąpionych są zamieniane na `mcp__Danaco__…`, nowe narzędzia i pozycje startowe grup dopisane; nazwy bez odpowiednika
    w `tools/list` serwera Danaco trafiają do `missing`."""
    original = path.read_text(encoding="utf-8")
    data = json.loads(original)
    names = data.get("mcp")
    if not isinstance(names, list):
        return original, original
    result = replaced_names(path, names, served, missing)
    add_new_tools(result, served)
    result += group_entries(result, served)
    data["mcp"] = list(dict.fromkeys(result))
    adjust_builtin(data)
    return original, json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def tools_files() -> list[Path]:
    """Zwraca pliki `tools.json` profili z katalogów `TOOLS_FILES_ROOTS` w kolejności nazw."""
    found: list[Path] = []
    for root in TOOLS_FILES_ROOTS:
        found += sorted(root.rglob("tools.json")) if root.is_dir() else []
    return found


def servers_tsv_text() -> tuple[str, str]:
    """Zwraca dotychczasową i nową treść `servers.tsv`: bez serwerów zastąpionych, z wpisem serwera `Danaco`."""
    path = LEGACY_DIRECTORY / "servers.tsv"
    original = path.read_text(encoding="utf-8")
    lines = [line for line in original.splitlines() if line.startswith("#") or line.split("\t")[0] not in REPLACED_SERVERS]
    if not any(line.startswith("Danaco\t") for line in lines):
        lines.append(f"Danaco\t{WRAPPER_NAME}")
    return original, "\n".join(lines) + "\n"


def launcher_text() -> tuple[str, str]:
    """Zwraca dotychczasową i nową treść launchera z wpisem wrappera serwera `Danaco` w `MCP_PROGRAMS`; zmieniony układ pliku to ValueError."""
    original = LAUNCHER.read_text(encoding="utf-8")
    if f'"{WRAPPER_NAME}"' in original:
        return original, original
    anchor = '    "danaco-shell-mcp.py": (PYTHON, "danaco-shell-mcp.py"),\n'
    if anchor not in original:
        raise ValueError("Launcher: brak wpisu danaco-shell-mcp.py w MCP_PROGRAMS (zmieniony układ pliku).")
    return original, original.replace(anchor, anchor + f'    "{WRAPPER_NAME}": (PYTHON, "{WRAPPER_NAME}"),\n')


def hook_references() -> list[str]:
    """Zwraca wiersze hooków i reguł z nazwami serwerów zastąpionych; dopasowania wymagają dopisania nazw `mcp__Danaco__…`."""
    pattern = re.compile("|".join(re.escape(name) for name in REPLACED_SERVERS) + r"|danaco_programs_run|danaco_shell|danaco_agent_")
    rows: list[str] = []
    for root in HOOK_ROOTS:
        for path in sorted(root.rglob("*")):
            if path.suffix not in (".py", ".sh", ".json", ".tsv") or "tests" in path.parts or ".git" in path.parts or path.name == "tools.json":
                continue
            try:
                for number, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                    if pattern.search(line):
                        rows.append(f"{path}:{number}: {line.strip()[:160]}")
            except OSError:
                continue
    return rows


def unified(path: Path, before: str, after: str) -> str:
    """Zwraca różnicę obu treści pliku w formacie unified z jednym wierszem kontekstu."""
    return "".join(difflib.unified_diff(before.splitlines(True), after.splitlines(True), str(path), str(path), n=1))


def wrapper_text() -> str:
    """Zwraca treść wrappera uruchamiającego serwer `Danaco` z dowiązania instalacji."""
    return ('#!/usr/bin/env python3\n# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official\n'
            '"""Serwer MCP Danaco (monorepo danaco-code-mcp) uruchamiany przez launcher z katalogu serwerów MCP."""\n'
            f'import runpy\n\nrunpy.run_path("{INSTALL_DIRECTORY / ENTRYPOINT}", run_name="__main__")\n')


def plan(served: set[str], missing: list[str]) -> list[tuple[str, Path, str, str]]:
    """Zwraca listę zmian (rodzaj, plik, treść, nowa treść) dla wrappera, `servers.tsv`, plików `tools.json`, launchera i poprawek konfiguracji."""
    changes: list[tuple[str, Path, str, str]] = []
    wrapper = LEGACY_DIRECTORY / WRAPPER_NAME
    before = wrapper.read_text(encoding="utf-8") if wrapper.exists() else ""
    if before != wrapper_text():
        changes.append(("wrapper", wrapper, before, wrapper_text()))
    before, after = servers_tsv_text()
    if before != after:
        changes.append(("servers.tsv", LEGACY_DIRECTORY / "servers.tsv", before, after))
    launcher = launcher_text()
    for path in tools_files():
        before, after = rewrite_tools_file(path, served, missing)
        if before != after:
            changes.append(("tools.json", path, before, after))
    patched = {path: (before, after) for path, before, after in config_patches(missing, {LAUNCHER: launcher})}
    before, after = patched.pop(LAUNCHER, launcher)  # Wpis MCP_PROGRAMS i poprawki launchera trafiają do jednego zapisu.
    if before != after:
        changes.append(("launcher", LAUNCHER, before, after))
    for path, (before, after) in patched.items():
        changes.append(("config", path, before, after))
    return changes

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl


def patch_outcome(index: int, patch: tuple, before: str, after: str, missing: list[str]) -> str:
    """Zwraca treść pliku po poprawce `patch` z `CONFIG_PATCHES`; brak fragmentu dopisuje do `missing` i zostawia treść bez zmian.

    Poprawka już zastosowana (także przez kolejną poprawkę łańcucha) i plik przebudowany z nazwami Danaco nie zmieniają treści;
    fragment z `OPTIONAL_FRAGMENTS` może nie występować."""
    path, old, new = patch[:3]
    expected = patch[3] if len(patch) > 3 else 1
    superseded = any(later[0] == path and later[1] in new and later[2] in after for later in CONFIG_PATCHES[index + 1:])
    if new in after or superseded:
        return after
    if (path, old) in OPTIONAL_FRAGMENTS:
        return after.replace(old, new)  # Brak wystąpień jest dopuszczalny, każde obecne jest poprawiane.
    if after.count(old) == expected:
        return after.replace(old, new)
    added = set(re.findall(r"[A-Za-z_][\w-]*", new)) - set(re.findall(r"[A-Za-z_][\w-]*", old))
    if (NEW_PREFIX in after or '"Danaco"' in after) and all(word in after for word in added):
        return after  # Plik jest przebudowany w repozytorium konfiguracji, a nazwy Danaco już w nim występują.
    missing.append(f"{path}: fragment do poprawki → {old[:80]!r} (wystąpień: {after.count(old)})")
    return after


def config_patches(missing: list[str], base: dict[Path, tuple[str, str]] | None = None) -> list[tuple[Path, str, str]]:
    """Zwraca listę (plik, treść, treść po poprawkach) dla `CONFIG_PATCHES`.

    `base` podaje treść już zmienioną innym krokiem planu (launcher). Brak fragmentu trafia do `missing`, chyba że plik przebudowano i ma
    już wszystkie nazwy dopisywane przez poprawkę."""
    contents: dict[Path, tuple[str, str]] = dict(base or {})
    for index, patch in enumerate(CONFIG_PATCHES):
        path = patch[0]
        before, after = contents.get(path) or ((text := path.read_text(encoding="utf-8")), text)
        contents[path] = (before, patch_outcome(index, patch, before, after, missing))
    return [(path, before, after) for path, (before, after) in contents.items() if before != after or path in (base or {})]


def install_link_ok() -> bool:
    """Zwraca prawdę, gdy dowiązanie instalacji wskazuje wydanie produkcyjne projektu (`environments/production/danaco-code-mcp`)."""
    return INSTALL_DIRECTORY.is_symlink() and os.readlink(INSTALL_DIRECTORY) == str(PRODUCTION_LINK)


def report_plan(changes: list[tuple[str, Path, str, str]], missing: list[str], served: set[str], stale: bool, show_diff: bool) -> str:
    """Wypisuje plan wdrożenia (liczby, nazwy bez odpowiednika, pliki do zmiany, odwołania hooków) i zwraca nazwę wydania produkcyjnego."""
    production = releases.Project(releases.PROJECT).current("production", ELEMENT) or "brak wydania produkcyjnego"
    print(f"Serwer Danaco: {len(served)} narzędzi; zmian plików: {len(changes)}; produkcja: {production}; instalacja: {INSTALL_DIRECTORY} "
          f"({'nie wskazuje produkcji' if stale else 'wskazuje produkcję'})")
    if missing:
        print(f"Nazwy bez odpowiednika w serwerze Danaco (wdrożenie zablokowane): {len(set(m.split(' → ')[1] for m in missing))}")
        for row in sorted({m.split(': ', 1)[1] for m in missing}):
            print("  " + row)
    for kind, path, before, after in changes:
        print(f"- {kind}: {path}")
        if show_diff:
            print(unified(path, before, after))
    references = hook_references()
    print(f"Odwołania hooków i reguł do nazw zastąpionych (do przeglądu i dopisania nazw {NEW_PREFIX}…): {len(references)}")
    for row in references:
        print("  " + row)
    return production


def apply_refusal(missing: list[str]) -> str:
    """Zwraca powód odmowy `--apply` (nazwy bez odpowiednika, konto inne niż root, brak wydania produkcyjnego) albo pusty napis."""
    if missing:
        return "--apply odrzucone: profile używają nazw, których serwer Danaco nie wystawia."
    if os.geteuid() != 0:
        return "--apply wymaga konta root (sudo) w sesji uwierzytelnionej przez Danaco Official."
    if not PRODUCTION_LINK.is_dir():
        return f"--apply odrzucone: brak wydania produkcyjnego {PRODUCTION_LINK}; najpierw deploy/releases.py build, stage i promote."
    return ""


def apply(changes: list[tuple[str, Path, str, str]], stale: bool, production: str) -> int:
    """Zapisuje zmiany planu po kopii plików, przestawia dowiązanie instalacji na produkcję i zwraca kod wyjścia 0."""
    saved = deploy_backup.backup([path for _kind, path, _before, _after in changes]) if changes or stale else None
    if stale:
        if INSTALL_DIRECTORY.exists() and not INSTALL_DIRECTORY.is_symlink():
            INSTALL_DIRECTORY.rename(INSTALL_DIRECTORY.with_name(INSTALL_DIRECTORY.name + "-legacy-" + deploy_backup.release_name()))  # Dawna instalacja nie pochodzi z wydania, więc zostaje obok pod nową nazwą.
        releases.point(INSTALL_DIRECTORY, str(PRODUCTION_LINK))
    for _kind, path, _before, after in changes:
        deploy_backup.write_preserving(path, after)
    print(f"Zastosowano. Produkcja: {production}; kopia plików: {saved or 'brak zmian'} "
          f"(wycofanie: --rollback {saved.name if saved else '-'}). Następny krok: danaco-code-cli-admin render, potem nowa sesja.")
    return 0


def main(argv: list[str]) -> int:
    """Wykonuje polecenie skryptu (`--check`, `--apply`, `--rollback`) i zwraca kod wyjścia: 0 bez zmian albo po zapisie, 1 plan ze zmianami, 2 odmowa."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="plan zmian bez zapisu (tryb domyślny)")
    parser.add_argument("--apply", action="store_true", help="wykonuje zmiany (root, sesja uwierzytelniona przez Danaco Official)")
    parser.add_argument("--diff", action="store_true", help="w trybie --check wypisuje pełne różnice plików")
    parser.add_argument("--rollback", metavar="KOPIA", help="przywraca pliki z kopii w katalogu danaco-code-mcp-backups")
    options = parser.parse_args(argv)
    if options.rollback:
        return deploy_backup.rollback(options.rollback) if os.geteuid() == 0 else 2
    served = served_names()
    missing: list[str] = []
    changes = plan(served, missing)
    stale = not install_link_ok()
    production = report_plan(changes, missing, served, stale, options.diff)
    if options.check or not options.apply:
        return 1 if changes or missing or stale else 0
    refusal = apply_refusal(missing)
    if refusal:
        print(refusal, file=sys.stderr)
        return 2
    return apply(changes, stale, production)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
