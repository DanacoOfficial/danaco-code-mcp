# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/programs/src/danaco_programs/programs_index.py
# Responsibility:   Indeks katalogu programów Danaco: synchronizacja kopii katalogu z hosta programów, odczyt rejestru, aliasów i skilli oraz wyszukiwanie.
# Dependencies:     services/programs/src/danaco_programs/programs_settings.py, services/programs/src/danaco_programs/machines.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Indeks katalogu programów Danaco dla programu Programs.

W trybie `remote` kopia katalogu powstaje poleceniem rsync z hosta programów w wątku tła, a w trybie `local` indeks czyta katalog
bezpośrednio. Obiekt `INDEX` przechowuje wpisy rejestru, kategorie, aliasy i skille objęte przydziałem programów profilu."""
from __future__ import annotations

import json
import pathlib
import re
import subprocess
import threading
import time
from typing import Any

from danaco_core.assignment import category_key, fold
from danaco_programs import machines
from danaco_programs import programs_settings as settings
from danaco_programs.programs_settings import (ALIASES_FILE, CATALOG, CATEGORIES_FILE, INDEX_LOCK, LOCAL, NEXUS, NEXUS_CATALOG, REGISTRY_DIR,
                                               SKILLS_DIR, SSH, VMS_FILE, catalog_path, command_env)

SYNC_INTERVAL_S = 600  # Stała określa odstęp odświeżeń katalogu po udanej synchronizacji.
SYNC_RETRY_S = 180  # Odstęp ponowienia po nieudanej synchronizacji (niedostępny host programów nie może blokować kolejnych żądań).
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
    """Tryb remote: kopia katalogu z hosta programów; zwraca ostrzeżenie o nieudanej próbie (puste, gdy kopia jest aktualna)."""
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
    """Funkcja zwraca pola nagłówka YAML (`---`) pliku SKILL.md jako słownik napisów; brak nagłówka albo pliku daje pusty słownik."""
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
            if not settings.ASSIGNMENT.allows(name, category):
                continue
            entries[name] = entry
            categories.setdefault(category, {"description": "", "count": 0})["count"] += 1
    return full_entries, entries, categories


def add_category_descriptions(categories: dict[str, dict]) -> None:
    """Dopisuje opisy kategorii z categories.json; przy przydziale tylko do kategorii, które mają programy."""
    try:
        for name, description in json.loads(catalog_path(CATEGORIES_FILE).read_text()).items():
            if settings.ASSIGNMENT.restricts and name not in categories:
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
    """Klasa przechowuje indeks katalogu: wpisy rejestru, aliasy, skille i kategorie objête przydziałem oraz znacznik czasu wczytania."""

    def __init__(self):
        """Konstruktor tworzy pusty indeks; wpisy wczytuje pierwsze wywołanie `refresh`."""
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
        """Funkcja zwraca najnowszy czas modyfikacji plików rejestru, skilli, aliasów i kategorii kopii katalogu."""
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
        """Funkcja odświeża indeks, a zmiana kategorii wywołuje `on_change`.

        Synchronizacja katalogu (remote) działa w tle; `wait` (obsługa narzędzia) czeka na pierwszą synchronizację tylko przy pustej
        kopii, a tools/list i instrukcje przekazują wait=False."""
        thread = ensure_sync()
        if wait and thread is not None and not self.full_entries:
            thread.join(SYNC_COLD_WAIT_S)
        with INDEX_LOCK:
            changed = self._refresh()
        if changed and notify and self.on_change is not None:
            self.on_change()

    def _refresh(self) -> bool:
        """Funkcja wczytuje indeks ponownie, gdy kopia katalogu jest nowsza, i zwraca prawdę po zmianie kategorii."""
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
        """Funkcja zwraca katalog skilla programu (pole `skill` wpisu albo nazwa programu) albo None, gdy skilla nie ma."""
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
        """Funkcja zwraca najwyżej `limit` pozycji (punkty, nazwa, kategoria, opis, rodzaj) od najlepiej dopasowanej do zapytania."""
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

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
