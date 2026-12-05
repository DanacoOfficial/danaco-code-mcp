# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/remote/src/danaco_remote/tools.py
# Responsibility:   Rejestr narzędzi usługi zdalnej.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Rejestr narzędzi usługi zdalnej: narzędzia programów, narzędzia maszyn wirtualnych i wywołanie narzędzia.

Użytkownicy zdalni widzą wyłącznie narzędzia katalogu programów (`SearchPrograms`, `ProgramsCatalog`, `ProgramsDescribe`,
`ProgramsRun`, `Programs<Kategoria>`) oraz narzędzia maszyn wirtualnych potrzebne do pracy programami (`VmCatalog` i
`Vm<Pula><Operacja>` dla operacji info, status, start, stop, exec, upload i get). Nazwy i schematy narzędzi programów pochodzą
z programu Programs, więc są takie same jak w serwerze sesji lokalnych. Żadne narzędzie plików, powłoki, git, agentów ani zadań
nie jest udostępniane, a nazwy spoza dozwolonego wzorca są odrzucane przy budowie rejestru.
"""
from __future__ import annotations

import copy
import logging
import re
import threading
import time
from typing import Any

from danaco_remote.config import Settings
from danaco_remote.machine import MachineTools
from danaco_remote.program_modules import Modules
from danaco_remote.tool_types import Definition, Identity, Outcome, text_handler

LOGGER = logging.getLogger("danaco_remote")
ALLOWED_NAME = re.compile(r"^(SearchPrograms|Programs[A-Za-z0-9]+|VmCatalog|Vm(Linux|Windows|Android|DesignStudio)"
                          r"(Info|Status|Start|Stop|Exec|Upload|Get))$")
CACHE_SECONDS = 10.0

RUN_TEXT = """Wykonuje polecenie bash z programami katalogu Danaco w jednorazowej maszynie wirtualnej Linux Danaco: przesyła pliki wejściowe do maszyny, wykonuje polecenie, pobiera wyniki i kończy sesję, po której maszyna wraca do stanu pierwotnego.

# Instrukcje
- Pliki z `files` trafiają do $INPUT_DIR, polecenie wykonuje się w $OUTPUT_DIR, a zawartość $OUTPUT_DIR wraca do `results_dir`.
- Ścieżki w `files` i `results_dir` wskazują katalogi otwartego transferu plików; klient Danaco Code otwiera transfer, przesyła pliki i odbiera wyniki samodzielnie.
- Maszyna startuje z czystego wzorca, czeka w kolejce, gdy gniazda są zajęte, i po wykonaniu polecenia znika razem z danymi.
- Przed użyciem każdego programu z polecenia należy odczytać jego kartę narzędziem {describe}.
- Wynik zawiera kod wyjścia, czas, wyjście polecenia (stdout i stderr razem) skrócone do granicy wyniku oraz wykaz pobranych plików; pełne wyjście leży w pliku output-stdout.txt w `results_dir`.
- Polecenie z programem spoza przydziału, plik spoza transferu użytkownika albo przekroczony limit użytkownika kończy wywołanie komunikatem błędu bez uruchomienia maszyny.

NIE należy używać do pracy interaktywnej w kilku krokach ani na maszynach Windows, Android i design-studio; służą do tego narzędzia `Vm<Pula><Operacja>`. NIE należy wysyłać programów spoza przydziału; narzędzie je odrzuca.

