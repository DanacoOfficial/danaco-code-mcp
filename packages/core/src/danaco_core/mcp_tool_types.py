# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           packages/core/src/danaco_core/mcp_tool_types.py
# Responsibility:   Typy narzędzi rdzenia MCP: wynik, kontekst wywołania, specyfikacja narzędzia i pola wspólne.
# Dependencies:     packages/core/src/danaco_core/mcp_settings.py, packages/core/src/danaco_core/mcp_arguments.py, packages/core/src/danaco_core/mcp_overflow.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Typy narzędzi rdzenia MCP: wynik (`ToolResult`), kontekst wywołania (`Context`) i specyfikacja narzędzia (`ToolSpec`).

Macierz `COMMON_MATRIX` i poziom schematu `DANACO_CODE_MCP_CORE_SCHEMA_LEVEL` (basic, standard, full) wyznaczają pola wspólne
wstrzykiwane do schematu wejścia. Moduł sprawdza też dane wyniku względem schematu wyjścia i wybiera pola `fields`.
"""
from __future__ import annotations


import dataclasses
from collections.abc import Callable, Collection
from typing import Any

from danaco_core import cache
from danaco_core import mcp_environment
from typing import TYPE_CHECKING

from danaco_core.mcp_arguments import schema
from danaco_core.mcp_overflow import link_item
from danaco_core.mcp_settings import ERROR_CODES, ToolError, setting, structured_output

if TYPE_CHECKING:
    from danaco_core.mcp_core import Server


_ALL = None
COMMON_MATRIX: dict[str, set[str] | None] = {
    "verbosity": _ALL,
    "fields": {"read", "glob", "grep", "shell", "shell_job", "web_fetch", "web_search", "task_get", "task_list", "stat", "report", "status"},
    "format": {"read", "glob", "grep", "notebook_edit", "shell", "shell_job", "web_fetch", "web_search", "task_create", "task_get",
               "task_list", "task_update", "stat", "report", "status"},
    "meta": _ALL,
    "budget_tokens": {"read", "glob", "grep", "shell", "shell_job", "web_fetch", "web_search", "notebook_edit", "task_list", "report"},
    "unchanged_since": {"read", "glob", "grep", "web_fetch", "web_search", "notebook_edit", "task_get", "task_list", "stat", "report",
                        "status"},
    "cursor": {"glob", "grep", "shell_job", "web_search", "report", "task_list"},
    "save_to": {"glob", "grep", "read", "notebook_edit", "shell", "shell_job", "web_fetch", "web_search", "task_list", "edit", "report"},
    "note": {"write", "edit", "notebook_edit", "shell", "task_create", "task_update"},
}
#: Poziom pola wspólnego określa litera: V oznacza zawsze (także basic), S standard i full, F tylko full.
COMMON_LEVELS = {"verbosity": "V", "fields": "S", "format": "S", "meta": "F", "budget_tokens": "F", "unchanged_since": "S",
                 "cursor": "S", "save_to": "S", "note": "F"}
COMMON_FIELDS: dict[str, tuple[dict[str, Any], str]] = {
    "verbosity": ({"type": "string", "enum": ["quiet", "normal", "verbose"], "default": "normal",
                   "description": "Szczegółowość wyniku: quiet, normal albo verbose. Domyślnie normal."},
                  "Quiet daje samo potwierdzenie, verbose dodaje wiersz nagłówkowy."),
    "fields": ({"type": "array", "items": {"type": "string"},
                "description": "Nazwy pól wyniku do zwrócenia; reszta pomijana. Domyślnie wszystkie."},
               "Nieznana nazwa daje błąd z listą dozwolonych."),
    "format": ({"type": "string", "enum": ["text", "json", "markdown", "compact"], "default": "text",
                "description": "Format tekstu wyniku: text, json, markdown albo compact. Domyślnie text."},
               "Compact pomija ozdobniki i puste pola."),
    "meta": ({"type": "string", "enum": ["none", "min", "full"], "default": "min",
              "description": "Zakres bloku meta: none, min albo full. Domyślnie min."},
             "Full dodaje wersję, identyfikatory i szacunek tokenów."),
    "budget_tokens": ({"type": "integer", "minimum": 0, "default": 0,
                       "description": "Przybliżony limit tokenów wyniku; 0 wyłącza. Domyślnie 0."},
                      "Nadwyżka trafia do pliku wskazanego w wyniku."),
    "unchanged_since": ({"type": "string",
                         "description": "Etag poprzedniego wyniku; zgodny daje wynik bez treści. Domyślnie brak."},
                        "Wartość none wymusza pełną treść."),
    "cursor": ({"type": "string", "description": "Wartość cursor lub next_cursor z poprzedniego wyniku. Domyślnie od początku."},
               "Kursor wygasa po 300 s (DANACO_CODE_MCP_CORE_CURSOR_TTL_S)."),
    "save_to": ({"type": "string", "description": "Plik zapisu wyniku; w wyniku tylko ścieżka i podgląd. Domyślnie brak."},
                "Ścieżka względna wskazuje katalog wyników sesji."),
    "note": ({"type": "string", "maxLength": 160, "description": "Cel wywołania (jedno zdanie, do 160 znaków). Domyślnie brak."},
             "Trafia do dziennika aktywności."),
}
LEVEL_ORDER = {"basic": ("B", "V"), "standard": ("B", "V", "S"), "full": ("B", "V", "S", "F")}
ENVELOPE_PROPERTIES: dict[str, Any] = {
    "ok": {"type": "boolean"}, "meta": {"type": "object"}, "digest": {"type": "string"}, "saved_to": {"type": "string"},
    "unchanged": {"type": "boolean"}, "etag": {"type": "string"}, "next_cursor": {"type": "string"},
    "error": {"type": "object", "properties": {"code": {"type": "string", "enum": list(ERROR_CODES)}, "message": {"type": "string"},
                                               "hint": {"type": "string"}, "detail": {"type": "string"}}, "required": ["code", "message"]},
    "activity": {"type": "object"}, "danaco": {"type": "object"},
}
ECHO_FIELDS = ("content", "old_string", "new_string", "command", "stdin", "url", "query")


def schema_level() -> str:
    return str(setting("CORE", "SCHEMA_LEVEL", default="standard", choices=("basic", "standard", "full")))


def short_name(name: str) -> str:
    """Zwraca klucz macierzy pól wspólnych: nazwa źródłowa bez `danaco_` albo odwzorowanie nazwy po zbudowaniu (`naming.LEGACY_SHORT`)."""
    from danaco_core import naming
    return naming.legacy_short(name)


@dataclasses.dataclass
class ToolResult:
    """Klasa przenosi wynik narzędzia nowego typu: dane (do `structuredContent`), treść istotną (do tekstu) i wskazówki dla rdzenia."""

    data: dict[str, Any] = dataclasses.field(default_factory=dict)
    text: str | None = None          # Pole zawiera treść istotną; None oznacza potwierdzenie z `confirm`.
    confirm: dict[str, str] | None = None  # Pole zawiera potwierdzenia w postaci {"quiet": "OK …", "compact": "OK …"}.
    markdown: str | None = None      # Pole zawiera postać dla format=markdown.
    summary: str | None = None       # Pole zawiera postać dla trybu tekstu summary.
    digest: str = ""                 # Pole zawiera zdanie po polsku do dziennika aktywności.
    etag: str = ""                   # Pole zawiera skrót treści do `unchanged_since`.
    next_cursor: str = ""
    control: list[str] = dataclasses.field(default_factory=list)  # Pole zawiera linie sterujące (ucięcie, warn:, unblocked:).
    truncated: bool = False
    cached: bool = False
    hidden_by_policy: int = 0
    saved_tokens_est: int = 0
    limits_hit: list[str] = dataclasses.field(default_factory=list)
    target: str = ""                 # Pole zawiera cel w skrócie do wiersza strumienia.
    ref: str = ""
    detail: list[str] = dataclasses.field(default_factory=list)
    status: str = ""                 # Wymusza status zdarzenia (ok, unchanged, error, denied, limit, running, exited, stopped).
    hint: str = ""
    saved: dict[str, Any] | None = None  # Wypełnia rdzeń przy save_to.
    allow_save: bool = True          # False: wynik nie nadaje się do save_to (na przykład potwierdzenie).
    verbatim: list[str] | str = dataclasses.field(default_factory=list)  # Pole zawiera treść dosłowną (dokument, plik, strona) w `text`; lint ją pomija.
    blocks: list[dict[str, Any]] = dataclasses.field(default_factory=list)  # Pole zawiera dodatkowe bloki content (na przykład obraz) po bloku tekstowym; występują tylko bez błędu.
    is_error: bool = False           # True: odpowiedź ma isError:true i ok:false mimo wyniku (na przykład kod wyjścia polecenia ≠ 0).
    links: list[dict[str, str]] = dataclasses.field(default_factory=list)  # Pole zawiera odnośniki do plików wyniku jako bloki `resource_link` po bloku tekstowym.

    def add_link(self, path_or_uri: str, description: str = "", mime: str = "", name: str = "") -> None:
        """Dodaje odnośnik do pliku wyniku (ścieżka bezwzględna, `file://` albo `danaco://`); rdzeń wylicza `uri`, `name` i `mimeType`."""
        self.links.append(link_item(path_or_uri, description, mime, name))


@dataclasses.dataclass
class Context:
    """Klasa niesie kontekst wywołania przekazywany obsłudze narzędzia nowego typu."""

    server: Server
    spec: ToolSpec
    session: str
    request_id: str
    verbosity: str
    fmt: str
    meta: str
    fields: list[str] | None
    budget_tokens: int
    unchanged_since: str
    cursor: str
    save_to: str
    note: str

    @property
    def area(self) -> str:
        return self.server.area or "CORE"

    def setting(self, param: str, call_value: Any = None, default: Any = None, kind: str = "str",
                choices: Collection[str] | None = None) -> Any:
        """Metoda zwraca ustawienie obszaru serwera według hierarchii `setting`."""
        return setting(self.area, param, call_value, default, kind, choices)

    @property
    def snapshots(self) -> cache.SnapshotStore:
        return self.server.snapshots

    @property
    def content_cache(self) -> cache.ContentCache:
        return self.server.content_cache


@dataclasses.dataclass
class ToolSpec:
    """Opis narzędzia nowego typu; pola wspólne dokłada rdzeń według macierzy i poziomu schematu."""

    name: str
    handler: Callable[[dict[str, Any], Context], Any]
    title: str
    description: str
    properties: dict[str, Any]
    required: list[str] = dataclasses.field(default_factory=list)
    annotations: dict[str, Any] = dataclasses.field(default_factory=dict)
    result_properties: dict[str, Any] = dataclasses.field(default_factory=dict)
    kind: str = "read"
    common: list[str] | None = None
    levels: dict[str, str] = dataclasses.field(default_factory=dict)  # Pole zawiera poziom pól własnych: B (domyślnie), S albo F.
    target: Callable[[dict[str, Any]], str] | None = None
    etag_line: bool = False  # True: pierwszy wiersz wyniku w trybie domyślnym niesie etag (`@ etag=…`) dla unchanged_since.
    mask_output: bool = False  # True: treść wyniku przechodzi przez wspólny filtr maskujący poświadczenia (`mcp_guard.mask_result`).

    @property
    def short(self) -> str:
        return short_name(self.name)

    def common_fields(self) -> list[str]:
        """Metoda zwraca pola wspólne narzędzia: listę `common` albo pola z macierzy COMMON_MATRIX."""
        if self.common is not None:
            return list(self.common)
        return [f for f, who in COMMON_MATRIX.items() if who is _ALL or self.short in who]

    def format_key(self) -> str:
        """Zwraca nazwę pola postaci wyniku: `format`, a przy kolizji z polem własnym `result_format`."""
        return "result_format" if "format" in self.properties else "format"

    def field_property(self, field: str) -> dict[str, Any]:
        """Metoda zwraca definicję pola wspólnego; przy DANACO_CODE_MCP_CORE_SCHEMA_COMPACT=0 opis zawiera tekst rozszerzony."""
        definition, extra = COMMON_FIELDS[field]
        definition = dict(definition)
        if str(mcp_environment.env_get("DANACO_CODE_MCP_CORE_SCHEMA_COMPACT", "1")).strip() == "0":
            definition["description"] = f"{definition['description']} {extra}"
        return definition

    def all_properties(self) -> dict[str, Any]:
        """Metoda zwraca pola własne narzędzia razem z polami wspólnymi."""
        props = dict(self.properties)
        for field in self.common_fields():
            props[self.format_key() if field == "format" else field] = self.field_property(field)
        return props

    def field_level(self, key: str) -> str:
        """Metoda zwraca poziom schematu pola (B, V, S albo F); pole bez poziomu należy do poziomu B."""
        if key in self.properties:
            return self.levels.get(key, "B")
        field = "format" if key == self.format_key() else key
        return COMMON_LEVELS.get(field, "B")

    def input_schema(self, level: str | None = None) -> dict[str, Any]:
        """Metoda zwraca schemat wejścia z polami widocznymi na poziomie `level` (domyślnie DANACO_CODE_MCP_CORE_SCHEMA_LEVEL)."""
        visible = LEVEL_ORDER[level or schema_level()]
        props = {k: v for k, v in self.all_properties().items() if self.field_level(k) in visible}
        required = [r for r in self.required if r in props]
        return schema(props, required)

    def output_schema(self) -> dict[str, Any]:
        return {"type": "object", "properties": {**ENVELOPE_PROPERTIES, **self.result_properties}, "required": ["ok"]}

    def definition(self, level: str | None = None) -> dict[str, Any]:
        """Metoda zwraca definicję narzędzia do `tools/list`, ze schematem wyniku przy włączonym `structured_output`."""
        tool: dict[str, Any] = {"name": self.name, "title": self.title, "description": self.description,
                                "inputSchema": self.input_schema(level), "annotations": {"title": self.title, **self.annotations}}
        if structured_output():
            tool["outputSchema"] = self.output_schema()
        return tool


_JSON_KINDS: dict[str, type | tuple[type, ...]] = {
    "string": str, "integer": int, "number": (int, float), "boolean": bool, "object": dict, "array": list, "null": type(None),
}


def _type_matches(value: Any, declared: list[Any]) -> bool:
    """Funkcja sprawdza, czy wartość ma jeden z typów JSON Schema; wartość logiczna nie jest liczbą."""
    return any(isinstance(value, _JSON_KINDS[t]) and not (t in ("integer", "number") and isinstance(value, bool))
               for t in declared if t in _JSON_KINDS)


def check_against_schema(data: dict[str, Any], output_schema: dict[str, Any]) -> list[str]:
    """Sprawdza zgodność `structuredContent` z `outputSchema` (wymagane pola i typy pól najwyższego poziomu)."""
    problems = [f"brak pola wymaganego {name}" for name in output_schema.get("required", []) if name not in data]
    for name, definition in output_schema.get("properties", {}).items():
        if name not in data:
            continue
        declared = definition.get("type")
        kinds = declared if isinstance(declared, list) else [declared]
        if kinds != [None] and not _type_matches(data[name], kinds):
            problems.append(f"pole {name}: zły typ {type(data[name]).__name__}")
    return problems


def _dig(value: Any, path: str) -> Any:
    """Funkcja zwraca wartość spod ścieżki `a.b.c` albo None, gdy ścieżka nie istnieje."""
    for part in path.split("."):
        value = value.get(part) if isinstance(value, dict) else None
    return value


def _place(result: dict[str, Any], head: str, rest: str, value: Any) -> None:
    """Funkcja wstawia wartość pod ścieżkę `head.rest` i tworzy brakujące słowniki pośrednie."""
    node = result.setdefault(head, {})
    parts = rest.split(".")
    for part in parts[:-1]:
        node = node.setdefault(part, {})
    node[parts[-1]] = value


def select_fields(env: dict[str, Any], fields: list[str], allowed: dict[str, Any]) -> dict[str, Any]:
    """Wybiera pola wyniku (`fields`, także ścieżki `a.b`); nieznana nazwa kończy się błędem ToolError z listą dozwolonych."""
    names = [name for name in allowed if name not in ("ok", "meta", "activity", "error", "digest", "saved_to", "unchanged", "etag",
                                                      "next_cursor")]
    result: dict[str, Any] = {"ok": env.get("ok", True)}
    for field in fields:
        head, _, rest = field.partition(".")
        if head not in allowed:
            raise ToolError("invalid_argument", f"Pole fields wskazuje nieznane pole {field}. Dozwolone: {', '.join(names)}.",
                            'Podaj nazwy z listy, np. fields=["' + (names[0] if names else "ok") + '"].')
        if head not in env:
            continue
        if not rest:
            result[head] = env[head]
            continue
        value = _dig(env[head], rest)
        if value is not None:
            _place(result, head, rest, value)
    for key in ("error", "unchanged", "next_cursor", "saved_to"):
        if key in env:
            result[key] = env[key]
    return result

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
