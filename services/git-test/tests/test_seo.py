# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           tests/git-test/test_seo.py
# Responsibility:   Tests and corpus of the SEO rules: for each rule at least 5 defective and 3 correct pages, automatic fixes and Lighthouse through the program provider.
# Dependencies:     services/git-test/src/danaco_git_test/techniques/web/seo_check.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Korpus reguł `seo.*`. Każda reguła ma co najmniej 5 przypadków z błędem (ustalenie w wierszu ze znacznikiem `BUG`, a dla reguł całego serwisu w pliku robots.txt albo sitemap.xml)
i 3 przypadki poprawne bez ustalenia tej reguły. Pomiar Lighthouse jest sprawdzany na programie zastępczym wywoływanym przez interfejs dostawcy programów."""
import hashlib
import json
import os
import stat
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.realpath(__file__))
sys.dont_write_bytecode = True
import support  # noqa: F401
from danaco_git_test.techniques.web import seo_check  # noqa: E402
from danaco_git_test.providers import ProviderChain  # noqa: E402
from danaco_git_test.settings import Settings  # noqa: E402
from danaco_git_test.techniques.compat import use_chain  # noqa: E402

DESCRIPTION = "Opis strony {name} zawiera dość słów, aby mieścić się w zalecanym przedziale długości fragmentu wyników."
MARK = " <!-- BUG -->"
SCORE_BUGS = ({"performance": 0.5}, {"seo": 0.89}, {"accessibility": 0.1}, {"best": 0.7}, {"performance": 0.3, "seo": 0.2})
SCORE_OKS = ({}, {"performance": 0.9, "seo": 0.9}, {"best": 1.0, "accessibility": 0.95})
VITALS_BUGS = ({"lcp": 4000}, {"cls": 0.5}, {"tbt": 900}, {"lcp": 2501}, {"cls": 0.11})
VITALS_OKS = ({}, {"lcp": 2500, "cls": 0.1, "tbt": 200}, {"lcp": 1, "cls": 0, "tbt": 0})
UNAVAILABLE_BUGS = ("no-output", "exit-1", "invalid-json", "empty-file", "no-program")
UNAVAILABLE_OKS = ({}, {"performance": 0.95}, {"lcp": 2000})
UNAVAILABLE_OPTIONS = {"no-output": {"write": False}, "exit-1": {"exit_code": 1, "write": False}, "invalid-json": {"text": "{niepoprawny"}, "empty-file": {"text": ""}}


def page(name, title=None, description=None, canonical=None, og=("og:title", "og:description", "og:image"), twitter='<meta name="twitter:card" content="summary">', body=None, marks=(), head_extra=(), doctype_mark=False):
    """Buduje stronę HTML; znacznik BUG trafia do wierszy wskazanych w marks (doctype, head, title, description, canonical, og, twitter)."""
    def m(key):
        return MARK if key in marks else ""
    title = f"Strona testowa Danaco {name}" if title is None else title
    description = DESCRIPTION.format(name=name) if description is None else description
    canonical = f"https://example.com/{name}" if canonical is None else canonical
    lines = ["<!DOCTYPE html>" + (MARK if doctype_mark else ""), '<html lang="pl">', "<head>" + m("head"), '<meta charset="utf-8">']
    if title is not False:
        lines.append(f"<title>{title}</title>" + m("title"))
    if description is not False:
        lines.append(description if description.startswith("<") else f'<meta name="description" content="{description}">' + m("description"))
    if canonical is not False:
        lines.append(canonical if canonical.startswith("<") else f'<link rel="canonical" href="{canonical}">' + m("canonical"))
    for key in og:
        lines.append(f'<meta property="{key}" content="x">' + m("og"))
    if twitter:
        lines.append(twitter + m("twitter"))
    lines += list(head_extra)
    lines += ["</head>", "<body>"] + (["<h1>Nagłówek główny</h1>", "<p>Treść strony.</p>"] if body is None else list(body)) + ["</body>", "</html>", ""]
    return "\n".join(lines)


def clean_og():
    return page("x.html")


class Seo(unittest.TestCase):
    def repository(self, pages, robots=True, sitemap=True, extra=None):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = directory.name
        files = {"home.html": page("home.html"), **pages, **(extra or {})}
        if robots:
            files["robots.txt"] = "User-agent: *\nAllow: /\n"
        if sitemap:
            files["sitemap.xml"] = "<urlset></urlset>\n"
        for name, text in files.items():
            full = os.path.join(root, name)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "w", encoding="utf-8") as stream:
                stream.write(text)
        return root, sorted(files)

    def analyze(self, root, files, config=None, fix=False):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        with use_chain(ProviderChain.from_settings(Settings.from_environment())):
            return seo_check.analyze(root, {"seo": config or {}}, files, fix, work.name)

    def marker(self, root, name):
        with open(os.path.join(root, name), encoding="utf-8") as stream:
            return next(number for number, text in enumerate(stream, 1) if "BUG" in text)

    def corpus(self, rule, bugs, goods, config=None):
        """Parametry bugs i goods są słownikami z nazwą pliku i treścią zestawu stron; w bugs znacznik BUG wskazuje wiersz ustalenia w pliku b.html."""
        self.assertGreaterEqual(len(bugs), 5)
        self.assertGreaterEqual(len(goods), 3)
        for index, files in enumerate(bugs):
            root, names = self.repository(files)
            found = self.analyze(root, names, config)
            matches = [item for item in found if item.rule == rule]
            self.assertTrue(matches, f"bug {index}: brak {rule}; ustalenia: " + "; ".join(item.render() for item in found))
            target = [name for name in files if "BUG" in files[name]]
            self.assertTrue(target, f"bug {index}: brak znacznika")
            line = self.marker(root, target[0])
            self.assertTrue(any(item.path == target[0] and item.line == line for item in matches), f"bug {index}: oczekiwane {target[0]}:{line}, jest " + ", ".join(item.place() for item in matches))
            self.assertTrue(all(item.expected and item.message for item in matches))
        for index, files in enumerate(goods):
            root, names = self.repository(files)
            found = self.analyze(root, names, config)
            self.assertEqual([item for item in found if item.rule == rule], [], f"good {index}: fałszywe ustalenie")

    def test_base_page_is_clean(self):
        root, names = self.repository({})
        self.assertEqual(self.analyze(root, names), [])

    def test_title_missing(self):
        bugs = [{"b.html": page("b.html", title=False, marks=("head",))}, {"b.html": page("b.html", title="", marks=("title",))}, {"b.html": page("b.html", title="   ", marks=("title",))},
                {"b.html": page("b.html", title="", marks=("title",), body=["<h1>x</h1>"])}, {"b.html": page("b.html", title=False, marks=("head",), head_extra=["<script>var a=1;</script>"])}]
        goods = [{"b.html": page("b.html")}, {"b.html": page("b.html", title="Tom &amp; Jerry w stronie Danaco")}, {"b.html": page("b.html", title="Strona\n  wieloliniowa Danaco")}]
        self.corpus("seo.title-missing", bugs, goods)

    def test_title_length(self):
        bugs = [{"b.html": page("b.html", title=text, marks=("title",))} for text in ("Home", "Short", "Czternaście zn.", "x" * 61, "Bardzo długi tytuł " * 8)]
        bugs[2] = {"b.html": page("b.html", title="Fourteen chars", marks=("title",))}
        goods = [{"b.html": page("b.html", title="x" * 15)}, {"b.html": page("b.html", title="y" * 60)}, {"b.html": page("b.html", title="Strona Danaco o długości średniej")}]
        self.corpus("seo.title-length", bugs, goods)

    def test_description_missing(self):
        bugs = [{"b.html": page("b.html", description=False, marks=("head",))}, {"b.html": page("b.html", description="", marks=("description",))}, {"b.html": page("b.html", description="   ", marks=("description",))},
                {"b.html": page("b.html", description='<meta name="description"> <!-- BUG -->')}, {"b.html": page("b.html", description='<meta name="description" content=""> <!-- BUG -->')}]
        goods = [{"b.html": page("b.html")}, {"b.html": page("b.html", description="d" * 70)}, {"b.html": page("b.html", description="e" * 160)}]
        self.corpus("seo.description-missing", bugs, goods)

    def test_description_length(self):
        bugs = [{"b.html": page("b.html", description="d" * count, marks=("description",))} for count in (1, 10, 69, 161, 400)]
        goods = [{"b.html": page("b.html", description="d" * 70)}, {"b.html": page("b.html", description="d" * 100)}, {"b.html": page("b.html", description="d" * 160)}]
        self.corpus("seo.description-length", bugs, goods)

    def test_canonical_missing(self):
        bugs = [{"b.html": page("b.html", canonical=False, marks=("head",))}, {"b.html": page("b.html", canonical="", marks=("canonical",))},
                {"b.html": page("b.html", canonical='<link rel="canonical"> <!-- BUG -->')}, {"b.html": page("b.html", canonical="   ", marks=("canonical",))},
                {"b.html": page("b.html", canonical='<link rel="canonical" href=""> <!-- BUG -->')}]
        goods = [{"b.html": page("b.html")}, {"b.html": page("b.html", canonical="/b.html")}, {"b.html": page("b.html", canonical="https://example.com/a/b/c")}]
        self.corpus("seo.canonical-missing", bugs, goods)

    def test_h1_missing(self):
        bugs = [{"b.html": page("b.html", body=["<p>tekst</p>"], doctype_mark=True)}, {"b.html": page("b.html", body=["<h2>Podtytuł</h2> <!-- BUG -->"])}, {"b.html": page("b.html", body=[], doctype_mark=True)},
                {"b.html": page("b.html", body=["<h3>x</h3> <!-- BUG -->", "<h4>y</h4>"])}, {"b.html": page("b.html", body=["<div>h1</div>"], doctype_mark=True)}]
        goods = [{"b.html": page("b.html")}, {"b.html": page("b.html", body=["<h1>A</h1>", "<h2>B</h2>"])}, {"b.html": page("b.html", body=["<H1>Wielkie litery</H1>"])}]
        self.corpus("seo.h1-missing", bugs, goods)

    def test_h1_multiple(self):
        bugs = [{"b.html": page("b.html", body=["<h1>A</h1>", "<h1>B</h1> <!-- BUG -->"])}, {"b.html": page("b.html", body=["<h1>A</h1>", "<p>x</p>", "<h1>B</h1> <!-- BUG -->"])},
                {"b.html": page("b.html", body=["<h1>A</h1>", "<h2>x</h2>", "<h1>B</h1> <!-- BUG -->", "<h1>C</h1>"])}, {"b.html": page("b.html", body=["<h1>A</h1>", "<section><h1>B</h1></section> <!-- BUG -->"])},
                {"b.html": page("b.html", body=["<h1>A</h1>", "<h1>A</h1> <!-- BUG -->"])}]
        goods = [{"b.html": page("b.html")}, {"b.html": page("b.html", body=["<h1>A</h1>", "<h2>B</h2>", "<h2>C</h2>"])}, {"b.html": page("b.html", body=["<h1>A</h1>", "<p>h1</p>"])}]
        self.corpus("seo.h1-multiple", bugs, goods)

    def test_heading_order(self):
        bugs = [{"b.html": page("b.html", body=["<h1>A</h1>", "<h3>B</h3> <!-- BUG -->"])}, {"b.html": page("b.html", body=["<h1>A</h1>", "<h2>B</h2>", "<h4>C</h4> <!-- BUG -->"])},
                {"b.html": page("b.html", body=["<h1>A</h1>", "<h4>B</h4> <!-- BUG -->"])}, {"b.html": page("b.html", body=["<h1>A</h1>", "<h2>B</h2>", "<h3>C</h3>", "<h6>D</h6> <!-- BUG -->"])},
                {"b.html": page("b.html", body=["<h1>A</h1>", "<h2>B</h2>", "<h2>C</h2>", "<h5>D</h5> <!-- BUG -->"])}]
        goods = [{"b.html": page("b.html", body=["<h1>A</h1>", "<h2>B</h2>", "<h3>C</h3>"])}, {"b.html": page("b.html", body=["<h1>A</h1>", "<h2>B</h2>", "<h3>C</h3>", "<h2>D</h2>"])}, {"b.html": page("b.html", body=["<h1>A</h1>", "<h2>B</h2>", "<h3>C</h3>", "<h4>D</h4>", "<h2>E</h2>"])}]
        self.corpus("seo.heading-order", bugs, goods)

    def test_img_alt(self):
        bugs = [{"b.html": page("b.html", body=["<h1>A</h1>", '<img src="a.png"> <!-- BUG -->'])}, {"b.html": page("b.html", body=["<h1>A</h1>", '<img src="a.png" width="10" height="10"> <!-- BUG -->'])},
                {"b.html": page("b.html", body=["<h1>A</h1>", '<img src="a.png" /> <!-- BUG -->'])}, {"b.html": page("b.html", body=["<h1>A</h1>", '<IMG SRC="a.png"> <!-- BUG -->'])},
                {"b.html": page("b.html", body=["<h1>A</h1>", "<img> <!-- BUG -->"])}]
        goods = [{"b.html": page("b.html", body=["<h1>A</h1>", '<img src="a.png" alt="Opis">'])}, {"b.html": page("b.html", body=["<h1>A</h1>", '<img src="a.png" alt="">'])}, {"b.html": page("b.html", body=["<h1>A</h1>", '<img src="a.png" width="1" alt="x" height="2">'])}]
        self.corpus("seo.img-alt", bugs, goods)

    def test_open_graph(self):
        bugs = [{"b.html": page("b.html", og=(), marks=("head",))}, {"b.html": page("b.html", og=("og:title", "og:description"), marks=("head",))}, {"b.html": page("b.html", og=("og:description", "og:image"), marks=("head",))},
                {"b.html": page("b.html", og=("og:title", "og:image"), marks=("head",))}, {"b.html": page("b.html", og=("og:title",), marks=("head",))}]
        goods = [{"b.html": page("b.html")}, {"b.html": page("b.html", og=("og:title", "og:description", "og:image", "og:url"))}, {"b.html": page("b.html", og=("og:image", "og:title", "og:description"))}]
        self.corpus("seo.open-graph", bugs, goods)

    def test_twitter_card(self):
        bugs = [{"b.html": page("b.html", twitter="", marks=("head",))}, {"b.html": page("b.html", twitter='<meta name="twitter:card" content=""> <!-- BUG -->')},
                {"b.html": page("b.html", twitter='<meta name="twitter:cards" content="summary">', marks=("head",))}, {"b.html": page("b.html", twitter='<meta name="twitter:title" content="x">', marks=("head",))},
                {"b.html": page("b.html", twitter='<meta property="twitter:card" content="  "> <!-- BUG -->')}]
        goods = [{"b.html": page("b.html")}, {"b.html": page("b.html", twitter='<meta name="twitter:card" content="summary_large_image">')}, {"b.html": page("b.html", twitter='<meta property="twitter:card" content="player">')}]
        self.corpus("seo.twitter-card", bugs, goods)

    def test_jsonld_invalid(self):
        def script(text):
            return ["<h1>A</h1>", f'<script type="application/ld+json">{text}</script> <!-- BUG -->']
        bugs = [{"b.html": page("b.html", body=script('{"@context": "https://schema.org", "@type": "Thing",}'))}, {"b.html": page("b.html", body=script('{"@type": "Thing"}'))},
                {"b.html": page("b.html", body=script('{"@context": "https://schema.org"}'))}, {"b.html": page("b.html", body=script("{name: 1}"))}, {"b.html": page("b.html", body=script(""))}]
        def ok(text):
            return ["<h1>A</h1>", f'<script type="application/ld+json">{text}</script>']
        goods = [{"b.html": page("b.html", body=ok('{"@context": "https://schema.org", "@type": "Organization", "name": "Danaco"}'))},
                 {"b.html": page("b.html", body=ok('{"@context": "https://schema.org", "@graph": [{"@type": "WebSite"}, {"@type": "Person"}]}'))}, {"b.html": page("b.html", body=ok('[{"@type": "Thing"}]'))}]
        self.corpus("seo.jsonld-invalid", bugs, goods)

    def test_hreflang_invalid(self):
        def link(code, href):
            return f'<link rel="alternate" hreflang="{code}" href="{href}"> <!-- BUG -->'
        bugs = [{"b.html": page("b.html", head_extra=[link("english", "https://example.com/en")])}, {"b.html": page("b.html", head_extra=[link("en_US", "https://example.com/en")])},
                {"b.html": page("b.html", head_extra=[link("en", "/en")])}, {"b.html": page("b.html", head_extra=[link("pl", "//example.com/pl")])}, {"b.html": page("b.html", head_extra=[link("", "https://example.com/x")])}]
        goods = [{"b.html": page("b.html", head_extra=['<link rel="alternate" hreflang="pl" href="https://example.com/pl">'])}, {"b.html": page("b.html", head_extra=['<link rel="alternate" hreflang="en-GB" href="https://example.com/en">'])},
                 {"b.html": page("b.html", head_extra=['<link rel="alternate" hreflang="x-default" href="https://example.com/">'])}]
        self.corpus("seo.hreflang-invalid", bugs, goods)

    def test_link_broken(self):
        def body(href):
            return ["<h1>A</h1>", f'<a href="{href}">odnośnik</a> <!-- BUG -->']
        bugs = [{"b.html": page("b.html", body=body(href))} for href in ("missing.html", "missing.html?x=1", "dir/missing", "/missing.html", "")]
        goods = [{"b.html": page("b.html", body=["<h1>A</h1>", '<a href="home.html">dom</a>', '<a href="home.html#top">dom</a>'])}, {"b.html": page("b.html", body=["<h1>A</h1>", '<a href="https://example.com/x">x</a>', '<a href="mailto:a@example.com">m</a>', '<a href="#top">t</a>'])},
                 {"b.html": page("b.html", body=["<h1>A</h1>", '<a href="/home.html">dom</a>', '<a href="home">dom</a>'])}]
        self.corpus("seo.link-broken", bugs, goods)

    def test_title_duplicate(self):
        def second(title, other="Tytuł pierwszej strony Danaco"):
            return {"a.html": page("a.html", title=other), "b.html": page("b.html", title=title, marks=("title",))}
        bugs = [second("Tytuł pierwszej strony Danaco"), second("TYTUŁ PIERWSZEJ STRONY DANACO"), second("tytuł pierwszej strony danaco"), second("Powtórzony tytuł strony", "Powtórzony tytuł strony"),
                {"a.html": page("a.html", title="Wspólny tytuł stron Danaco"), "b.html": page("b.html", title="Wspólny tytuł stron Danaco", marks=("title",)), "c.html": page("c.html", title="Wspólny tytuł stron Danaco")}]
        goods = [{"a.html": page("a.html"), "b.html": page("b.html")}, {"b.html": page("b.html")}, {"a.html": page("a.html", title="Tytuł strony Danaco A"), "b.html": page("b.html", title="Tytuł strony Danaco B")}]
        self.corpus("seo.title-duplicate", bugs, goods)

    def test_description_duplicate(self):
        text = "Ten sam opis strony powtórzony w dwóch dokumentach, długi na tyle, aby zmieścić się w limicie."
        def second(value, other=text):
            return {"a.html": page("a.html", description=other), "b.html": page("b.html", description=value, marks=("description",))}
        bugs = [second(text), second(text.upper()), second(text.lower()), second(" " + text + " "),
                {"a.html": page("a.html", description=text), "b.html": page("b.html", description=text, marks=("description",)), "c.html": page("c.html", description=text)}]
        goods = [{"a.html": page("a.html"), "b.html": page("b.html")}, {"b.html": page("b.html")}, {"a.html": page("a.html", description=text), "b.html": page("b.html", description=text + " Dodatek.")}]
        self.corpus("seo.description-duplicate", bugs, goods)

    def test_robots_and_sitemap(self):
        for rule, name in (("seo.robots-missing", "robots.txt"), ("seo.sitemap-missing", "sitemap.xml")):
            variants = [({}, {}), ({"b.html": page("b.html")}, {}), ({"sub/c.html": page("c.html")}, {}), ({}, {"site_root": "public"}), ({"b.html": page("b.html"), "c.html": page("c.html")}, {})]
            for pages, config in variants:
                directory = tempfile.TemporaryDirectory()
                self.addCleanup(directory.cleanup)
                root = directory.name
                for file_name, text in {"home.html": page("home.html"), **pages}.items():
                    os.makedirs(os.path.dirname(os.path.join(root, file_name)), exist_ok=True)
                    with open(os.path.join(root, file_name), "w", encoding="utf-8") as stream:
                        stream.write(text)
                if config:
                    os.makedirs(os.path.join(root, "public"))
                    os.replace(os.path.join(root, "home.html"), os.path.join(root, "public", "home.html"))
                other = "sitemap.xml" if name == "robots.txt" else "robots.txt"
                with open(os.path.join(root, config.get("site_root", ""), other), "w", encoding="utf-8") as stream:
                    stream.write("x\n")
                names = sorted(os.path.relpath(os.path.join(d, f), root) for d, _, fs in os.walk(root) for f in fs)
                found = [item for item in self.analyze(root, names, config) if item.rule == rule]
                self.assertEqual([(item.path, item.line) for item in found], [(os.path.join(config.get("site_root", ""), name), 1)], (rule, pages, config))
            for index in range(3):
                directory = tempfile.TemporaryDirectory()
                self.addCleanup(directory.cleanup)
                root = directory.name
                with open(os.path.join(root, "home.html"), "w", encoding="utf-8") as stream:
                    stream.write(page("home.html"))
                if index < 2:
                    with open(os.path.join(root, name), "w", encoding="utf-8") as stream:
                        stream.write("x\n")
                names = ["home.html", name] if index < 2 else []
                self.assertEqual([item for item in self.analyze(root, names) if item.rule == rule], [])

    def fixture(self, rule, bug):
        root, names = self.repository({"b.html": bug})
        return root, names

    def test_fixes_are_applied_idempotent_and_leave_clean_files_untouched(self):
        cases = {
            "seo.title-missing": [page("b.html", title=False, body=["<h1>Główny nagłówek</h1>"]), page("b.html", title=False, body=["<h1>Inny</h1>"]), page("b.html", title=False, body=["<p>x</p>"]),
                                  page("b.html", title=False, body=["<h1>A &amp; B</h1>"]), page("b.html", title=False, body=["<h1>Tytuł z H1</h1>", "<h2>x</h2>"])],
            "seo.description-missing": [page("b.html", description=False, body=["<h1>A</h1>", "<p>" + "Akapit o odpowiedniej długości, który opisuje stronę wystarczająco dokładnie dla wyszukiwarki. " * 2 + "</p>"]) for _ in range(5)],
            "seo.canonical-missing": [page("b.html", canonical=False) for _ in range(5)],
            "seo.img-alt": [page("b.html", body=["<h1>A</h1>", f'<img src="img/foto-{index}_x.png">']) for index in range(5)],
        }
        for rule, bugs in cases.items():
            for index, bug in enumerate(bugs):
                root, names = self.repository({"b.html": bug})
                config = {"base_url": "https://example.com"}
                found = [item for item in self.analyze(root, names, config, fix=True) if item.rule == rule]
                self.assertTrue(found and all(item.fix_applied for item in found), (rule, index, found))
                digest = {name: hashlib.sha256(open(os.path.join(root, name), "rb").read()).hexdigest() for name in names}
                again = self.analyze(root, names, config, fix=True)
                self.assertEqual([item for item in again if item.rule == rule], [], (rule, index))
                self.assertEqual(digest, {name: hashlib.sha256(open(os.path.join(root, name), "rb").read()).hexdigest() for name in names}, (rule, index))
            for index in range(3):
                root, names = self.repository({"b.html": page("b.html")})
                before = {name: open(os.path.join(root, name), "rb").read() for name in names}
                self.analyze(root, names, {"base_url": "https://example.com"}, fix=True)
                self.assertEqual(before, {name: open(os.path.join(root, name), "rb").read() for name in names}, (rule, index))

    def test_fix_creates_robots_and_sitemap_only_when_safe(self):
        for count in range(1, 6):
            root, names = self.repository({f"p{index}.html": page(f"p{index}.html") for index in range(count)}, robots=False, sitemap=False)
            found = self.analyze(root, names, {"base_url": "https://example.com"}, fix=True)
            self.assertTrue(all(item.fix_applied for item in found if item.rule in ("seo.robots-missing", "seo.sitemap-missing")), found)
            self.assertIn("Sitemap: https://example.com/sitemap.xml", open(os.path.join(root, "robots.txt"), encoding="utf-8").read())
            sitemap = open(os.path.join(root, "sitemap.xml"), encoding="utf-8").read()
            self.assertEqual(sitemap.count("<loc>"), count + 1)
        root, names = self.repository({}, robots=False, sitemap=False)
        found = self.analyze(root, names, {}, fix=True)
        self.assertTrue(next(item for item in found if item.rule == "seo.robots-missing").fix_applied)
        self.assertFalse(next(item for item in found if item.rule == "seo.sitemap-missing").fix_applied)
        self.assertFalse(os.path.exists(os.path.join(root, "sitemap.xml")))

    def lighthouse(self, report, exit_code=0, write=True, text=None):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        program = os.path.join(directory.name, "lighthouse")
        with open(program, "w", encoding="utf-8") as stream:
            stream.write("#!/usr/bin/env python3\nimport os, sys\npath = [a.split('=', 1)[1] for a in sys.argv if a.startswith('--output-path=')][0]\nif os.environ.get('FAKE_WRITE') == '1':\n    open(path, 'w').write(os.environ['FAKE_REPORT'])\nsys.exit(int(os.environ.get('FAKE_EXIT', '0')))\n")
        os.chmod(program, os.stat(program).st_mode | stat.S_IXUSR)
        environment = {"DANACO_CODE_MCP_GIT_TEST_PROGRAMS_DIR": directory.name, "FAKE_REPORT": text if text is not None else json.dumps(report), "FAKE_EXIT": str(exit_code), "FAKE_WRITE": "1" if write else "0"}
        root, names = self.repository({})
        with mock.patch.dict(os.environ, environment):
            return self.analyze(root, names, {"lighthouse": [{"url": "https://example.com/", "path": "home.html"}]})

    @staticmethod
    def report(performance=1.0, seo=1.0, accessibility=1.0, best=1.0, lcp=1200, cls=0.01, tbt=50):
        return {"categories": {"performance": {"score": performance}, "seo": {"score": seo}, "accessibility": {"score": accessibility}, "best-practices": {"score": best}},
                "audits": {"largest-contentful-paint": {"numericValue": lcp}, "cumulative-layout-shift": {"numericValue": cls}, "total-blocking-time": {"numericValue": tbt}}}

    def test_lighthouse_scores(self):
        for kwargs in SCORE_BUGS:
            found = [item for item in self.lighthouse(self.report(**kwargs)) if item.rule == "seo.lighthouse-score"]
            self.assertTrue(found and all(item.path == "home.html" and item.line == 1 and item.expected for item in found), kwargs)
        for kwargs in SCORE_OKS:
            self.assertEqual([item for item in self.lighthouse(self.report(**kwargs)) if item.rule == "seo.lighthouse-score"], [], kwargs)

    def test_lighthouse_web_vitals(self):
        for kwargs in VITALS_BUGS:
            found = [item for item in self.lighthouse(self.report(**kwargs)) if item.rule == "seo.web-vitals"]
            self.assertEqual(len(found), 1, kwargs)
            self.assertTrue(found[0].path == "home.html" and found[0].expected, kwargs)
        for kwargs in VITALS_OKS:
            self.assertEqual([item for item in self.lighthouse(self.report(**kwargs)) if item.rule == "seo.web-vitals"], [], kwargs)

    def unavailable(self, name):
        """Metoda zwraca ustalenia dla przypadku braku pomiaru Lighthouse: brak pliku wyniku, kod wyjścia 1, niepoprawny JSON, pusty plik albo brak programu."""
        if name != "no-program":
            return self.lighthouse(None, **UNAVAILABLE_OPTIONS[name])
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_GIT_TEST_PROGRAMS_DIR": "", "PATH": "/nonexistent-danaco-bin"}):
            root, names = self.repository({})
            return self.analyze(root, names, {"lighthouse": [{"url": "https://example.com/", "path": "home.html"}]})

    def test_lighthouse_unavailable_is_explicit(self):
        for name in UNAVAILABLE_BUGS:
            found = self.unavailable(name)
            self.assertEqual([item.rule for item in found if item.rule.startswith("seo.lighthouse")], ["seo.lighthouse-unavailable"], name)
            self.assertEqual([item.path for item in found if item.rule == "seo.lighthouse-unavailable"], ["home.html"], name)
        for kwargs in UNAVAILABLE_OKS:
            self.assertEqual([item for item in self.lighthouse(self.report(**kwargs)) if item.rule.startswith("seo.lighthouse")], [], kwargs)


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
