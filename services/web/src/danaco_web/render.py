# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/web/src/danaco_web/render.py
# Responsibility:   Zamiana odpowiedzi HTTP na tekst wyniku `Fetch`.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Zamiana odpowiedzi HTTP na tekst wyniku `Fetch`: dekodowanie, HTML na markdown albo tekst, wybór treści głównej,
sekcji i fragmentów, wycinek JSON, stronicowanie. Tylko biblioteka standardowa."""
from __future__ import annotations

import dataclasses
import html.parser
import json
import re
import urllib.parse
from typing import Any

from danaco_web.http import Response, WebError

RESULT_FORMATS = ("markdown", "text", "raw", "headers", "links", "headings", "meta", "tables")
TABLE_CELL_MAX = 200     # Stała ogranicza liczbę znaków tekstu komórki w result_format=tables (dalej stoi „…”).
TABLE_HEADING_MAX = 80   # Stała ogranicza liczbę znaków nagłówka sekcji przy tabeli.
TABLE_COLSPAN_MAX = 100  # Stała ogranicza największe powtórzenie komórki z colspan.
MAX_DEPTH = 120          # Głębokość drzewa HTML; głębsze elementy są spłaszczane.
MAX_NODES = 150000       # Stała ogranicza liczbę elementów drzewa HTML.
MAX_MATCH_CHARS = 50000  # Stała ogranicza część bloku przeszukiwaną wyrażeniem find.

_META_CHARSET = re.compile(rb"""<meta[^>]+charset\s*=\s*["']?\s*([A-Za-z0-9_.:-]+)|<\?xml[^>]+encoding\s*=\s*["']([A-Za-z0-9_.:-]+)""", re.IGNORECASE)


def decode_body(body: bytes, content_type: str = "", forced: str = "") -> tuple:
    """Zwraca parę (tekst, nazwa kodowania). Kolejność wyboru to: pole charset, BOM, nagłówek Content-Type, znacznik w treści, UTF-8, cp1250."""
    candidates: list = []
    if forced:
        candidates.append(forced)
    if body.startswith(b"\xef\xbb\xbf"):
        candidates.append("utf-8-sig")
    elif body.startswith((b"\xff\xfe", b"\xfe\xff")):
        candidates.append("utf-16")
    match = re.search(r"charset\s*=\s*[\"']?([A-Za-z0-9_.:-]+)", content_type or "", re.IGNORECASE)
    if match:
        candidates.append(match.group(1))
    found = _META_CHARSET.search(body[:4096])
    if found:
        candidates.append((found.group(1) or found.group(2)).decode("ascii", "ignore"))
    for name in candidates:
        try:
            return body.decode(name), name.lower()
        except (LookupError, UnicodeDecodeError):
            continue
    try:
        return body.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        pass
    try:
        return body.decode("cp1250"), "cp1250"
    except UnicodeDecodeError:
        return body.decode("utf-8", "replace"), "utf-8"


def classify(content_type: str, body: bytes) -> str:
    """Html | json | xml | text | binary."""
    ctype = (content_type or "").split(";")[0].strip().lower()
    if ctype in ("text/html", "application/xhtml+xml"):
        return "html"
    if ctype == "application/json" or ctype.endswith("+json") or ctype in ("text/json", "application/ld+json"):
        return "json"
    if ctype in ("application/xml", "text/xml") or ctype.endswith("+xml") and ctype != "image/svg+xml":
        return "xml"
    if ctype.startswith("text/") or ctype in ("application/javascript", "application/x-javascript", "application/yaml",
                                              "application/x-yaml", "application/toml", "application/x-ndjson"):
        return "text"
    if not ctype:
        head = body[:2048]
        if b"\x00" in head:
            return "binary"
        if head.lstrip().lower().startswith((b"<!doctype html", b"<html")):
            return "html"
        return "text"
    return "binary"


VOID_TAGS = frozenset((
    "area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr",
))
SKIP_TAGS = frozenset((
    "script", "style", "noscript", "template", "svg", "iframe", "object", "canvas", "select", "datalist", "math", "audio",
    "video",
))
HEADINGS = frozenset(("h1", "h2", "h3", "h4", "h5", "h6"))
BLOCK_TAGS = frozenset((
    "address", "article", "aside", "body", "details", "dd", "div", "dl", "dt", "fieldset", "figcaption", "figure", "footer",
    "form", "header", "main", "nav", "p", "section", "summary", "center", "caption", "thead", "tbody", "tfoot", "tr", "legend",
    "hgroup", "menu", "dir",
))
CLOSES_P = frozenset((
    "address", "article", "aside", "blockquote", "details", "div", "dl", "fieldset", "figcaption", "figure", "footer", "form",
    "h1", "h2", "h3", "h4", "h5", "h6", "header", "hr", "main", "nav", "ol", "p", "pre", "section", "table", "ul",
))
INLINE_TAGS = frozenset((
    "a", "span", "b", "i", "em", "strong", "code", "small", "sub", "sup", "abbr", "time", "mark", "u", "s", "del", "ins",
    "label",
))
BOILER_TAGS = frozenset(("nav", "aside", "footer", "dialog", "menu"))
BOILER_ROLES = frozenset(("navigation", "banner", "contentinfo", "complementary", "search", "dialog", "alertdialog"))
BOILER_TOKENS = frozenset((
    "nav", "navbar", "navigation", "menu", "sidebar", "footer", "cookie", "cookies", "consent", "gdpr", "banner", "breadcrumb",
    "breadcrumbs", "share", "sharing", "social", "related", "comments", "comment", "advert", "ads", "ad", "promo", "popup",
    "modal", "newsletter", "subscribe", "skip", "toolbar", "masthead", "pagination",
))
INLINE_MARKS = {"strong": "**", "b": "**", "em": "*", "i": "*", "code": "`"}
IGNORED_TAGS = frozenset(("input", "button", "textarea", "option", "optgroup", "head", "script", "style"))
_HIDDEN_STYLE = re.compile(r"display\s*:\s*none|visibility\s*:\s*hidden", re.IGNORECASE)
_WS = re.compile(r"\s+")


class Node:
    __slots__ = ("attrs", "children", "parent", "tag")

    def __init__(self, tag: str, attrs: dict, parent: Node | None):
        self.tag, self.attrs, self.parent = tag, attrs, parent
        self.children: list[Node | str] = []


class Document:
    def __init__(self):
        self.root = Node("#root", {}, None)
        self.body: Node | None = None
        self.title = ""
        self.meta: dict = {}
        self.base = ""
        self.lang = ""
        self.alternates: list = []
        self.canonical = ""
        self.dropped = False


class _Builder(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.doc = Document()
        self.stack = [self.doc.root]
        self.skip = ""
        self.skip_count = 0
        self.in_title = False
        self.title_parts: list = []
        self.nodes = 0

    def _meta_tag(self, attributes: dict[str, str]) -> None:
        doc = self.doc
        name = (attributes.get("name") or attributes.get("property") or attributes.get("itemprop") or "").lower()
        content = attributes.get("content", "").strip()
        if name and content and name not in doc.meta:
            doc.meta[name] = content
        if attributes.get("charset"):
            doc.meta.setdefault("charset", attributes["charset"])

    def _link_tag(self, attributes: dict[str, str]) -> None:
        doc = self.doc
        rel = attributes.get("rel", "").lower()
        if "canonical" in rel and not doc.canonical:
            doc.canonical = attributes.get("href", "")
        elif "alternate" in rel and attributes.get("href") and len(doc.alternates) < 10:
            doc.alternates.append((attributes.get("type", ""), attributes.get("title", ""), attributes["href"]))

    def _head_tag(self, tag: str, attributes: dict[str, str]) -> bool:
        """Znaczniki html, head, title, base, meta i link zapisują dane dokumentu zamiast węzłów; True, gdy obsłużono znacznik."""
        doc = self.doc
        if tag == "html":
            doc.lang = attributes.get("lang", doc.lang)
        elif tag == "title":
            self.in_title = True
        elif tag == "base":
            doc.base = attributes.get("href", doc.base)
        elif tag == "meta":
            self._meta_tag(attributes)
        elif tag == "link":
            self._link_tag(attributes)
        elif tag != "head":
            return False
        return True

    def handle_starttag(self, tag, attrs):
        if self.skip:
            if tag == self.skip and tag not in VOID_TAGS:
                self.skip_count += 1
            return
        attributes = {k.lower(): (v or "") for k, v in attrs}
        doc = self.doc
        if self._head_tag(tag, attributes):
            return
        if tag in SKIP_TAGS:
            self.skip, self.skip_count = tag, 1
            return
        if self.nodes >= MAX_NODES:
            doc.dropped = True
            return
        self._implied_close(tag)
        node = Node(tag, attributes, self.stack[-1])
        self.stack[-1].children.append(node)
        self.nodes += 1
        if tag == "body" and doc.body is None:
            doc.body = node
        if tag not in VOID_TAGS and len(self.stack) < MAX_DEPTH:
            self.stack.append(node)

    def handle_endtag(self, tag):
        if self.skip:
            if tag == self.skip:
                self.skip_count -= 1
                if self.skip_count <= 0:
                    self.skip = ""
            return
        if tag == "title":
            self.in_title = False
            self.doc.title = _WS.sub(" ", "".join(self.title_parts)).strip()
            return
        if tag in VOID_TAGS or tag in ("html", "head"):
            return
        for index in range(len(self.stack) - 1, max(0, len(self.stack) - 31), -1):
            if self.stack[index].tag == tag:
                del self.stack[index:]
                break

    def handle_data(self, data):
        if self.skip or not data:
            return
        if self.in_title:
            self.title_parts.append(data)
            return
        self.stack[-1].children.append(data)

    def _implied_close(self, tag):
        stack = self.stack
        if tag in CLOSES_P and stack[-1].tag == "p":
            stack.pop()
        if tag in ("li", "dt", "dd", "td", "th", "tr", "thead", "tbody", "tfoot", "option"):
            same = {"li": ("li",), "dt": ("dt", "dd"), "dd": ("dt", "dd"), "td": ("td", "th"), "th": ("td", "th"),
                    "tr": ("tr",), "thead": ("thead", "tbody", "tfoot"), "tbody": ("thead", "tbody", "tfoot"),
                    "tfoot": ("thead", "tbody", "tfoot"), "option": ("option",)}[tag]
            stop = {"li": ("ul", "ol"), "dt": ("dl",), "dd": ("dl",), "td": ("tr", "table"), "th": ("tr", "table"),
                    "tr": ("table",), "thead": ("table",), "tbody": ("table",), "tfoot": ("table",), "option": ("select",)}[tag]
            for index in range(len(stack) - 1, 0, -1):
                if stack[index].tag in same:
                    del stack[index:]
                    break
                if stack[index].tag in stop:
                    break


def parse_html(text: str) -> Document:
    builder = _Builder()
    builder.feed(text)
    builder.close()
    return builder.doc


def _text_of(node: Node, memo: dict) -> tuple:
    """Zwraca parę (długość tekstu, długość tekstu w odnośnikach) poddrzewa; wyniki zapisuje w `memo` po identyfikatorze."""
    cached = memo.get(id(node))
    if cached is not None:
        return cached
    total = links = 0
    for child in node.children:
        if isinstance(child, str):
            size = len(child.strip())
            total += size
            if node.tag == "a":
                links += size
        else:
            child_total, child_links = _text_of(child, memo)
            total += child_total
            links += child_total if node.tag == "a" else child_links
    memo[id(node)] = (total, links)
    return total, links


def _tokens(value: str) -> set:
    return {t for t in re.split(r"[^a-z0-9]+", value.lower()) if t}


def _is_hidden(node: Node) -> bool:
    attrs = node.attrs
    return ("hidden" in attrs or attrs.get("aria-hidden", "").lower() == "true" or bool(_HIDDEN_STYLE.search(attrs.get("style", "")))
            or attrs.get("type", "").lower() == "hidden")


def _has_inputs(node: Node) -> bool:
    for child in node.children:
        if isinstance(child, Node) and (child.tag in ("input", "textarea", "select", "button") or _has_inputs(child)):
            return True
    return False


def remove_boilerplate(root: Node, boilerplate: bool) -> None:
    """Usuwa z poddrzewa elementy ukryte oraz (przy `boilerplate`) nawigację, stopki, formularze i bloki reklamowe."""
    memo: dict = {}
    total = max(1, _text_of(root, memo)[0])

    def clean(node: Node) -> None:
        kept: list[Node | str] = []
        for child in node.children:
            if isinstance(child, str):
                kept.append(child)
                continue
            drop = _is_hidden(child)
            if not drop and boilerplate and child.tag not in ("html", "body", "main", "article"):
                if (child.tag in BOILER_TAGS or child.attrs.get("role", "").lower() in BOILER_ROLES
                        or (child.tag == "form" and _has_inputs(child))):
                    drop = True
                elif _tokens(child.attrs.get("class", "") + " " + child.attrs.get("id", "")) & BOILER_TOKENS:
                    drop = _text_of(child, memo)[0] <= total * 0.5
            if not drop:
                clean(child)
                kept.append(child)
        node.children = kept

    clean(root)


def _find_all(node: Node, predicate, out: list | None = None) -> list:
    out = [] if out is None else out
    for child in node.children:
        if isinstance(child, Node):
            if predicate(child):
                out.append(child)
            _find_all(child, predicate, out)
    return out


def _dominant(start: Node) -> Node:
    memo: dict = {}

    def score(node: Node) -> int:
        total, links = _text_of(node, memo)
        return max(0, total - 2 * links)

    current = start
    while True:
        best, best_score = None, -1
        for child in current.children:
            if isinstance(child, Node) and child.tag not in INLINE_TAGS:
                value = score(child)
                if value > best_score:
                    best, best_score = child, value
        if best is None or current.tag in ("p", "li", "pre", "table", "ul", "ol", "blockquote") or current.tag in HEADINGS:
            break
        if score(current) > 0 and best_score >= 0.7 * score(current):
            current = best
        else:
            break
    return current if _text_of(current, memo)[0] >= 200 else start


def _ancestors(node: Node):
    parent = node.parent
    while parent is not None:
        yield parent
        parent = parent.parent


def select_main(doc: Document, main_only: bool) -> Node:
    """Zwraca węzeł treści głównej: `main`/`[role=main]`, pojedynczy `article` albo dominujący blok o największej gęstości tekstu."""
    body = doc.body or doc.root
    remove_boilerplate(body, boilerplate=main_only)
    if not main_only:
        return body
    memo: dict = {}
    mains = _find_all(body, lambda n: n.tag == "main" or n.attrs.get("role", "").lower() == "main")
    if mains:
        chosen = max(mains, key=lambda n: _text_of(n, memo)[0])
        if _text_of(chosen, memo)[0] >= 80:
            return chosen
    articles = _find_all(body, lambda n: n.tag == "article")
    top = [a for a in articles if not any(p is not a and p.tag == "article" for p in _ancestors(a))]
    if len(top) == 1 and _text_of(top[0], memo)[0] >= 200:
        return top[0]
    return _dominant(body)


@dataclasses.dataclass
class Block:
    level: int      # Pole przyjmuje 1–6 dla nagłówka i 0 dla pozostałych bloków.
    text: str

    def render(self, markdown: bool) -> str:
        return "#" * self.level + " " + self.text if self.level and markdown else self.text


def _table_rows(table: Node) -> tuple[list[Node], bool]:
    """Wiersze `tr` tabeli (bez wchodzenia w tabele zagnieżdżone) i znacznik, czy tabela ma zagnieżdżoną tabelę."""
    rows: list[Node] = []
    nested = False
    for child in table.children:
        if not isinstance(child, Node):
            continue
        if child.tag == "table":
            nested = True
        elif child.tag == "tr":
            rows.append(child)
        else:
            inner_rows, inner_nested = _table_rows(child)
            rows.extend(inner_rows)
            nested = nested or inner_nested
    return rows, nested


class Renderer:
    """Klasa zamienia drzewo HTML na listę bloków (nagłówki, akapity, listy, tabele, kod) z odnośnikami i obrazami według trybów."""

    def __init__(self, base: str, markdown: bool, links: str = "inline", images: str = "alt", shared: Renderer | None = None):
        self.base, self.markdown, self.links_mode, self.images_mode = base, markdown, links, images
        self.blocks: list[Block] = []
        self.buf: list[str] = []
        self.links: list[tuple[str, str]] = shared.links if shared else []
        self.notes: list[str] = shared.notes if shared else []
        self.note_numbers: dict[str, int] = shared.note_numbers if shared else {}
        self.no_links = 0

    def sub(self) -> Renderer:
        child = Renderer(self.base, self.markdown, self.links_mode, self.images_mode, shared=self)
        child.no_links = self.no_links
        return child

    def text(self, value: str) -> None:
        self.buf.append(_WS.sub(" ", value))

    def flush(self, level: int = 0) -> None:
        raw = "".join(self.buf)
        self.buf = []
        lines = [re.sub(r" {2,}", " ", line).strip() for line in raw.split("\n")]
        while lines and not lines[0]:
            lines.pop(0)
        while lines and not lines[-1]:
            lines.pop()
        text = "\n".join(lines)
        if level:
            text = re.sub(r"\s*[¶#]+\s*$", "", " ".join(lines)).strip()
        if text:
            self.blocks.append(Block(level, text))

    def walk(self, node: Node) -> None:
        for child in node.children:
            if isinstance(child, str):
                self.text(child)
            else:
                self.element(child)

    def heading(self, el: Node) -> None:
        self.flush()
        self.no_links += 1
        self.walk(el)
        self.no_links -= 1
        self.flush(int(el.tag[1]))

    def quote(self, el: Node) -> None:
        inner = self.sub()
        inner.walk(el)
        inner.flush()
        quoted = "\n\n".join(b.render(self.markdown) for b in inner.blocks)
        if quoted:
            prefix = "> " if self.markdown else "  "
            self.blocks.append(Block(0, "\n".join(prefix + line if line else prefix.rstrip() for line in quoted.split("\n"))))

    def block_element(self, el: Node) -> bool:
        """Elementy blokowe (nagłówki, kod, listy, tabele, cytaty, kontenery); False, gdy element jest śródwierszowy."""
        tag = el.tag
        if tag in HEADINGS:
            self.heading(el)
        elif tag == "br":
            self.buf.append("\n")
        elif tag == "hr":
            self.flush()
        elif tag in BLOCK_TAGS:
            self.flush()
            self.walk(el)
            self.flush()
        elif tag in ("pre", "ul", "ol", "table", "blockquote"):
            self.flush()
            {"pre": self.pre, "ul": self.listing, "ol": self.listing, "table": self.table, "blockquote": self.quote}[tag](el)
        else:
            return False
        return True

    def element(self, el: Node) -> None:
        tag = el.tag
        if self.block_element(el):
            return
        if tag == "a":
            self.anchor(el)
        elif tag == "img":
            self.image(el)
        elif self.markdown and tag in INLINE_MARKS:
            self.wrap(el, INLINE_MARKS[tag])
        elif tag not in IGNORED_TAGS:
            self.walk(el)

    def wrap(self, el: Node, mark: str) -> None:
        index = len(self.buf)
        self.walk(el)
        inner = "".join(self.buf[index:])
        del self.buf[index:]
        core = inner.strip()
        if not core or "\n" in core:
            self.buf.append(inner)
            return
        self.buf.append((" " if inner[:1] == " " else "") + mark + core + mark + (" " if inner[-1:] == " " else ""))

    def resolve(self, href: str) -> str:
        href = href.strip()
        if not href or href.startswith("#") or re.match(r"(?i)(javascript|data|vbscript|blob):", href):
            return ""
        try:
            joined = urllib.parse.urljoin(self.base, href) if self.base else href
        except ValueError:
            return ""
        return joined if re.match(r"(?i)(https?|mailto|tel):", joined) else ""

    def anchor(self, el: Node) -> None:
        index = len(self.buf)
        self.walk(el)
        inner = "".join(self.buf[index:])
        del self.buf[index:]
        label = _WS.sub(" ", inner).strip()
        url = self.resolve(el.attrs.get("href", ""))
        if not label and url:
            label = (el.attrs.get("title") or el.attrs.get("aria-label") or "").strip()
        if not url or not label:
            self.buf.append(inner)
            return
        self.links.append((label, url))
        if self.links_mode == "none" or self.no_links:
            self.buf.append(inner)
        elif self.links_mode == "list":
            number = self.note_numbers.get(url)
            if number is None:
                self.notes.append(url)
                number = self.note_numbers[url] = len(self.notes)
            self.buf.append(f"{label}[{number}]")
        else:
            self.buf.append(f"[{label}]({url})" if self.markdown else f"{label} ({url})")

    def image(self, el: Node) -> None:
        alt = _WS.sub(" ", el.attrs.get("alt", "")).strip()
        if self.images_mode == "alt" and alt:
            self.buf.append(f"[obraz: {alt}]")

    def pre(self, el: Node) -> None:
        parts: list = []

        def collect(node: Node) -> None:
            for child in node.children:
                if isinstance(child, str):
                    parts.append(child)
                elif child.tag == "br":
                    parts.append("\n")
                else:
                    collect(child)

        collect(el)
        code = "".join(parts).strip("\n").rstrip()
        if not code.strip():
            return
        if not self.markdown:
            self.blocks.append(Block(0, code))
            return
        language = ""
        for node in [el] + [c for c in el.children if isinstance(c, Node)]:
            match = re.search(r"(?:language|lang)-([A-Za-z0-9_+-]+)", node.attrs.get("class", ""))
            if match:
                language = match.group(1)
                break
        fence = "````" if "```" in code else "```"
        self.blocks.append(Block(0, f"{fence}{language}\n{code}\n{fence}"))

    def listing(self, el: Node) -> None:
        ordered = el.tag == "ol"
        try:
            number = int(el.attrs.get("start", "1"))
        except ValueError:
            number = 1
        items: list = []
        for child in el.children:
            if not isinstance(child, Node):
                continue
            if child.tag in ("ul", "ol"):
                inner = self.sub()
                inner.listing(child)
                items.append("\n".join("  " + line for line in "\n".join(b.text for b in inner.blocks).split("\n")))
                continue
            if child.tag != "li":
                continue
            inner = self.sub()
            inner.walk(child)
            inner.flush()
            parts = [b.render(self.markdown) for b in inner.blocks]
            marker = f"{number}. " if ordered else "- "
            number += 1
            lines = "\n".join(parts).split("\n") if parts else [""]
            pad = " " * len(marker)
            items.append(marker + lines[0] + "".join("\n" + (pad + line if line else "") for line in lines[1:]))
        if items:
            self.blocks.append(Block(0, "\n".join(items)))

    def cell_text(self, cell: Node) -> str:
        inner = self.sub()
        inner.walk(cell)
        inner.flush()
        return " ".join(b.text.replace("\n", " ") for b in inner.blocks).replace("|", "\\|")

    def table(self, el: Node) -> None:
        rows, nested = _table_rows(el)
        caption = next((c for c in el.children if isinstance(c, Node) and c.tag == "caption"), None)
        if caption is not None:
            self.walk(caption)
            self.flush()
        cells = [[c for c in row.children if isinstance(c, Node) and c.tag in ("td", "th")] for row in rows]
        width = max((len(r) for r in cells), default=0)
        if nested or width <= 1:
            self._flatten_cells(cells)
            return
        grid = [self._padded_texts(row, width) for row in cells]
        if grid:
            self._add_grid(grid, width)

    def _flatten_cells(self, cells: list[list[Node]]) -> None:
        """Komórki tabeli zagnieżdżonej albo jednokolumnowej jako zwykłe bloki, jedna po drugiej."""
        for cell in (cell for row in cells for cell in row):
            self.walk(cell)
            self.flush()

    def _padded_texts(self, row: list[Node], width: int) -> list[str]:
        texts = [self.cell_text(cell) for cell in row]
        return texts + [""] * (width - len(texts))

    def _add_grid(self, grid: list[list[str]], width: int) -> None:
        """Dodaje blok tabeli: w Markdown z wierszem nagłówka i separatorem, w tekście z wierszami rozdzielonymi kreską pionową."""
        if self.markdown:
            lines = ["| " + " | ".join(grid[0]) + " |", "| " + " | ".join(["---"] * width) + " |"]
            lines += ["| " + " | ".join(row) + " |" for row in grid[1:]]
        else:
            lines = [" | ".join(row) for row in grid]
        self.blocks.append(Block(0, "\n".join(lines)))

    def finish(self) -> list:
        self.flush()
        return self.blocks


def html_blocks(doc: Document, base: str, main_only: bool, markdown: bool, links: str = "inline", images: str = "alt") -> tuple:
    """(bloki, odnośniki) z dokumentu; przy `main_only` tylko treść główna (z nagłówkiem h1, jeśli leży poza nią)."""
    root = select_main(doc, main_only)
    renderer = Renderer(doc.base and urllib.parse.urljoin(base, doc.base) or base, markdown, links, images)
    renderer.walk(root)
    blocks = renderer.finish()
    if main_only and root is not (doc.body or doc.root):
        inside = _find_all(root, lambda n: n.tag == "h1")
        if not inside and root.tag != "h1":
            outside = _find_all(doc.body or doc.root, lambda n: n.tag == "h1")
            if outside:
                head = Renderer(base, markdown, "none", images)
                head.walk(outside[0])
                title = head.finish()
                if title:
                    blocks = [Block(1, " ".join(b.text for b in title))] + blocks
    if renderer.notes and links == "list":
        blocks.append(Block(0, "\n".join(f"[{i}] {url}" for i, url in enumerate(renderer.notes, 1))))
    return blocks, renderer.links


def join_blocks(blocks: list, markdown: bool) -> str:
    return "\n\n".join(block.render(markdown) for block in blocks)


def _normalize(value: str) -> str:
    return _WS.sub(" ", value).strip().casefold()


def pick_section(blocks: list, wanted: str) -> list:
    """Zwraca sekcję zaczynającą się nagłówkiem o podanym tekście (dokładny, potem zawierający) do następnego nagłówka tego samego lub wyższego poziomu."""
    key = _normalize(wanted)
    headings = [(i, b) for i, b in enumerate(blocks) if b.level]
    chosen = next((h for h in headings if _normalize(h[1].text) == key), None) or next(
        (h for h in headings if key in _normalize(h[1].text)), None)
    if chosen is None:
        names = ", ".join(f'"{b.text[:40]}"' for _, b in headings[:8])
        raise WebError("no_match", "Nie znaleziono sekcji o podanym nagłówku.",
                       f"Dostępne nagłówki: {names}." if names else "Strona nie ma nagłówków.")
    start, heading = chosen
    end = len(blocks)
    for index in range(start + 1, len(blocks)):
        if blocks[index].level and blocks[index].level <= heading.level:
            end = index
            break
    return blocks[start:end]


_NESTED_QUANTIFIER = re.compile(r"\((?:[^()\\]|\\.)*[+*](?:[^()\\]|\\.)*\)\s*[+*{]")


def compile_pattern(pattern: str) -> re.Pattern:
    if len(pattern) > 300:
        raise WebError("invalid_argument", "Wyrażenie find jest dłuższe niż 300 znaków.")
    if _NESTED_QUANTIFIER.search(pattern):
        raise WebError("invalid_argument", "Wyrażenie find z zagnieżdżonymi kwantyfikatorami jest odrzucone (ryzyko zawieszenia).")
    try:
        return re.compile(pattern, re.IGNORECASE)
    except re.error as error:
        raise WebError("invalid_argument", f"Wyrażenie find jest niepoprawne: {error}.") from None


def pick_matches(blocks: list, pattern: str, context: int) -> tuple:
    """(bloki pasujące z kontekstem ±context, liczba trafień); grupy rozdziela blok '…'."""
    regex = compile_pattern(pattern)
    hits = [i for i, block in enumerate(blocks) if regex.search(block.text[:MAX_MATCH_CHARS])]
    wanted: set[int] = set()
    for i in hits:
        wanted.update(range(max(0, i - context), min(len(blocks), i + context + 1)))
    keep = sorted(wanted)
    result: list = []
    previous = None
    for j in keep:
        if previous is not None and j != previous + 1:
            result.append(Block(0, "…"))
        result.append(blocks[j])
        previous = j
    return result, len(hits)


_PATH_TOKEN = re.compile(r"""\[(?:(-?\d+)|(\*)|"((?:[^"\\]|\\.)*)"|'((?:[^'\\]|\\.)*)')\]|([^.\[\]]+)""")


def _path_step(values: list[Any], match: re.Match[str]) -> list[Any]:
    """Zwraca wartości wskazane jednym członem ścieżki (`[*]`, `[n]` albo klucz) dla każdej z bieżących wartości."""
    index, star, dq, sq, name = match.groups()
    key = name if name is not None else (dq if dq is not None else sq)
    selected: list[Any] = []
    for value in values:
        if star:
            selected.extend(value if isinstance(value, list) else list(value.values()) if isinstance(value, dict) else [])
        elif index is not None:
            if isinstance(value, list) and -len(value) <= int(index) < len(value):
                selected.append(value[int(index)])
        elif isinstance(value, dict) and key in value:
            selected.append(value[key])
    return selected


def json_select(data: Any, path: str) -> Any:
    """Zwraca wycinek JSON wskazany ścieżką `a.b[0].c`, `items[*].name`, `["klucz z kropką"]`; opcjonalny początek `$`."""
    text = path.strip()
    text = text.removeprefix("$")
    text = text.lstrip(".")
    values = [data]
    position = 0
    wildcard = False
    while position < len(text):
        if text[position] == ".":
            position += 1
            continue
        match = _PATH_TOKEN.match(text, position)
        if not match:
            raise WebError("invalid_argument", f"Ścieżka json_path jest niepoprawna w pozycji {position + 1}.")
        position = match.end()
        if match.group(2):
            wildcard = True
        values = _path_step(values, match)
        if not values:
            raise WebError("no_match", "Ścieżka json_path nie wskazuje żadnej wartości.")
    return values if wildcard else values[0]


def dump_json(value) -> str:
    if isinstance(value, str):
        return value
    compact = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return compact if len(compact) > 1500 else json.dumps(value, ensure_ascii=False, indent=1)


@dataclasses.dataclass
class RenderOptions:
    result_format: str = "markdown"
    main_only: bool = True
    links: str = "inline"
    images: str = "alt"
    section: str = ""
    find: str = ""
    find_context: int = 1
    json_path: str = ""
    links_filter: str = ""
    same_host: bool = False
    outline_first: bool = False
    outline_threshold: int = 0
    charset: str = ""
    table: int = 0           # Pole zawiera numer tabeli przy result_format=tables; 0 oznacza wszystkie.


@dataclasses.dataclass
class Rendered:
    text: str
    title: str = ""
    kind: str = ""
    charset: str = ""
    matches: int = 0
    outlined: bool = False


def format_headers(resp: Response) -> str:
    lines = [f"HTTP/{resp.version} {resp.status} {resp.reason}".rstrip()]
    for name, value in resp.raw_headers:
        if name.lower() == "set-cookie":
            value = value.split("=", 1)[0] + "=[ZAMASKOWANO]"
        lines.append(f"{name.lower()}: {value}")
    return "\n".join(lines)


def _basic_meta(resp: Response, charset: str = "") -> dict:
    fields = {"status": f"{resp.status} {resp.reason}".strip(), "content_type": resp.headers.get("content-type", ""),
              "length": resp.headers.get("content-length", "") or (str(len(resp.body)) if resp.body else ""),
              "modified": resp.headers.get("last-modified", ""), "etag": resp.headers.get("etag", ""),
              "charset": charset}
    if resp.redirects:
        fields["final"] = resp.url
    return {k: v for k, v in fields.items() if v}


def _meta_text(meta: dict) -> str:
    return "\n".join(f"{k}: {v}" for k, v in meta.items())


def _paragraph_blocks(text: str) -> list:
    return [Block(0, part.strip("\n")) for part in re.split(r"\n\s*\n", text.replace("\r\n", "\n")) if part.strip()]


def render_response(resp: Response, options: RenderOptions) -> Rendered:
    """Zamienia odpowiedź na tekst wyniku według `result_format` i opcji (section, find, json_path, links_filter...)."""
    fmt = options.result_format
    if fmt not in RESULT_FORMATS:
        raise WebError("invalid_argument", f"Pole result_format przyjmuje wartości: {', '.join(RESULT_FORMATS)}.")
    if fmt == "headers":
        return Rendered(format_headers(resp), kind="headers")
    ctype = resp.headers.get("content-type", "")
    kind = classify(ctype, resp.body)
    if kind == "binary":
        if fmt == "meta":
            return Rendered(_meta_text(_basic_meta(resp)), kind=kind)
        raise WebError("binary", f"Typ treści {ctype.split(';')[0] or 'nieznany'} nie jest tekstem.",
                       'Dla result_format="headers" albo "meta" odpowiedź jest dostępna; plik pobierz poleceniem powłoki.')
    text, charset = decode_body(resp.body, ctype, options.charset)
    if (options.section or options.find) and fmt not in ("markdown", "text", "tables"):
        raise WebError("invalid_argument", "Pola section i find działają dla result_format markdown albo text.")
    if options.json_path and kind != "json":
        raise WebError("invalid_argument", "Pole json_path działa tylko dla odpowiedzi JSON.")
    if kind == "json":
        try:
            data = json.loads(text)
        except ValueError:
            kind = "text"
        else:
            return _render_json(resp, options, text, data, charset)
    if kind == "html":
        return _render_html(resp, options, text, charset)
    return _render_plain(resp, options, text, kind, charset)


def _render_json(resp: Response, options: RenderOptions, text: str, data, charset: str) -> Rendered:
    fmt = options.result_format
    if fmt == "meta":
        return Rendered(_meta_text(_basic_meta(resp, charset)), kind="json", charset=charset)
    if fmt in ("links", "headings", "tables"):
        raise WebError("invalid_argument", f"Pole result_format={fmt} wymaga odpowiedzi HTML.")
    if fmt == "raw" and not options.json_path:
        return Rendered(text.replace("\r\n", "\n"), kind="json", charset=charset)
    out = dump_json(json_select(data, options.json_path) if options.json_path else data)
    if options.find:
        lines = _paragraph_blocks(out) if "\n\n" in out else [Block(0, line) for line in out.split("\n")]
        blocks, hits = pick_matches(lines, options.find, options.find_context)
        return Rendered(join_blocks(blocks, False) if hits else "0", kind="json", charset=charset, matches=hits)
    return Rendered(out, kind="json", charset=charset)


def _html_meta(resp: Response, doc: Document, title: str, charset: str) -> str:
    """Zwraca tekst wyniku `meta` dla HTML: nagłówki odpowiedzi oraz znaczniki tytułu, opisu, kanonicznego adresu i alternatyw."""
    base = resp.url
    meta = _basic_meta(resp, charset)
    extra = {"title": title, "lang": doc.lang, "canonical": doc.canonical and urllib.parse.urljoin(base, doc.canonical),
             "description": doc.meta.get("description") or doc.meta.get("og:description", ""),
             "robots": doc.meta.get("robots", ""), "author": doc.meta.get("author", ""),
             "published": doc.meta.get("article:published_time", ""), "site": doc.meta.get("og:site_name", ""),
             "og_type": doc.meta.get("og:type", ""), "image": doc.meta.get("og:image", "")}
    meta.update({k: v for k, v in extra.items() if v})
    for number, (link_type, name, href) in enumerate(doc.alternates[:5], 1):
        meta[f"alternate_{number}"] = f"{name or link_type} {urllib.parse.urljoin(base, href)}".strip()
    return _meta_text(meta)


def _html_links(doc: Document, base: str, options: RenderOptions) -> list[str]:
    """Zwraca wiersze `etykieta<TAB>adres` odnośników strony bez powtórzeń, z filtrem `links_filter` i `same_host`."""
    _, links = html_blocks(doc, base, False, False, "none", "drop")
    host = urllib.parse.urlsplit(base).hostname
    regex = compile_pattern(options.links_filter) if options.links_filter else None
    seen: set[str] = set()
    rows = []
    for label, url in links:
        if url in seen or (regex and not (regex.search(url) or regex.search(label))):
            continue
        if options.same_host and urllib.parse.urlsplit(url).hostname != host:
            continue
        seen.add(url)
        rows.append(f"{label}\t{url}")
    return rows


def _plain_text(node: Node) -> str:
    """Tekst wewnętrzny poddrzewa po zwinięciu białych znaków (bez odnośników, obrazów i pól formularzy); elementy blokowe,
    tabele zagnieżdżone i `br` rozdzielają słowa spacją."""
    parts: list[str] = []

    def collect(current: Node) -> None:
        for child in current.children:
            if isinstance(child, str):
                parts.append(child)
            elif child.tag not in IGNORED_TAGS:
                separated = child.tag in BLOCK_TAGS or child.tag in HEADINGS or child.tag in ("br", "table", "ul", "ol", "li", "pre", "td", "th")
                parts.append(" " if separated else "")
                collect(child)
                parts.append(" " if separated else "")

    collect(node)
    return _WS.sub(" ", "".join(parts)).strip()


def _cell_markdown(cell: Node) -> str:
    """Zwraca tekst komórki tabeli: zwinięte białe znaki, najwyżej TABLE_CELL_MAX znaków (dalej „…”), `|` jako `\\|`."""
    text = _plain_text(cell)
    if len(text) > TABLE_CELL_MAX:
        text = text[:TABLE_CELL_MAX] + "…"
    return text.replace("|", "\\|")


def _colspan(cell: Node) -> int:
    try:
        return min(TABLE_COLSPAN_MAX, max(1, int(cell.attrs.get("colspan", "1").strip())))
    except ValueError:
        return 1


def table_markdown(table: Node) -> str:
    """Tabela HTML jako tabela markdown (nagłówek z `thead` albo z pierwszego wiersza złożonego z `th`, inaczej `kol. 1 | kol. 2 | …`);
    komórka z `colspan` jest powtarzana, tabele zagnieżdżone są spłaszczone do tekstu komórki. Pusty napis, gdy tabela nie ma wierszy."""
    rows: list[tuple[bool, bool, list[str]]] = []  # Krotka zawiera (wiersz w thead, wszystkie komórki th, teksty komórek).
    for row in _table_rows(table)[0]:
        cells = [c for c in row.children if isinstance(c, Node) and c.tag in ("td", "th")]
        texts = [text for cell in cells for text in [_cell_markdown(cell)] * _colspan(cell)]
        if texts:
            rows.append((row.parent is not None and row.parent.tag == "thead", all(c.tag == "th" for c in cells), texts))
    if not rows:
        return ""
    width = max(len(texts) for _, _, texts in rows)
    head = next((i for i, row in enumerate(rows) if row[0]), 0 if rows[0][1] else None)
    header = [f"kol. {i}" for i in range(1, width + 1)] if head is None else rows[head][2]
    body = [row[2] for i, row in enumerate(rows) if i != head]
    lines = ["|" + "|".join(f" {value} " for value in header + [""] * (width - len(header))) + "|", "|" + "|".join(["---"] * width) + "|"]
    lines += ["|" + "|".join(f" {value} " for value in texts + [""] * (width - len(texts))) + "|" for texts in body]
    return "\n".join(lines)


def _tables_with_headings(root: Node) -> list[tuple[Node, str]]:
    """Zwraca tabele poddrzewa w kolejności dokumentu (bez zagnieżdżonych) z tekstem ostatniego nagłówka h1–h6 przed każdą (≤ TABLE_HEADING_MAX)."""
    found: list[tuple[Node, str]] = []
    heading = ""

    def walk(node: Node) -> None:
        nonlocal heading
        for child in node.children:
            if not isinstance(child, Node):
                continue
            if child.tag in HEADINGS:
                heading = re.sub(r"\s*[¶#]+\s*$", "", _plain_text(child)).strip()
                if len(heading) > TABLE_HEADING_MAX:
                    heading = heading[:TABLE_HEADING_MAX - 1].rstrip() + "…"
            elif child.tag == "table":
                found.append((child, heading))
            else:
                walk(child)

    walk(root)
    return found


def _render_tables(doc: Document, options: RenderOptions, title: str, charset: str) -> Rendered:
    """`result_format=tables`: tabele HTML jako bloki `## Tabela <n>[ — nagłówek]` i tabela markdown; section i find działają na tych blokach."""
    root = select_main(doc, options.main_only)
    tables = [(heading, markdown) for node, heading in _tables_with_headings(root) if (markdown := table_markdown(node))]
    if options.table > len(tables):
        raise WebError("not_found", f"tabela {options.table}; strona ma {len(tables)} tabel")
    if not tables:
        return Rendered("OK 0 tabel", title, "html", charset)
    blocks: list[Block] = []
    for number, (heading, markdown) in enumerate(tables, 1):
        if not options.table or options.table == number:
            blocks += [Block(2, f"Tabela {number}" + (f" — {heading}" if heading else "")), Block(0, markdown)]
    matches = 0
    if options.section:
        blocks = pick_section(blocks, options.section)
    if options.find:
        blocks, matches = pick_matches(blocks, options.find, max(0, options.find_context))
        if not matches:
            return Rendered("0", title, "html", charset)
    return Rendered(join_blocks(blocks, True), title, "html", charset, matches=matches)


def _html_content(doc: Document, base: str, options: RenderOptions, title: str, charset: str) -> Rendered:
    """Zwraca treść HTML jako markdown albo tekst z wyborem sekcji (`section`), fragmentów (`find`) i zarysem dużej strony."""
    markdown = options.result_format == "markdown"
    blocks, _ = html_blocks(doc, base, options.main_only, markdown, options.links, options.images)
    matches = 0
    if options.section:
        blocks = pick_section(blocks, options.section)
    if options.find:
        blocks, matches = pick_matches(blocks, options.find, max(0, options.find_context))
        if not matches:
            return Rendered("0", title, "html", charset)
    out = join_blocks(blocks, markdown)
    if options.outline_first and options.outline_threshold and not options.section and not options.find \
            and len(out) > options.outline_threshold:
        return Rendered(_outline(blocks, title, len(out)), title, "html", charset, outlined=True)
    return Rendered(out if out.strip() else "0", title, "html", charset, matches=matches)


def _render_html(resp: Response, options: RenderOptions, text: str, charset: str) -> Rendered:
    fmt = options.result_format
    doc = parse_html(text)
    title = doc.title or doc.meta.get("og:title", "")
    base = resp.url
    if fmt == "raw":
        return Rendered(text.replace("\r\n", "\n"), title, "html", charset)
    if fmt == "meta":
        return Rendered(_html_meta(resp, doc, title, charset), title, "html", charset)
    if fmt == "links":
        rows = _html_links(doc, base, options)
        return Rendered("\n".join(rows) if rows else "0", title, "html", charset, matches=len(rows))
    if fmt == "headings":
        blocks, _ = html_blocks(doc, base, False, False, "none", "drop")
        rows = [f"{b.level}\t{b.text}" for b in blocks if b.level]
        return Rendered("\n".join(rows) if rows else "0", title, "html", charset, matches=len(rows))
    if fmt == "tables":
        return _render_tables(doc, options, title, charset)
    return _html_content(doc, base, options, title, charset)


def _render_plain(resp: Response, options: RenderOptions, text: str, kind: str, charset: str) -> Rendered:
    fmt = options.result_format
    if fmt == "meta":
        return Rendered(_meta_text(_basic_meta(resp, charset)), kind=kind, charset=charset)
    if fmt == "links":
        urls = list(dict.fromkeys(re.findall(r"https?://[^\s<>\"')\]]+", text)))
        return Rendered("\n".join(urls) if urls else "0", kind=kind, charset=charset, matches=len(urls))
    if fmt == "headings":
        raise WebError("invalid_argument", "Pole result_format=headings wymaga odpowiedzi HTML.")
    if fmt == "tables":
        raise WebError("invalid_argument", "Pole result_format=tables wymaga odpowiedzi HTML.")
    body = text.replace("\r\n", "\n").strip("\n")
    if options.find:
        blocks, hits = pick_matches(_paragraph_blocks(body), options.find, max(0, options.find_context))
        return Rendered(join_blocks(blocks, False) if hits else "0", kind=kind, charset=charset, matches=hits)
    if options.section:
        raise WebError("invalid_argument", "Pole section działa dla odpowiedzi HTML.")
    return Rendered(body if body.strip() else "0", kind=kind, charset=charset)


def _outline(blocks: list, title: str, size: int) -> str:
    lines = []
    if title:
        lines.append(f"title: {title}")
    lines.append(f"chars: {size}")
    heads = [b for b in blocks if b.level]
    if heads:
        lines.append("headings:")
        lines.extend(f"{'  ' * (b.level - 1)}{b.text}" for b in heads[:40])
    first = next((b.text for b in blocks if not b.level and len(b.text) > 40), "")
    if first:
        lines.append("start: " + first[:300])
    lines.append("hint: wskaż nagłówek w polu section albo wzorzec w polu find")
    return "\n".join(lines)


def paginate(text: str, offset: int, max_bytes: int) -> tuple:
    """Zwraca fragment tekstu w granicach bajtów UTF-8: (fragment, następny offset albo 0, pominięte wiersze, rozmiar całości w bajtach).

    Odcięcie następuje na granicy znaku, a gdy to możliwe na końcu wiersza; offset i max_bytes liczy się w bajtach."""
    data = text.encode("utf-8")
    total = len(data)
    if offset < 0 or (offset >= total > 0 and offset > 0):
        raise WebError("invalid_argument", f"Pole offset wykracza poza wynik ({total} B).")
    start = offset
    while start < total and (data[start] & 0xC0) == 0x80:
        start += 1
    end = min(total, start + max(1, max_bytes))
    next_offset = 0
    omitted = 0
    if end < total:
        while end > start and (data[end] & 0xC0) == 0x80:
            end -= 1
        newline = data.rfind(b"\n", start + max_bytes // 2, end)
        if newline != -1:
            end = newline
            next_offset = end + 1
        else:
            next_offset = end
        omitted = data[next_offset:].count(b"\n") + 1
    return data[start:end].decode("utf-8", "ignore"), next_offset, omitted, total

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
