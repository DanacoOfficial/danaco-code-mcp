# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/programs/src/danaco_programs/server.py
# Responsibility:   Serwer programu Programs.
# Dependencies:     services/programs/src/danaco_programs/programs_settings.py, programs_index.py, programs_catalog_tools.py, programs_jobs.py,
#                   programs_texts.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Serwer programu Programs: katalog programów Danaco (rejestr, skille, kategorie) i uruchamianie programów na hoście programów.

Narzędzia wspólne: SearchPrograms, ProgramsCatalog, ProgramsDescribe, ProgramsRun, do tego Programs<Kategoria> na kategorię przydziału.
Opis wszystkich trybów, zmiennych i zdarzeń podglądu: README.md i program.md programu. Moduł udostępnia nazwy modułów `programs_*`,
a przydział programów (`ASSIGNMENT`) i funkcję `deliver` odczytuje na żądanie z modułu `programs_settings`.
"""
from __future__ import annotations

import json
import os
import secrets
import socket
import time
from typing import Any

from danaco_core import assignment, mcp_core as core, mcp_notify, mcp_resources, naming, preview
from danaco_core.assignment import category_key
from danaco_programs import programs_settings as settings
from danaco_programs import prompts as programs_prompts
from danaco_programs import run as programs_run
from danaco_programs.programs_catalog_tools import (boolean_argument, category_aliases, category_handler, category_line,  # noqa: F401 — nazwy udostępniane przez server
                                                    category_text, category_tool_name, integer_argument, schema, text_argument, tool_catalog,
                                                    tool_describe, tool_search)
from danaco_programs.programs_index import INDEX, SYNC_STATE, ensure_sync, optional_skill
from danaco_programs.programs_jobs import (RunJob, emit_run_preview, fetch_results, finish_job, input_files, nexus_account,  # noqa: F401 — nazwy udostępniane przez server
                                          protected_paths, run_outcome, stage_job)
from danaco_programs.programs_settings import (CATEGORIES_FILE, EXCHANGE, INDEX_LOCK, LIST_LIMIT, LOCAL, NEXUS, PREVIEW_TARGET_CHARS,  # noqa: F401 — nazwy udostępniane przez server
                                               PROGRAMS_HOST, TOOL_NAMES, VERSION, ArgumentError, catalog_path, clip, command_env, tool_ref)
from danaco_programs.programs_texts import (CATALOG_TEXT, CATEGORY_INPUT_PROPERTIES, DESCRIBE_TEXT, INSTRUCTIONS_INTRO, READ_ONLY, RUN_ANNOTATIONS,
                                            RUN_INPUT_PROPERTIES, RUN_OUTPUT_SCHEMA, RUN_TEXT, SEARCH_TEXT)

#: Nazwy stanu zmiennego, które moduł odczytuje z `programs_settings` przy każdym odwołaniu `server.<nazwa>`.
SETTINGS_STATE = ("ASSIGNMENT", "ASSIGNMENT_STAT", "deliver", "RESULT_LIMIT")


def __getattr__(name: str) -> Any:
    """Funkcja zwraca bieżącą wartość stanu zmiennego z modułu `programs_settings` (PEP 562); inna nazwa daje AttributeError."""
    if name in SETTINGS_STATE:
        return getattr(settings, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def tool_run(arg: dict) -> tuple[str, dict]:
    """Funkcja obsługuje narzędzie ProgramsRun: sprawdza polecenie, pliki i dostęp, wysyła zadanie na host programów i zwraca odpowiedź z wynikami."""
    command = text_argument(arg, "command", required=True, high=20000)
    INDEX.refresh()
    outside = settings.ASSIGNMENT.outside_assignment(command, {n: e["_category"] for n, e in INDEX.full_entries.items()}, INDEX.aliases)
    if outside:
        return run_outcome("blocked", "Polecenie używa programów spoza przydziału tego profilu: " + ", ".join(outside) +
                           f". Należy użyć programów z wykazu narzędzia {tool_ref('catalog')} albo {tool_ref('search')}.")
    files = input_files(arg)
    missing = [p for p in files if not os.path.exists(p)]
    if missing:
        return run_outcome("error", "Nie ma plików wejściowych: " + ", ".join(missing) + ".")
    timeout = integer_argument(arg, "timeout_s", 3600, 10, 86400)
    keep_job = boolean_argument(arg, "keep_job", False)
    requested_results = text_argument(arg, "results_dir", high=4096)
    protected = protected_paths(files, requested_results)
    if protected:
        return run_outcome("blocked", f"Ścieżka chroniona: {protected} (dostęp odrzucony przez politykę). Nie należy szukać obejścia.")
    account = nexus_account()
    if not account:
        message = (f"Nie można połączyć się z {NEXUS} (ssh {NEXUS} id -un). Należy sprawdzić klucz techniczny "
                   "konta i plik ~/.ssh/config.")
        preview.emit("process", "ProgramsRun", state="error", target=clip(command, PREVIEW_TARGET_CHARS), summary=clip(message, 160))
        return run_outcome("error", message)
    name = time.strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(3)
    results_dir = os.path.abspath(os.path.expanduser(requested_results or os.path.join(os.getcwd(), "nexus-results", name)))
    try:
        os.makedirs(results_dir, exist_ok=True)  # Przed wykonaniem polecenia: niedostępny katalog wyników nie może przerwać zadania po fakcie.
    except OSError as error:
        return run_outcome("error", f"Nie można założyć katalogu wyników {results_dir}: {error}")
    job = RunJob(command, files, timeout, name, f"{EXCHANGE}/{account}/{socket.gethostname()}/{name}", results_dir, not LOCAL,
                 command_env())
    mcp_notify.progress(1, 3, f"1/3 wysyłam pliki ({len(files)})")
    failure = stage_job(job)
    if failure:
        emit_run_preview(job, "error", "przygotowanie zadania nie powiodło się", tail=programs_run.tail_lines(failure[0]))
        return failure
    emit_run_preview(job, "running", f"wykonanie na {PROGRAMS_HOST}")
    try:
        return finish_job(job, keep_job)
    except Exception as error:
        emit_run_preview(job, "error", f"przerwano: {error.__class__.__name__}; katalog zadania: {job.job_dir}"[:300])
        raise


def tool_definitions() -> dict:
    """Zwraca narzędzia programu: nazwa przypisana do krotki (obsługa, tytuł, opis, schemat wejścia, adnotacje, schemat wyniku albo None).

    Wynik zawiera cztery narzędzia wspólne (TOOL_NAMES) i po jednym narzędziu „otwórz kategorię” na każdą kategorię z INDEX.categories.
    """
    if reload_enabled():  # Lista narzędzi zależy od przydziału: zmiana pliku jest uwzględniona już przy ustalaniu programu obsługującego narzędzie.
        SERVER.reload_assignment()
    INDEX.refresh(wait=False)
    refs = {key: tool_ref(key) for key in TOOL_NAMES}
    categories = sorted(INDEX.categories)
    category_field = {"type": "string", "description": "Kategoria katalogu, do której zawęża się wynik. Domyślnie wszystkie "
                                                       "kategorie przydziału profilu.", "examples": ["video"]}
    if categories:
        category_field["enum"] = categories
    definitions = {
        TOOL_NAMES["search"]: (tool_search, "Wyszukiwanie programów Danaco", SEARCH_TEXT.format(**refs), schema({
            "query": {"type": "string", "minLength": 2, "maxLength": 200,
                      "description": "Słowa kluczowe zadania, tematu albo nazwy po polsku lub angielsku. "
                                     "Domyślnie brak (wymagany).",
                      "examples": ["usuń tło ze zdjęcia"]},
            "category": category_field,
            "kind": {"type": "string", "enum": ["all", "programs", "skills"], "default": "all",
                     "description": "Rodzaj wyników: all (programy i skille), programs albo skills. Domyślnie all."},
            "limit": {"type": "integer", "minimum": 1, "maximum": 60, "default": 15,
                      "description": "Najwyższa liczba pozycji wyniku. Domyślnie 15."}}, ["query"]), READ_ONLY, None),
        TOOL_NAMES["catalog"]: (tool_catalog, "Katalog programów Danaco", CATALOG_TEXT.format(**refs), schema({
            "category": {**category_field, "description": "Kategoria do otwarcia; bez niej wynikiem jest wykaz kategorii. "
                                                          "Domyślnie brak."}}), READ_ONLY, None),
        TOOL_NAMES["describe"]: (tool_describe, "Karta programu i skill", DESCRIBE_TEXT.format(**refs), schema({
            "name": {"type": "string", "minLength": 1, "maxLength": 120,
                     "description": "Dokładna nazwa programu, wrappera albo skilla z wyniku wyszukiwania lub katalogu. "
                                    "Domyślnie brak (wymagany).",
                     "examples": ["ffmpeg9"]},
            "include_skill": {"type": "boolean", "default": True,
                              "description": "Dołącza treść SKILL.md; wartość false wystarcza dla skilla wspólnego odczytanego "
                                             "w tej sesji. Domyślnie true."}}, ["name"]), READ_ONLY, None),
        TOOL_NAMES["run"]: (tool_run, "Uruchomienie programów na " + PROGRAMS_HOST, RUN_TEXT.format(**refs, programs_host=PROGRAMS_HOST),
                             schema(RUN_INPUT_PROPERTIES, ["command"]), RUN_ANNOTATIONS, RUN_OUTPUT_SCHEMA),
    }
    for category in categories:
        name = category_tool_name(category)
        if name in definitions:  # Kategoria nie może przesłonić narzędzia wspólnego.
            continue
        definitions[name] = (category_handler(category), f"Kategoria {category}",
                             category_text(category, INDEX.categories[category]), schema(CATEGORY_INPUT_PROPERTIES), READ_ONLY, None)
    return definitions


def instructions() -> str:
    """Zasady programu: intro (3 poziomy, bramka skilla) i zasada przydziału; kategorie są osobnymi narzędziami."""
    INDEX.refresh(wait=False)
    lines = [INSTRUCTIONS_INTRO.format(**{key: tool_ref(key) for key in TOOL_NAMES})]
    if settings.ASSIGNMENT.error:
        lines += ["", f"UWAGA: przydział programów tego profilu jest nieczytelny ({settings.ASSIGNMENT.error}), więc katalog jest pusty."]
    elif settings.ASSIGNMENT.restricts:
        lines += ["", ("Katalog jest ograniczony przydziałem programów tego profilu: wykazy zawierają tylko programy "
                       f"z przydziału, a {tool_ref('run')} nie wykona innych.")]
    return "\n".join(lines)


def catalog_overview() -> str:
    """Zwraca wykaz kategorii (z liczbą programów i opisem) oraz wskazanie maszyn wirtualnych; to treść zasobu katalogu."""
    lines = [f"Kategorie ({len(INDEX.categories)}, razem {len(INDEX.entries)} programów):"]
    lines += [category_line(n, c) for n, c in sorted(INDEX.categories.items())]
    lines += ["", f"Maszyny wirtualne: narzędzie {tool_ref('vm_catalog')} albo zasób danaco://programs/vms."]
    return "\n".join(lines)


def category_order() -> list[str]:
    """Kolejność kategorii z categories.json (klucze pliku); pusta lista, gdy pliku brak albo jest nieczytelny."""
    try:
        data = json.loads(catalog_path(CATEGORIES_FILE).read_text())
    except (OSError, ValueError):
        return []
    return list(data) if isinstance(data, dict) else []


def category_listing(name: str) -> str:
    """Zwraca programy kategorii w postaci wyniku ProgramsCatalog z `category`, bez zapisu nadwyżki do pliku."""
    key = category_key(name)
    entries = sorted((n, e) for n, e in INDEX.entries.items() if category_key(e["_category"]) == key)
    lines = [f"Kategoria {name} ({len(entries)}); opis i skill programu: narzędzie {tool_ref('describe')} "
             "(obowiązkowe przed użyciem, poza programami oznaczonymi „[skill opcjonalny]”)."]
    lines += [f"- {n}{' [skill opcjonalny]' if optional_skill(e) else ''}: "
              f"{clip(e.get('short_description') or e.get('purpose', ''), LIST_LIMIT)}" for n, e in entries]
    return "\n".join(lines)


def catalog_resource_text() -> str:
    """Zwraca zasób `danaco://programs/catalog`: instrukcję programu i wykaz programów kategorii dla każdej kategorii przydziału."""
    text = [instructions(), "", catalog_overview()]
    for name, category in sorted(INDEX.categories.items()):
        if category["count"]:
            text += ["", f"## {name}", "", category_listing(name)]
    return "\n".join(text)


def client_attached() -> bool:
    """Czy serwer obsłużył już `initialize` (przed nim powiadomienia nie są wysyłane)."""
    return mcp_notify._log_state.get("send") is not None  # noqa: SLF001 — rdzeń nie udostępnia publicznego odczytu


def reload_enabled() -> bool:
    return core.setting("PROGRAMS", "ASSIGNMENT_RELOAD", default=False, kind="bool") is True


PROMPTS_SOURCE = programs_prompts.Source(INDEX, category_order, clip, catalog_resource_text)


class ProgramsServer(core.Server):
    """Serwer programu Programs: rdzeń, prompty MCP i przeładowanie przydziału (zdolności `prompts` deklaruje `ProgramInfo`)."""

    def reload_assignment(self) -> bool:
        """Wczytuje przydział ponownie po zmianie pliku DANACO_CODE_MCP_ASSIGNMENT i zgłasza zmianę list; zwraca, czy przeładowano."""
        if not reload_enabled() or not assignment.changed_since(settings.ASSIGNMENT_STAT):  # Warunek działa także przy wywołaniu z agregatu.
            return False
        with INDEX_LOCK:
            settings.ASSIGNMENT_STAT = assignment.signature()
            settings.ASSIGNMENT = assignment.from_environment()
            INDEX.stamp = -1.0
            INDEX.refresh(wait=False, notify=False)
        self.announce_lists()
        return True

    def announce_lists(self) -> None:
        """Wysyła powiadomienia o zmianie list narzędzi, promptów i zasobów (przydział albo kategorie katalogu)."""
        if client_attached():
            self._send({"jsonrpc": "2.0", "method": "notifications/tools/list_changed"})
            if programs_prompts.enabled():
                self._send({"jsonrpc": "2.0", "method": "notifications/prompts/list_changed"})
            mcp_resources.notify_list_changed()

    def handle(self, message: dict[str, Any], sync: bool = False) -> None:
        method, id_ = message.get("method"), message.get("id")
        if id_ is None:
            return super().handle(message, sync)
        if method in ("tools/call", "prompts/list") and reload_enabled():
            self.reload_assignment()
        params = message.get("params") or {}
        if method in programs_prompts.METHODS and programs_prompts.enabled() and isinstance(params, dict):
            try:
                result = programs_prompts.call(str(method), params)
            except programs_prompts.PromptError as error:
                self.respond(id_, error={"code": error.code, "message": error.message})
            except Exception as error:  # noqa: BLE001 — granica metody: błąd widoku katalogu wraca jako błąd JSON-RPC, serwer działa dalej
                self.respond(id_, error={"code": -32603, "message": f"ERR internal: {error.__class__.__name__}"})
            else:
                self.respond(id_, result)
            return None
        return super().handle(message, sync)


def setup() -> None:
    """Podłącza widok katalogu do promptów i rejestruje zasoby `danaco://programs/…` (raz, przed pętlą stdio)."""
    programs_prompts.bind(PROMPTS_SOURCE)
    programs_prompts.register_resources()
    SYNC_STATE["active"] = True  # Synchronizacja katalogu rusza dopiero w procesie obsługującym klienta (po ponownym uruchomieniu serwera).
    ensure_sync()


SERVER = ProgramsServer(naming.SERVER_NAME, VERSION, tool_definitions, instructions,
                        is_error=lambda data: data["type"] in ("blocked", "error"),
                        lint_tools=(TOOL_NAMES["search"], TOOL_NAMES["catalog"]))
INDEX.on_change = SERVER.announce_lists

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
