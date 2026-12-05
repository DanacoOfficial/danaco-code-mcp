# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/programs/src/danaco_programs/prompts.py
# Responsibility:   Prompty MCP (`prompts/list`, `prompts/get`) i zasoby katalogu oraz skilli programu Programs.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Prompty MCP (`prompts/list`, `prompts/get`) i zasoby katalogu oraz skilli programu Programs.

Widok katalogu (`Source`) przekazuje serwer programu przez `bind`. Zmienne: `DANACO_CODE_MCP_PROGRAMS_PROMPTS` (1), `DANACO_CODE_MCP_PROGRAMS_PROMPTS_MAX` (100).
"""
from __future__ import annotations

import dataclasses
import os
import pathlib
import re
import threading
from collections.abc import Callable
from typing import Any

from danaco_core import assignment, mcp_core, mcp_guard, mcp_resources
from danaco_programs import legacy_names

METHODS = ("prompts/list", "prompts/get")
CODE_INVALID = -32602
CODE_INTERNAL = -32603
DEFAULT_MAX = 100
NAME_LIMIT = 64
DESCRIPTION_LIMIT = 250
MARKDOWN = "text/markdown"
CATALOG_URI = "danaco://programs/catalog"
SKILL_PREFIX = "danaco://programs/skill/"
ARGUMENT = {"name": legacy_names.PROMPT_TASK_ARGUMENT, "description": "Zadanie do wykonania tym skillem (opcjonalne).", "required": False}


class PromptError(Exception):
    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code, self.message = code, message


@dataclasses.dataclass(frozen=True)
class Skill:
    name: str
    directory: str
    title: str
    description: str
    file: str


@dataclasses.dataclass
class Source:
    index: Any
    category_order: Callable[[], list[str]]
    clip: Callable[[str, int], str]
    catalog_text: Callable[[], str]


_LOCK = threading.RLock()
_STATE: dict[str, Any] = {"source": None}
_NAMES: dict[str, str] = {}
_SENTENCES: dict[tuple[str, int], str] = {}


def bind(source: Source) -> None:
    with _LOCK:
        _STATE["source"] = source


def _source() -> Source:
    source = _STATE["source"]
    if source is None:
        raise PromptError(CODE_INTERNAL, "ERR internal: katalog programów nie jest podłączony.")
    return source


def enabled() -> bool:
    return bool(mcp_core.setting("PROGRAMS", "PROMPTS", default=True, kind="bool") is True)


def maximum() -> int:
    return max(1, int(mcp_core.setting("PROGRAMS", "PROMPTS_MAX", default=DEFAULT_MAX, kind="int")))


def prompt_name(directory: str, used: set[str]) -> str:
    base = re.sub(r"[^a-zA-Z0-9_-]", "-", directory)[:NAME_LIMIT] or "skill"
    name, number = base, 1
    while name in used:
        number += 1
        suffix = f"-{number}"
        name = base[:NAME_LIMIT - len(suffix)] + suffix
    return name


def first_sentence(path: str) -> str:
    """Zwraca pierwsze zdanie treści SKILL.md (po nagłówku YAML, bez wierszy tytułów); pusty napis, gdy pliku brak."""
    try:
        stamp = os.stat(path).st_mtime_ns
        cached = _SENTENCES.get((path, stamp))
        if cached is not None:
            return cached
        text = pathlib.Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    if text.startswith("---"):
        end = text.find("\n---", 3)
        text = text[end + 4:] if end >= 0 else ""
    paragraph: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith(("#", "---", "```", "|")):
            if paragraph:
                break
            continue
        paragraph.append(stripped)
    sentence = re.split(r"(?<=[.!?])\s", " ".join(paragraph), maxsplit=1)[0]
    _SENTENCES[(path, stamp)] = sentence
    return sentence


def skills() -> list[Skill]:
    """Zwraca skille przydziału w kolejności: kategoria (jak categories.json), nazwa programu; potem skille wspólne bez programu według nazwy."""
    source = _source()
    index = source.index
    index.refresh()
    ranks = {assignment.category_key(name): number for number, name in enumerate(source.category_order())}

    def order(item: tuple[str, dict]) -> tuple[int, str, str]:
        key = assignment.category_key(item[1]["_category"])
        return ranks.get(key, len(ranks)), key, item[0]

    by_skill: dict[str, list[tuple[str, dict]]] = {}
    for name, entry in sorted(index.entries.items(), key=order):
        directory = index.entry_skill(name)
        if directory:
            by_skill.setdefault(directory, []).append((name, entry))
    standalone = sorted(name for name in index.skills if name not in index.full_entries and name not in index.linked_skills
                        and name not in index.machine_hidden)
    used: set[str] = set()
    result: list[Skill] = []
    for directory in [*by_skill, *standalone]:
        meta = index.skills[directory]
        programs = by_skill.get(directory)
        if programs:
            first_name, first = programs[0]
            title = first_name if len(programs) == 1 else directory
            text = str(first.get("short_description") or first.get("purpose") or meta.get("description") or "")
        else:
            title, text = directory, first_sentence(meta["file"]) or str(meta.get("description") or "")
        name = prompt_name(directory, used)
        used.add(name)
        result.append(Skill(name, directory, title, source.clip(text, DESCRIPTION_LIMIT), meta["file"]))
    with _LOCK:
        _NAMES.clear()
        _NAMES.update({skill.name: skill.directory for skill in result})
    return result


def find(name: str) -> Skill | None:
    return next((skill for skill in skills() if skill.name == name), None)


def prompts_list() -> dict[str, Any]:
    return {"prompts": [{"name": skill.name, "title": skill.title, "description": skill.description, "arguments": [dict(ARGUMENT)]}
                        for skill in skills()[:maximum()]]}


def _cut(data: bytes, omitted: int) -> tuple[bytes, int]:
    end = data.rfind(b"\n") + 1
    return (data[:end], omitted + len(data) - end) if omitted and end > 0 else (data, omitted)


def skill_text(skill: Skill) -> str:
    """Zwraca treść SKILL.md do `RESOURCES_MAX_BYTES` (ucięta do pełnego wiersza z dopiskiem), po maskowaniu poświadczeń."""
    try:
        with open(skill.file, "rb") as stream:
            size = os.fstat(stream.fileno()).st_size
            data = stream.read(mcp_resources.max_bytes())
    except FileNotFoundError:
        raise PromptError(CODE_INVALID, f"ERR not_found: skill {mcp_guard.mask(skill.name)}: plik SKILL.md nie istnieje.") from None
    except OSError as error:
        raise PromptError(CODE_INTERNAL, f"ERR internal: {error.strerror or error.__class__.__name__}.") from None
    data, omitted = _cut(data, max(0, size - len(data)))
    text = data.decode("utf-8", "replace")
    if mcp_core.mask_results_enabled():
        text = mcp_guard.mask_result(text)[0]
    if omitted:
        text += ("" if text.endswith("\n") or not text else "\n") + f"…[+{omitted} bajtów, plik={skill.file}]"
    return text


def prompts_get(params: dict[str, Any]) -> dict[str, Any]:
    name = params.get("name")
    if not isinstance(name, str) or not name.strip():
        raise PromptError(CODE_INVALID, "ERR invalid_argument: pole name musi być niepustym napisem.")
    arguments = params.get("arguments")
    arguments = {} if arguments is None else arguments
    if not isinstance(arguments, dict):
        raise PromptError(CODE_INVALID, "ERR invalid_argument: pole arguments musi być obiektem.")
    task = arguments.get(legacy_names.PROMPT_TASK_ARGUMENT)
    if task is not None and not isinstance(task, str):
        raise PromptError(CODE_INVALID, f"ERR invalid_argument: argument {legacy_names.PROMPT_TASK_ARGUMENT} musi być napisem.")
    skill = find(name)
    if skill is None:
        raise PromptError(CODE_INVALID, f"ERR not_found: skill {mcp_guard.mask(name)} nie należy do przydziału tego profilu albo nie istnieje.")
    messages = [{"role": "user", "content": {"type": "text", "text": skill_text(skill)}}]
    if task and task.strip():
        messages.append({"role": "user", "content": {"type": "text", "text": f"{legacy_names.PROMPT_TASK_PREFIX}{task}"}})
    return {"description": skill.description, "messages": messages}


def call(method: str, params: dict[str, Any]) -> dict[str, Any]:
    return prompts_list() if method == "prompts/list" else prompts_get(params)


def _limited(text: str) -> str:
    data = text.encode("utf-8")
    limit = mcp_resources.max_bytes()
    if len(data) <= limit:
        return text
    data, omitted = _cut(data[:limit], len(data) - limit)
    return data.decode("utf-8", "replace") + f"\n…[+{omitted} bajtów]"


def _skill_items() -> list[dict[str, Any]]:
    return [{"uri": SKILL_PREFIX + skill.name, "name": skill.name, "description": skill.description, "mimeType": MARKDOWN}
            for skill in skills()]


def _read_skill(uri: str, params: dict[str, str]) -> Any:
    requested = params.get(legacy_names.SKILL_TEMPLATE_VARIABLE, "")
    skill = find(requested)
    if skill is None:
        raise FileNotFoundError(requested)
    return pathlib.Path(skill.file), MARKDOWN


def register_resources() -> None:
    """Rejestruje zasoby katalogu w `mcp_resources` (idempotentnie): wykaz i skille przydziału."""
    source = _source()
    mcp_resources.register(mcp_resources.Provider(
        CATALOG_URI, "catalog", "Katalog programów przydziału: kategorie i programy każdej kategorii.", MARKDOWN,
        lambda: [{"uri": CATALOG_URI, "name": "catalog"}], lambda uri, params: (_limited(source.catalog_text()), MARKDOWN)))
    mcp_resources.register(mcp_resources.Provider(
        SKILL_PREFIX + "{" + legacy_names.SKILL_TEMPLATE_VARIABLE + "}", "skill", "SKILL.md skilla z przydziału profilu.", MARKDOWN, _skill_items, _read_skill))

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
