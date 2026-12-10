# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/programs/src/danaco_programs/programs_catalog_tools.py
# Responsibility:   Narzędzia katalogu programu Programs: SearchPrograms, ProgramsDescribe, ProgramsCatalog i narzędzia kategorii Programs<Kategoria>.
# Dependencies:     services/programs/src/danaco_programs/programs_index.py, services/programs/src/danaco_programs/programs_settings.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Narzędzia katalogu programu Programs: wyszukiwanie, karta programu ze skillem, wykaz kategorii i wykazy programów kategorii.

Wynik każdego narzędzia przechodzi przez `programs_settings.deliver`, którą usługa zdalna zastępuje ucięciem wyniku."""
from __future__ import annotations

import json
import os
import pathlib
import re

from danaco_core import config, mcp_resources, naming
from danaco_core import mcp_core as core
from danaco_core.assignment import category_key
from danaco_programs import programs_settings as settings
from danaco_programs import prompts as programs_prompts
from danaco_programs.programs_index import INDEX, optional_skill
from danaco_programs.programs_settings import (CATEGORIES_FILE, CATEGORY_NAMES_FILE, CATEGORY_QUERY_LIMIT, CATEGORY_TEXT_LIMIT, DESCRIBE_LIMIT,
                                               GROUP_LIMIT, LIST_LIMIT, LOCAL, READ_HINT, SKILL_MARGIN, TOOL_NAMES, ArgumentError,
                                               catalog_path, clip, tool_ref)


def with_warning(text: str) -> str:
    """Funkcja dokleja do wyniku ostrzeżenie o nieudanej synchronizacji katalogu z hostem programów (tryb remote)."""
    return f"{INDEX.warning}\n{text}" if INDEX.warning else text


def text_argument(arg: dict, name: str, required: bool = False, low: int = 1, high: int = 1000) -> str:
    """Funkcja zwraca pole tekstowe wywołania o długości od `low` do `high`; brak pola wymaganego albo zła długość daje ArgumentError."""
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
    """Funkcja dokłada odnośniki `resource_link` do skilli pozycji wyniku w kolejności wyniku (powtórzenia usuwa rdzeń).

    Odnośnik wskazuje zasób `danaco://programs/skill/<nazwa>`, gdy ten proces go obsługuje, a w przeciwnym razie plik SKILL.md (`file://`)."""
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
    """Funkcja obsługuje narzędzie SearchPrograms i zwraca wykaz pasujących programów i skilli; nieznana kategoria daje ArgumentError."""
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
    return settings.deliver(with_warning("\n".join(lines)), "search")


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
    room = max(settings.RESULT_LIMIT - sum(len(p) for p in shown) - SKILL_MARGIN, 1000)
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


def describe_target(requested: str) -> tuple[str, dict | None, dict | None]:
    """Funkcja zwraca nazwę główną, wpis rejestru i widoczny skill dla nazwy programu, wrappera albo skilla; brak daje None."""
    name = INDEX.resolve_name(requested)
    entry = INDEX.entries.get(name)
    skill = INDEX.skills.get(INDEX.entry_skill(name) or name) if entry else INDEX.skills.get(requested)
    if skill and (skill["name"] in INDEX.hidden_skills or skill["name"] in INDEX.machine_hidden):
        skill = None
    return name, entry, skill


def tool_describe(arg: dict) -> str:
    """Funkcja obsługuje narzędzie ProgramsDescribe i zwraca kartę programu ze skillem albo wykaz podobnych nazw."""
    INDEX.refresh()
    requested = text_argument(arg, "name", required=True, high=120)
    include_skill = boolean_argument(arg, "include_skill", True)
    name, entry, skill = describe_target(requested)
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
    return settings.deliver("\n\n".join(parts), "describe")


def category_line(name: str, category: dict) -> str:
    """Funkcja zwraca wiersz wykazu kategorii z liczbą programów i opisem skróconym do GROUP_LIMIT."""
    return f"- {name} ({category['count']}): {clip(category.get('description', ''), GROUP_LIMIT)}".rstrip(": ")


def tool_categories(arg: dict) -> str:
    """Funkcja obsługuje ProgramsCatalog bez pola `category` i zwraca wykaz kategorii od najliczniejszej."""
    INDEX.refresh()
    lines = [f"Kategorie katalogu ({len(INDEX.entries)} poleceń, {len(INDEX.skills) - len(INDEX.hidden_skills)} skilli):"]
    lines += [category_line(n, c) for n, c in sorted(INDEX.categories.items(), key=lambda x: -x[1]["count"])]
    return settings.deliver("\n".join(lines), "categories")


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
    """Funkcja zwraca wiersz wykazu programu z oznaczeniem skilla opcjonalnego i opisem skróconym do LIST_LIMIT."""
    return (f"- {name}{' [skill opcjonalny]' if optional_skill(entry) else ''}: "
            f"{clip(entry.get('short_description') or entry.get('purpose', ''), LIST_LIMIT)}")


def subcategory_noun(count: int) -> str:
    """Funkcja zwraca odmianę słowa „podkategoria” po liczbie `count`."""
    if count == 1:
        return "podkategoria"
    return "podkategorie" if count % 10 in (2, 3, 4) and count % 100 not in (12, 13, 14) else "podkategorii"


def subcategory_overview(requested: str, key: str, subcategories: list[dict], entries: list[tuple[str, dict]], describe: str) -> str:
    """Funkcja zwraca wykaz podkategorii kategorii oraz programy kategorii spoza podkategorii, aby żaden program nie został pominięty."""
    present = {name for name, _ in entries}
    covered = {program for item in subcategories for program in item.get("programs", [])}
    rest = [(n, e) for n, e in entries if n not in covered]
    visible = [item for item in subcategories if present & set(item.get("programs", []))]
    lines = [f"Kategoria {requested}: {len(visible)} {subcategory_noun(len(visible))}. Wywołanie podkategorii zwraca jej programy z opisami."]
    lines += [f"- {item['tool']}: {item['description']}" for item in visible]
    if rest:
        lines += ["", f"Programy spoza podkategorii ({len(rest)}); {describe}"] + [program_line(n, e) for n, e in rest]
    return settings.deliver("\n".join(lines), f"list-{key}")


def subcategory_programs(requested: str, key: str, item: dict | None, wanted: str, entries: list[tuple[str, dict]], describe: str) -> str:
    """Funkcja zwraca programy wybranej podkategorii; nieznana podkategoria daje ArgumentError."""
    if item is None:
        raise ArgumentError(f"Podkategoria „{wanted}” nie istnieje w kategorii {requested}.")
    names = set(item.get("programs", []))
    chosen = [(n, e) for n, e in entries if n in names]
    header = f"Podkategoria {item['tool']} ({len(chosen)}); {describe}"
    return settings.deliver("\n".join([header] + [program_line(n, e) for n, e in chosen]), f"list-{key}-{item.get('key', '')}")


def tool_list(arg: dict) -> str:
    """Funkcja obsługuje ProgramsCatalog z polem `category` i narzędzia kategorii: zwraca wykaz podkategorii albo programów.

    Kategoria z podziałem bez pola `subcategory` daje wykaz podkategorii, a z polem programy podkategorii; nieznana kategoria albo
    podkategoria daje ArgumentError."""
    INDEX.refresh()
    requested = str(arg.get("category", ""))
    key = category_key(requested)
    entries = sorted((n, e) for n, e in INDEX.entries.items() if category_key(e["_category"]) == key)
    if not entries:
        raise ArgumentError(f"Kategoria „{requested}” nie istnieje. Dostępne kategorie: {', '.join(sorted(INDEX.categories))}.")
    subcategories = load_subcategories().get(key, [])
    wanted = str(arg.get("subcategory") or "")
    describe = (f"opis i skill programu: narzędzie {tool_ref('describe')} (obowiązkowe przed użyciem, poza programami oznaczonymi "
                "„[skill opcjonalny]”).")
    if subcategories and not wanted:
        return subcategory_overview(requested, key, subcategories, entries, describe)
    if wanted:
        item = next((item for item in subcategories if wanted in (item.get("key"), item.get("tool"))), None)
        return subcategory_programs(requested, key, item, wanted, entries, describe)
    header = f"Kategoria {requested} ({len(entries)}); {describe}"
    return settings.deliver("\n".join([header] + [program_line(n, e) for n, e in entries]), f"list-{key}")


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
        """Funkcja obsługuje narzędzie kategorii: z polem `query` wyszukuje w kategorii, bez niego zwraca wykaz programów."""
        query = text_argument(arg, "query", low=2, high=200)
        if query:
            return tool_search({"query": query, "category": category, "limit": CATEGORY_QUERY_LIMIT})
        return tool_list({"category": category, "subcategory": text_argument(arg, "subcategory", high=120)})
    handler.__name__ = f"tool_category_{category_key(category)}"
    return handler


def category_text(category: str, info: dict) -> str:
    """Funkcja zwraca opis narzędzia kategorii w układzie kontraktu opisów.

    Pierwszy wiersz to pierwsze zdanie opisu kategorii z categories.json (najwyżej CATEGORY_TEXT_LIMIT znaków), dalej są `# Instrukcje`
    i zdanie „NIE …”."""
    description = " ".join(str(info.get("description", "")).split())
    first = re.split(r"(?<=[.!?])\s", description, maxsplit=1)[0]
    summary = clip(first, CATEGORY_TEXT_LIMIT) or f"Programy kategorii {category}."
    refs = {key: tool_ref(key) for key in TOOL_NAMES}
    return (f"{summary}\n\n# Instrukcje\n"
            "- Bez pola `query` zwraca wszystkie programy kategorii z oznaczeniem „[skill opcjonalny]” i jednym zdaniem przeznaczenia; "
            f"pole `query` zawęża wykaz do programów pasujących do słów kluczowych.\n- Przed użyciem programu należy odczytać jego kartę "
            f"narzędziem {refs['describe']}.\n\nNIE należy używać do szukania w całym katalogu; służy do tego {refs['search']}.")

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
