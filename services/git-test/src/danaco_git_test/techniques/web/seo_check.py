#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/web/seo_check.py
# Responsibility:   Static SEO verification of HTML pages (meta, canonical, hreflang, headings, images, structured data, links, robots.txt, sitemap.xml) and Lighthouse scores, with safe automatic fixes.
# Dependencies:     services/git-test/src/danaco_git_test/techniques/compat.py, services/git-test/src/danaco_git_test/techniques/web/provider.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Kontrola SEO stron HTML repozytorium. Reguły `seo.*` wskazują plik i wiersz oraz rekomendację. Opcja `--fix` uzupełnia tylko to, co jest bezpieczne: brakujące `<title>` (z H1),
meta description (z pierwszego akapitu o wystarczającej długości), canonical (gdy podano `seo.base_url`), atrybut `alt` (z nazwy pliku), `robots.txt` i `sitemap.xml` (gdy podano
`seo.base_url`). Pozostałe ustalenia to rekomendacje. Wyniki Core Web Vitals pochodzą z Lighthouse uruchamianego przez dostawcę programów (`provider.run_program`) dla adresów
z `seo.lighthouse`; bez tej konfiguracji nie jest wykonywane żadne żądanie sieciowe."""
from __future__ import annotations

import dataclasses
import html.parser
import json
import os
import re
import sys
import tempfile
import time
import urllib.parse

from danaco_git_test.techniques.compat import Finding, Step, ToolFailure, ToolMissing, read_text  # noqa: E402
from danaco_git_test.techniques.web.provider import run_program  # noqa: E402

PAGE_SUFFIXES = (".html", ".htm")
SKIPPED = ("node_modules/", "vendor/", "dist/", "build/", ".next/", "tests/visual-baseline/", "tools/")
DEFAULTS = {"title_min": 15, "title_max": 60, "description_min": 70, "description_max": 160, "base_url": "", "site_root": "", "lighthouse": [],
            "score_min": 0.9, "lcp_ms": 2500, "cls": 0.1, "tbt_ms": 200}
HREFLANG = re.compile(r"^(x-default|[a-z]{2,3}(-[A-Za-z0-9]{2,8})*)$")
EXTERNAL = re.compile(r"^(?:[a-z][a-z0-9+.-]*:|//|#)", re.IGNORECASE)
HEADINGS = ("h1", "h2", "h3", "h4", "h5", "h6")


@dataclasses.dataclass
class Page:
    """Klasa Page zawiera elementy strony istotne dla SEO z numerami wierszy."""

    path: str
    head_line: int = 1
    title: str | None = None
    title_line: int = 0
    meta: dict[str, tuple[str, int]] = dataclasses.field(default_factory=dict)
    canonical: tuple[str, int] | None = None
    hreflang: list[tuple[str, str, int]] = dataclasses.field(default_factory=list)
    headings: list[tuple[int, int, str]] = dataclasses.field(default_factory=list)
    images: list[tuple[dict, int]] = dataclasses.field(default_factory=list)
    anchors: list[tuple[str, int]] = dataclasses.field(default_factory=list)
    jsonld: list[tuple[str, int]] = dataclasses.field(default_factory=list)
    first_paragraph: str = ""


class Parser(html.parser.HTMLParser):
    """Klasa Parser zbiera elementy SEO ze strony HTML razem z numerami wierszy."""

    def __init__(self, page: Page) -> None:
        super().__init__(convert_charrefs=True)
        self.page = page
        self.stack: list[str] = []
        self.buffer = ""
        self.script_type = ""
        self.start_line = 1

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {name: (value or "") for name, value in attrs}
        line = self.getpos()[0]
        page = self.page
        if tag == "head":
            page.head_line = line
        elif tag == "meta":
            key = (values.get("name") or values.get("property") or "").lower()
            if key and key not in page.meta:
                page.meta[key] = (values.get("content", ""), line)
        elif tag == "link":
            relation = values.get("rel", "").lower().split()
            if "canonical" in relation:
                page.canonical = (values.get("href", ""), line)
            if "alternate" in relation and "hreflang" in values:
                page.hreflang.append((values["hreflang"], values.get("href", ""), line))
        elif tag in HEADINGS:
            page.headings.append((int(tag[1]), line, ""))
        elif tag == "img":
            page.images.append(({name: value for name, value in attrs}, line))
        elif tag == "a" and values.get("href") is not None:
            page.anchors.append((values["href"], line))
        elif tag == "script":
            self.script_type = values.get("type", "").lower()
        if tag in ("title", "script", "p") or tag in HEADINGS:
            self.stack.append(tag)
            self.buffer = ""
            self.start_line = line

    def handle_data(self, data: str) -> None:
        if self.stack:
            self.buffer += data

    def handle_endtag(self, tag: str) -> None:
        if not self.stack or self.stack[-1] != tag:
            return
        self.stack.pop()
        text = self.buffer.strip()
        page = self.page
        if tag == "title":
            page.title, page.title_line = text, self.start_line
        elif tag == "script" and self.script_type == "application/ld+json":
            page.jsonld.append((text, self.start_line))
        elif tag in HEADINGS:
            for index in range(len(page.headings) - 1, -1, -1):
                if page.headings[index][1] == self.start_line and not page.headings[index][2]:
                    page.headings[index] = (page.headings[index][0], page.headings[index][1], text)
                    break
        elif tag == "p" and not page.first_paragraph:
            page.first_paragraph = re.sub(r"\s+", " ", text)
        self.buffer = ""
        self.script_type = ""


def parse(root: str, name: str) -> Page:
    """Funkcja wczytuje stronę i zwraca jej elementy SEO."""
    page = Page(name)
    parser = Parser(page)
    parser.feed(read_text(os.path.join(root, name)))
    parser.close()
    return page


def pages_of(root: str, files: list[str]) -> list[str]:
    """Funkcja zwraca strony HTML repozytorium bez katalogów zewnętrznych, budowy i narzędzi."""
    return sorted(name for name in files if name.endswith(PAGE_SUFFIXES) and not name.startswith(SKIPPED) and os.path.isfile(os.path.join(root, name)))


def resolves(root: str, site_root: str, page: str, href: str) -> bool:
    """Funkcja zwraca prawdę, gdy odnośnik wewnętrzny wskazuje istniejący plik, katalog ze stroną główną albo stronę bez rozszerzenia."""
    target = urllib.parse.unquote(urllib.parse.urlparse(href).path)
    if not target:
        return True
    base = os.path.join(root, site_root) if target.startswith("/") else os.path.join(root, os.path.dirname(page))
    static_directory = any(part in ("public", "static") for part in page.split("/")[:-1])
    if target.startswith("/") and static_directory and not os.path.isfile(os.path.join(base, "index.html")):
        return True  # Zasoby statyczne (public, static) aplikacji budowanej z tras: adresów tras nie da się sprawdzić w źródłach.
    full = os.path.normpath(os.path.join(base, target.lstrip("/")))
    return os.path.isfile(full) or os.path.isfile(os.path.join(full, "index.html")) or os.path.isfile(full + ".html")


def make(rule: str, page: Page, line: int, message: str, expected: str) -> Finding:
    """Funkcja buduje ustalenie SEO."""
    return Finding(rule, page.path, max(line, 1), 0, message, expected, ecosystem="web")


def page_findings(root: str, page: Page, settings: dict) -> list[Finding]:
    """Funkcja zwraca ustalenia dla jednej strony."""
    found: list[Finding] = []
    title, description = page.title, page.meta.get("description")
    if not title:
        found.append(make("seo.title-missing", page, page.title_line or page.head_line, "brak elementu <title> albo jest pusty", "unikalny <title> o długości %d-%d znaków w <head>" % (settings["title_min"], settings["title_max"])))
    elif not settings["title_min"] <= len(title) <= settings["title_max"]:
        found.append(make("seo.title-length", page, page.title_line, f"długość <title> to {len(title)} znaków (dozwolone {settings['title_min']}-{settings['title_max']})", "opisowy tytuł mieszczący się w wynikach wyszukiwania; skróć albo rozbuduj"))
    if description is None or not description[0].strip():
        found.append(make("seo.description-missing", page, description[1] if description else page.head_line, "brak meta description albo jest pusty", "<meta name=\"description\"> o długości %d-%d znaków" % (settings["description_min"], settings["description_max"])))
    elif not settings["description_min"] <= len(description[0].strip()) <= settings["description_max"]:
        found.append(make("seo.description-length", page, description[1], f"długość meta description to {len(description[0].strip())} znaków (dozwolone {settings['description_min']}-{settings['description_max']})", "opis streszczający stronę mieszczący się w limicie fragmentu wyników"))
    if page.canonical is None or not page.canonical[0].strip():
        found.append(make("seo.canonical-missing", page, page.canonical[1] if page.canonical else page.head_line, "brak <link rel=\"canonical\"> z adresem", "kanoniczny adres bezwzględny strony, aby uniknąć duplikatów treści"))
    if not any(item[0] == 1 for item in page.headings):
        found.append(make("seo.h1-missing", page, page.headings[0][1] if page.headings else 1, "strona nie ma nagłówka H1", "dokładnie jeden nagłówek H1 opisujący stronę"))
    for _, line, _ in [item for item in page.headings if item[0] == 1][1:]:
        found.append(make("seo.h1-multiple", page, line, "strona ma więcej niż jeden nagłówek H1", "jeden H1; kolejne sekcje jako H2 i niżej"))
    previous = 0
    for level, line, _ in page.headings:
        if previous and level > previous + 1:
            found.append(make("seo.heading-order", page, line, f"nagłówek H{level} następuje po H{previous} z pominięciem poziomu", f"kolejność poziomów bez przeskoków: użyj H{previous + 1}"))
        previous = level
    for attributes, line in page.images:
        if "alt" not in attributes:
            found.append(make("seo.img-alt", page, line, f"obraz {attributes.get('src') or '(bez src)'} nie ma atrybutu alt", "alt opisujący obraz albo pusty alt=\"\" dla obrazu dekoracyjnego"))
    missing = [name for name in ("og:title", "og:description", "og:image") if name not in page.meta or not page.meta[name][0].strip()]
    if missing:
        found.append(make("seo.open-graph", page, page.head_line, "brakuje znaczników Open Graph: " + ", ".join(missing), "og:title, og:description i og:image dla podglądu w mediach społecznościowych"))
    if "twitter:card" not in page.meta or not page.meta["twitter:card"][0].strip():
        found.append(make("seo.twitter-card", page, page.meta["twitter:card"][1] if "twitter:card" in page.meta else page.head_line, "brak meta twitter:card albo pusta wartość", "<meta name=\"twitter:card\" content=\"summary_large_image\"> oraz twitter:title i twitter:image"))
    for text, line in page.jsonld:
        try:
            data = json.loads(text)
        except ValueError as error:
            found.append(make("seo.jsonld-invalid", page, line, f"JSON-LD nie jest poprawnym JSON: {str(error)[:80]}", "poprawny JSON z kluczami @context i @type"))
            continue
        items = data if isinstance(data, list) else data.get("@graph", [data]) if isinstance(data, dict) else []
        has_context = isinstance(data, list) or (isinstance(data, dict) and "@context" in data)
        if not items or not has_context or not all(isinstance(item, dict) and item.get("@type") for item in items):
            found.append(make("seo.jsonld-invalid", page, line, "JSON-LD bez @context albo @type", "obiekt schema.org z kluczami @context i @type"))
    for code, href, line in page.hreflang:
        if not HREFLANG.match(code) or not re.match(r"^https?://", href):
            found.append(make("seo.hreflang-invalid", page, line, f"hreflang=\"{code}\" href=\"{href}\" jest niepoprawny", "kod języka (np. pl, en-GB, x-default) i bezwzględny adres https"))
    for href, line in page.anchors:
        if not href.strip():
            found.append(make("seo.link-broken", page, line, "odnośnik z pustym href", "adres docelowy albo przycisk <button>"))
        elif not EXTERNAL.match(href) and not resolves(root, settings["site_root"], page.path, href):
            found.append(make("seo.link-broken", page, line, f"odnośnik wewnętrzny {href} wskazuje nieistniejący plik", "istniejąca strona docelowa albo poprawiony adres"))
    return found


def duplicate_findings(pages: list[Page]) -> list[Finding]:
    """Funkcja zwraca ustalenia o powtórzonych tytułach i opisach (każde powtórzenie poza pierwszym)."""
    found: list[Finding] = []
    seen_title: dict[str, str] = {}
    seen_description: dict[str, str] = {}
    for page in pages:
        if page.title:
            first = seen_title.setdefault(page.title.lower(), page.path)
            if first != page.path:
                found.append(make("seo.title-duplicate", page, page.title_line, f"<title> powtarza tytuł strony {first}", "unikalny tytuł każdej strony"))
        description = page.meta.get("description")
        if description and description[0].strip():
            first = seen_description.setdefault(description[0].strip().lower(), page.path)
            if first != page.path:
                found.append(make("seo.description-duplicate", page, description[1], f"meta description powtarza opis strony {first}", "unikalny opis każdej strony"))
    return found


def site_findings(root: str, settings: dict, pages: list[Page]) -> list[Finding]:
    """Funkcja zwraca ustalenia dotyczące całego serwisu: robots.txt i sitemap.xml."""
    if not pages:
        return []
    found: list[Finding] = []
    base = os.path.join(root, settings["site_root"])
    for name, rule, hint in (("robots.txt", "seo.robots-missing", "plik robots.txt z regułą User-agent i wskazaniem mapy witryny"), ("sitemap.xml", "seo.sitemap-missing", "plik sitemap.xml z adresami wszystkich stron")):
        if not os.path.isfile(os.path.join(base, name)):
            found.append(Finding(rule, os.path.normpath(os.path.join(settings["site_root"], name)), 1, 0, f"brak pliku {name} w katalogu głównym serwisu", hint, ecosystem="web"))
    return found


def lighthouse_findings(settings: dict, workdir: str) -> list[Finding]:
    """Funkcja uruchamia Lighthouse przez dostawcę programów dla adresów z konfiguracji i zwraca ustalenia o wynikach poniżej progów oraz o Core Web Vitals ponad budżet."""
    found: list[Finding] = []
    for index, target in enumerate(settings["lighthouse"]):
        url, source = (target, ".github/git-test.json") if isinstance(target, str) else (target["url"], target.get("path", ".github/git-test.json"))
        output = os.path.join(workdir, f"lighthouse-{index}.json")
        try:
            code, _, error = run_program("lighthouse", [url, "--output=json", f"--output-path={output}", "--chrome-flags=--headless --no-sandbox", "--quiet", "--only-categories=performance,seo,accessibility,best-practices"], workdir, 300)
            if code or not os.path.isfile(output):
                raise ToolFailure((error.strip().splitlines() or ["brak komunikatu"])[-1][:160])
            with open(output, encoding="utf-8") as stream:
                report = json.load(stream)
        except (ToolMissing, ToolFailure, ValueError) as error:
            found.append(Finding("seo.lighthouse-unavailable", source, 1, 0, f"Lighthouse dla {url} nie wykonał pomiaru: {error}", "dostępny program lighthouse u dostawcy programów i osiągalny adres", ecosystem="web"))
            continue
        for key, value in report.get("categories", {}).items():
            if value.get("score") is not None and value["score"] < settings["score_min"]:
                found.append(Finding("seo.lighthouse-score", source, 1, 0, f"{url}: kategoria {key} ma wynik {value['score']:.2f} (próg {settings['score_min']})", "napraw audyty kategorii z raportu Lighthouse dla " + url, ecosystem="web"))
        audits = report.get("audits", {})
        for key, limit, label in (("largest-contentful-paint", settings["lcp_ms"], "LCP [ms]"), ("cumulative-layout-shift", settings["cls"], "CLS"), ("total-blocking-time", settings["tbt_ms"], "TBT [ms]")):
            value = audits.get(key, {}).get("numericValue")
            if value is not None and value > limit:
                found.append(Finding("seo.web-vitals", source, 1, 0, f"{url}: {label} = {value:.3g} przekracza budżet {limit}", "skróć krytyczną ścieżkę renderowania, zdefiniuj wymiary mediów i podziel zadania JavaScript", ecosystem="web"))
    return found


def html_escape(text: str) -> str:
    """Funkcja zastępuje znaki specjalne HTML w tekście wstawianym do atrybutu albo elementu."""
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def title_from(page: Page) -> str:
    """Funkcja buduje tytuł z pierwszego nagłówka H1 albo nazwy pliku."""
    for level, _, text in page.headings:
        if level == 1 and text:
            return text
    return os.path.splitext(os.path.basename(page.path))[0].replace("-", " ").replace("_", " ").strip().capitalize() or "Strona"


def alt_from(src: str) -> str:
    """Funkcja buduje tekst alternatywny z nazwy pliku obrazu."""
    stem = os.path.splitext(os.path.basename(urllib.parse.urlparse(src).path))[0]
    return re.sub(r"[-_]+", " ", stem).strip() or "obraz"


def page_url(settings: dict, name: str) -> str:
    """Funkcja zwraca bezwzględny adres strony z `seo.base_url`."""
    relative = os.path.relpath(name, settings["site_root"] or ".").replace(os.sep, "/")
    return settings["base_url"].rstrip("/") + "/" + (relative[: -len("index.html")] if relative.endswith("index.html") else relative)


def add_alt(match: re.Match) -> str:
    """Funkcja dopisuje atrybut alt do znacznika img, który go nie ma."""
    tag = match.group(0)
    if re.search(r"\balt\s*=", tag, re.IGNORECASE):
        return tag
    source = re.search(r"\bsrc\s*=\s*[\"']([^\"']*)[\"']", tag)
    return tag[:4] + f' alt="{html_escape(alt_from(source.group(1)) if source else "obraz")}"' + tag[4:]


def head_inserts(page: Page, rules: set[str], settings: dict) -> dict[str, str]:
    """Funkcja zwraca elementy <head> do wstawienia dla reguł z bezpieczną poprawką, według reguły."""
    inserts: dict[str, str] = {}
    if "seo.title-missing" in rules:
        inserts["seo.title-missing"] = f"<title>{html_escape(title_from(page))}</title>"
    paragraph = page.first_paragraph
    if "seo.description-missing" in rules and len(paragraph) >= settings["description_min"]:
        text = paragraph if len(paragraph) <= settings["description_max"] else paragraph[: settings["description_max"]].rsplit(" ", 1)[0]
        inserts["seo.description-missing"] = f'<meta name="description" content="{html_escape(text)}">'
    if "seo.canonical-missing" in rules and settings["base_url"]:
        inserts["seo.canonical-missing"] = f'<link rel="canonical" href="{page_url(settings, page.path)}">'
    return inserts


def apply_fixes(root: str, settings: dict, pages: list[Page], found: list[Finding]) -> list[Finding]:
    """Funkcja poprawia ustalenia z bezpieczną poprawką i zwraca listę ustaleń z oznaczeniem fix_applied."""
    by_path: dict[str, list[Finding]] = {}
    for item in found:
        by_path.setdefault(item.path, []).append(item)
    fixed: set[tuple[str, int, str]] = set()
    for page in pages:
        items = by_path.get(page.path, [])
        rules = {item.rule for item in items}
        if not rules:
            continue
        full = os.path.join(root, page.path)
        original = text = read_text(full)
        inserts = head_inserts(page, rules, settings)
        if inserts:
            body = "\n".join(inserts.values())
            text, count = re.subn(r"(<head\b[^>]*>)", lambda match: match.group(1) + "\n" + body, text, count=1, flags=re.IGNORECASE)
            if count:
                fixed.update((item.path, item.line, item.rule) for item in items if item.rule in inserts)
        if "seo.img-alt" in rules:
            text = re.sub(r"<img\b[^>]*>", add_alt, text, flags=re.IGNORECASE)
            fixed.update((item.path, item.line, item.rule) for item in items if item.rule == "seo.img-alt")
        if text != original:
            with open(full, "w", encoding="utf-8", newline="") as stream:
                stream.write(text)
    base = os.path.join(root, settings["site_root"])
    for item in found:
        if item.rule == "seo.robots-missing":
            os.makedirs(base, exist_ok=True)
            with open(os.path.join(base, "robots.txt"), "w", encoding="utf-8") as stream:
                stream.write("User-agent: *\nAllow: /\n" + (f"Sitemap: {settings['base_url'].rstrip('/')}/sitemap.xml\n" if settings["base_url"] else ""))
            fixed.add((item.path, item.line, item.rule))
        if item.rule == "seo.sitemap-missing" and settings["base_url"]:
            urls = [f"  <url><loc>{page_url(settings, page.path)}</loc></url>" for page in pages]
            with open(os.path.join(base, "sitemap.xml"), "w", encoding="utf-8") as stream:
                stream.write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "\n".join(urls) + "\n</urlset>\n")
            fixed.add((item.path, item.line, item.rule))
    return [dataclasses.replace(item, fix_applied=True) if (item.path, item.line, item.rule) in fixed else item for item in found]


def analyze(root: str, config: dict, files: list[str], fix: bool, workdir: str) -> list[Finding]:
    """Funkcja zwraca ustalenia SEO dla stron repozytorium; --fix poprawia to, co bezpieczne."""
    settings = {**DEFAULTS, **config.get("seo", {})}
    pages = [parse(root, name) for name in pages_of(root, files)]
    found: list[Finding] = []
    for page in pages:
        found += page_findings(root, page, settings)
    found += duplicate_findings(pages) + site_findings(root, settings, pages)
    if fix:
        found = apply_fixes(root, settings, pages, found)
    found += lighthouse_findings(settings, workdir) if settings["lighthouse"] else []
    return sorted(found, key=lambda item: (item.path, item.line, item.rule))


def run(root: str, config: dict, files: list[str], fix: bool, workdir: str) -> list[Step]:
    """Funkcja zwraca krok weryfikacji SEO; repozytorium bez stron HTML daje krok pominięty."""
    started = time.perf_counter()
    if not pages_of(root, files) and not config.get("seo", {}).get("lighthouse"):
        return [Step("web", "SEO", "skipped", 0.0, ["brak stron HTML: nic do sprawdzenia"], [])]
    with tempfile.TemporaryDirectory(prefix="seo-", dir=workdir) as scratch:
        found = analyze(root, config, files, fix, scratch)
    detail = [item.render() for item in found[:25]] + ([f"… oraz {len(found) - 25} kolejnych ustaleń"] if len(found) > 25 else [])
    return [Step("web", "SEO", "fail" if any(not item.fix_applied for item in found) else "ok", time.perf_counter() - started, detail, found)]

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
