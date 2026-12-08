# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           tests/git-test/test_runtime.py
# Responsibility:   Tests and corpus of the runtime rules in headless Chromium: for each rule at least 5 defective pages (detected at the marked line) and 3 correct pages (no finding).
# Dependencies:     services/git-test/src/danaco_git_test/techniques/web/runtime_check.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Korpus reguł `runtime.*`: każda reguła ma co najmniej 5 stron z błędem, w których ustalenie ma wskazać plik i wiersz ze znacznikiem `BUG`, oraz 3 strony poprawne bez ustalenia.
Przeglądarka, moduł Playwright i axe-core pochodzą od dostawcy programów (zmienne `DANACO_CODE_MCP_GIT_TEST_*`). Ich brak powoduje niepowodzenie testu, a nie pominięcie."""
import base64
import os
import re
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.realpath(__file__))
sys.dont_write_bytecode = True
import support  # noqa: F401
from danaco_git_test.techniques.web import runtime_check  # noqa: E402
from danaco_git_test.providers import ProviderChain  # noqa: E402
from danaco_git_test.settings import Settings  # noqa: E402
from danaco_git_test.techniques.compat import use_chain  # noqa: E402

PAGE = '<!DOCTYPE html>\n<html lang="en">\n<head><meta charset="utf-8"><title>Test</title></head>\n<body>\n<main>\n{body}\n</main>\n</body>\n</html>\n'
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")
PNG_URI = "data:image/png;base64," + base64.b64encode(PNG).decode()
ASSETS = {"ok.json": b"{}", "ok.png": PNG, "ok.css": b"body{margin:0}", "ok.js": b"window.okLoaded=true;", "broken.svg": b"<svg"}
DEAD = "http://127.0.0.1:1"

CONSOLE = (
    ['<script>console.error("BUG 1");</script>', '<script>console.error("BUG", {a: 1});</script>', '<script>function f(){ console.error("BUG f"); }\nf();</script>',
     '<script>["x"].forEach(function(v){ console.error("BUG " + v); });</script>', '<script>window.addEventListener("load", function(){ console.error("BUG late"); });</script>'],
    ['<script>console.log("ok");</script>', '<script>console.warn("ok warn");</script>', '<p>ok</p>'])
EXCEPTION = (
    ['<script>throw new Error("BUG 1");</script>', '<script>undefinedFunction(); // BUG</script>', '<script>var o = null; o.field = 1; // BUG</script>',
     '<script>JSON.parse("{BUG"); </script>', '<script>new Array(-1); // BUG</script>'],
    ['<script>try { throw new Error("x"); } catch (e) { window.caught = e; }</script>', '<script>function g(){ return 1; } g();</script>', '<p>ok</p>'])
REQUEST_FAILED = (
    [f'<script>fetch("{DEAD}/a.json").catch(function(){{}}); // BUG</script>', f'<img src="{DEAD}/a.png" alt="x"> <!-- BUG -->', f'<script src="{DEAD}/a.js"></script> <!-- BUG -->',
     f'<link rel="stylesheet" href="{DEAD}/a.css"> <!-- BUG -->', f'<script>var r = new XMLHttpRequest(); r.open("GET", "{DEAD}/b.json"); r.send(); // BUG</script>'],
    ['<script>fetch("ok.json");</script>', '<link rel="stylesheet" href="ok.css">', '<p>ok</p>'])
HTTP_ERROR = (
    ['<img src="gone.png" alt="x"> <!-- BUG -->', '<script src="gone.js"></script> <!-- BUG -->', '<link rel="stylesheet" href="gone.css"> <!-- BUG -->',
     '<script>fetch("gone.json").catch(function(){}); // BUG</script>', '<img src="a/b/gone.gif" alt="x"> <!-- BUG -->'],
    ['<img src="ok.png" alt="x">', '<script src="ok.js"></script>', '<link rel="stylesheet" href="ok.css">'])
BROKEN_IMAGE = (
    ['<img src="gone.png" alt="x"> <!-- BUG -->', '<img src="ok.json" alt="x"> <!-- BUG -->', '<img src="broken.svg" alt="x"> <!-- BUG -->',
     '<img src="data:image/png;base64,AAAA" alt="x"> <!-- BUG -->', '<img src="gone.webp" srcset="gone-2x.webp 2x" alt="x"> <!-- BUG -->'],
    ['<img src="ok.png" alt="x">', f'<img src="{PNG_URI}" alt="x">', '<p>ok</p>'])
FONT = (
    [f'<style>@font-face {{ font-family: "Bug{i}"; src: url("gone{i}.woff2") format("woff2"); }} /* BUG */\n.t {{ font-family: "Bug{i}", sans-serif; }}</style><p class="t">text</p>' for i in range(5)],
    ['<style>.t { font-family: Georgia, serif; }</style><p class="t">text</p>',
     '<style>@font-face { font-family: "Unused"; src: url("gone.woff2"); }</style><p>text</p>', '<p style="font-family: sans-serif">text</p>'])
FORM = (
    ['<input type="text" name="a" data-m="BUG">', '<select name="b" data-m="BUG"><option>1</option></select>', '<textarea name="c" data-m="BUG"></textarea>',
     '<input type="email" name="d" placeholder="mail" data-m="BUG">', '<input type="checkbox" name="e" data-m="BUG">'],
    ['<label for="a">A</label><input id="a" name="a">', '<label>B <input name="b"></label>', '<input name="c" aria-label="C">'])
ACCESS = (
    ['<!DOCTYPE html>\n<html>\n<head><meta charset="utf-8"><title>t</title></head>\n<body><main><p>x</p></main></body>\n</html>\n',
     PAGE.format(body='<img src="ok.png"> <!-- BUG -->'), PAGE.format(body='<button data-m="BUG"></button>'), PAGE.format(body='<a href="ok.json" data-m="BUG"></a>'),
     '<!DOCTYPE html>\n<html lang="en">\n<head><meta charset="utf-8"></head>\n<body><main><p>x</p></main></body>\n</html>\n'],
    [PAGE.format(body='<h1>x</h1>'), PAGE.format(body='<a href="ok.json">link</a><button>go</button>'), PAGE.format(body='<img src="ok.png" alt="logo">')])
VISUAL_BUGS = range(5)
VISUAL_OKS = range(5, 8)
BUILD_BUGS = (["python3", "-c", "raise SystemExit(1)"], ["python3", "-c", "raise SystemExit(2)"], ["python3", "-c", "import sys; sys.stderr.write('boom'); sys.exit(3)"],
              ["program-that-does-not-exist-danaco"], ["python3", "-c", "import time; time.sleep(30)"])
BUILD_OKS = tuple(["python3", "-c", f"import os; os.makedirs('dist'); open('dist/index.html','w').write('<!DOCTYPE html><html lang=\"en\"><head><title>t</title></head><body><main><p>{text}</p></main></body></html>')"] for text in ("ok", "build", "done"))
BROWSER_BUGS = ({"DANACO_CODE_MCP_GIT_TEST_BROWSERS_PATH": "/nonexistent-danaco-browsers"}, {"DANACO_CODE_MCP_GIT_TEST_NODE_MODULES": "/nonexistent-danaco-modules"},
                {"DANACO_CODE_MCP_GIT_TEST_AXE_PATH": "/nonexistent/axe.min.js"}, {"DANACO_CODE_MCP_GIT_TEST_PROGRAMS_DIR": "", "PATH": "/nonexistent-danaco-bin"},
                {"DANACO_CODE_MCP_GIT_TEST_BROWSERS_PATH": "/nonexistent-danaco-browsers", "DANACO_CODE_MCP_GIT_TEST_AXE_PATH": "/nonexistent/axe.min.js"})
BROWSER_OKS = ({}, {"axe": True}, {"axe": False})


class RuntimeCase(unittest.TestCase):
    def build(self, pages):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = directory.name
        for name, text in pages.items():
            with open(os.path.join(root, name), "w", encoding="utf-8") as stream:
                stream.write(text)
        for name, data in ASSETS.items():
            with open(os.path.join(root, name), "wb") as stream:
                stream.write(data)
        return root

    def analyze(self, root, runtime=None, environment=None, fix=False):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        with mock.patch.dict(os.environ, environment or {}), use_chain(ProviderChain.from_settings(Settings.from_environment())):
            return runtime_check.analyze(root, {"runtime": runtime or {}}, work.name, fix)

    def assert_corpus(self, rule, bugs, goods, runtime=None, line=True):
        pages = {}
        for index, body in enumerate(bugs):
            pages[f"bug{index}.html"] = body if body.startswith("<!DOCTYPE") else PAGE.format(body=body)
        for index, body in enumerate(goods):
            pages[f"ok{index}.html"] = body if body.startswith("<!DOCTYPE") else PAGE.format(body=body)
        self.assertGreaterEqual(len(bugs), 5)
        self.assertGreaterEqual(len(goods), 3)
        root = self.build(pages)
        found = self.analyze(root, runtime or {"axe": False})
        self.assertFalse([item for item in found if item.rule == "runtime.browser-missing"], "brak przeglądarki, Playwrighta albo axe-core: " + "; ".join(item.message for item in found))
        for name in pages:
            matches = [item for item in found if item.rule.startswith(rule) and re.search(rf"trasie /{re.escape(name)}(?![\w.])", item.message)]
            if name.startswith("bug"):
                self.assertTrue(matches, f"{name}: brak ustalenia {rule}; ustalenia: " + "; ".join(item.render() for item in found))
                if line:
                    with open(os.path.join(root, name), encoding="utf-8") as stream:
                        marker = next(number for number, text in enumerate(stream, 1) if "BUG" in text)
                    self.assertTrue(any(item.path.endswith(name) and item.line == marker for item in matches), f"{name}: oczekiwane {name}:{marker}, jest " + ", ".join(item.place() for item in matches))
                self.assertTrue(all(item.expected for item in matches))
            else:
                self.assertEqual(matches, [], f"{name}: fałszywe ustalenie " + "; ".join(item.render() for item in matches))

    def test_console_error(self):
        self.assert_corpus("runtime.console-error", *CONSOLE)

    def test_page_exception(self):
        self.assert_corpus("runtime.page-exception", *EXCEPTION)

    def test_request_failed(self):
        self.assert_corpus("runtime.request-failed", *REQUEST_FAILED)

    def test_http_error(self):
        self.assert_corpus("runtime.http-error", *HTTP_ERROR)

    def test_broken_image(self):
        self.assert_corpus("runtime.broken-image", *BROKEN_IMAGE)

    def test_font_failed(self):
        self.assert_corpus("runtime.font-failed", *FONT)

    def test_form_label(self):
        self.assert_corpus("runtime.form-label", *FORM)

    def test_accessibility(self):
        self.assert_corpus("runtime.a11y.", *ACCESS, runtime={"axe": True}, line=False)

    def test_visual_regression(self):
        before = {f"p{index}.html": PAGE.format(body=f'<p style="color:#123">page {index}</p>') for index in (*VISUAL_BUGS, *VISUAL_OKS)}
        root = self.build(before)
        self.analyze(root, {"axe": False}, fix=True)
        self.assertTrue(os.path.isdir(os.path.join(root, "tests", "visual-baseline")))
        for index in VISUAL_BUGS:
            with open(os.path.join(root, f"p{index}.html"), "w", encoding="utf-8") as stream:
                stream.write(PAGE.format(body=f'<div style="background:#000;height:600px;width:100%;color:#fff">changed {index}</div>'))
        found = [item for item in self.analyze(root, {"axe": False}) if item.rule == "runtime.visual-regression"]
        self.assertEqual({item.path for item in found}, {f"p{index}.html" for index in VISUAL_BUGS})
        self.assertTrue(all(item.line == 1 and item.expected for item in found))

    def test_build_failed(self):
        for index, command in enumerate(BUILD_BUGS):
            root = self.build({"index.html": PAGE.format(body="<p>x</p>")})
            found = self.analyze(root, {"build": command, "build_timeout": 2 if index == 4 else 60, "axe": False})
            self.assertEqual([item.rule for item in found], ["runtime.build-failed"], command)
            self.assertTrue(found[0].path and found[0].line == 1 and found[0].expected)
        for command in BUILD_OKS:
            root = self.build({"index.html": PAGE.format(body="<p>x</p>")})
            self.assertEqual(self.analyze(root, {"build": command, "axe": False}), [])

    def test_browser_missing_is_an_explicit_failure(self):
        root = self.build({"index.html": PAGE.format(body="<p>x</p>")})
        for environment in BROWSER_BUGS:
            found = self.analyze(root, {}, environment)
            self.assertEqual([item.rule for item in found], ["runtime.browser-missing"], environment)
            self.assertTrue(found[0].line >= 1 and found[0].expected)
        for runtime in BROWSER_OKS:
            self.assertEqual([item.rule for item in self.analyze(root, runtime)], [], runtime)


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
