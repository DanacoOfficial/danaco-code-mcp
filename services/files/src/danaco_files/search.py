# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/files/src/danaco_files/search.py
# Responsibility:   Wyszukiwanie plików i treści dla `SearchFile`, `SearchContent` i `Stat` (czysta logika, tylko biblioteka standardowa oraz `rg` jako podproces; bez `mcp_core` i bez `mcp_guard`).
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Wyszukiwanie plików i treści dla `SearchFile`, `SearchContent` i `Stat` (czysta logika, tylko biblioteka standardowa
oraz `rg` jako podproces; bez `mcp_core` i bez `mcp_guard`).

Ochrona ścieżek jest wstrzykiwana: funkcje przyjmują wywołanie `protected(path) -> bool` (w serwerze `mcp_guard.is_protected`) i
liczą wpisy ukryte przez politykę. Wpisy chronione są pomijane już w trakcie przeszukiwania (przycinanie katalogów, wzorce
`--glob '!…'` dla `rg`), a dodatkowo odfiltrowywane z wyniku — druga linia obrony.

Jedyny związek z rdzeniem to `mcp_notify.ticker` w `run_grep` (powiadomienia postępu; bez tokena w wywołaniu nie robi nic).
"""
from __future__ import annotations

import base64
import json
import os
import re
import stat as stat_module
import subprocess
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import IO, Any, TypedDict, Unpack

from danaco_files import ops as files_ops
from danaco_core import mcp_environment
from danaco_core import mcp_notify
from danaco_core import config

EXCLUDE_PRESETS = {
    "vcs": (".git", ".hg", ".svn", ".bzr"),
    "deps": ("node_modules", "bower_components", ".venv", "venv", "site-packages", ".tox"),
    "build": ("dist", "build", "target", "out", ".next", ".nuxt"),
    "cache": ("__pycache__", ".cache", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".gradle", ".parcel-cache"),
}


def parse_time_spec(spec: str, now: float | None = None, reference: Callable[[str], str] | None = None) -> float:
    """Zwraca moment graniczny: data ISO (`2026-11-01`, `2026-11-01T10:00:00Z`), względny (`30m`, `2h`, `7d`, `2w`) albo plik wzorcowy.

    `reference` przekształca ścieżkę pliku wzorcowego przed odczytem czasu (w serwerze jest to kontrola polityki ścieżek, która rzuca
    wyjątek dla ścieżek chronionych), więc czas modyfikacji i istnienie plików chronionych nie są ujawniane."""
    spec = spec.strip()
    now = time.time() if now is None else now
    match = re.fullmatch(r"(\d+)\s*([smhdw])", spec)
    if match:
        return now - int(match.group(1)) * {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}[match.group(2)]
    for fmt in ("%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            import calendar
            return float(calendar.timegm(time.strptime(spec, fmt)))
        except ValueError:
            continue
    path = reference(spec) if reference is not None else spec
    if os.path.exists(path):
        return os.stat(path).st_mtime
    raise ValueError(f"Nieczytelny czas {spec!r}: użyj daty ISO (2026-11-01), czasu względnego (2h, 7d) albo ścieżki pliku wzorcowego.")


def parse_size(spec: str) -> int:
    match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*([kKmMgG]?)[bB]?", spec.strip())
    if not match:
        raise ValueError(f"Nieczytelny rozmiar {spec!r}: użyj liczby z przyrostkiem k, M albo G, np. 10k.")
    return int(float(match.group(1)) * {"": 1, "k": 1024, "m": 1024 ** 2, "g": 1024 ** 3}[match.group(2).lower()])


MAX_BRACE_ALTERNATIVES = 1000


def expand_braces(pattern: str) -> list[str]:
    """Zamienia `a.{py,js}` na [`a.py`, `a.js`] i rozwija zagnieżdżenia rekurencyjnie. Wzorzec rozwijający się do ponad
    `MAX_BRACE_ALTERNATIVES` alternatyw jest odrzucany (ValueError), zanim lista urośnie wykładniczo."""
    start = pattern.find("{")
    if start < 0:
        return [pattern]
    depth, parts, begin = 0, [], start + 1
    for index in range(start, len(pattern)):
        char = pattern[index]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                parts.append(pattern[begin:index])
                head, tail = pattern[:start], pattern[index + 1:]
                expanded = [item for part in parts for item in expand_braces(head + part + tail)]
                if len(expanded) > MAX_BRACE_ALTERNATIVES:
                    raise ValueError(f"Wzorzec rozwija się do ponad {MAX_BRACE_ALTERNATIVES} alternatyw {{a,b}}; należy go uprościć.")
                return expanded
        elif char == "," and depth == 1:
            parts.append(pattern[begin:index])
            begin = index + 1
    return [pattern]


def _bracket_to_regex(item: str, index: int) -> tuple[str, int]:
    """Zamienia klasę znaków `[abc]` albo `[!abc]` od pozycji `index` na parę (fragment wyrażenia, następna pozycja)."""
    end = item.find("]", index + 2)
    if end < 0:
        return re.escape(item[index]), index + 1
    body = item[index + 1:end]
    body = "^" + body[1:] if body.startswith("!") else body
    return "[" + body.replace("\\", "\\\\") + "]", end + 1


def _glob_alternative(item: str) -> str:
    """Jedna alternatywa wzorca glob (po rozwinięciu `{a,b}`) jako fragment wyrażenia regularnego."""
    out: list[str] = []
    index = 0
    while index < len(item):
        char = item[index]
        if item.startswith("**/", index):
            out.append("(?:.*/)?")
            index += 3
        elif item.startswith("**", index):
            out.append(".*")
            index += 2
        elif char == "*":
            out.append("[^/]*")
            index += 1
        elif char == "?":
            out.append("[^/]")
            index += 1
        elif char == "[":
            fragment, index = _bracket_to_regex(item, index)
            out.append(fragment)
        else:
            out.append(re.escape(char))
            index += 1
    return "".join(out)


def glob_to_regex(pattern: str) -> re.Pattern[str]:
    """Zamienia wzorzec glob (`*`, `?`, `[ ]`, `**`, `{a,b}`) na wyrażenie dla ścieżki względnej z `/`."""
    alternatives = [_glob_alternative(item) for item in expand_braces(pattern.strip("/") if pattern.strip("/") else pattern)]
    return re.compile("^(?:" + "|".join(alternatives) + ")$")


def exclude_to_regex(pattern: str) -> re.Pattern[str]:
    """Wykluczenie w stylu gitignore: bez `/` pasuje do dowolnego członu ścieżki, ze `/` — od korzenia; obejmuje podkatalogi."""
    body = glob_to_regex(pattern.rstrip("/")).pattern[4:-2]  # Kod odcina „^(?:” na początku i „)$” na końcu.
    if "/" in pattern.strip("/"):
        return re.compile(f"^(?:{body})(?:/.*)?$")
    return re.compile(f"^(?:.*/)?(?:{body})(?:/.*)?$")


def static_prefix(pattern: str) -> str:
    """Początkowe człony wzorca bez znaków specjalnych (od nich zaczyna się przeszukiwanie)."""
    kept = []
    for segment in pattern.split("/"):
        if re.search(r"[*?\[{]", segment):
            break
        kept.append(segment)
    return "/".join(kept[:-1]) if kept and len(kept) == len(pattern.split("/")) else "/".join(kept)


@dataclass
class GlobOptions:
    pattern: str
    root: str
    sort: str = "mtime"
    order: str = ""
    types: str = "f"
    max_depth: int = 0
    newer_than: float | None = None
    older_than: float | None = None
    include_hidden: bool = False
    respect_gitignore: bool = False
    exclude: list[str] = field(default_factory=list)
    presets: list[str] = field(default_factory=lambda: ["vcs"])
    min_size: int | None = None
    max_size: int | None = None
    name_regex: str = ""
    time_budget_s: float = 30.0
    scan_max: int = 3_000_000
    on_progress: Callable[[int, int], None] | None = None   # Funkcja przyjmuje (przejrzane wpisy, trafienia), a kod woła ją co GLOB_PROGRESS_EVERY wpisów.


GLOB_PROGRESS_EVERY = 1000


@dataclass
class GlobResult:
    entries: list[dict[str, Any]] = field(default_factory=list)
    hidden_by_policy: int = 0
    excluded_by_preset: int = 0
    scanned: int = 0
    timed_out: bool = False


def _entry_record(path: str, kind: str) -> dict[str, Any] | None:
    try:
        info = os.lstat(path)
    except OSError:
        return None
    return {"path": path, "type": kind, "size": info.st_size, "mtime": info.st_mtime, "mode": oct(stat_module.S_IMODE(info.st_mode))[2:]}


class _GlobScan:
    """Klasa prowadzi przebieg wyszukiwania glob: filtry wpisu (wzorzec, wykluczenia, nazwa, czas, rozmiar, polityka) i zbierany wynik."""

    def __init__(self, options: GlobOptions, protected: Callable[[str], bool]) -> None:
        self.options = options
        self.protected = protected
        self.result = GlobResult()
        self.regex = glob_to_regex(options.pattern)
        self.name_filter = re.compile(options.name_regex) if options.name_regex else None
        self.allow_hidden = options.include_hidden or any(seg.startswith(".") and seg not in (".", "..")
                                                          for seg in options.pattern.split("/"))
        self.blocked_names = {name for preset in options.presets for name in EXCLUDE_PRESETS.get(preset, ())}
        self.excludes = [exclude_to_regex(item) for item in options.exclude]
        self.deadline = time.monotonic() + options.time_budget_s
        self.protected_cache: dict[str, bool] = {}

    def is_protected(self, path: str) -> bool:
        if path not in self.protected_cache:
            self.protected_cache[path] = self.protected(path)
        return self.protected_cache[path]

    def excluded(self, relative: str) -> bool:
        return bool(self.excludes) and any(item.match(relative) for item in self.excludes)

    def _within_limits(self, record: dict[str, Any], kind: str) -> bool:
        """Sprawdza, czy czas modyfikacji mieści się w granicach `newer_than` i `older_than`, a rozmiar pliku w granicach `min_size` i `max_size`."""
        options = self.options
        if options.newer_than is not None and record["mtime"] <= options.newer_than:
            return False
        if options.older_than is not None and record["mtime"] >= options.older_than:
            return False
        too_small = options.min_size is not None and record["size"] < options.min_size
        too_large = options.max_size is not None and record["size"] > options.max_size
        return not (kind == "f" and (too_small or too_large))

    def consider(self, path: str, relative: str, kind: str) -> None:
        if self.options.types and kind not in self.options.types:
            return
        if not self.regex.match(relative) or self.excluded(relative):
            return
        if self.name_filter and not self.name_filter.search(os.path.basename(path)):
            return
        record = _entry_record(path, kind)
        if record is None or not self._within_limits(record, kind):
            return
        if self.is_protected(path):
            self.result.hidden_by_policy += 1
            return
        self.result.entries.append(record)

    def report_progress(self) -> None:
        """Co `GLOB_PROGRESS_EVERY` przejrzanych wpisów woła wstrzykniętą funkcję postępu (liczba przejrzanych, liczba trafień)."""
        callback = self.options.on_progress
        if callback is not None and self.result.scanned % GLOB_PROGRESS_EVERY == 0:
            callback(self.result.scanned, len(self.result.entries))

    def visit(self, entry: os.DirEntry[str], relative_dir: str, depth: int) -> tuple[str, str, int] | None:
        """Jeden wpis katalogu; zwraca podkatalog do dalszego przeglądania (ścieżka, ścieżka względna, głębokość) albo None."""
        self.result.scanned += 1
        self.report_progress()
        name = entry.name
        relative = f"{relative_dir}/{name}" if relative_dir and relative_dir != "." else name
        try:
            is_link = entry.is_symlink()
            is_dir = entry.is_dir(follow_symlinks=False)
        except OSError:
            return None
        if name.startswith(".") and not self.allow_hidden:
            return None
        if name in self.blocked_names and is_dir:
            self.result.excluded_by_preset += 1
            return None
        self.consider(entry.path, relative, "l" if is_link else "d" if is_dir else "f")
        descend = is_dir and not is_link and (not self.options.max_depth or depth + 1 < self.options.max_depth)
        return self._subdirectory(entry.path, relative, depth + 1) if descend else None

    def _subdirectory(self, path: str, relative: str, depth: int) -> tuple[str, str, int] | None:
        """Podkatalog do dalszego przeglądania albo None, gdy jest wykluczony lub chroniony polityką."""
        if self.excluded(relative):
            return None
        if self.is_protected(path):
            self.result.hidden_by_policy += 1
            return None
        return path, relative, depth

    def walk(self, start: str) -> None:
        """Przegląda drzewo od `start` (stos, bez rekurencji) do wyczerpania albo przekroczenia czasu lub liczby wpisów."""
        root = self.options.root
        stack = [(start, os.path.relpath(start, root).replace(os.sep, "/") if start != root else "", 0)]
        while stack:
            directory, relative_dir, depth = stack.pop()
            if time.monotonic() > self.deadline or self.result.scanned > self.options.scan_max:
                self.result.timed_out = True
                break
            try:
                entries = list(os.scandir(directory))
            except OSError:
                continue
            for entry in entries:
                child = self.visit(entry, relative_dir, depth)
                if child is not None:
                    stack.append(child)


def glob_search(options: GlobOptions, protected: Callable[[str], bool], file_list: list[str] | None = None) -> GlobResult:
    """Zwraca wpisy pasujące do wzorca. `file_list` (na przykład z `rg --files`) zastępuje przechodzenie po drzewie (tryb respect_gitignore)."""
    scan = _GlobScan(options, protected)
    root = options.root
    if file_list is not None:
        for path in file_list:
            scan.result.scanned += 1
            scan.report_progress()
            scan.consider(path, os.path.relpath(path, root).replace(os.sep, "/"), "f")
        return scan.result
    prefix = static_prefix(options.pattern)
    start = os.path.join(root, prefix) if prefix else root
    if os.path.isdir(start):
        scan.walk(start)
    return scan.result


def sort_entries(entries: list[dict[str, Any]], key: str, order: str) -> list[dict[str, Any]]:
    """Sortuje wpisy; domyślnie mtime malejąco (najnowsze pierwsze), a dla nazwy i rozmiaru: nazwa rosnąco, rozmiar malejąco."""
    order = order or ("asc" if key == "name" else "desc")
    reverse = order == "desc"
    selector = {"mtime": lambda e: (e["mtime"], e["path"]), "size": lambda e: (e["size"], e["path"]), "name": lambda e: e["path"]}[key]
    return sorted(entries, key=selector, reverse=reverse)


def factor_paths(paths: list[str]) -> tuple[str, list[str]]:
    """Zwraca parę (wspólny prefiks katalogu, ścieżki względne) dla stylu `factored`."""
    if not paths:
        return "", []
    prefix = os.path.commonpath(paths) if len(paths) > 1 else os.path.dirname(paths[0])
    prefix = prefix if os.path.isdir(prefix) or len(paths) > 1 else os.path.dirname(paths[0])
    prefix = prefix.rstrip("/")
    return prefix, [os.path.relpath(p, prefix or "/") for p in paths]


def tree_lines(paths: list[str], root: str, with_counts: bool = True) -> list[str]:
    """Zwraca drzewo z wcięciami i licznikami plików w katalogach."""
    counts: dict[str, int] = {}
    structure: dict[str, Any] = {}
    for path in paths:
        relative = os.path.relpath(path, root)
        parts = relative.split(os.sep)
        node = structure
        for index, part in enumerate(parts):
            node = node.setdefault(part, {})
            counts["/".join(parts[:index + 1])] = counts.get("/".join(parts[:index + 1]), 0) + 1
    lines: list[str] = []

    def walk(node: dict[str, Any], prefix: str, depth: int) -> None:
        for name in sorted(node, key=lambda n: (not node[n], n)):
            key = f"{prefix}/{name}" if prefix else name
            is_dir = bool(node[name])
            label = name + ("/" if is_dir else "")
            if is_dir and with_counts:
                label += f"\t{counts[key]}"
            lines.append("  " * depth + label)
            if is_dir:
                walk(node[name], key, depth + 1)

    walk(structure, "", 0)
    return lines


def group_counts(paths: list[str], root: str, mode: str, depth: int = 1) -> list[tuple[str, int]]:
    """Zwraca liczniki plików według katalogu (do `depth` członów względem korzenia) albo rozszerzenia."""
    counter: dict[str, int] = {}
    for path in paths:
        relative = os.path.relpath(path, root)
        if mode == "ext":
            key = os.path.splitext(relative)[1].lower() or "(brak)"
        else:
            parts = relative.split(os.sep)[:-1]
            key = "/".join(parts[:max(depth, 1)]) or "."
        counter[key] = counter.get(key, 0) + 1
    return sorted(counter.items(), key=lambda item: (-item[1], item[0]))


def glob_size_text(size: int) -> str:
    """Zwraca rozmiar czytelny dla widoku `sizes`: bajty (`300 B`) albo kB, MB, GB (podstawa 1024) z jednym miejscem po przecinku (`1,4 kB`)."""
    if size < 1024:
        return f"{size} B"
    value = float(size)
    for unit in ("kB", "MB", "GB", "TB"):
        value /= 1024
        if value < 1024 or unit == "TB":
            return f"{value:.1f} {unit}".replace(".", ",")
    return f"{size} B"


def glob_size_groups(entries: list[dict[str, Any]], root: str, depth: int = 1) -> tuple[list[dict[str, Any]], int, int]:
    """Agreguje pliki według katalogów do `depth` członów względem `root` (widok `sizes`).

    Plik wchodzi do sum każdego katalogu nadrzędnego od głębokości 1 do `depth`, a pliki leżące bezpośrednio w `root` tworzą wiersz `.`.
    Zwraca (wiersze `{key, size, files}` malejąco po rozmiarze, a przy równych rozmiarach rosnąco po ścieżce; suma rozmiarów; liczba plików)."""
    totals: dict[str, list[int]] = {}
    total_size = 0
    for entry in entries:
        parts = os.path.relpath(entry["path"], root).split(os.sep)[:-1]
        keys = ["/".join(parts[:level]) for level in range(1, min(len(parts), max(depth, 1)) + 1)] or ["."]
        for key in keys:
            cell = totals.setdefault(key, [0, 0])
            cell[0] += entry["size"]
            cell[1] += 1
        total_size += entry["size"]
    rows = [{"key": key, "size": cell[0], "files": cell[1]} for key, cell in totals.items()]
    rows.sort(key=lambda row: (-row["size"], row["key"]))
    return rows, total_size, len(entries)


def glob_size_total_line(total_size: int, total_files: int) -> str:
    return f"razem: {glob_size_text(total_size)} w {total_files} plikach"


@dataclass
class GrepOptions:
    pattern: str
    paths: list[str]
    glob: str = ""
    type: str = ""
    ignore_case: bool = False
    before: int = 0
    after: int = 0
    multiline: bool = False
    fixed: bool = False
    max_count: int = 0
    threads: int = 0
    max_filesize: str = ""
    files_without_match: bool = False
    exclusion_globs: list[str] = field(default_factory=list)
    backend: str = "rg"
    timeout_s: float = 60.0
    store_max: int = 20000
    only_matching: bool = False


GrepItem = tuple[str, int, str, int]


@dataclass
class GrepResult:
    files: dict[str, dict[str, Any]] = field(default_factory=dict)   # Słownik przypisuje ścieżce wartość {"count": n, "items": [(rodzaj, numer, tekst, offset)]}.
    order: list[str] = field(default_factory=list)
    files_searched: int = 0
    matches_total: int = 0
    elapsed_ms: int = 0
    stored: int = 0
    timed_out: bool = False
    without_match: list[str] = field(default_factory=list)
    hidden_by_policy: int = 0
    error: str = ""


def build_rg_args(options: GrepOptions) -> list[str]:
    args = ["--no-messages", "--no-config", "--color", "never"]
    args.append("--files-without-match" if options.files_without_match else "--json")
    args += ["-F"] if options.fixed else []
    args += ["-i"] if options.ignore_case else []
    if options.multiline:
        args += ["-U", "--multiline-dotall"]
    args += _context_args(options)
    args += _limit_args(options)
    args += _filter_args(options)
    args += ["-e", options.pattern, "--", *options.paths]
    return args


def _context_args(options: GrepOptions) -> list[str]:
    if options.files_without_match:
        return []
    return (["-B", str(options.before)] if options.before else []) + (["-A", str(options.after)] if options.after else [])


def _limit_args(options: GrepOptions) -> list[str]:
    args: list[str] = []
    if options.max_count:
        args += ["-m", str(options.max_count)]
    if options.threads:
        args += ["--threads", str(options.threads)]
    if options.max_filesize:
        args += ["--max-filesize", options.max_filesize]
    return args


def _filter_args(options: GrepOptions) -> list[str]:
    args = ["-t", options.type] if options.type else []
    for item in re.split(r"\s+", options.glob.strip()) if options.glob else []:
        if item:
            args += ["--glob", item]
    for item in options.exclusion_globs:
        args += ["--glob", item]
    return args


def _text_of(node: dict[str, Any] | None) -> str:
    if not node:
        return ""
    if "text" in node:
        return str(node["text"])
    if "bytes" in node:
        return base64.b64decode(node["bytes"]).decode("utf-8", "replace")
    return ""


def _store_event(result: GrepResult, options: GrepOptions, kind: str, data: dict[str, Any], path: str) -> None:
    """Dopisuje dopasowanie albo kontekst z jednego zdarzenia JSON `rg` do wyniku (liczniki i przechowywane wiersze)."""
    entry = result.files.get(path)
    if entry is None:
        entry = result.files[path] = {"count": 0, "items": []}
        result.order.append(path)
    number = data.get("line_number") or 0
    text = _text_of(data.get("lines")).rstrip("\n")
    submatches = data.get("submatches", [])
    if kind == "match":
        entry["count"] += max(len(submatches), 1)
        result.matches_total += max(len(submatches), 1)
    if result.stored >= options.store_max:
        return
    offset = data.get("absolute_offset", 0)
    if kind == "match" and options.only_matching:
        for sub in submatches:
            entry["items"].append(("m", number, _text_of(sub.get("match")), offset + sub.get("start", 0)))
            result.stored += 1
        return
    for index, line in enumerate(text.split("\n") if "\n" in text else [text]):
        entry["items"].append(("m" if kind == "match" else "c", number + index, line, offset))
        result.stored += 1


def _read_json_stream(stream: IO[bytes], result: GrepResult, options: GrepOptions, blocked: Callable[[str], bool],
                      files_seen: list[int] | None = None) -> None:
    """Zdarzenia JSON `rg` (match, context, summary) składane w wynik; ścieżki chronione są pomijane.

    `files_seen` (opcjonalny jednoelementowy licznik dla powiadomień postępu) rośnie przy każdym zdarzeniu `begin`."""
    for raw in stream:
        try:
            event = json.loads(raw)
        except ValueError:
            continue
        kind, data = event.get("type"), event.get("data", {})
        if kind == "begin" and files_seen is not None:
            files_seen[0] += 1
        if kind in ("match", "context"):
            path = _text_of(data.get("path"))
            if not blocked(path):
                _store_event(result, options, kind, data, path)
        elif kind == "summary":
            stats = data.get("stats", {})
            result.files_searched = stats.get("searches", 0)
            result.elapsed_ms = int(stats.get("elapsed", {}).get("nanos", 0) / 1e6 + stats.get("elapsed", {}).get("secs", 0) * 1000)


def _pipes(process: subprocess.Popen[bytes]) -> tuple[IO[bytes], IO[bytes]]:
    if process.stdout is None or process.stderr is None:
        raise OSError("Podproces wyszukiwania nie ma otwartych potoków.")
    return process.stdout, process.stderr


def _grep_environment() -> dict[str, str]:
    return {"PATH": config.raw("PATH", "/usr/bin:/bin"), "LC_ALL": "C.UTF-8", "HOME": config.raw("HOME", mcp_environment.temp_dir())}


def run_grep(options: GrepOptions, protected: Callable[[str], bool]) -> GrepResult:
    """Uruchamia `rg` (JSON) i składa wynik; wpisy ścieżek chronionych są odrzucane (pas i szelki obok `--glob '!…'`)."""
    result = GrepResult()
    program = files_ops.find_program(options.backend)
    if not program:
        raise FileNotFoundError(f"Program wyszukiwania {options.backend} jest niedostępny.")
    started = time.monotonic()
    process = subprocess.Popen([program, *build_rg_args(options)], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               env=_grep_environment(), stdin=subprocess.DEVNULL, text=False)

    def expire() -> None:
        result.timed_out = True
        process.kill()

    timer = threading.Timer(options.timeout_s, expire)
    timer.daemon = True
    timer.start()
    protected_cache: dict[str, bool] = {}
    hidden: set[str] = set()

    def blocked(path: str) -> bool:
        if path not in protected_cache:
            protected_cache[path] = protected(path)
            if protected_cache[path]:
                hidden.add(path)
        return protected_cache[path]

    files_seen = [0]

    def grep_progress_text() -> str:
        elapsed = int(time.monotonic() - started)
        return (f"przeszukuję · {files_seen[0]} plików · {result.matches_total} trafień · "
                f"{elapsed // 3600:02d}:{elapsed % 3600 // 60:02d}:{elapsed % 60:02d}")

    try:
        out, err = _pipes(process)
        with mcp_notify.ticker(grep_progress_text, total=options.timeout_s):
            if options.files_without_match:
                result.without_match = [path for path in (raw.decode("utf-8", "replace").rstrip("\n") for raw in out) if path and not blocked(path)]
                files_seen[0] = len(result.without_match)
            else:
                _read_json_stream(out, result, options, blocked, files_seen)
        out.close()
        error_text = err.read().decode("utf-8", "replace").strip()
        code = process.wait()
    finally:
        timer.cancel()
        if process.poll() is None:
            process.kill()
    if code == 2 and error_text and not result.matches_total and not result.without_match:
        result.error = error_text.split("\n")[0][:300]
    if not result.elapsed_ms:
        result.elapsed_ms = int((time.monotonic() - started) * 1000)
    result.hidden_by_policy = len(hidden)
    return result


def collapse_blocks(items: list[GrepItem], context: bool) -> list[GrepItem]:
    """Zwraca elementy jednego pliku z separatorem `--` między nieciągłymi blokami kontekstu."""
    if not context:
        return items
    result: list[GrepItem] = []
    previous = None
    for item in items:
        if previous is not None and item[1] > previous + 1:
            result.append(("s", 0, "--", 0))
        result.append(item)
        previous = item[1]
    return result


class GrepLineOptions(TypedDict, total=False):
    """Klasa opisuje opcje składania wierszy wyniku `grep_lines` (argumenty nazwane)."""

    numbers: bool
    max_columns: int
    context: bool
    dedupe: bool
    count_by: str
    enclosing: Callable[[str, int], str] | None
    sort: str


def _ordered_paths(result: GrepResult, sort: str) -> list[str]:
    order = list(result.order)
    if sort == "mtime":
        order.sort(key=lambda p: -(os.stat(p).st_mtime if os.path.exists(p) else 0))
    elif sort == "path":
        order.sort()
    return order


def _count_rows(result: GrepResult, order: list[str], count_by: str, style: str) -> list[str]:
    counter: dict[str, int] = {}
    for path in order:
        key = (os.path.splitext(path)[1].lower() or "(brak)") if count_by == "ext" else os.path.dirname(path) if count_by == "dir" else path
        counter[key] = counter.get(key, 0) + result.files[path]["count"]
    return [f"{key}\t{count}" if style == "compact" else f"{key}:{count}" for key, count in sorted(counter.items(), key=lambda i: (-i[1], i[0]))]


def _dedupe_rows(result: GrepResult, order: list[str], max_columns: int) -> list[str]:
    groups: dict[str, list[str]] = {}
    for path in order:
        for kind, number, text, _ in result.files[path]["items"]:
            if kind == "m":
                groups.setdefault(text.strip(), []).append(f"{path}:{number}")
    rows = []
    for text, where in sorted(groups.items(), key=lambda i: (-len(i[1]), i[0])):
        shown = ",".join(where[:5]) + (f",+{len(where) - 5}" if len(where) > 5 else "")
        rows.append(f"{files_ops.truncate_line(text, max_columns)}\t×{len(where)}\t{shown}")
    return rows


def _content_rows(result: GrepResult, order: list[str], style: str, options: GrepLineOptions) -> list[str]:
    numbers, max_columns, enclosing = options.get("numbers", True), options.get("max_columns", 0), options.get("enclosing")
    lines: list[str] = []
    for path in order:
        items = collapse_blocks(result.files[path]["items"], options.get("context", False))
        if style == "compact":
            lines.append(path)
        for kind, number, text, _ in items:
            if kind == "s":
                lines.append("--")
                continue
            body = files_ops.truncate_line(text, max_columns)
            symbol = enclosing(path, number) if enclosing is not None and kind == "m" else ""
            body = f"{body}\t@{symbol}" if symbol else body
            sep = ":" if kind == "m" else "-"
            if style == "compact":
                lines.append(f"  {number}{sep}{body}" if numbers else f"  {body}")
            else:
                lines.append(f"{path}{sep}{number}{sep}{body}" if numbers else f"{path}{sep}{body}")
    return lines


def grep_lines(result: GrepResult, mode: str, style: str, **options: Unpack[GrepLineOptions]) -> list[str]:
    """Zwraca wiersze wyniku według `output_mode` (content|files_with_matches|count) i stylu (`text`: plik:wiersz:tekst; `compact`: grupy)."""
    order = _ordered_paths(result, options.get("sort", ""))
    if options.get("count_by"):
        return _count_rows(result, order, options["count_by"], style)
    if mode == "files_with_matches":
        return [path for path in order if result.files[path]["count"]]
    if mode == "count":
        return [f"{path}\t{result.files[path]['count']}" if style == "compact" else f"{path}:{result.files[path]['count']}"
                for path in order if result.files[path]["count"]]
    if options.get("dedupe"):
        return _dedupe_rows(result, order, options.get("max_columns", 0))
    return _content_rows(result, order, style, options)


def python_enclosing(cache: dict[str, Any]) -> Callable[[str, int], str]:
    """Zwraca funkcję, która dla pary (ścieżka, wiersz) podaje nazwę kwalifikowaną najgłębszej klasy lub funkcji Pythona obejmującej wiersz."""
    import ast

    def lookup(file: str, line: int) -> str:
        if not file.endswith((".py", ".pyi")):
            return ""
        if file not in cache:
            try:
                with open(file, encoding="utf-8", errors="replace") as stream:
                    cache[file] = [(s, e, q) for s, e, _, _, _, q in files_ops._python_nodes(ast.parse(stream.read()))]
            except (OSError, SyntaxError, ValueError):
                cache[file] = []
        best = ""
        for start, end, qualified in cache[file]:
            if start <= line <= end and len(qualified) >= len(best):
                best = qualified
        return best

    return lookup


STAT_COLUMNS = ("exists", "type", "size", "mtime", "mode", "account", "symlink", "sha256", "lines", "encoding", "eol", "protected")


def _file_kind(mode: int) -> str:
    if stat_module.S_ISLNK(mode):
        return "l"
    if stat_module.S_ISDIR(mode):
        return "d"
    return "f" if stat_module.S_ISREG(mode) else "o"


def _account_name(uid: int) -> str:
    try:
        import pwd
        return pwd.getpwuid(uid).pw_name
    except (ImportError, KeyError):
        return str(uid)


def stat_entry(path: str, columns: list[str], want_hash: bool = False) -> dict[str, Any]:
    """Zwraca metadane jednej ścieżki (bez treści). Dla nieistniejącej ścieżki zwraca tylko pole `exists: false`."""
    entry: dict[str, Any] = {"path": path}
    try:
        info = os.lstat(path)
    except OSError:
        entry["exists"] = False
        return entry
    entry["exists"] = True
    kind = _file_kind(info.st_mode)
    entry["type"] = kind
    entry["size"] = info.st_size
    entry["mtime"] = files_ops.iso_utc(info.st_mtime)
    entry["mode"] = oct(stat_module.S_IMODE(info.st_mode))[2:]
    if "account" in columns:
        entry["account"] = _account_name(info.st_uid)
    if "symlink" in columns and kind == "l":
        entry["symlink"] = os.readlink(path)
    if kind == "f" and ({"sha256", "lines", "encoding", "eol"} & set(columns) or want_hash):
        try:
            scan = files_ops.scan_file(path)
        except OSError:
            return entry
        entry["sha256"] = scan["sha256"]
        entry["lines"] = scan["lines"]
        entry["eol"] = scan["eol"]
        file_kind, _ = files_ops.classify(path, scan["head"])
        entry["encoding"] = files_ops.guess_encoding(scan["head"]) if file_kind in ("text", "notebook") else file_kind
    return entry

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
