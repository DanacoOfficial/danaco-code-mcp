# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/programs/src/danaco_programs/server.py
# Responsibility:   Serwer programu Programs.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Serwer programu Programs: katalog programów Danaco (rejestr, skille, kategorie) i uruchamianie programów na danaco-nexus.

Narzędzia wspólne: SearchPrograms, ProgramsCatalog, ProgramsDescribe, ProgramsRun, do tego Programs<Kategoria> na kategorię przydziału.
Opis wszystkich trybów, zmiennych i zdarzeń podglądu: README.md i program.md programu.
"""
from __future__ import annotations

import dataclasses
import json
import os
import pathlib
import re
import secrets
import shlex
import socket
import subprocess
import threading
import time
from typing import Any

from danaco_core import assignment, mcp_core as core, mcp_environment, mcp_guard, mcp_notify, mcp_resources, naming, preview
from danaco_core.assignment import category_key, fold
from danaco_programs import machines, prompts as programs_prompts
from danaco_programs import run as programs_run
from danaco_programs.run import save_output, truncate
from danaco_core import config

NEXUS = config.raw("DANACO_CODE_MCP_NEXUS_HOST", "danaco-nexus")
MODE = (config.raw("DANACO_CODE_MCP_PROGRAMS_MODE") or "").lower() or ("local" if socket.gethostname() == NEXUS else "remote")
LOCAL = MODE == "local"
NEXUS_CATALOG = "/danaco-nexus/danaco-programs/catalog"
_catalog_override = config.raw("DANACO_CODE_MCP_CATALOG")
if LOCAL:
    CATALOG = pathlib.Path(_catalog_override or NEXUS_CATALOG)
else:
    _default_cache = pathlib.Path.home() / ".cache"
    CATALOG = pathlib.Path(_catalog_override or
                           pathlib.Path(config.raw("XDG_CACHE_HOME", _default_cache)) / "danaco-programs" / "catalog")
REGISTRY_DIR, SKILLS_DIR = "registry", "skills"
VMS_FILE, CATEGORIES_FILE, ALIASES_FILE = "vms.json", "categories.json", "aliases.json"
CATEGORY_NAMES_FILE = pathlib.Path(__file__).resolve().with_name("categories-names.json")
EXCHANGE = config.raw("DANACO_CODE_MCP_EXCHANGE_DIR", "/danaco-nexus/danaco-cache/system/programs-jobs")
GROUP_LIMIT = 500  # Stała ogranicza liczbę znaków opisu kategorii w ProgramsCatalog bez category.
CATEGORY_TEXT_LIMIT = 160  # Stała ogranicza liczbę znaków opisu narzędzia kategorii (pierwsze zdanie opisu kategorii) na poziomie 1.
LIST_LIMIT = 500  # Stała ogranicza liczbę znaków opisu programu w wykazie kategorii i w SearchPrograms (decyzja Danaco Official).
DESCRIBE_LIMIT = 0  # Stała steruje opisem pełnym programu w ProgramsDescribe na poziomie 3: 0 oznacza brak limitu (decyzja Danaco Official).
CATEGORY_QUERY_LIMIT = 30  # Stała ogranicza liczbę pozycji wyniku narzędzia kategorii z polem `query`.
RESULT_LIMIT = 10000  # Stała ogranicza liczbę znaków wyniku narzędzia (MAX_MCP_OUTPUT_TOKENS=4000); reszta trafia do pliku.
SKILL_MARGIN = 700  # Stała rezerwuje znaki na nagłówek skilla, wskazanie pliku i wykaz materiałów dodatkowych.
MAX_RESULT_FILES = 20  # Stała ogranicza liczbę plików wyszczególnionych w odpowiedzi ProgramsRun.
PREVIEW_TARGET_CHARS = 500  # Stała ogranicza liczbę znaków polecenia w zdarzeniu podglądu.
SSH = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", "-o", "ServerAliveInterval=30"]
VERSION = "4.1.0"
ASSIGNMENT = assignment.from_environment()
ASSIGNMENT_STAT = assignment.signature()
INDEX_LOCK = threading.RLock()
OVERFLOW_DIRECTORY = "danaco-programs-results"
READ_HINT = "`Read`"


def command_env(**extra: str) -> dict[str, str]:
    """Zwraca środowisko podprocesów: lista dozwolona, bez zmiennych niosących poświadczenia."""
    return mcp_environment.command_environment(**extra)


def catalog_path(name: str) -> pathlib.Path:
    return CATALOG / name


def clip(text: str, limit: int) -> str:
    """Zwraca tekst w jednym wierszu, najwyżej `limit` znaków (ucięcie na granicy słowa, z wielokropkiem)."""
    flat = " ".join(str(text or "").split())
    if len(flat) <= limit:
        return flat
    cut = flat[: max(limit - 1, 1)]
    return cut[: cut.rfind(" ")].rstrip(" ,;:—-") + "…" if " " in cut[limit // 2:] else cut + "…"


def overflow_dir() -> pathlib.Path:
    return core.overflow_dir(OVERFLOW_DIRECTORY)


def store_overflow(label: str, text: str) -> str:
    """Zapisuje pełną treść wyniku w pliku (0600) i zwraca jego ścieżkę; pusty napis, gdy zapis się nie powiódł."""
    return core.store_overflow(label, text, OVERFLOW_DIRECTORY)


def deliver(text: str, label: str) -> str:
    """Wynik narzędzia w granicach RESULT_LIMIT; dłuższy zapisany w całości w pliku, odpowiedź podaje jego ścieżkę."""
    return core.deliver(text, label, RESULT_LIMIT, OVERFLOW_DIRECTORY)


WHERE_PROGRAMS = (
    "Na tym serwerze (danaco-nexus) programy uruchamia się po nazwie w narzędziu `Bash` albo narzędziem {run}."
    if LOCAL else
    "Ten serwer nie ma programów: uruchamia je narzędzie {run}. Pliki wejściowe trafiają na danaco-nexus do $INPUT_DIR, "
    "polecenie wykonuje się tam w katalogu $OUTPUT_DIR, a zawartość $OUTPUT_DIR wraca do `results_dir`."
)
INSTRUCTIONS_INTRO = (
    "Programy Danaco działają wyłącznie na danaco-nexus (/danaco-nexus/danaco-programs). Katalog ma trzy poziomy: (1) każda "
    "kategoria ma własne narzędzie `Programs<Kategoria>` z opisem jej zawartości, które zwraca programy kategorii "
    "z krótkim opisem (pole query zawęża wykaz); {search} szuka w całym katalogu, a {catalog} bez pola category podaje "
    "wykaz kategorii; (2) {describe} daje kartę programu i skill; (3) {run} uruchamia programy. Maszyny wirtualne "
    "(Windows, Android, Linux, design-studio) opisuje {vm_catalog}: przed wejściem na maszynę obowiązkowo należy "
    "odczytać jej skill. Przed pierwszym użyciem "
    "programu w sesji obowiązkowo należy odczytać {describe} (karta i skill); bez tego uruchomienie programu jest "
    "blokowane. Dotyczy to każdego programu w poleceniu, także podstawowych z pułapkami tego serwera (grep, sed, find, rm, "
    "git, ssh), dlatego polecenie należy sprawdzić przed wysłaniem. Wyjątek: proste narzędzia o oczywistym działaniu (ls, "
    "cat, wc, sort i podobne) mają skill opcjonalny; wykazy i {describe} oznaczają je „[skill opcjonalny]”, a ich kartę "
    "odczytuje się tylko w razie potrzeby. Skill wspólny kilku programów odczytuje się raz: dla kolejnych programów z tym "
    "skillem wystarczy {describe} z include_skill równym false. Przed instalacją albo uznaniem, że programu brak, należy "
    "otworzyć właściwą kategorię. " + WHERE_PROGRAMS
)


SYNC_INTERVAL_S = 600  # Stała określa odstęp odświeżeń katalogu po udanej synchronizacji.
SYNC_RETRY_S = 180  # Odstęp ponowienia po nieudanej synchronizacji (brak nexusa nie może blokować kolejnych żądań).
SYNC_COLD_WAIT_S = 20  # Stała określa najdłuższe czekanie obsługi narzędzia na pierwszą synchronizację przy pustej kopii katalogu.
SYNC_LOCK = threading.Lock()
SYNC_STATE: dict[str, Any] = {"failed_at": 0.0, "warning": "", "thread": None, "active": False}  # Active: po setup (serve).


def sync_due(force: bool = False) -> bool:
    """Tryb remote: czy kopia katalogu wymaga odświeżenia (po porażce dopiero po SYNC_RETRY_S)."""
    if LOCAL:
        return False
    if force:
        return True
    if time.time() - SYNC_STATE["failed_at"] < SYNC_RETRY_S:
        return False
    try:
        return time.time() - (CATALOG / ".synced").stat().st_mtime >= SYNC_INTERVAL_S
    except OSError:
        return True


def sync_catalog(force: bool = False) -> str:
    """Tryb remote: kopia katalogu z nexusa; zwraca ostrzeżenie o nieudanej próbie (puste, gdy kopia jest aktualna)."""
    if not sync_due(force):
        return SYNC_STATE["warning"]
    includes = [f"--include=/{REGISTRY_DIR}/***", f"--include=/{VMS_FILE}", f"--include=/{CATEGORIES_FILE}",
                f"--include=/{ALIASES_FILE}", f"--include=/{SKILLS_DIR}/", f"--include=/{SKILLS_DIR}/*/",
                f"--include=/{SKILLS_DIR}/*/SKILL.md", f"--include=/{SKILLS_DIR}/*/references/***"]
    try:
        CATALOG.mkdir(parents=True, exist_ok=True)
        result = subprocess.run(
            ["rsync", "-a", "--delete", "-e", " ".join(SSH), *includes, "--exclude=*", f"{NEXUS}:{NEXUS_CATALOG}/", f"{CATALOG}/"],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300, env=command_env(), check=False)
        failure = (result.stderr.strip()[-300:] or f"kod wyjścia {result.returncode}") if result.returncode != 0 else ""
    except (OSError, subprocess.TimeoutExpired) as error:
        failure = f"{error.__class__.__name__}: {error}"[-300:]
    if failure:
        SYNC_STATE.update(failed_at=time.time(), warning=f"(uwaga: nie udało się odświeżyć katalogu z {NEXUS}: {failure})")
        return SYNC_STATE["warning"]
    (CATALOG / ".synced").touch()
    SYNC_STATE.update(failed_at=0.0, warning="")
    return ""


def sync_worker() -> None:
    """Wątek tła: synchronizacja katalogu, potem odświeżenie indeksu (zmiana kategorii wysyła powiadomienia list)."""
    try:
        sync_catalog()
    finally:
        SYNC_STATE["thread"] = None
    INDEX.refresh(wait=False)


def ensure_sync() -> threading.Thread | None:
    """Uruchamia synchronizację w tle, gdy jest wymagana i żadna nie trwa; nigdy nie blokuje wołającego. Zwraca trwający wątek."""
    with SYNC_LOCK:
        thread = SYNC_STATE["thread"]
        if thread is not None and thread.is_alive():
            return thread
        if not SYNC_STATE["active"] or not sync_due():
            return None
        thread = threading.Thread(target=sync_worker, name="programs-catalog-sync", daemon=True)
        SYNC_STATE["thread"] = thread
        thread.start()
        return thread


def frontmatter(path: pathlib.Path) -> dict:
    try:
        text = path.read_text(errors="replace")
    except OSError:
        return {}
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    result = {}
    for line in text[3:end].splitlines():
        m = re.match(r"^([A-Za-z_-]+):\s*(.*)$", line)
        if m:
            result[m.group(1)] = m.group(2).strip().strip('"')
    return result


def optional_skill(entry: dict) -> bool:
    return entry.get("skill_optional") is True


def load_registry() -> tuple[dict[str, dict], dict[str, dict], dict[str, dict]]:
    """Zwraca wpisy rejestru: (cały katalog, część objęta przydziałem, kategorie z liczbą programów przydziału)."""
    full_entries: dict[str, dict] = {}
    entries: dict[str, dict] = {}
    categories: dict[str, dict] = {}
    for file in sorted(catalog_path(REGISTRY_DIR).glob("*.json")):
        try:
            data = json.loads(file.read_text())
        except (OSError, ValueError):
            continue
        for entry in data.get("tools") or []:
            name = entry.get("command") or ""
            if not name:
                continue
            category = entry.get("category") or data.get("category") or "other"
            entry = dict(entry, _category=category, _file=str(file))
            full_entries[name] = entry
            if not ASSIGNMENT.allows(name, category):
                continue
            entries[name] = entry
            categories.setdefault(category, {"description": "", "count": 0})["count"] += 1
    return full_entries, entries, categories


def add_category_descriptions(categories: dict[str, dict]) -> None:
    """Dopisuje opisy kategorii z categories.json; przy przydziale tylko do kategorii, które mają programy."""
    try:
        for name, description in json.loads(catalog_path(CATEGORIES_FILE).read_text()).items():
            if ASSIGNMENT.restricts and name not in categories:
                continue
            categories.setdefault(name, {"count": 0})["description"] = description
    except (OSError, ValueError):
        pass


def load_aliases(full_entries: dict[str, dict]) -> dict[str, str]:
    """Nazwa wrappera na pozycja główna: z pól `aliases` wpisów i z aliases.json (ma pierwszeństwo)."""
    aliases = {alias: name for name, e in full_entries.items() for alias in (e.get("aliases") or [])}
    try:
        data = json.loads(catalog_path(ALIASES_FILE).read_text())
        for alias, alias_data in (data.get("aliases") or {}).items():
            if alias_data.get("alias_of") in full_entries:
                aliases[alias] = alias_data["alias_of"]
    except (OSError, ValueError, AttributeError):
        pass
    return aliases


def load_skills() -> dict[str, dict]:
    """Skille katalogu: nazwa na {name, description, file}."""
    skills: dict[str, dict] = {}
    skills_dir = catalog_path(SKILLS_DIR)
    if not skills_dir.is_dir():
        return skills
    for directory in sorted(skills_dir.iterdir()):
        file = directory / "SKILL.md"
        if file.is_file():
            meta = frontmatter(file)
            skills[directory.name] = {"name": directory.name, "description": meta.get("description", ""), "file": str(file)}
    return skills


class Index:
    def __init__(self):
        self.stamp = 0.0
        self.full_entries: dict[str, dict] = {}  # Cały katalog; `entries` to część objęta przydziałem.
        self.aliases: dict[str, str] = {}  # Słownik przypisuje nazwie wrappera pozycję główną katalogu.
        self.entries: dict[str, dict] = {}
        self.skills: dict[str, dict] = {}
        self.categories: dict[str, dict] = {}
        self.warning = ""
        self.linked_skills: set[str] = set()
        self.hidden_skills: set[str] = set()
        self.machine_hidden: set[str] = set()  # Zbiór zawiera skille maszyn spoza przydziału maszyn profilu.
        self.signature: tuple | None = None  # Pole zawiera kategorie z opisami z ostatniego wczytania (None przed pierwszym).
        self.on_change = None  # Wywołanie po zmianie kategorii (narzędzia kategorii zależą od rejestru).

    def current_stamp(self) -> float:
        newest = 0.0
        registry, skills = catalog_path(REGISTRY_DIR), catalog_path(SKILLS_DIR)
        for path in (registry, skills, catalog_path(ALIASES_FILE), catalog_path(CATEGORIES_FILE),
                     *registry.glob("*.json"), *skills.glob("*/SKILL.md")):
            try:
                newest = max(newest, path.stat().st_mtime)
            except OSError:
                pass
        return newest

    def refresh(self, wait: bool = True, notify: bool = True) -> None:
        """Odświeża indeks. Synchronizacja katalogu (remote) działa w tle; `wait` (obsługa narzędzia) czeka na pierwszą
        synchronizację tylko przy pustej kopii, a tools/list i instrukcje przekazują wait=False. Zmiana kategorii woła `on_change`."""
        thread = ensure_sync()
        if wait and thread is not None and not self.full_entries:
            thread.join(SYNC_COLD_WAIT_S)
        with INDEX_LOCK:
            changed = self._refresh()
        if changed and notify and self.on_change is not None:
            self.on_change()

    def _refresh(self) -> bool:
        self.warning = SYNC_STATE["warning"]
        if self.full_entries and self.current_stamp() <= self.stamp:
            return False
        full_entries, entries, categories = load_registry()
        add_category_descriptions(categories)
        aliases = load_aliases(full_entries)
        skills = load_skills()
        self.full_entries, self.entries, self.skills, self.categories, self.aliases = full_entries, entries, skills, categories, aliases
        self.linked_skills = {self.entry_skill(n) for n in full_entries} - {None}
        available = {self.entry_skill(n) for n in entries} - {None}
        self.hidden_skills = self.linked_skills - available
        self.machine_hidden = machines.hidden_skills(catalog_path(VMS_FILE))
        self.stamp = self.current_stamp()
        signature = tuple(sorted((name, str(info.get("description", ""))) for name, info in categories.items()))
        changed = self.signature is not None and signature != self.signature
        self.signature = signature
        return changed

    def entry_skill(self, name: str) -> str | None:
        entry = self.full_entries.get(name, {})
        for candidate in (entry.get("skill"), name):
            if candidate and candidate in self.skills:
                return candidate
        return None

    def resolve_name(self, name: str) -> str:
        """Zwraca nazwę pozycji katalogu: dokładną albo wrapper (alias)."""
        if name in self.entries:
            return name
        return self.aliases[name] if self.aliases.get(name) in self.entries else name

    def command_points(self, name: str, entry: dict, words: list[str]) -> int:
        """Zwraca punkty dopasowania słów zapytania do programu: nazwa, `when_to_use`, przeznaczenie, kategoria i opis skilla."""
        n = fold(name)
        fields = {
            "when": fold(" ".join(entry.get("when_to_use") or [])),
            "purpose": fold(entry.get("purpose", "")),
            "category": fold(entry["_category"]),
            "skill": fold(self.skills.get(self.entry_skill(name) or "", {}).get("description", "")),
        }
        points = 0
        for w in words:
            if w == n:
                points += 100
            elif n.startswith(w):
                points += 40
            elif w in n:
                points += 20
            points += (8 * (w in fields["when"]) + 5 * (w in fields["purpose"]) + 5 * (w in fields["category"])
                       + 3 * (w in fields["skill"]))
        if words and all(w in n or any(w in v for v in fields.values()) for w in words):
            points += 15
        return points

    def search(self, query: str, category: str | None, limit: int) -> list[tuple[int, str, str, str, str]]:
        self.refresh()
        words = [w for w in re.split(r"\s+", fold(query)) if w]
        results = []
        for name, entry in self.entries.items():
            if category and category_key(entry["_category"]) != category_key(category):
                continue
            points = self.command_points(name, entry, words)
            if points:
                results.append((points, name, entry["_category"], entry.get("purpose", ""), "command"))
        if not category:
            for name, skill in self.skills.items():
                if name in self.full_entries or name in self.linked_skills or name in self.machine_hidden:
                    continue
                n, description = fold(name), fold(skill["description"])
                points = sum(30 * (w in n) + 4 * (w in description) for w in words)
                if points:
                    results.append((points, name, "skill", skill["description"], "skill"))
        results.sort(key=lambda r: (-r[0], r[1]))
        return results[:limit]


INDEX = Index()


def with_warning(text: str) -> str:
    """Dokleja ostrzeżenie o nieudanej synchronizacji katalogu z nexusem (tryb remote)."""
    return f"{INDEX.warning}\n{text}" if INDEX.warning else text


TOOL_NAMES = {"search": "SearchPrograms", "catalog": "ProgramsCatalog", "describe": "ProgramsDescribe",
              "run": "ProgramsRun", "vm_catalog": "VmCatalog"}


def tool_ref(key: str) -> str:
    """Zwraca nazwę narzędzia do opisów i komunikatów, z jednej tabeli TOOL_NAMES."""
    return f"`{TOOL_NAMES[key]}`"


ArgumentError = core.ArgumentError


def text_argument(arg: dict, name: str, required: bool = False, low: int = 1, high: int = 1000) -> str:
    return core.text_argument(arg, name, required, low, high)


integer_argument = core.integer_argument


def boolean_argument(arg: dict, name: str, default: bool) -> bool:
    return core.boolean_argument(arg, name, default)


def choice_argument(arg: dict, name: str, default: str, allowed: tuple[str, ...]) -> str:
    return core.choice_argument(arg, name, allowed, default, blank_default=False)


def prompt_command(name: str) -> str:
    """Zwraca polecenie ukośnikowe klienta dla promptu skilla: /mcp__Danaco__<nazwa>."""
    return f"/{naming.PREFIX}{name}"


def search_skill_links(results: list[tuple[int, str, str, str, str]]) -> None:
    """Dokłada odnośniki `resource_link` do skilli pozycji wyniku (kolejność wyniku; powtórzenia usuwa rdzeń): `danaco://programs/skill/<nazwa>`
    dla zasobu obsługiwanego przez ten proces, inaczej `file://` pliku SKILL.md."""
    try:
        by_directory = {skill.directory: skill for skill in programs_prompts.skills()}
    except programs_prompts.PromptError:
        by_directory = {}
    prompts_on = programs_prompts.enabled()
    for _, name, _category, _description, kind in results:
        directory = name if kind == "skill" else INDEX.entry_skill(name)
        meta = INDEX.skills.get(directory or "")
        if not meta:
            continue
        skill = by_directory.get(directory)
        uri = programs_prompts.SKILL_PREFIX + skill.name if skill else ""
        if not uri or not mcp_resources.is_registered(uri):
            uri = pathlib.Path(meta["file"]).as_uri()
        description = f"SKILL.md · prompt {prompt_command(skill.name)}" if skill and prompts_on else "SKILL.md"
        core.add_call_link(uri, description, "text/markdown", directory)


def tool_search(arg: dict) -> str:
    query = text_argument(arg, "query", required=True, low=2, high=200)
    limit = integer_argument(arg, "limit", 15, 1, 60)
    kind_filter = choice_argument(arg, "kind", "all", ("all", "programs", "skills"))
    category = text_argument(arg, "category", high=60) or None
    if category and not any(category_key(c) == category_key(category) for c in INDEX.categories):
        raise ArgumentError(f"Kategoria „{category}” nie istnieje. Dostępne kategorie: {', '.join(sorted(INDEX.categories))}.")
    results = INDEX.search(query, category, 60 if kind_filter != "all" else limit)
    if kind_filter != "all":
        results = [r for r in results if (r[4] == "skill") == (kind_filter == "skills")][:limit]
    if not results:
        return with_warning(f"Brak wyników. Należy spróbować synonimu albo przejrzeć katalog narzędziem {tool_ref('catalog')}.")
    lines = [f"Wyników: {len(results)}; opis i skill programu: narzędzie {tool_ref('describe')}."]
    for _, name, category, description, kind in results:
        if kind == "skill":
            lines.append(f"- {name} [skill]: {clip(description, LIST_LIMIT)}")
        else:
            mark = " (+skill)" if INDEX.entry_skill(name) else ""
            if optional_skill(INDEX.entries[name]):
                mark += " [skill opcjonalny]"
            lines.append(f"- {name}{mark} [{category}]: {clip(description, LIST_LIMIT)}")
    search_skill_links(results)
    return deliver(with_warning("\n".join(lines)), "search")


def trim_description(text: str, limit: int) -> str:
    """Opis programu do `limit` znaków: najpierw odpadają sekcje pomocnicze, potem tekst jest ucinany na granicy wiersza."""
    if len(text) <= limit:
        return text
    sections: list[list[str]] = []
    for line in text.splitlines():
        if re.match(r"^[A-ZĄĆĘŁŃÓŚŹŻ][^:\n]{2,40}:", line) or not sections:
            sections.append([line])
        else:
            sections[-1].append(line)
    for prefix in ("Test działania:", "Powiązane programy:", "Pełna instrukcja:", "Wejście i wyjście:"):
        if len("\n".join("\n".join(s) for s in sections)) <= limit:
            break
        sections = [s for s in sections if not s[0].startswith(prefix)]
    joined = "\n".join("\n".join(s) for s in sections)
    if len(joined) <= limit:
        return joined
    cut = joined[:limit]
    return cut[: cut.rfind("\n")] if "\n" in cut[limit // 2:] else cut


def describe_card(name: str, entry: dict) -> str:
    """Karta programu (poziom 3): nagłówek i pełny opis szczegółowy (DESCRIBE_LIMIT > 0 skraca opis; pełny wpis w pliku rejestru)."""
    header = [f"{name} — kategoria {entry['_category']}" + (" [skill opcjonalny]" if optional_skill(entry) else ""),
              f"ścieżka: {entry.get('path', '-')}" + (f" | wersja: {entry['version']}" if entry.get("version") else "")
              + (f" | zweryfikowano: {entry['verified']}" if entry.get("verified") else "")]
    body = str(entry.get("detailed_description") or entry.get("short_description") or entry.get("purpose") or "")
    trimmed = trim_description(body, DESCRIBE_LIMIT) if DESCRIBE_LIMIT > 0 else body
    suffix = f"\n[opis skrócony do {DESCRIBE_LIMIT} znaków; pełny wpis: {entry['_file']}]" if trimmed != body else ""
    return "\n".join(header) + "\n" + trimmed + suffix


def skill_sections(skill: dict, shown: list[str]) -> list[str]:
    """Zwraca treść skilla w granicach wyniku (po uwzględnieniu już pokazanych części) i wykaz materiałów dodatkowych."""
    text = pathlib.Path(skill["file"]).read_text(errors="replace")
    room = max(RESULT_LIMIT - sum(len(p) for p in shown) - SKILL_MARGIN, 1000)
    if len(text) > room:
        cut = text[:room]
        text = (cut[: cut.rfind("\n")] + f"\n\n[… pokazano {room} z {len(text)} znaków skilla; całość: {skill['file']} "
                                         f"(odczytaj plik narzędziem {READ_HINT})]")
    sections = [f"--- SKILL: {skill['file']} ---\n{text}"]
    references = pathlib.Path(skill["file"]).parent / "references"
    if references.is_dir():
        files = sorted(p.name for p in references.iterdir())
        if files:
            sections.append(f"Materiały dodatkowe ({references}): " + ", ".join(files))
    return sections


def describe_prompt_name(directory: str) -> str:
    """Nazwa promptu MCP skilla `directory` (pusta, gdy prompty są wyłączone albo skilla brak w ich wykazie)."""
    if not programs_prompts.enabled():
        return ""
    try:
        return next((s.name for s in programs_prompts.skills() if s.directory == directory), "")
    except programs_prompts.PromptError:
        return ""


def describe_skill_link(skill: dict) -> None:
    """Odnośnik do SKILL.md: zasób `danaco://programs/skill/<nazwa>`, a gdy zasoby są wyłączone — plik skilla."""
    uri = programs_prompts.SKILL_PREFIX + skill["name"]
    prompt = describe_prompt_name(skill["name"])
    description = "SKILL.md w całości" + (f" · prompt {prompt_command(prompt)}" if prompt else "")
    if not mcp_resources.is_registered(uri):
        if not os.path.isfile(skill["file"]):
            return
        uri = pathlib.Path(skill["file"]).as_uri()
    core.add_call_link(uri, description, "text/markdown", skill["name"])


def describe_links(entry: dict | None, skill: dict | None) -> None:
    """Odnośniki wyniku ProgramsDescribe w kolejności: skill, plik programu (tylko gdy istnieje lokalnie), wpis rejestru."""
    if skill:
        describe_skill_link(skill)
    if not entry:
        return
    program = str(entry.get("path") or "")
    if LOCAL and program.startswith("/") and os.path.isfile(program):
        core.add_call_link(pathlib.Path(program).as_uri(), "Plik programu", "application/octet-stream", os.path.basename(program))
    registry = str(entry.get("_file") or "")
    if registry and os.path.isfile(registry):
        core.add_call_link(pathlib.Path(registry).as_uri(), f"Wpis rejestru, kategoria {entry['_category']}", "application/json",
                           os.path.basename(registry))


def tool_describe(arg: dict) -> str:
    INDEX.refresh()
    requested = text_argument(arg, "name", required=True, high=120)
    include_skill = boolean_argument(arg, "include_skill", True)
    name = INDEX.resolve_name(requested)
    entry = INDEX.entries.get(name)
    skill = INDEX.skills.get(INDEX.entry_skill(name) or name) if entry else INDEX.skills.get(requested)
    if skill and (skill["name"] in INDEX.hidden_skills or skill["name"] in INDEX.machine_hidden):
        skill = None
    if not entry and not skill:
        similar = [r[1] for r in INDEX.search(requested, None, 8)]
        return (f"Nie znam „{requested}”. Podobne: {', '.join(similar) or 'brak'}. Należy podać dokładną nazwę z wyniku "
                f"{tool_ref('search')} albo {tool_ref('catalog')}.")
    parts = []
    if name != requested and entry:
        parts.append(f"„{requested}” to wrapper; opisuję „{name}”.")
    if entry:
        if optional_skill(entry):
            parts.append(f"[skill opcjonalny] {name} to proste narzędzie o oczywistym działaniu: przeczytanie opisu "
                         "i skilla nie jest warunkiem użycia programu.")
        parts.append(describe_card(name, entry))
    if skill and include_skill:
        parts.extend(skill_sections(skill, parts))
    describe_links(entry, skill)
    return deliver("\n\n".join(parts), "describe")


def category_line(name: str, category: dict) -> str:
    return f"- {name} ({category['count']}): {clip(category.get('description', ''), GROUP_LIMIT)}".rstrip(": ")


def tool_categories(arg: dict) -> str:
    INDEX.refresh()
    lines = [f"Kategorie katalogu ({len(INDEX.entries)} poleceń, {len(INDEX.skills) - len(INDEX.hidden_skills)} skilli):"]
    lines += [category_line(n, c) for n, c in sorted(INDEX.categories.items(), key=lambda x: -x[1]["count"])]
    return deliver("\n".join(lines), "categories")


def nexus_account() -> str | None:
    """Konto, jako które pracujemy na nexusie (katalog wymiany należy do niego)."""
    return programs_run.nexus_account(LOCAL, SSH, NEXUS, command_env())


def run_outcome(kind: str, message: str, **fields) -> tuple[str, dict]:
    """Wynik ProgramsRun jako para: tekst dla modelu i obiekt `structuredContent` zgodny z RUN_OUTPUT_SCHEMA."""
    data: dict[str, Any] = {"type": kind, "message": message, "exitCode": None, "durationMs": 0, "bytes": 0, "truncated": False,
            "stdoutPath": None, "stderrPath": None, "resultsDir": None, "files": [], "job": None}
    data.update(fields)
    return message, data


@dataclasses.dataclass
class RunJob:
    """Klasa opisuje zadanie ProgramsRun: polecenie, pliki wejściowe, katalogi na nexusie i lokalnie oraz środowisko podprocesów."""

    command: str
    files: list[str]
    timeout: int
    job: str
    job_dir: str
    results_dir: str
    remote: bool
    environment: dict[str, str]
    start: float = dataclasses.field(default_factory=time.time)


def input_files(arg: dict) -> list[str]:
    """Zwraca ścieżki bezwzględne plików wejściowych z pola `files` (najwyżej 100 niepustych napisów)."""
    raw_files = arg.get("files") or []
    if not isinstance(raw_files, list) or not all(isinstance(p, str) and p.strip() for p in raw_files) or len(raw_files) > 100:
        raise ArgumentError("Pole files musi być listą najwyżej 100 niepustych ścieżek.")
    paths = [os.path.abspath(os.path.expanduser(p)) for p in raw_files]
    names = [os.path.basename(p) for p in paths]
    repeated = sorted({n for n in names if names.count(n) > 1})
    if repeated:
        raise ArgumentError("Pliki wejściowe trafiają do jednego katalogu $INPUT_DIR, więc ich nazwy muszą być różne; powtórzone: "
                            + ", ".join(repeated) + ".")
    return paths


def on_nexus(job: RunJob, script: str, limit_s: int) -> subprocess.CompletedProcess[str]:
    """Wykonuje skrypt bash na nexusie (przez ssh w trybie remote, lokalnie w trybie local)."""
    if job.remote:
        return subprocess.run([*SSH, NEXUS, "bash -lc " + shlex.quote(script)], stdin=subprocess.DEVNULL, capture_output=True,
                              text=True, timeout=limit_s, errors="replace", env=job.environment, check=False)
    return subprocess.run(["bash", "-lc", script], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=limit_s,
                          errors="replace", env=job.environment, check=False)


def stage_job(job: RunJob) -> tuple[str, dict] | None:
    """Zakłada katalog zadania i przekazuje pliki wejściowe; wynik błędu ProgramsRun albo None, gdy wszystko się udało."""
    # Umask 077: katalogi konta i zadania zakłada to konto we wspólnym korzeniu (sticky), bez wglądu dla innych kont.
    quoted = shlex.quote(job.job_dir)
    prepared = on_nexus(job, f"umask 077 && mkdir -p {quoted}/input {quoted}/output", 60)
    if prepared.returncode != 0:
        return run_outcome("error", f"Nie można założyć katalogu zadania na {NEXUS}: {prepared.stderr.strip()[-500:]}", job=job.job)
    if not job.files:
        return None
    total = len(job.files)
    many = total > 5  # Powyżej pięciu plików każdy plik jest wysyłany osobno i raportowany.
    if not job.remote:  # Na nexusie wystarczą dowiązania - bez kopiowania dużych plików.
        for index, path in enumerate(job.files, 1):
            os.symlink(path, os.path.join(job.job_dir, "input", os.path.basename(path.rstrip("/"))))
            if many:
                mcp_notify.progress(1, 3, f"1/3 wysyłam pliki ({index}/{total})")
        return None
    for index, batch in enumerate([[path] for path in job.files] if many else [job.files], 1):
        sent = subprocess.run(["rsync", "-a", "-e", " ".join(SSH), *batch, f"{NEXUS}:{job.job_dir}/input/"],
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=job.timeout, env=job.environment,
                              check=False)
        if sent.returncode != 0:
            return run_outcome("error", f"Wysyłanie plików na {NEXUS} nie powiodło się: {sent.stderr.strip()[-800:]}", job=job.job)
        if many:
            mcp_notify.progress(1, 3, f"1/3 wysyłam pliki ({index}/{total})")
    return None


def execute_job(job: RunJob) -> tuple[int, str, str]:
    """Wykonuje polecenie w katalogu wyjściowym zadania; zwraca (kod wyjścia, stdout, stderr), kod 124 przy przekroczeniu czasu."""
    inp, out = f"{shlex.quote(job.job_dir)}/input", f"{shlex.quote(job.job_dir)}/output"
    script = f"cd {out} && export INPUT_DIR={inp} OUTPUT_DIR={out} && timeout {job.timeout} bash -c {shlex.quote(job.command)}"
    try:
        result = on_nexus(job, script, job.timeout + 120)
    except subprocess.TimeoutExpired:
        return 124, "", f"przekroczono limit {job.timeout} s"
    except OSError as error:
        return 127, "", f"nie można uruchomić polecenia: {error}"
    return result.returncode, result.stdout, result.stderr


def fetch_results(job: RunJob) -> str:
    """Pobiera zawartość $OUTPUT_DIR do katalogu wyników; zwraca opis błędu albo pusty napis."""
    try:
        os.makedirs(job.results_dir, exist_ok=True)
        if job.remote:
            fetched = subprocess.run(["rsync", "-a", "-e", " ".join(SSH), f"{NEXUS}:{job.job_dir}/output/", job.results_dir + "/"],
                                     stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=max(600, job.timeout),
                                     env=job.environment, check=False)
        else:
            fetched = subprocess.run(["cp", "-a", f"{job.job_dir}/output/.", job.results_dir + "/"], stdin=subprocess.DEVNULL,
                                     capture_output=True, text=True, env=job.environment, check=False)
    except (OSError, subprocess.TimeoutExpired) as error:
        return f"{error.__class__.__name__}: {error}"[-500:]
    return fetched.stderr.strip()[-500:] if fetched.returncode != 0 else ""


def _run_kind(code: int, fetch_error: str) -> str:
    """Zwraca rodzaj wyniku ProgramsRun: `timeout` (kod 124), `success` (kod 0 i pobrane wyniki) albo `error`."""
    if code == 124:
        return "timeout"
    return "success" if code == 0 and not fetch_error else "error"


def run_report(job: RunJob, code: int, stdout: str, stderr: str, fetch_error: str) -> tuple[str, dict]:
    """Buduje odpowiedź ProgramsRun: tekst (stdout, stderr, wykaz plików) i obiekt `structuredContent`."""
    stdout_path = save_output(job.results_dir, "output-stdout.txt", stdout)
    stderr_path = save_output(job.results_dir, "output-stderr.txt", stderr)
    fetched_files = sorted(p for p in pathlib.Path(job.results_dir).rglob("*") if p.is_file())
    size = sum(p.stat().st_size for p in fetched_files)
    where = "zdalnie" if job.remote else "lokalnie"
    parts = [f"Zadanie {job.job} na {NEXUS} ({where}): kod wyjścia {code}, czas {time.time() - job.start:.1f} s."]
    parts += [f"--- {label} ---\n" + truncate(text, path)
              for label, text, path in (("stdout", stdout, stdout_path), ("stderr", stderr, stderr_path)) if text.strip()]
    if fetch_error:
        parts.append(f"UWAGA: pobieranie wyników nie powiodło się ({fetch_error}); katalog zadania zostaje na {NEXUS}: {job.job_dir}")
    parts.append(f"Wyniki: {len(fetched_files)} plików, {size / 1e6:.1f} MB w {job.results_dir}" +
                 ("".join(f"\n- {p}" for p in fetched_files[:MAX_RESULT_FILES])) +
                 ("\n- …" if len(fetched_files) > MAX_RESULT_FILES else ""))
    kind = _run_kind(code, fetch_error)
    listed = [str(p) for p in fetched_files[:MAX_RESULT_FILES]]
    extras: dict[str, Any] = {"links": programs_run.result_links(stdout_path, stderr_path, listed)}
    preview_files = programs_run.preview_entries(job.results_dir, listed)
    if preview_files:
        extras["log_extra"] = {"preview": preview_files}
    if kind == "success" and core.setting("PROGRAMS", "RUN_PREVIEW_IMAGES", default=False, kind="bool") is True:
        image = programs_run.preview_image_block(listed, int(core.setting("FILES", "READ_IMAGE_MAX_BYTES", default=3_500_000, kind="int")))
        if image:
            extras["content_blocks"] = [image]
    return run_outcome(kind, deliver("\n\n".join(parts), "run"), exitCode=code, durationMs=int((time.time() - job.start) * 1000),
                       bytes=size, truncated=bool(stdout_path or stderr_path), stdoutPath=stdout_path or None,
                       stderrPath=stderr_path or None, resultsDir=job.results_dir, files=listed, job=job.job, **extras)


def emit_run_preview(job: RunJob, state: str, summary: str, **extra: Any) -> None:
    """Zdarzenie panelu procesów podglądu operatora dla ProgramsRun: cel to polecenie, `job` to identyfikator zadania nexusa."""
    preview.emit("process", "ProgramsRun", state=state, target=clip(job.command, PREVIEW_TARGET_CHARS), summary=summary, job=job.job,
                 elapsed_s=round(time.time() - job.start, 1), **extra)


def tool_run(arg: dict) -> tuple[str, dict]:
    command = text_argument(arg, "command", required=True, high=20000)
    INDEX.refresh()
    outside = ASSIGNMENT.outside_assignment(command, {n: e["_category"] for n, e in INDEX.full_entries.items()}, INDEX.aliases)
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
    emit_run_preview(job, "running", f"wykonanie na {NEXUS}")
    try:
        return finish_job(job, keep_job)
    except Exception as error:
        emit_run_preview(job, "error", f"przerwano: {error.__class__.__name__}; katalog zadania: {job.job_dir}"[:300])
        raise


def protected_paths(files: list[str], results_dir: str) -> str:
    """Pierwsze pole odrzucone przez politykę ścieżek (`mcp_guard`): plik wejściowy (odczyt) albo katalog wyników (zapis); pusty napis,
    gdy wszystkie ścieżki są dozwolone."""
    for path in files:
        try:
            mcp_guard.check_path("read", path, tool=TOOL_NAMES["run"])
        except mcp_guard.PolicyDenied:
            return f"files: {os.path.basename(path.rstrip('/')) or path}"
    if results_dir:
        try:
            mcp_guard.check_path("write", os.path.abspath(os.path.expanduser(results_dir)), tool=TOOL_NAMES["run"])
        except mcp_guard.PolicyDenied:
            return "results_dir"
    return ""


def finish_job(job: RunJob, keep_job: bool) -> tuple[str, dict]:
    """Wykonuje zadanie, pobiera wyniki, sprząta katalog zadania i zgłasza końcowe zdarzenie podglądu (`ok` albo `error`)."""
    begin = time.monotonic()
    with mcp_notify.ticker(lambda: "2/3 wykonuję na danaco-nexus · " + time.strftime("%H:%M:%S", time.gmtime(time.monotonic() - begin)),
                           total=3):
        code, stdout, stderr = execute_job(job)
    fetch_error = fetch_results(job)
    fetched = [p for p in pathlib.Path(job.results_dir).rglob("*") if p.is_file()]
    mcp_notify.progress(3, 3, f"3/3 pobieram wyniki ({len(fetched)} plików, {sum(p.stat().st_size for p in fetched) / 1e6:.1f} MB)")
    if not keep_job and not fetch_error:
        on_nexus(job, f"/usr/bin/rm -rf -- {shlex.quote(job.job_dir)}", 300)  # Polecenie /usr/bin/rm sprząta katalog z pominięciem kosza.
    report = run_report(job, code, stdout, stderr, fetch_error)
    succeeded = report[1]["type"] == "success"
    emit_run_preview(job, "ok" if succeeded else "error", f"kod wyjścia {code}" + (f"; {fetch_error}" if fetch_error else ""),
                     exit_code=code, tail=programs_run.tail_lines(stdout, stderr))
    return report


SUBCATEGORIES_FILE = pathlib.Path(__file__).resolve().with_name("subcategories.json")


def load_subcategories() -> dict[str, list[dict]]:
    """Zwraca podkategorie katalogu: klucz kategorii przypisany do listy {key, tool, description, programs}; brak pliku oznacza kategorie bez podziału."""
    path = config.raw("DANACO_CODE_MCP_PROGRAMS_SUBCATEGORIES_FILE") or str(SUBCATEGORIES_FILE)  # Inny plik służy testom.
    try:
        data = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {category_key(key): list(value) for key, value in data.items() if isinstance(value, list)} if isinstance(data, dict) else {}


def program_line(name: str, entry: dict) -> str:
    return (f"- {name}{' [skill opcjonalny]' if optional_skill(entry) else ''}: "
            f"{clip(entry.get('short_description') or entry.get('purpose', ''), LIST_LIMIT)}")


def tool_list(arg: dict) -> str:
    """Wykaz kategorii: przy podziale na podkategorie (bez pola `subcategory`) wykaz podkategorii, z polem — programy podkategorii;
    programy kategorii spoza podkategorii są dołączane do wykazu podkategorii, aby żaden program nie został pominięty."""
    INDEX.refresh()
    requested = str(arg.get("category", ""))
    key = category_key(requested)
    entries = sorted((n, e) for n, e in INDEX.entries.items() if category_key(e["_category"]) == key)
    if not entries:
        raise ArgumentError(f"Kategoria „{requested}” nie istnieje. Dostępne kategorie: {', '.join(sorted(INDEX.categories))}.")
    subcategories = load_subcategories().get(key, [])
    present = {name for name, _ in entries}
    covered = {program for item in subcategories for program in item.get("programs", [])}
    rest = [(n, e) for n, e in entries if n not in covered]
    wanted = str(arg.get("subcategory") or "")
    describe = (f"opis i skill programu: narzędzie {tool_ref('describe')} (obowiązkowe przed użyciem, poza programami oznaczonymi "
                "„[skill opcjonalny]”).")
    if subcategories and not wanted:
        visible = [item for item in subcategories if present & set(item.get("programs", []))]
        count = len(visible)
        noun = ("podkategoria" if count == 1 else "podkategorie" if count % 10 in (2, 3, 4) and count % 100 not in (12, 13, 14)
                else "podkategorii")
        lines = [f"Kategoria {requested}: {count} {noun}. Wywołanie podkategorii zwraca jej programy z opisami."]
        lines += [f"- {item['tool']}: {item['description']}" for item in visible]
        if rest:
            lines += ["", f"Programy spoza podkategorii ({len(rest)}); {describe}"] + [program_line(n, e) for n, e in rest]
        return deliver("\n".join(lines), f"list-{key}")
    if wanted:
        item = next((item for item in subcategories if wanted in (item.get("key"), item.get("tool"))), None)
        if item is None:
            raise ArgumentError(f"Podkategoria „{wanted}” nie istnieje w kategorii {requested}.")
        names = set(item.get("programs", []))
        chosen = [(n, e) for n, e in entries if n in names]
        header = f"Podkategoria {item['tool']} ({len(chosen)}); {describe}"
        return deliver("\n".join([header] + [program_line(n, e) for n, e in chosen]), f"list-{key}-{item.get('key', '')}")
    header = f"Kategoria {requested} ({len(entries)}); {describe}"
    return deliver("\n".join([header] + [program_line(n, e) for n, e in entries]), f"list-{key}")


def schema(properties: dict, required: list[str] | None = None) -> dict:
    """Buduje schemat wejścia narzędzia: jeden płaski obiekt bez pól spoza `properties`."""
    return core.schema(properties, required, required_first=False)


def catalog_link(uri: str, fallback: pathlib.Path | str, description: str, name: str) -> None:
    """Dodaje odnośnik wyniku ProgramsCatalog: adres `danaco://` zasobu obsługiwanego w tym procesie, inaczej plik (`file://`)."""
    target = uri if mcp_resources.is_registered(uri) else str(fallback)
    if target.startswith(("danaco://", "/")):
        core.add_call_link(target, description, "text/markdown" if target.startswith("danaco://") or target.endswith(".md") else "application/json",
                           name)


def catalog_skill_links(category: str) -> None:
    """Dodaje odnośniki do skilli programów kategorii (jeden na skill, w kolejności nazw programów); bez podłączonego źródła promptów nie dodaje żadnego."""
    key = category_key(category)
    try:
        by_directory = {skill.directory: skill for skill in programs_prompts.skills()}
    except programs_prompts.PromptError:
        return
    seen: set[str] = set()
    for name, entry in sorted(INDEX.entries.items()):
        if category_key(entry["_category"]) != key:
            continue
        skill = by_directory.get(INDEX.entry_skill(name) or "")
        if skill is None or skill.name in seen:
            continue
        seen.add(skill.name)
        catalog_link(programs_prompts.SKILL_PREFIX + skill.name, skill.file, skill.description, skill.name)


def tool_catalog(arg: dict) -> str:
    """Bez `category` zwraca wykaz kategorii, z `category` programy tej kategorii; po tekście dodaje odnośniki do zasobu katalogu i skilli."""
    category = text_argument(arg, "category", high=60)
    text = tool_list({"category": category}) if category else tool_categories({})
    catalog_link(programs_prompts.CATALOG_URI, catalog_path(CATEGORIES_FILE), "kategorie i programy przydziału (etap 1+2)", "katalog")
    if category:
        catalog_skill_links(category)
    return text


def category_aliases() -> dict[str, str]:
    """Tabela członów nazw kategorii (taksonomia nazw, sekcja „Kategorie programów”): klucz kategorii na człon po „Programs”; brak pliku daje pustą tabelę."""
    try:
        data = json.loads(CATEGORY_NAMES_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {category_key(key): str(value) for key, value in data.items()} if isinstance(data, dict) else {}


def category_tool_name(category: str) -> str:
    """Zwraca nazwę narzędzia „otwórz kategorię” po zbudowaniu: Programs + człon z tabeli aliasów albo PascalCase klucza kategorii."""
    key = category_key(category)
    member = category_aliases().get(key) or " ".join(part for part in re.split(r"[^a-z0-9]+", key) if part)
    return naming.build_name(f"Programs {member}")


def category_handler(category: str):
    """Tworzy obsługę narzędzia kategorii: bez `query` zwraca wykaz programów kategorii, z `query` wyszukuje w jej obrębie."""
    def handler(arg: dict) -> str:
        query = text_argument(arg, "query", low=2, high=200)
        if query:
            return tool_search({"query": query, "category": category, "limit": CATEGORY_QUERY_LIMIT})
        return tool_list({"category": category, "subcategory": text_argument(arg, "subcategory", high=120)})
    handler.__name__ = f"tool_category_{category_key(category)}"
    return handler


def category_text(category: str, info: dict) -> str:
    """Opis narzędzia kategorii w układzie kontraktu opisów: pierwszy wiersz to pierwsze zdanie opisu kategorii z categories.json
    (najwyżej CATEGORY_TEXT_LIMIT znaków), dalej `# Instrukcje` i zdanie „NIE …”."""
    description = " ".join(str(info.get("description", "")).split())
    first = re.split(r"(?<=[.!?])\s", description, maxsplit=1)[0]
    summary = clip(first, CATEGORY_TEXT_LIMIT) or f"Programy kategorii {category}."
    refs = {key: tool_ref(key) for key in TOOL_NAMES}
    return (f"{summary}\n\n# Instrukcje\n"
            "- Bez pola `query` zwraca wszystkie programy kategorii z oznaczeniem „[skill opcjonalny]” i jednym zdaniem przeznaczenia; "
            f"pole `query` zawęża wykaz do programów pasujących do słów kluczowych.\n- Przed użyciem programu należy odczytać jego kartę "
            f"narzędziem {refs['describe']}.\n\nNIE należy używać do szukania w całym katalogu; służy do tego {refs['search']}.")


SEARCH_TEXT = """Wyszukuje programy i skille katalogu Danaco według zadania, tematu albo nazwy; obejmuje wyłącznie programy z przydziału profilu.

