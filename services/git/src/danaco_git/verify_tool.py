# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           git/danaco_git/verify_tool.py
# Responsibility:   MCP tool ProjectVerify: runs the verification engine from agent sessions.
# Dependencies:     danaco_verify (engine), danaco_core
# Author:           Danaco Official
# Version:          1.1.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Narzędzie ProjectVerify: weryfikacja projektu silnikiem danaco_verify (ten sam silnik co polecenie danaco-project-verify): ustalenia z plikiem i wierszem, wyjaśnieniem i statusem poprawki."""
from __future__ import annotations

import os
import sys
from typing import Any

from danaco_core import mcp_core as core
from danaco_core import preview

_SERVICES = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__)))))
_ENGINE = os.path.join(_SERVICES, "verify", "src")
if os.path.isdir(_ENGINE) and _ENGINE not in sys.path:
    sys.path.insert(0, _ENGINE)

from danaco_verify import engine, registry, settings  # noqa: E402
from danaco_verify.area import SCOPES  # noqa: E402

NAME = "ProjectVerify"
ANNOTATIONS = {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True}

DESCRIPTION = """Weryfikuje projekt Danaco silnikiem weryfikacji: znajduje błędy w kodzie, testach, konfiguracji, dokumentacji i strukturze, podaje miejsce (plik, wiersz, kolumna), wyjaśnienie i oczekiwaną wartość, a w trybie fix stosuje poprawki bezpieczne.

# Instrukcje
- path wskazuje katalog w repozytorium git (także podkatalog); bez path działa katalog roboczy serwera.
- mode=check (domyślnie) tylko sprawdza i nie zmienia plików; mode=fix zapisuje poprawki obszarów, które je mają, i oznacza ustalenia fix_applied=true.
- scope: staged (pliki z indeksu, szybki), changed (pliki zmienione względem gałęzi bazowej, commity i testy dotknięte zmianą; przed wypchnięciem), full (wszystkie pliki; przed scaleniem), release (pełny z obszarami wydania).
- areas zawęża obszary (identyfikatory); bez areas działają wszystkie obszary zakresu. Wykaz obszarów zwraca wywołanie z areas=["list"].
- format: text (domyślnie) albo json. Wynik zawiera status każdego obszaru i ustalenia z polami rule, path, line, column, message, expected i fix_applied oraz liczby według reguł.
- Programy zewnętrzne (lintery, analizatory, PostgreSQL, przeglądarka) silnik bierze z PATH i katalogów ze zmiennej DANACO_CODE_MCP_VERIFY_PROGRAMS_DIR albo z serwera zdalnego (DANACO_CODE_MCP_VERIFY_REMOTE_URL i DANACO_CODE_MCP_VERIFY_REMOTE_TOKEN_FILE). Brak programu w obu źródłach to jawny błąd z instrukcją (status missing), nigdy zaliczenie.

NIE należy używać do uruchamiania testów jednego projektu poleceniem projektu ani do commitów; służą do tego Nurt i GitCommit.

Przykład: path „/srv/projects/acme/repository”, scope „staged”, mode „check”."""

AREAS_LIST = "list"
PROPERTIES = {
    "path": {"type": "string", "description": "Katalog w repozytorium git (także podkatalog). Domyślnie katalog roboczy serwera."},
    "mode": {"type": "string", "enum": list(engine.MODES), "description": "check: tylko sprawdza; fix: stosuje poprawki bezpieczne. Domyślnie check."},
    "scope": {"type": "string", "enum": list(SCOPES), "description": "Zakres: staged (indeks), changed (zmiany względem gałęzi bazowej), full (wszystkie pliki), release (pełny z obszarami wydania). Domyślnie full."},
    "areas": {"type": "array", "items": {"type": "string"}, "description": "Identyfikatory obszarów; [\"list\"] zwraca wykaz obszarów. Domyślnie wszystkie obszary zakresu."},
    "format": {"type": "string", "enum": ["text", "json"], "description": "Postać tekstu wyniku: text albo json. Domyślnie text."},
}
RESULT_PROPERTIES = {"passed": {"type": "boolean"}, "scope": {"type": "string"}, "mode": {"type": "string"}, "findings_total": {"type": "integer"}, "fixed_total": {"type": "integer"},
                     "by_rule": {"type": "object"}, "results": {"type": "array"}, "areas": {"type": "array"}}


def handler(arg: dict[str, Any], ctx: core.Context) -> core.ToolResult:
    """Wykonuje weryfikację; błędy wywołania i konfiguracji to ArgumentError albo ToolError z podpowiedzią."""
    path = core.text_argument(arg, "path", high=4096) or os.getcwd()
    mode = core.choice_argument(arg, "mode", engine.MODES, "check")
    scope = core.choice_argument(arg, "scope", SCOPES, "full")
    fmt = core.choice_argument(arg, "format", ("text", "json"), "text")
    names = [str(item) for item in (arg.get("areas") or [])]
    try:
        current = settings.Settings.from_environment()
        registry.discover(current.plugins)
        if names == [AREAS_LIST]:
            listing = [{"id": area.id, "title": area.title, "scopes": list(area.scopes), "fixable": area.fixable, "programs": list(area.programs)} for area in registry.areas().values()]
            return core.ToolResult(data={"areas": listing}, text="\n".join(f"{item['id']}\t{','.join(item['scopes'])}\t{item['title']}" for item in listing), target=path)
        report = engine.run(path, mode=mode, scope=scope, areas=names, settings=current)
    except (engine.VerifyError, registry.RegistryError, settings.SettingsError) as error:
        raise core.ToolError("invalid_argument", str(error), "Sprawdź path, scope, mode i areas oraz zmienne DANACO_CODE_MCP_VERIFY_*.") from None
    data = report.to_dict()
    summary = f"{report.root}: {'zaliczone' if report.passed else 'niezaliczone'}, ustaleń {data['findings_total']}"
    try:
        preview.emit("git", NAME, "ok" if report.passed else "warn", report.root, summary)
    except Exception:  # noqa: BLE001 — podgląd jest dodatkiem; jego wyjątek nie może zmienić wyniku w błąd
        pass
    return core.ToolResult(data=data, text=report.render(fmt), digest=f"{NAME}: {summary}.", target=report.root, allow_save=True)


def spec() -> core.ToolSpec:
    """Zwraca opis narzędzia dla rejestru narzędzi programu git."""
    return core.ToolSpec(NAME, handler, "Weryfikacja projektu Danaco", DESCRIPTION, PROPERTIES, [], dict(ANNOTATIONS), RESULT_PROPERTIES, "write", common=["verbosity", "meta"],
                         target=lambda arg: str(arg.get("path") or "-"), mask_output=True)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
