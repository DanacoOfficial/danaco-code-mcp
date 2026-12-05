# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/tasks/src/danaco_tasks/store.py
# Responsibility:   Magazyn zadań sesji programu Tasks serwera Danaco (biblioteka standardowa, bez rdzenia).
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Magazyn zadań sesji programu Tasks serwera Danaco (biblioteka standardowa, bez rdzenia).

Stan sesji to jeden plik JSON zmieniany w sekcji krytycznej (flock) na świeżo wczytanym stanie, zapis atomowy. Odczyt nie blokuje;
plik z niepoprawnym JSON jest odkładany na bok tylko w sekcji krytycznej. Cykle `blockedBy` są wykrywane po każdej zmianie.
NativeMirror odtwarza zadania w układzie katalogu zadań Code CLI.
"""
from __future__ import annotations

import calendar
import contextlib
import fcntl
import hashlib
import itertools
import json
import os
import re
import secrets
import sys
import time
from collections.abc import Callable
from typing import Any, TypedDict, Unpack

sys.dont_write_bytecode = True

STATUSES = ("pending", "in_progress", "completed", "blocked", "cancelled")
OPEN = ("pending", "in_progress", "blocked")
RESOLVED = ("completed", "cancelled")
PRIORITIES = ("low", "normal", "high", "urgent")
PRIORITY_RANK = {"urgent": 0, "high": 1, "normal": 2, "low": 3}
SCHEMA_VERSION = 1
SUBJECT_MAX = 300
DESCRIPTION_MAX = 20000
SHORT_MAX = 400
TAGS_MAX = 20
TAG_RE = re.compile(r"^[\w.:/#+@-]{1,40}$")
ID_RE = re.compile(r"^\d{1,9}$")
REF_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_.-]{0,30}$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?Z?)?$")
METADATA_MAX_CHARS = 8192
ASSIGNEE_MAX = 80
DONE_SUMMARY_MAX = 300
#: Stała zawiera nazwę pola wykonawcy w interfejsie wbudowanego TaskUpdate. Słownik Danaco zakazuje tego terminu; wyjątek wynika z wymogu
#: zgodności nazw pól z narzędziami wbudowanymi. Nazwa występuje w kodzie tylko tutaj.
ASSIGNEE = "owner"
#: Słownik zawiera wartości domyślne ustawień obszaru zadań i jest jednym źródłem dla serwera i akcji config raportu.
SETTING_DEFAULTS = {"MAX": 500, "HISTORY_KEEP": 50, "LIST_DONE_DAYS": 7, "LIST_FORMAT": "compact", "AUTO_UNBLOCK": True,
                    "BOARD_SYNC": True, "DEDUPE": False, "NATIVE_SYNC": True}
CREATE_KEYS = ("ref", "subject", "description", "activeForm", "status", "priority", "tags", "blockedBy", "blocks", ASSIGNEE,
               "metadata", "done_when", "due", "estimate_min", "parent_id", "progress")
UPDATE_KEYS = ("subject", "description", "activeForm", "status", "priority", "tags", "add_tags", "remove_tags", "addBlockedBy",
               "removeBlockedBy", "addBlocks", "removeBlocks", ASSIGNEE, "metadata", "done_when", "due", "estimate_min", "parent_id",
               "done_summary", "comment", "progress")
SINGLE_ONLY = ("subject", "description")


class StoreError(Exception):
    """Wyjątek opisuje błąd magazynu: kod zgodny z `mcp_core.ERROR_CODES`, komunikat (pełne zdanie) i podpowiedź."""

    def __init__(self, code: str, message: str, hint: str = ""):
        super().__init__(message)
        self.code, self.message, self.hint = code, message, hint


def _io_code(error: OSError) -> str:
    """Zwraca kod z listy rdzenia dla błędu odczytu albo zapisu pliku stanu: brak uprawnień albo brak pliku."""
    return "permission" if isinstance(error, PermissionError) else "not_found"


def iso(timestamp: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(timestamp))


def sha8(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:8]


def clean_text(value: Any, name: str, high: int, required: bool = False) -> str:
    if value is None:
        if required:
            raise StoreError("invalid_argument", f"Pole {name} jest wymagane.")
        return ""
    if not isinstance(value, str):
        raise StoreError("invalid_argument", f"Pole {name} musi być napisem.")
    text = value.strip()
    if required and not text:
        raise StoreError("invalid_argument", f"Pole {name} nie może być puste.")
    if len(text) > high:
        raise StoreError("invalid_argument", f"Pole {name} może mieć najwyżej {high} znaków; podano {len(text)}.")
    return text


def clean_choice(value: Any, name: str, allowed: tuple, extra: tuple = ()) -> str:
    if value not in allowed and value not in extra:
        raise StoreError("invalid_argument", f"Pole {name} przyjmuje wyłącznie wartości: {', '.join(allowed + extra)}; podano {value!r}.")
    return value


def clean_assignee(value: Any) -> str:
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise StoreError("invalid_argument", f"Pole {ASSIGNEE} musi być napisem albo numerem agenta.")
    return clean_text(str(value), ASSIGNEE, ASSIGNEE_MAX)


def clean_tags(value: Any, name: str = "tags") -> list[str]:
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise StoreError("invalid_argument", f"Pole {name} musi być listą napisów.")
    tags: list[str] = []
    for item in value:
        tag = item.strip()
        if not TAG_RE.match(tag):
            raise StoreError("invalid_argument", f"Tag {tag!r} jest niepoprawny: dozwolone litery, cyfry i . : / # + @ - (do 40 znaków).")
        if tag not in tags:
            tags.append(tag)
    if len(tags) > TAGS_MAX:
        raise StoreError("invalid_argument", f"Zadanie może mieć najwyżej {TAGS_MAX} tagów.")
    return tags


def clean_id_list(value: Any, name: str, allow_refs: bool = False) -> list[str]:
    if not isinstance(value, list):
        raise StoreError("invalid_argument", f"Pole {name} musi być listą identyfikatorów zadań.")
    result: list[str] = []
    for item in value:
        text = str(item).strip().lstrip("#") if isinstance(item, (str, int)) and not isinstance(item, bool) else ""
        if not (ID_RE.match(text) or (allow_refs and REF_RE.match(text))):
            raise StoreError("invalid_argument", f"Identyfikator {item!r} w polu {name} jest niepoprawny; oczekiwany numer zadania"
                             + (" albo ref z tego wsadu." if allow_refs else "."))
        if text not in result:
            result.append(text)
    return result


def clean_metadata(value: Any) -> dict:
    if not isinstance(value, dict):
        raise StoreError("invalid_argument", "Pole metadata musi być obiektem.")
    if len(json.dumps(value, ensure_ascii=False)) > METADATA_MAX_CHARS:
        raise StoreError("invalid_argument", f"Pole metadata może mieć najwyżej {METADATA_MAX_CHARS} znaków po serializacji.")
    return value


def clean_due(value: Any) -> str:
    text = clean_text(value, "due", 40)
    if text and not DATE_RE.match(text):
        raise StoreError("invalid_argument", "Pole due musi mieć postać RRRR-MM-DD albo RRRR-MM-DDTGG:MM[:SS][Z].")
    return text


def clean_estimate(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 100000:
        raise StoreError("invalid_argument", "Pole estimate_min musi być liczbą całkowitą minut od 0 do 100000.")
    return value


def clean_progress(value: Any) -> int:
    """Zwraca postęp zadania w procentach jako liczbę całkowitą 0–100 (napis z samymi cyframi jest akceptowany jak w rdzeniu)."""
    if isinstance(value, str) and value.strip().isdigit():
        value = int(value.strip())
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 100:
        raise StoreError("invalid_argument", "Pole progress musi być liczbą całkowitą od 0 do 100.")
    return value


def clean_parent(value: Any) -> str:
    text = str(value).strip().lstrip("#") if isinstance(value, (str, int)) and not isinstance(value, bool) else ""
    if text and not (ID_RE.match(text) or REF_RE.match(text)):
        raise StoreError("invalid_argument", "Pole parent_id musi być numerem zadania.")
    return text


def normalize(spec: dict, keys: tuple, creating: bool) -> dict:
    """Pola zadania po walidacji; nieznane klucze są błędem. Pola puste (`None`) są pomijane."""
    if not isinstance(spec, dict):
        raise StoreError("invalid_argument", "Zadanie musi być obiektem.")
    unknown = sorted(set(spec) - set(keys))
    if unknown:
        raise StoreError("invalid_argument", f"Pola {', '.join(unknown)} nie należą do zadania. Dozwolone: {', '.join(keys)}.")
    out: dict = {}
    for key, value in spec.items():
        if value is None:
            continue
        out[key] = _normalize_field(key, value, creating)
    if creating and not out.get("subject"):
        raise StoreError("invalid_argument", "Pole subject jest wymagane.")
    return out


def _clean_ref(value: Any, key: str) -> str:
    text = clean_text(value, key, SHORT_MAX)
    if text and not REF_RE.match(text):
        raise StoreError("invalid_argument", "Pole ref musi zaczynać się literą (litery, cyfry, _ . -, do 31 znaków).")
    return text


#: Słownik zawiera walidatory pól niezależne od trybu (tworzenie albo zmiana) i przypisuje kluczowi funkcję (wartość, nazwa pola).
FIELD_CLEANERS: dict[str, Callable[[Any, str], Any]] = {
    "subject": lambda value, key: clean_text(value, key, SUBJECT_MAX, required=True),
    "description": lambda value, key: clean_text(value, key, DESCRIPTION_MAX),
    "activeForm": lambda value, key: clean_text(value, key, SHORT_MAX),
    "done_when": lambda value, key: clean_text(value, key, SHORT_MAX),
    "comment": lambda value, key: clean_text(value, key, SHORT_MAX),
    "done_summary": lambda value, key: clean_text(value, key, DONE_SUMMARY_MAX),
    "ref": _clean_ref,
    "priority": lambda value, key: clean_choice(value, key, PRIORITIES),
    ASSIGNEE: lambda value, key: clean_assignee(value),
    "tags": clean_tags,
    "add_tags": clean_tags,
    "remove_tags": clean_tags,
    "metadata": lambda value, key: clean_metadata(value),
    "due": lambda value, key: clean_due(value),
    "estimate_min": lambda value, key: clean_estimate(value),
    "progress": lambda value, key: clean_progress(value),
}
ID_LIST_KEYS = ("blockedBy", "blocks", "addBlockedBy", "removeBlockedBy", "addBlocks", "removeBlocks")


def _normalize_field(key: str, value: Any, creating: bool) -> Any:
    if key == "status":
        return clean_choice(value, key, STATUSES, () if creating else ("deleted",))
    if key in ID_LIST_KEYS:
        return clean_id_list(value, key, allow_refs=creating)
    cleaner = FIELD_CLEANERS.get(key)
    return cleaner(value, key) if cleaner else clean_parent(value)


def find_cycle(deps: dict[str, list[str]]) -> list[str] | None:
    """Zwraca cykl w grafie `zadanie → jego blokady` jako listę [a, b, …, a] albo None (DFS iteracyjny, kolory)."""
    state: dict[str, int] = {}
    for root in deps:
        if state.get(root):
            continue
        stack = [(root, iter(deps.get(root, ())))]
        path = [root]
        state[root] = 1
        while stack:
            node, children = stack[-1]
            advanced = False
            for child in children:
                if child not in deps:
                    continue
                if state.get(child) == 1:
                    return path[path.index(child):] + [child]
                if not state.get(child):
                    state[child] = 1
                    path.append(child)
                    stack.append((child, iter(deps.get(child, ()))))
                    advanced = True
                    break
            if not advanced:
                state[node] = 2
                path.pop()
                stack.pop()
    return None


def cycle_message(cycle: list[str]) -> str:
    steps = ", ".join(f"{a} czeka na {b}" for a, b in itertools.pairwise(cycle))
    return f"Zależności tworzą cykl ({' → '.join(cycle)}): {steps}."


def blocks_map(tasks: dict) -> dict[str, list[str]]:
    result: dict[str, list[str]] = {tid: [] for tid in tasks}
    for tid, task in tasks.items():
        for blocker in task.get("blockedBy", []):
            if blocker in result:
                result[blocker].append(tid)
    return {tid: sorted(items, key=int) for tid, items in result.items()}


def is_ready(task: dict, tasks: dict) -> bool:
    """Zadanie `pending`, którego wszystkie blokady są zakończone albo anulowane (usunięta blokada nie blokuje)."""
    return task.get("status") == "pending" and all(tasks.get(b, {}).get("status", "completed") in RESOLVED
                                                   for b in task.get("blockedBy", []))


def public(task: dict, tasks: dict, blocks: dict | None = None, history: int | None = 0, keep_revision: bool = False) -> dict:
    """Zwraca widok zadania dla narzędzi z wyliczonym `blocks`.

    Argument history oznacza: 0 bez historii, N ostatnich wpisów, None całą historię. Rewizja magazynu `grev` jest pomijana, chyba że ustawiono keep_revision."""
    blocks = blocks if blocks is not None else blocks_map(tasks)
    view = {k: v for k, v in task.items() if k != "history" and (keep_revision or k != "grev")}
    view["blocks"] = blocks.get(task["id"], [])
    if history is None:
        view["history"] = list(task.get("history", []))
    elif history:
        view["history"] = task.get("history", [])[-history:]
    return view


def atomic_write(path: str, text: str, mode: int = 0o660) -> None:
    """Zapis przez plik tymczasowy w tym samym katalogu, `fsync` i `os.replace`; błąd nie zostawia pliku częściowego."""
    os.makedirs(os.path.dirname(path), mode=0o770, exist_ok=True)
    temp = f"{path}.{secrets.token_hex(4)}.tmp"
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temp)
        raise


class NativeMirror:
    """Mirror zadań w układzie magazynu Code CLI (pliki numer.json, `.lock`, `.highwatermark`)."""

    def __init__(self, directory: str):
        self.directory = directory

    @staticmethod
    def view(task: dict, blocks: list[str]) -> dict | None:
        """Zawartość pliku Code CLI albo None, gdy zadania nie należy pokazywać (anulowane)."""
        if task["status"] == "cancelled":
            return None
        out: dict = {"id": task["id"], "subject": task["subject"], "description": task.get("description", "")}
        if task.get("activeForm"):
            out["activeForm"] = task["activeForm"]
        out.update({"status": "pending" if task["status"] == "blocked" else task["status"], "blocks": blocks,
                    "blockedBy": task.get("blockedBy", [])})
        if task.get(ASSIGNEE):
            out[ASSIGNEE] = task[ASSIGNEE]
        meta = dict(task.get("metadata") or {})
        if task.get("progress") is not None:
            meta["progress"] = task["progress"]
        if task["status"] == "blocked":
            meta.setdefault("danacoStatus", "blocked")
        if meta:
            out["metadata"] = meta
        return out

    def floor(self) -> int:
        """Najwyższy numer zajęty w katalogu Code CLI: max(.highwatermark, numery plików); 0, gdy katalog nie istnieje."""
        top = 0
        try:
            with open(os.path.join(self.directory, ".highwatermark"), encoding="utf-8") as stream:
                top = int(stream.read().strip() or 0)
        except (OSError, ValueError):
            pass
        try:
            names = os.listdir(self.directory)
        except OSError:
            return top
        return max([top] + [int(n[:-5]) for n in names if n.endswith(".json") and n[:-5].isdigit()])

    def sync(self, tasks: dict, recorded: dict, changed: set) -> tuple[dict, list[str]]:
        """Dopisuje zmienione pliki; zwraca (nowy zapis skrótów, ostrzeżenia o plikach cudzych zadań zmienionych teraz)."""
        blocks = blocks_map(tasks)
        result: dict[str, str] = {}
        warnings: list[str] = []
        os.makedirs(self.directory, mode=0o770, exist_ok=True)
        for tid, task in tasks.items():
            body = self.view(task, blocks.get(tid, []))
            if body is None:
                continue
            text = json.dumps(body, ensure_ascii=False, indent=2) + "\n"
            outcome = self._write(tid, text, recorded.get(tid))
            if outcome == "conflict":
                if tid in changed:
                    warnings.append(f"zadanie {tid}: plik w magazynie Code CLI ma cudzą treść, mirror go nie nadpisał")
                if tid in recorded:
                    result[tid] = recorded[tid]
            else:
                result[tid] = sha8(text)
        for tid in set(recorded) - set(result):
            self._remove(tid, recorded[tid])
        self._housekeeping(tasks)
        return result, warnings

    def _path(self, tid: str) -> str:
        return os.path.join(self.directory, f"{tid}.json")

    def _write(self, tid: str, text: str, last: str | None) -> str:
        path = self._path(tid)
        try:
            with open(path, encoding="utf-8") as stream:
                existing = stream.read()
        except FileNotFoundError:
            existing = None
        if existing is not None:
            if sha8(existing) == sha8(text):
                return "same"
            if sha8(existing) != last:
                return "conflict"
        atomic_write(path, text, 0o644)
        return "written"

    def _remove(self, tid: str, last: str) -> None:
        path = self._path(tid)
        try:
            with open(path, encoding="utf-8") as stream:
                if sha8(stream.read()) != last:
                    return
            os.unlink(path)
        except OSError:
            pass

    def _housekeeping(self, tasks: dict) -> None:
        lock = os.path.join(self.directory, ".lock")
        if not os.path.exists(lock):
            with contextlib.suppress(OSError):
                open(lock, "a").close()
        mark = os.path.join(self.directory, ".highwatermark")
        top = max((int(t) for t in tasks), default=0)
        try:
            with open(mark, encoding="utf-8") as stream:
                current = int(stream.read().strip() or 0)
        except (OSError, ValueError):
            current = 0
        if top > current:
            atomic_write(mark, str(top), 0o644)


Clock = Callable[[], float]
ChangeHook = Callable[[dict], list[str]]


class StoreOptions(TypedDict, total=False):
    """Klasa opisuje opcje `TaskStore` (argumenty nazwane)."""

    max_tasks: int
    history_keep: int
    native: str | None
    clock: Clock
    on_change: ChangeHook | None
    notify: Callable[[str], None] | None
    on_saved: Callable[[list[str]], None] | None


class TaskStore:
    """Klasa przechowuje zadania jednej sesji.

    Argument native to katalog mirror Code CLI albo None; on_change wywołuje się po zapisie, pod blokadą, z pełnym stanem i zwraca ostrzeżenia (tablica
    tasks.md); notify wywołuje się po zapisie z powodem `tasks` (pulpit sesji); on_saved wywołuje się po zapisie z numerami zmienionych i usuniętych zadań
    (powiadomienia o zasobach). Błąd haków notify i on_saved nie zmienia wyniku zmiany."""

    def __init__(self, path: str, **options: Unpack[StoreOptions]) -> None:
        self.path, self.lock_path = path, path + ".lock"
        self.max_tasks, self.history_keep = max(1, options.get("max_tasks", 500)), max(1, options.get("history_keep", 50))
        native = options.get("native")
        self.mirror = NativeMirror(native) if native else None
        self.clock = options.get("clock", time.time)
        self.on_change = options.get("on_change")
        self.notify = options.get("notify")
        self.on_saved = options.get("on_saved")

    # Poniżej leżą odczyt i zapis pliku.
    def _fresh(self) -> dict:
        return {"version": SCHEMA_VERSION, "rev": 0, "next_id": 1, "tasks": {}, "native": {}}

    def _load(self, repair: bool = False) -> dict:
        """Wczytuje stan. Plik o niepoprawnym JSON odkłada na bok tylko przy repair (sekcja krytyczna); błąd odczytu nie zmienia pliku."""
        try:
            with open(self.path, encoding="utf-8") as stream:
                data = json.load(stream)
        except FileNotFoundError:
            return self._fresh()
        except ValueError:
            if not repair:
                raise StoreError("invalid_argument", "Plik stanu zadań zawiera niepoprawny JSON; zostanie odłożony przy najbliższej zmianie.",
                                 "Plik zostanie odłożony przy najbliższej zmianie zadań tej sesji (TaskCreate lub TaskUpdate); "
                                 "odczyt go nie naprawia.") from None
            aside = f"{self.path}.corrupt-{int(self.clock())}"
            try:
                os.replace(self.path, aside)
            except OSError as error:
                raise StoreError(_io_code(error), f"Plik stanu zadań zawiera niepoprawny JSON i nie dało się go odłożyć: {error.strerror}.") from None
            raise StoreError("invalid_argument", "Plik stanu zadań był uszkodzony i został odłożony na bok; zadania sesji zaczynają się od nowa.",
                             "Powtórz wywołanie; kopia uszkodzonego pliku leży obok pliku stanu.") from None
        except OSError as error:
            raise StoreError(_io_code(error), f"Plik stanu zadań jest nieczytelny: {error.strerror or error.__class__.__name__}.",
                             "Powtórz wywołanie; plik stanu nie został zmieniony.") from None
        if not isinstance(data, dict) or not isinstance(data.get("tasks"), dict):
            raise StoreError("invalid_argument", "Plik stanu zadań ma niepoprawną strukturę.")
        for key, value in self._fresh().items():
            data.setdefault(key, value)
        return data

    def _save(self, data: dict) -> None:
        atomic_write(self.path, json.dumps(data, ensure_ascii=False, separators=(",", ":")))

    @contextlib.contextmanager
    def _locked(self):
        os.makedirs(os.path.dirname(self.path), mode=0o770, exist_ok=True)
        fd = os.open(self.lock_path, os.O_RDWR | os.O_CREAT, 0o660)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally:
            os.close(fd)

    def _mutate(self, fn: Callable[[dict, float], Any]) -> tuple[Any, dict]:
        """Sekcja krytyczna: świeży stan na `fn(data, now)` na zapis, gdy `fn` ustawiło `data['_changed']`. Zwraca (wynik, meta)."""
        with self._locked():
            data = self._load(repair=True)
            if self.mirror:
                data["next_id"] = max(data["next_id"], self.mirror.floor() + 1)
            now = self.clock()
            known = set(data["tasks"])
            result = fn(data, now)
            warnings: list[str] = []
            if data.pop("_changed", False):
                data["rev"] += 1
                changed = {tid for tid, task in data["tasks"].items() if task.get("grev") == "pending"}
                touched = changed | (known - set(data["tasks"]))  # Zbiór obejmuje zadania zmienione i usunięte w tej zmianie.
                for tid in changed:
                    data["tasks"][tid]["grev"] = data["rev"]
                if self.mirror:
                    try:
                        data["native"], warnings = self.mirror.sync(data["tasks"], data.get("native", {}), changed)
                    except OSError as error:
                        warnings = [f"mirror w magazynie Code CLI nie powstał: {error.strerror or error.__class__.__name__}"]
                self._save(data)
                if self.on_change:
                    try:
                        warnings += self.on_change(data)
                    except Exception as error:  # noqa: BLE001 — tablica jest pochodną zapisanego stanu: jej błąd nie cofa zmiany
                        warnings.append(f"tablica zadań nie została odświeżona: {error.__class__.__name__}: {error}")
                if self.notify:
                    with contextlib.suppress(Exception):  # Pulpit sesji jest dodatkiem: jego błąd nie cofa zapisanej zmiany.
                        self.notify("tasks")
                if self.on_saved:
                    with contextlib.suppress(Exception):  # Powiadomienia o zasobach są dodatkiem: ich błąd nie cofa zapisanej zmiany.
                        self.on_saved(sorted(touched, key=lambda tid: (len(tid), tid)))
            return result, {"rev": data["rev"], "warnings": warnings}

    # Poniżej leży odczyt.
    def snapshot(self) -> dict:
        """Świeży stan bez blokady (zapis jest atomowy); brak pliku = pusty stan."""
        return self._load()

    def tasks(self) -> dict:
        return self._load()["tasks"]

    # Poniżej leży tworzenie zadań.
    def create(self, specs: list[dict], dedupe: bool = False) -> dict:
        """Tworzy zadania (wsad: wszystko albo nic; `ref` w `blockedBy`/`blocks`/`parent_id` wskazuje zadanie z tego wsadu).

        Zwraca {"created": [id…], "duplicates": [{"ref"?, "id"}], "refs": {ref: id}, "rev", "warnings"}."""
        if not isinstance(specs, list) or not specs:
            raise StoreError("invalid_argument", "Wsad zadań musi być niepustą listą.")
        prepared = [normalize(spec, CREATE_KEYS, creating=True) for spec in specs]
        refs = [p["ref"] for p in prepared if p.get("ref")]
        if len(set(refs)) != len(refs):
            raise StoreError("invalid_argument", "Wartości ref we wsadzie muszą być unikalne.")

        def work(data: dict, now: float) -> dict:
            return self._create(data, prepared, dedupe, now)
        result, meta = self._mutate(work)
        return {**result, **meta}

    @staticmethod
    def _assign_ids(tasks: dict, prepared: list[dict], dedupe: bool,
                    next_id: int) -> tuple[list[tuple[dict, str]], list[dict], dict[str, str], int]:
        """Przydziela numery nowym zadaniom wsadu; przy `dedupe` temat równy otwartemu zadaniu daje duplikat zamiast nowego zadania.
        Zwraca (nowe zadania z numerami, duplikaty, mapę ref na numer, następny wolny numer)."""
        duplicates: list[dict] = []
        fresh: list[tuple[dict, str]] = []
        seen = {" ".join(t["subject"].casefold().split()): tid for tid, t in tasks.items() if t["status"] in OPEN}
        mapping: dict[str, str] = {}
        for spec in prepared:
            key = " ".join(spec["subject"].casefold().split())
            if dedupe and key in seen:
                duplicates.append({"id": seen[key], **({"ref": spec["ref"]} if spec.get("ref") else {})})
                if spec.get("ref"):
                    mapping[spec["ref"]] = seen[key]
                continue
            tid = str(next_id)
            next_id += 1
            seen[key] = tid
            fresh.append((spec, tid))
            if spec.get("ref"):
                mapping[spec["ref"]] = tid
        return fresh, duplicates, mapping, next_id

    def _link_new(self, tasks: dict, fresh: list[tuple[dict, str]], mapping: dict[str, str], now: float) -> None:
        """Ustawia zależności nowych zadań: `blockedBy`, `parent_id` i `blocks` (odwrócone w `blockedBy` zadań docelowych)."""
        for spec, tid in fresh:
            record = tasks[tid]
            record["blockedBy"] = self._resolve(spec.get("blockedBy", []), mapping, tasks, "blockedBy")
            if spec.get("parent_id"):
                record["parent_id"] = self._resolve([spec["parent_id"]], mapping, tasks, "parent_id")[0]
            for target in self._resolve(spec.get("blocks", []), mapping, tasks, "blocks"):
                if tid not in tasks[target]["blockedBy"]:
                    tasks[target]["blockedBy"].append(tid)
                    self._log(tasks[target], now, {"blockedBy": [f"+{tid}"]}, "")

    def _create(self, data: dict, prepared: list[dict], dedupe: bool, now: float) -> dict:
        tasks = data["tasks"]
        fresh, duplicates, mapping, next_id = self._assign_ids(tasks, prepared, dedupe, data["next_id"])
        if len(tasks) + len(fresh) > self.max_tasks:
            raise StoreError("limit", f"Sesja ma już {len(tasks)} zadań, a limit wynosi {self.max_tasks} (DANACO_CODE_MCP_TASKS_MAX).",
                             "Usuń zbędne zadania (status deleted) albo zwiększ limit.")
        if not fresh:
            return {"created": [], "duplicates": duplicates, "refs": mapping}
        for spec, tid in fresh:
            tasks[tid] = self._new_record(spec, tid, now)
        self._link_new(tasks, fresh, mapping, now)
        data["next_id"] = next_id
        self._check_graph(tasks)
        data["_changed"] = True
        return {"created": [tid for _, tid in fresh], "duplicates": duplicates, "refs": mapping}

    def _new_record(self, spec: dict, tid: str, now: float) -> dict:
        status = spec.get("status", "pending")
        record = {"id": tid, "subject": spec["subject"], "description": spec.get("description", ""), "status": status,
                  "priority": spec.get("priority", "normal"), "tags": spec.get("tags", []), "blockedBy": [],
                  "created_at": iso(now), "updated_at": iso(now), "rev": 1, "grev": "pending",
                  "history": [{"rev": 1, "ts": iso(now), "event": "created"}]}
        for key in ("activeForm", ASSIGNEE, "done_when", "due", "estimate_min", "progress"):
            if spec.get(key) not in (None, ""):
                record[key] = spec[key]
        if spec.get("metadata"):
            record["metadata"] = spec["metadata"]
        if status in RESOLVED:
            record["closed_at"] = iso(now)
        return record

    def _resolve(self, items: list[str], mapping: dict, tasks: dict, name: str) -> list[str]:
        resolved: list[str] = []
        missing: list[str] = []
        for item in items:
            target = mapping.get(item, item)
            if target not in tasks:
                missing.append(item)
            elif target not in resolved:
                resolved.append(target)
        if missing:
            raise StoreError("not_found", f"Pole {name} wskazuje nieistniejące zadania: {', '.join(missing)}.",
                             "Podaj numery istniejących zadań albo ref z tego samego wsadu.")
        return resolved

    def _log(self, task: dict, now: float, changes: dict, comment: str) -> None:
        task["rev"] += 1
        task["updated_at"] = iso(now)
        task["grev"] = "pending"
        entry = {"rev": task["rev"], "ts": iso(now), "changes": changes}
        if comment:
            entry["comment"] = comment
        task["history"] = (task.get("history", []) + [entry])[-self.history_keep:]

    def _check_graph(self, tasks: dict) -> None:
        cycle = find_cycle({tid: t.get("blockedBy", []) for tid, t in tasks.items()})
        if cycle:
            raise StoreError("invalid_argument", cycle_message(cycle), "Usuń jedną z zależności (removeBlockedBy) albo zmień kolejność.")
        parents = {tid: [t["parent_id"]] if t.get("parent_id") else [] for tid, t in tasks.items()}
        cycle = find_cycle(parents)
        if cycle:
            raise StoreError("invalid_argument", "Pole parent_id tworzy pętlę zadań nadrzędnych: " + " → ".join(cycle) + ".")

    # Poniżej leży odczyt zadań.
    def get(self, ids: list[str], history: int | None = 0) -> list[dict]:
        tasks = self.tasks()
        blocks = blocks_map(tasks)
        missing = [i for i in ids if i not in tasks]
        if missing:
            raise StoreError("not_found", f"Nie ma zadań: {', '.join(missing)}.", "Wylistuj zadania narzędziem TaskList.")
        return [public(tasks[i], tasks, blocks, history) for i in ids]

    # Poniżej leży zmiana zadań.
    def update(self, ids: list[str], changes: dict, expect_rev: int | None = None) -> dict:
        """Zmienia jedno albo wiele zadań. `status: deleted` usuwa zadanie.

        Zwraca {"updated": [{"id", "rev", "fields", "statusChange"?}], "deleted": [id…], "unblocked": [id…], "rev", "warnings"}."""
        if not ids:
            raise StoreError("invalid_argument", "Brak identyfikatorów zadań do zmiany.")
        clean = normalize(changes, UPDATE_KEYS, creating=False)
        if len(ids) > 1:
            single = [k for k in SINGLE_ONLY if k in clean]
            if single:
                raise StoreError("invalid_argument", f"Pola {', '.join(single)} zmienia się pojedynczo; podano {len(ids)} zadań.")
            if expect_rev is not None:
                raise StoreError("invalid_argument", "Pole expect_rev dotyczy jednego zadania.")

        def work(data: dict, now: float) -> dict:
            return self._update(data, ids, clean, expect_rev, now)
        result, meta = self._mutate(work)
        return {**result, **meta}

    @staticmethod
    def _check_targets(tasks: dict, ids: list[str], expect_rev: int | None) -> None:
        """Wszystkie zadania muszą istnieć, a rewizja pierwszego zadania zgadzać się z `expect_rev`."""
        missing = [i for i in ids if i not in tasks]
        if missing:
            raise StoreError("not_found", f"Nie ma zadań: {', '.join(missing)}.", "Wylistuj zadania narzędziem TaskList.")
        if expect_rev is not None and tasks[ids[0]]["rev"] != expect_rev:
            raise StoreError("stale", f"Zadanie {ids[0]} ma rewizję {tasks[ids[0]]['rev']}, a oczekiwano {expect_rev}.",
                             "Odczytaj zadanie ponownie (TaskGet) i powtórz zmianę.")

    @staticmethod
    def _unblocked(tasks: dict, waiting_on: dict[str, set[str]], newly: set[str]) -> list[str]:
        """Zadania `pending` i `blocked`, które czekały na zadania zakończone w tej zmianie i nie mają już otwartych blokad."""
        return [t for t, task in tasks.items() if task["status"] in ("pending", "blocked") and waiting_on[t] & newly
                and all(tasks.get(b, {}).get("status", "completed") in RESOLVED for b in task["blockedBy"])]

    def _update(self, data: dict, ids: list[str], changes: dict, expect_rev: int | None, now: float) -> dict:
        tasks = data["tasks"]
        self._check_targets(tasks, ids, expect_rev)
        resolved_before = {t for t, task in tasks.items() if task["status"] in RESOLVED}
        waiting_on = {t: set(task["blockedBy"]) for t, task in tasks.items()}
        report: list[dict] = []
        deleted: list[str] = []
        comment = changes.get("comment", "")
        for tid in dict.fromkeys(ids):
            if changes.get("status") == "deleted":
                self._delete(data, tid, now)
                deleted.append(tid)
                continue
            fields, status_change = self._apply(data, tasks[tid], changes, now, comment)
            item = {"id": tid, "subject": tasks[tid]["subject"], "rev": tasks[tid]["rev"], "fields": fields}
            if status_change:
                item["statusChange"] = status_change
            report.append(item)
        self._check_graph(tasks)
        newly = ({t for t, task in tasks.items() if task["status"] in RESOLVED} | set(deleted)) - resolved_before
        unblocked = self._unblocked(tasks, waiting_on, newly)
        if deleted or any(r["fields"] for r in report) or any(t["grev"] == "pending" for t in tasks.values()):
            data["_changed"] = True
        return {"updated": report, "deleted": deleted, "unblocked": sorted(unblocked, key=int)}

    def _delete(self, data: dict, tid: str, now: float) -> None:
        tasks = data["tasks"]
        del tasks[tid]
        for task in tasks.values():
            if tid in task.get("blockedBy", []):
                task["blockedBy"] = [b for b in task["blockedBy"] if b != tid]
                self._log(task, now, {"blockedBy": [f"-{tid}"]}, f"usunięto zadanie {tid}")
            if task.get("parent_id") == tid:
                task.pop("parent_id")
                self._log(task, now, {"parent_id": [tid, ""]}, f"usunięto zadanie {tid}")

    def _apply(self, data: dict, task: dict, changes: dict, now: float, comment: str) -> tuple[list[str], dict | None]:
        tasks = data["tasks"]
        diff: dict[str, list] = {}
        self._scalars(task, changes, diff)
        self._tags(task, changes, diff)
        self._metadata(task, changes, diff)
        self._dependencies(data, task, changes, diff, now)
        if "parent_id" in changes:
            parent = changes["parent_id"]
            if parent and parent not in tasks:
                raise StoreError("not_found", f"Pole parent_id wskazuje nieistniejące zadanie {parent}.")
            if (parent or "") != task.get("parent_id", ""):
                diff["parent_id"] = [task.get("parent_id", ""), parent]
                if parent:
                    task["parent_id"] = parent
                else:
                    task.pop("parent_id", None)
        status_change = None
        if "status" in diff:
            status_change = {"from": diff["status"][0], "to": diff["status"][1]}
            task["closed_at"] = iso(now) if diff["status"][1] in RESOLVED else None
            if task["closed_at"] is None:
                task.pop("closed_at")
        if diff or comment:
            self._log(task, now, diff, comment)
        return sorted(diff), status_change

    def _scalars(self, task: dict, changes: dict, diff: dict) -> None:
        for key in ("subject", "description", "activeForm", "status", "priority", ASSIGNEE, "done_when", "due", "estimate_min",
                    "done_summary", "progress"):
            if key not in changes:
                continue
            new = changes[key]
            old = task.get(key, "" if key not in ("estimate_min", "progress") else None)
            if new != old and not (new in ("", None) and old in ("", None)):
                diff[key] = [old, new]
                if new in ("", None):
                    task.pop(key, None)
                else:
                    task[key] = new

    def _tags(self, task: dict, changes: dict, diff: dict) -> None:
        tags = list(task.get("tags", []))
        if "tags" in changes:
            tags = list(changes["tags"])
        tags = [t for t in tags if t not in changes.get("remove_tags", [])]
        tags += [t for t in changes.get("add_tags", []) if t not in tags]
        if len(tags) > TAGS_MAX:
            raise StoreError("invalid_argument", f"Zadanie może mieć najwyżej {TAGS_MAX} tagów.")
        if tags != task.get("tags", []):
            diff["tags"] = [task.get("tags", []), tags]
            task["tags"] = tags

    def _metadata(self, task: dict, changes: dict, diff: dict) -> None:
        if "metadata" not in changes:
            return
        merged = dict(task.get("metadata") or {})
        for key, value in changes["metadata"].items():
            if value is None:
                merged.pop(key, None)
            else:
                merged[key] = value
        clean_metadata(merged)
        if merged != (task.get("metadata") or {}):
            diff["metadata"] = sorted(set(changes["metadata"]))
            if merged:
                task["metadata"] = merged
            else:
                task.pop("metadata", None)

    @staticmethod
    def _check_known(tasks: dict, changes: dict) -> None:
        """Pola `add*` muszą wskazywać istniejące zadania (usunięcie nieistniejącego powiązania jest dozwolone)."""
        for key in ("addBlockedBy", "addBlocks"):
            unknown = [i for i in changes.get(key, []) if i not in tasks]
            if unknown:
                raise StoreError("not_found", f"Pole {key} wskazuje nieistniejące zadania: {', '.join(unknown)}.")

    @staticmethod
    def _blocked_by(task: dict, changes: dict, diff: dict) -> None:
        """Lista blokad zadania po `addBlockedBy` i `removeBlockedBy`; zadanie nie może czekać na siebie."""
        before = list(task.get("blockedBy", []))
        blocked = [b for b in before if b not in changes.get("removeBlockedBy", [])]
        blocked += [b for b in changes.get("addBlockedBy", []) if b not in blocked]
        if task["id"] in blocked:
            raise StoreError("invalid_argument", f"Zadanie {task['id']} nie może czekać samo na siebie.")
        if blocked != before:
            task["blockedBy"] = blocked
            diff["blockedBy"] = [f"+{b}" for b in blocked if b not in before] + [f"-{b}" for b in before if b not in blocked]

    def _blocks(self, tasks: dict, task: dict, changes: dict, diff: dict, now: float) -> None:
        """Obsługuje `addBlocks` i `removeBlocks`: zmienia listę blokad zadań docelowych (odwrotność `blockedBy`)."""
        tid = task["id"]
        for other_id in changes.get("addBlocks", []) + changes.get("removeBlocks", []):
            other = tasks.get(other_id)
            if other is None:
                continue
            adding = other_id in changes.get("addBlocks", [])
            if other_id == tid:
                raise StoreError("invalid_argument", f"Zadanie {tid} nie może blokować samego siebie.")
            if adding and tid not in other["blockedBy"]:
                other["blockedBy"].append(tid)
                self._log(other, now, {"blockedBy": [f"+{tid}"]}, "")
                diff.setdefault("blocks", []).append(f"+{other_id}")
            elif not adding and tid in other["blockedBy"]:
                other["blockedBy"] = [b for b in other["blockedBy"] if b != tid]
                self._log(other, now, {"blockedBy": [f"-{tid}"]}, "")
                diff.setdefault("blocks", []).append(f"-{other_id}")

    def _dependencies(self, data: dict, task: dict, changes: dict, diff: dict, now: float) -> None:
        self._check_known(data["tasks"], changes)
        self._blocked_by(task, changes, diff)
        self._blocks(data["tasks"], task, changes, diff, now)


def _due_epoch(text: str) -> float | None:
    """Termin `RRRR-MM-DD[THH:MM[:SS]][Z]` jako sekundy epoki UTC; sama data upływa z końcem doby; None dla pustego albo niepoprawnego."""
    match = re.match(r"^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2})(?::(\d{2}))?)?Z?$", text or "")
    if not match:
        return None
    parts = [int(g) if g else 0 for g in match.groups()]
    try:
        moment = calendar.timegm((parts[0], parts[1], parts[2], parts[3], parts[4], parts[5], 0, 0, 0))
    except (ValueError, OverflowError):
        return None
    return float(moment + (86400 if len(text) == 10 else 0))


def read_state(path: str, now: float | None = None) -> dict[str, int]:
    """Zwraca liczniki zadań z pliku stanu sesji (bez blokady i bez zmian pliku): total, open, pending, in_progress, blocked, ready, done,
    cancelled, overdue. `ready` oznacza pending bez otwartych blokad, a `overdue` oznacza otwarte z `due` wcześniejszym niż `now`.
    Brak pliku albo plik nieczytelny daje zera. Funkcję woła pulpit sesji (`ProgramInfo.readers`)."""
    counts = dict.fromkeys(("total", "open", "pending", "in_progress", "blocked", "ready", "done", "cancelled", "overdue"), 0)
    try:
        with open(path, encoding="utf-8") as stream:
            tasks = json.load(stream).get("tasks")
    except (OSError, ValueError, AttributeError):
        return counts
    if not isinstance(tasks, dict):
        return counts
    now = time.time() if now is None else now
    tasks = {str(tid): task for tid, task in tasks.items() if isinstance(task, dict)}
    counts["total"] = len(tasks)
    for task in tasks.values():
        status = task.get("status")
        if status in OPEN:
            counts["open"] += 1
            counts[status] += 1
            due = _due_epoch(str(task.get("due") or ""))
            if due is not None and due < now:
                counts["overdue"] += 1
        elif status == "completed":
            counts["done"] += 1
        elif status == "cancelled":
            counts["cancelled"] += 1
        if is_ready(task, tasks):
            counts["ready"] += 1
    return counts

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