# Instrukcje
- query zawiera zadanie, temat albo nazwę po polsku lub angielsku: „usuń tło ze zdjęcia”, „kodowanie av1”, „audyt wcag”.
- Wynik to lista do `limit` pozycji od najlepiej dopasowanej: nazwa, kategoria, oznaczenie „[skill opcjonalny]” i jedno zdanie przeznaczenia.
- `category` zawęża wyszukiwanie do jednej kategorii, `kind` do programów albo skilli.
- Przed użyciem znalezionego programu należy odczytać jego kartę narzędziem {describe}.

NIE należy używać, gdy nazwa programu jest znana; służy do tego {describe}. Przegląd całej kategorii zwraca {catalog} z `category`.

Przykłady: query „ocr pdf”; query „wideo av1”, kind „programs”; query „ikony”, category „graphics”."""

CATALOG_TEXT = """Przegląda katalog programów Danaco: bez `category` zwraca wykaz kategorii, z `category` wszystkie programy tej kategorii.

# Instrukcje
- Wykaz kategorii zawiera nazwę, liczbę programów i opis każdej kategorii z przydziału profilu.
- Wykaz programów kategorii zawiera nazwę programu, oznaczenie „[skill opcjonalny]” i jedno zdanie przeznaczenia.
- Należy użyć przed wyborem programu w nieznanej dziedzinie oraz przed uznaniem, że programu brak.
- Wykaz dłuższy niż granica wyniku trafia do pliku, a wynik zawiera jego ścieżkę.