Przykład: command „ffmpeg9 -i "$INPUT_DIR/film.mov" -c:v libsvtav1 film.mkv”, files [„/transfers/<id>/input/film.mov”]."""

INSTRUCTIONS = (
    "Programy Danaco działają w jednorazowych maszynach wirtualnych Danaco. Katalog programów ma trzy poziomy: (1) każda kategoria "
    "ma własne narzędzie `Programs<Kategoria>` z opisem jej zawartości, a `SearchPrograms` szuka w całym katalogu; (2) `ProgramsDescribe` "
    "daje kartę programu i skill, który należy odczytać przed pierwszym użyciem programu; (3) `ProgramsRun` wykonuje polecenie "
    "z programami w maszynie Linux i zwraca wyniki. Do pracy w wielu krokach służą maszyny wirtualne: `VmCatalog` opisuje cztery pule "
    "(linux, windows, android, design-studio), a narzędzia `Vm<Pula><Operacja>` prowadzą sesję: Start, Upload, Exec, Get i Stop. Sesja "
    "maszyny startuje z czystego wzorca i po Stop znika razem z danymi, dlatego wyniki należy pobrać narzędziem Get przed Stop. Pliki "
    "użytkownika przechodzą przez transfer plików klienta Danaco Code; ścieżki `source_dir`, `target_dir`, `files` i `results_dir` "
    "wskazują katalogi tego transferu, a usługa nie udostępnia dysku ani powłoki serwera."
)


class ToolRegistry:
    """Klasa buduje rejestr narzędzi dla użytkowników zdalnych i wykonuje wywołania narzędzi."""

    def __init__(self, settings: Settings, modules: Modules, machines: MachineTools) -> None:
        self.settings = settings
        self.modules = modules
        self.machines = machines
        self._cache: tuple[float, dict[str, Definition]] | None = None
        self._lock = threading.Lock()

    def tools(self) -> dict[str, Definition]:
        """Zwraca definicje wszystkich narzędzi dostępnych użytkownikom zdalnym; wynik jest odświeżany co kilka sekund."""
        with self._lock:
            if self._cache is not None and time.monotonic() - self._cache[0] < CACHE_SECONDS:
                return self._cache[1]
            built = {name: tool for name, tool in {**self._program_tools(), **self.machines.definitions()}.items()
                     if ALLOWED_NAME.match(name)}
            self._cache = (time.monotonic(), built)
            return built

    def _program_tools(self) -> dict[str, Definition]:
        server = self.modules.server
        result: dict[str, Definition] = {}
        for name, (handler, title, description, schema, hints, output) in server.tool_definitions().items():
            if name == server.TOOL_NAMES["run"]:
                description = RUN_TEXT.format(describe=server.tool_ref("describe"))
                result[name] = Definition(name, title, description, copy.deepcopy(schema), hints, output, self.machines.run_program)
                continue
            result[name] = Definition(name, title, description, schema, hints, output, text_handler(handler))
        return result

    def redact(self, text: str) -> str:
        """Zastępuje w tekście położenie katalogu programów na serwerze nazwami neutralnymi, aby wynik nie ujawniał ścieżek dysku."""
        return text.replace(str(self.settings.catalog_path), "catalog").replace(self.settings.programs_dir.rstrip("/"), "programs")

    def instructions(self) -> str:
        """Zwraca instrukcje serwera zwracane w odpowiedzi `initialize`."""
        return INSTRUCTIONS

    def call(self, identity: Identity, name: str, arguments: Any) -> dict[str, Any]:
        """Wykonuje narzędzie i zwraca wynik MCP z polami `content`, `isError` oraz `structuredContent`, gdy narzędzie go daje."""
        tools = self.tools()
        tool = tools.get(name)
        if tool is None:
            raise KeyError(name)
        server = self.modules.server
        began = time.monotonic()
        try:
            if arguments is None:
                arguments = {}
            if not isinstance(arguments, dict):
                raise server.ArgumentError("Argumenty narzędzia muszą być obiektem JSON.")
            unknown = sorted(set(arguments) - set(tool.input_schema.get("properties", {})))
            if unknown:
                raise server.ArgumentError(f"Pola {', '.join(unknown)} nie należą do narzędzia. Dozwolone pola: "
                                           f"{', '.join(tool.input_schema.get('properties', {})) or 'brak'}.")
            outcome = tool.handler(identity, arguments)
        except server.ArgumentError as error:
            outcome = Outcome(f"Błąd argumentów: {error}", True)
        except Exception:  # noqa: BLE001 — granica narzędzia: błąd wewnętrzny nie ujawnia ścieżek serwera ani szczegółów wyjątku
            LOGGER.exception("tool=%s user=%s błąd wewnętrzny", name, identity.key)
            outcome = Outcome("Błąd wewnętrzny usługi programów Danaco; wywołanie nie zostało wykonane.", True)
        LOGGER.info("tool=%s user=%s error=%s elapsed_ms=%d", name, identity.key, outcome.error, int((time.monotonic() - began) * 1000))
        result: dict[str, Any] = {"content": [{"type": "text", "text": self.redact(outcome.text)}], "isError": outcome.error}
        if outcome.data is not None:
            result["structuredContent"] = outcome.data
        return result

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