NIE należy używać do wyszukiwania programu według zadania; służy do tego {search}.

Przykłady: bez argumentów (wykaz kategorii); category „video”."""

DESCRIBE_TEXT = """Zwraca kartę programu katalogu Danaco i jego skill: ścieżkę, wersję, opis szczegółowy oraz SKILL.md z przykładami i pułapkami.

# Instrukcje
- Odczyt karty ze skillem jest obowiązkowy przed pierwszym użyciem programu w sesji, w `Bash` i w {run}; bez niego hook blokuje polecenie.
- Programy oznaczone „[skill opcjonalny]” nie wymagają karty.
- Skill wspólny kilku programów wystarczy odczytać raz; dla kolejnych programów z tym skillem `include_skill` wynosi false.
- Nazwa wrappera jest rozwijana do programu docelowego, co wynik zaznacza.
- Nazwa samego skilla, także skilla maszyny, zwraca ten skill.
- Treść dłuższa niż granica wyniku trafia do pliku, a wynik zawiera ścieżkę do odczytu narzędziem `Read`.

NIE należy używać do szukania programu; służy do tego {search}.

Przykłady: name „ffmpeg9”; name „rg”, include_skill false."""

RUN_TEXT = """Wykonuje polecenie bash z programami katalogu Danaco na danaco-nexus; z danaco-kvm-gra2 przesyła pliki wejściowe na danaco-nexus i zwraca wyniki.

# Instrukcje
- Pliki z `files` trafiają do $INPUT_DIR, polecenie wykonuje się w $OUTPUT_DIR, a zawartość $OUTPUT_DIR wraca do `results_dir`.
- Narzędzie obsługuje programy katalogu, także obliczenia długie i ciężkie: render, kodowanie, OCR, modele; wywołanie dłuższe niż 3 s działa dalej w tle jako zadanie job-N, a wynik zwraca Jobs.
- Przed użyciem każdego programu z polecenia należy odczytać jego kartę narzędziem {describe}.
- Wynik zawiera kod wyjścia, czas, stdout i stderr skrócone do granicy wyniku oraz wykaz pobranych plików; pełne wyjście leży w plikach output-stdout.txt i output-stderr.txt w `results_dir`.
- Polecenie z programem spoza przydziału profilu, brak pliku z `files` albo ścieżka chroniona w `files` lub `results_dir` kończy wywołanie komunikatem błędu bez uruchomienia polecenia.

NIE należy używać do zwykłych poleceń systemu sesji (ls, git, edycja plików); służy do tego `Bash`. NIE należy wysyłać programów spoza przydziału profilu; narzędzie je odrzuca.

Przykład: command „ffmpeg9 -i "$INPUT_DIR/film.mov" -c:v libsvtav1 film.mkv”, files [„/ścieżka/film.mov”]."""

READ_ONLY = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}
RUN_ANNOTATIONS = {"readOnlyHint": False, "destructiveHint": True, "idempotentHint": False, "openWorldHint": True}
RUN_OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "type": {"type": "string", "enum": ["success", "timeout", "blocked", "error"]},
        "message": {"type": "string"},
        "exitCode": {"type": ["integer", "null"]},
        "durationMs": {"type": "integer"},
        "bytes": {"type": "integer"},
        "truncated": {"type": "boolean"},
        "stdoutPath": {"type": ["string", "null"]},
        "stderrPath": {"type": ["string", "null"]},
        "resultsDir": {"type": ["string", "null"]},
        "files": {"type": "array", "items": {"type": "string"}},
        "job": {"type": ["string", "null"]},
    },
    "required": ["type", "message", "durationMs", "truncated"],
}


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
        TOOL_NAMES["run"]: (tool_run, "Uruchomienie programów na danaco-nexus", RUN_TEXT.format(**refs), schema({
            "command": {"type": "string", "minLength": 1, "maxLength": 20000,
                        "description": "Polecenie bash wykonywane w $OUTPUT_DIR; pliki wejściowe leżą w $INPUT_DIR. "
                                       "Domyślnie brak (wymagany).",
                        "examples": ["ffmpeg9 -i \"$INPUT_DIR/film.mov\" -c:v libsvtav1 film.mkv"]},
            "files": {"type": "array", "maxItems": 100, "items": {"type": "string", "minLength": 1},
                      "description": "Pliki lub katalogi wysyłane do $INPUT_DIR. Domyślnie brak plików."},
            "results_dir": {"type": "string", "maxLength": 4096,
                            "description": "Katalog, do którego wraca zawartość $OUTPUT_DIR. Domyślnie "
                                           "nexus-results/<nazwa job> w katalogu roboczym."},
            "timeout_s": {"type": "integer", "minimum": 10, "maximum": 86400, "default": 3600,
                          "description": "Timeout polecenia w sekundach. Domyślnie 3600."},
            "keep_job": {"type": "boolean", "default": False,
                         "description": "Zostawia katalog job na danaco-nexus po pobraniu wyników. Domyślnie false."}},
            ["command"]), RUN_ANNOTATIONS, RUN_OUTPUT_SCHEMA),
    }
    query_field = {"query": {"type": "string", "minLength": 2, "maxLength": 200,
                             "description": "Słowa kluczowe zawężające wykaz do programów tej kategorii. Domyślnie brak; "
                                            "wtedy narzędzie zwraca wszystkie programy kategorii."},
                   "subcategory": {"type": "string", "maxLength": 120,
                                   "description": "Podkategoria (klucz albo nazwa Danaco<Kategoria><Podkategoria>); zwraca jej programy. "
                                                  "Domyślnie brak; kategoria z podziałem zwraca wtedy wykaz podkategorii."}}
    for category in categories:
        name = category_tool_name(category)
        if name in definitions:  # Kategoria nie może przesłonić narzędzia wspólnego.
            continue
        definitions[name] = (category_handler(category), f"Kategoria {category}",
                             category_text(category, INDEX.categories[category]), schema(query_field), READ_ONLY, None)
    return definitions


def instructions() -> str:
    """Zasady programu: intro (3 poziomy, bramka skilla) i zasada przydziału; kategorie są osobnymi narzędziami."""
    INDEX.refresh(wait=False)
    lines = [INSTRUCTIONS_INTRO.format(**{key: tool_ref(key) for key in TOOL_NAMES})]
    if ASSIGNMENT.error:
        lines += ["", f"UWAGA: przydział programów tego profilu jest nieczytelny ({ASSIGNMENT.error}), więc katalog jest pusty."]
    elif ASSIGNMENT.restricts:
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
        global ASSIGNMENT, ASSIGNMENT_STAT
        if not reload_enabled() or not assignment.changed_since(ASSIGNMENT_STAT):  # Warunek działa także przy wywołaniu z agregatu.
            return False
        with INDEX_LOCK:
            ASSIGNMENT_STAT = assignment.signature()
            ASSIGNMENT = assignment.from_environment()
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
