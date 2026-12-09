#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/web/runtime_check.py
# Responsibility:   Runtime check in headless Chromium: build, local server, walk through all routes, console, network, images, fonts, forms, axe and visual comparison.
# Dependencies:     services/git-test/src/danaco_git_test/techniques/web/browser_probe.js, services/git-test/src/danaco_git_test/techniques/compat.py, playwright, node
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Sprawdzenie aplikacji w bezgłowej przeglądarce Chromium (Playwright z katalogu programów). Kolejność: opcjonalna budowa w kopii roboczej, serwer lokalny na wolnym
porcie 127.0.0.1, przejście wszystkich tras, zebranie błędów konsoli, wyjątków, nieudanych żądań, kodów HTTP od 400, zepsutych obrazów i czcionek, pól formularzy bez
etykiet, naruszeń WCAG (axe-core) oraz porównanie zrzutów z poprzednim wydaniem. Brak przeglądarki albo modułu Playwright to jawne niepowodzenie `runtime.browser-missing`,
a nie pominięcie. Każde ustalenie wskazuje plik i wiersz źródła (lub zbudowanego artefaktu) oraz podaje rekomendację."""
from __future__ import annotations

import functools
import http.server
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse

from danaco_git_test.techniques import compat  # noqa: E402
from danaco_git_test.techniques.compat import Finding, Step, ToolFailure, ToolMissing, read_text  # noqa: E402
from danaco_git_test.techniques.web import provider  # noqa: E402
from danaco_git_test.techniques.web.provider import run_program  # noqa: E402
from danaco_git_test.techniques.web.site_pages import html_pages, without_ignored  # noqa: E402

PROBE = os.path.join(os.path.dirname(os.path.realpath(__file__)), "browser_probe.js")
SITE_CANDIDATES = ("dist", "out", "build", "public", "site", ".")
TEXT_SUFFIXES = (".html", ".htm", ".css", ".js", ".mjs", ".svg")
ROUTE_LIMIT = 50
VISUAL_THRESHOLD = 0.02
MODULE_ERRORS = ("Cannot find module", "Executable doesn't exist", "browserType.launch", "Host system is missing dependencies")


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    """Klasa QuietHandler serwuje pliki statyczne bez wypisywania żądań."""

    def log_message(self, format: str, *args: object) -> None:
        return


def free_port() -> int:
    """Funkcja zwraca wolny port lokalny z puli systemu."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def site_directory(root: str, settings: dict) -> str:
    """Funkcja zwraca katalog z plikami do serwowania: z konfiguracji albo pierwszy z katalogów dist, out, build, public, site i korzeń zawierający stronę HTML."""
    if settings.get("site"):
        return os.path.join(root, settings["site"])
    for name in SITE_CANDIDATES:
        directory = os.path.join(root, name)
        if os.path.isdir(directory) and any(item.endswith((".html", ".htm")) for item in os.listdir(directory)):
            return directory
    return root


def discover_routes(site: str, settings: dict, root: str = "") -> list[str]:
    """Funkcja zwraca trasy do przejścia: z konfiguracji albo wszystkie strony HTML katalogu (index.html jako ścieżka katalogu), najwyżej ROUTE_LIMIT.

    Z korzeniem repozytorium `root` funkcja pomija strony wykluczone przez `.gitignore` (wyniki budowy innych narzędzi, na przykład `target/doc` programu
    `cargo doc`), chyba że sam katalog serwowany jest wykluczony, bo wtedy jest wynikiem budowy strony (`dist`, `build`) i jego strony są sprawdzane."""
    if settings.get("routes"):
        return list(settings["routes"])[:ROUTE_LIMIT]
    pages = without_ignored(root, site, html_pages(site, root))
    routes = ["/" + (relative[: -len("index.html")] if relative.endswith("index.html") else relative) for relative in pages]
    return sorted(set(routes))[:ROUTE_LIMIT]


def route_file(site: str, route: str) -> str:
    """Funkcja zwraca ścieżkę pliku strony dla trasy (względem katalogu serwowanego) albo pusty napis, gdy plik nie istnieje."""
    clean = urllib.parse.urlparse(route).path.lstrip("/")
    for candidate in (clean, os.path.join(clean, "index.html"), clean + ".html"):
        if candidate and os.path.isfile(os.path.join(site, candidate)):
            return candidate
        if not candidate and os.path.isfile(os.path.join(site, "index.html")):
            return "index.html"
    return ""


class Locator:
    """Klasa Locator ustala plik i wiersz źródła dla fragmentu treści (adres, fragment HTML, nazwa czcionki) w plikach tekstowych katalogu serwowanego."""

    def __init__(self, root: str, site: str, prefix: str) -> None:
        self.root, self.site, self.prefix = root, site, prefix
        self.texts: dict[str, list[str]] = {}
        for directory, names, files in os.walk(site):
            names[:] = [name for name in names if name not in ("node_modules", ".git")]
            for name in files:
                if name.endswith(TEXT_SUFFIXES):
                    full = os.path.join(directory, name)
                    self.texts[os.path.relpath(full, site).replace(os.sep, "/")] = read_text(full).splitlines()

    def path(self, name: str) -> str:
        """Funkcja zwraca ścieżkę pliku względem korzenia repozytorium."""
        return os.path.normpath(os.path.join(self.prefix, name)) if self.prefix else name

    def find(self, needle: str, preferred: str = "") -> tuple[str, int]:
        """Funkcja zwraca (plik, wiersz) pierwszego wystąpienia fragmentu, najpierw w pliku preferowanym; bez trafienia (preferowany, 1)."""
        needle = needle.strip()
        order = ([preferred] if preferred in self.texts else []) + [name for name in sorted(self.texts) if name != preferred]
        for name in order:
            for number, line in enumerate(self.texts[name], 1):
                if needle and needle in line:
                    return self.path(name), number
        return self.path(preferred or "index.html"), 1

    def find_tag(self, tag: str, token: str, preferred: str) -> tuple[str, int]:
        """Funkcja zwraca (plik, wiersz) pierwszego znacznika o nazwie tag zawierającego token (name albo id); bez tokenu pierwszy znacznik."""
        pattern = re.compile(rf"<{tag}\b", re.IGNORECASE)
        order = ([preferred] if preferred in self.texts else []) + [name for name in sorted(self.texts) if name != preferred]
        for name in order:
            for number, line in enumerate(self.texts[name], 1):
                if pattern.search(line) and (not token or token in line):
                    return self.path(name), number
        return self.path(preferred or "index.html"), 1

    def marker(self, name: str, number: int) -> tuple[str, int]:
        """Funkcja zwraca (plik, wiersz) dla znanego pliku serwowanego i numeru wiersza."""
        return self.path(name), number


def served_name(site: str, url: str, base: str) -> str:
    """Funkcja zwraca nazwę pliku względem katalogu serwowanego dla adresu z serwera lokalnego albo pusty napis, gdy adres jest zewnętrzny albo plik nie istnieje."""
    if not url.startswith(base):
        return ""
    name = urllib.parse.unquote(urllib.parse.urlparse(url).path).lstrip("/")
    return name if name and os.path.isfile(os.path.join(site, name)) else ""


def needle_of(url: str, base: str) -> str:
    """Funkcja zwraca fragment adresu do szukania w źródle: ścieżkę dla adresów lokalnych, a dla zewnętrznych cały adres bez schematu."""
    parsed = urllib.parse.urlparse(url)
    return parsed.path.lstrip("/") if url.startswith(base) else (parsed.netloc + parsed.path)


def convert(records: list[dict], locator: Locator, site: str, base: str) -> list[Finding]:
    """Funkcja zamienia zapisy sondy na ustalenia z plikiem, wierszem, wyjaśnieniem i rekomendacją."""
    found: list[Finding] = []
    for record in records:
        page = route_file(site, record["route"])
        place = lambda needle: locator.find(needle, page)  # noqa: E731
        if "navigation" in record:
            path, line = locator.path(page or "index.html"), 1
            found.append(Finding("runtime.request-failed", path, line, 0, f"trasa {record['route']} nie załadowała się: {record['navigation'][:160]}", "poprawna odpowiedź HTTP 200 i ładowanie strony w limicie czasu", ecosystem="web"))
            continue
        for item in record["console"]:
            if item["text"].startswith("Failed to load resource"):
                continue
            name = served_name(site, item.get("url", ""), base)
            path, line = locator.marker(name, int(item.get("lineNumber", 0)) + 1) if name else place(item["text"][:40])
            found.append(Finding("runtime.console-error", path, line, int(item.get("columnNumber", 0)) + 1 if name else 0, f"błąd w konsoli na trasie {record['route']}: {item['text'][:200]}", "brak błędów w konsoli; popraw przyczynę zgłoszoną w komunikacie", ecosystem="web"))
        for item in record["exceptions"]:
            match = re.search(r"(https?://[^\s)]+?):(\d+):(\d+)", item["stack"])
            name = served_name(site, match.group(1), base) if match else ""
            path, line = locator.marker(name, int(match.group(2))) if name and match else place(item["text"][:40])
            found.append(Finding("runtime.page-exception", path, line, int(match.group(3)) if match and name else 0, f"nieobsłużony wyjątek na trasie {record['route']}: {item['text'][:200]}", "kod nie zgłasza wyjątków; obsłuż błąd (try/catch, sprawdzenie null) albo popraw przyczynę", ecosystem="web"))
        for item in record["failed"]:
            path, line = place(needle_of(item["url"], base))
            found.append(Finding("runtime.request-failed", path, line, 0, f"żądanie {item['type']} do {item['url']} nie powiodło się ({item['error']}) na trasie {record['route']}", "wszystkie żądania kończą się odpowiedzią; popraw adres albo dostępność zasobu", ecosystem="web"))
        for item in record["http"]:
            path, line = place(needle_of(item["url"], base))
            found.append(Finding("runtime.http-error", path, line, 0, f"odpowiedź HTTP {item['status']} dla {item['type']} {item['url']} na trasie {record['route']}", "zasób zwraca kod 2xx albo 3xx; popraw adres albo dodaj brakujący plik", ecosystem="web"))
        for item in record["images"]:
            path, line = place(item["src"] or item["html"][:40])
            found.append(Finding("runtime.broken-image", path, line, 0, f"obraz {item['src'] or '(brak src)'} nie został zdekodowany na trasie {record['route']}", "poprawny plik obrazu pod adresem src (sprawdź ścieżkę i format)", ecosystem="web"))
        for family in record["fonts"]:
            path, line = place(family)
            found.append(Finding("runtime.font-failed", path, line, 0, f"czcionka {family} nie została załadowana na trasie {record['route']}", "dostępny plik czcionki w @font-face (adres, format, CORS)", ecosystem="web"))
        for item in record["labels"]:
            path, line = locator.find_tag(item["tag"], item["name"] or item["id"], page)
            found.append(Finding("runtime.form-label", path, line, 0, f"pole formularza bez etykiety na trasie {record['route']}: {item['html'][:100]}", "powiąż pole z <label for>, owiń je w <label> albo dodaj aria-label", ecosystem="web"))
        for item in record["axe"]:
            if item["id"] == "label":
                continue
            for node in item["nodes"][:5]:
                path, line = place(node["html"][:50])
                found.append(Finding(f"runtime.a11y.{item['id']}", path, line, 0, f"WCAG ({item['impact']}): {item['help']} na trasie {record['route']}, element {node['target']}", f"zgodność z regułą axe {item['id']}: {item['url']}", ecosystem="web"))
        visual = record.get("visual")
        if visual and (visual["sizeChanged"] or visual["ratio"] > VISUAL_THRESHOLD):
            path, line = locator.path(page or "index.html"), 1
            found.append(Finding("runtime.visual-regression", path, line, 0, f"zrzut trasy {record['route']} różni się od poprzedniego wydania ({visual['ratio']:.1%} pikseli{', zmieniony rozmiar' if visual['sizeChanged'] else ''})", "zmiana zamierzona: zaktualizuj wzorzec opcją --fix po oględzinach zrzutu; niezamierzona: popraw styl", ecosystem="web"))
    unique = {(item.rule, item.path, item.line, item.message): item for item in found}
    return list(unique.values())


def environment_failure(message: str) -> Finding:
    """Funkcja zwraca ustalenie o braku przeglądarki albo modułu Playwright: jawne niepowodzenie, nigdy pominięcie."""
    return Finding("runtime.browser-missing", "tools/git-test/runtime/browser_probe.js", 1, 0, f"kontrola w przeglądarce nie mogła się wykonać: {message[:200]}", "zainstalowany node, Playwright z Chromium i axe-core; ustaw DANACO_CODE_MCP_GIT_TEST_NODE_MODULES, DANACO_CODE_MCP_GIT_TEST_BROWSERS_PATH i DANACO_CODE_MCP_GIT_TEST_AXE_PATH", ecosystem="web")


def serve(site: str, port: int) -> tuple[http.server.ThreadingHTTPServer, threading.Thread]:
    """Funkcja uruchamia serwer plików statycznych na 127.0.0.1 w osobnym wątku."""
    handler = functools.partial(QuietHandler, directory=site)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


def wait_port(port: int, seconds: float) -> bool:
    """Funkcja czeka, aż port lokalny zacznie przyjmować połączenia."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        with socket.socket() as probe:
            probe.settimeout(0.5)
            if probe.connect_ex(("127.0.0.1", port)) == 0:
                return True
        time.sleep(0.25)
    return False


def build_copy(root: str, settings: dict, workdir: str) -> tuple[str, str, Finding | None]:
    """Funkcja buduje aplikację w kopii roboczej (nigdy w katalogu projektu) i zwraca (katalog kopii, katalog wyniku budowy, ustalenie o błędzie budowy)."""
    copy = os.path.join(workdir, "build-copy")
    os.makedirs(copy, exist_ok=True)
    subprocess.run(["cp", "-a", "--reflink=auto", root + os.sep + ".", copy], check=False, capture_output=True)
    output = os.path.join(copy, settings.get("output", "dist"))
    source = settings.get("build_file", "package.json")
    command = " ".join(settings["build"])
    try:
        code, out_text, error_text = run_program(settings["build"][0], settings["build"][1:], copy, int(settings.get("build_timeout", 1500)))
    except (ToolMissing, ToolFailure, OSError) as error:
        return copy, output, Finding("runtime.build-failed", source, 1, 0, f"budowa ({command}) nie wykonała się: {str(error)[:160]}", "dostępny program budowy i budowa w limicie czasu", ecosystem="web")
    if code:
        tail = (error_text or out_text).strip().splitlines()[-1:] or ["brak komunikatu"]
        return copy, output, Finding("runtime.build-failed", source, 1, 0, f"budowa ({command}) zakończyła się kodem {code}: {tail[0][:160]}", "budowa kończy się kodem 0; popraw błąd z komunikatu", ecosystem="web")
    return copy, output, None


def read_records(spec: dict) -> list[dict]:
    """Funkcja czyta zapisy tras z pliku wyniku sondy."""
    with open(spec["resultPath"], encoding="utf-8") as stream:
        return json.load(stream)["records"]


def remote_files(site: str, baseline: str, spec: dict) -> dict[str, bytes]:
    """Funkcja zbiera pliki wysyłane na serwer zdalny: sondę, konfigurację, pliki strony (`site/`) i zrzuty wzorcowe (`baseline/`); przekroczenie limitu rozmiaru to ToolFailure."""
    files: dict[str, bytes] = {}
    total = 0
    with open(PROBE, "rb") as stream:
        files["browser_probe.js"] = stream.read()
    for prefix, directory in (("site", site), ("baseline", baseline)):
        for folder, _, names in os.walk(directory) if os.path.isdir(directory) else []:
            for name in names:
                full = os.path.join(folder, name)
                with open(full, "rb") as stream:
                    content = stream.read()
                total += len(content)
                if total > compat.UPLOAD_LIMIT:
                    raise ToolFailure(f"pliki strony i zrzutów do wysłania na serwer zdalny przekraczają {compat.UPLOAD_LIMIT // (1024 * 1024)} MiB")
                files[prefix + "/" + os.path.relpath(full, directory).replace(os.sep, "/")] = content
    remote = {**spec, "serveDir": "site", "baseUrl": "", "axePath": "", "axeInline": bool(spec["axe"]), "shotsDir": "shots", "baselineDir": "baseline" if spec["baselineDir"] else "", "resultPath": "probe.json"}
    files["probe-config.json"] = json.dumps(remote).encode("utf-8")
    return files


def run_remote_probe(spec: dict, site: str, baseline: str, workdir: str, timeout: int) -> list[dict]:
    """Funkcja uruchamia sondę na serwerze zdalnym: wysyła stronę i konfigurację, odbiera zapisy tras i zrzuty (do katalogu roboczego); błąd sondy to ToolFailure."""
    done = provider.execute("node", ["browser_probe.js", "probe-config.json"], workdir, timeout, files=remote_files(site, baseline, spec), remote_only=True)
    for name, content in done.files.items():
        target = os.path.normpath(os.path.join(workdir, name))
        if os.path.isabs(name) or not target.startswith(os.path.normpath(workdir) + os.sep):
            continue
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "wb") as stream:
            stream.write(content)
    if done.code or "probe.json" not in done.files:
        raise ToolFailure((done.stderr.strip().splitlines() or ["brak komunikatu"])[0])
    with open(os.path.join(workdir, "probe.json"), encoding="utf-8") as stream:
        return json.load(stream)["records"]


def run_probe(settings: dict, base: str, routes: list[str], workdir: str, baseline: str, site: str = "") -> tuple[list[dict], Finding | None]:
    """Funkcja uruchamia sondę w Chromium przez łańcuch dostawców (najpierw lokalnie, potem na serwerze zdalnym) i zwraca zapisy tras; ustalenie runtime.browser-missing tylko wtedy, gdy żaden dostawca nie działa."""
    chain = compat.current_chain()
    use_axe = bool(settings.get("axe", True))
    axe = provider.axe_path(chain, workdir) if use_axe else ""
    spec = {"baseUrl": base, "routes": routes, "axePath": axe, "axe": use_axe, "tags": settings.get("tags", ["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"]),
            "shotsDir": os.path.join(workdir, "shots"), "baselineDir": baseline if os.path.isdir(baseline) else "", "resultPath": os.path.join(workdir, "probe.json"), "timeout": settings.get("timeout", 30)}
    timeout = int(settings.get("probe_timeout", 900))
    failure = "brak pliku axe-core (DANACO_CODE_MCP_GIT_TEST_AXE_PATH albo axe-core w modułach node); kontrola dostępności nie może być pominięta"
    if axe or not use_axe:
        spec_path = os.path.join(workdir, "probe-config.json")
        with open(spec_path, "w", encoding="utf-8") as stream:
            json.dump(spec, stream)
        try:
            code, _, error_text = run_program("node", [PROBE, spec_path], workdir, timeout)
        except (ToolMissing, ToolFailure) as error:
            failure = str(error)
        else:
            if not code and os.path.isfile(spec["resultPath"]):
                return read_records(spec), None
            message = (error_text.strip().splitlines() or ["brak komunikatu"])[0]
            failure = message if any(item in error_text for item in MODULE_ERRORS) else "sonda zakończyła się błędem: " + message
    if chain.remote is not None:
        try:
            return run_remote_probe(spec, site or workdir, baseline, workdir, timeout), None
        except (ToolMissing, ToolFailure) as error:
            failure = f"{failure}; dostawca zdalny: {error}"
    return [], environment_failure(failure)


def update_baseline(workdir: str, baseline: str) -> int:
    """Funkcja uzupełnia brakujące zrzuty wzorcowe (wydanie bazowe) ze świeżych zrzutów i zwraca liczbę zapisanych plików; istniejących wzorców nie zmienia."""
    shots = os.path.join(workdir, "shots")
    written = 0
    if os.path.isdir(shots):
        os.makedirs(baseline, exist_ok=True)
        for name in os.listdir(shots):
            if not os.path.exists(os.path.join(baseline, name)):
                shutil.copyfile(os.path.join(shots, name), os.path.join(baseline, name))
                written += 1
    return written


def analyze(root: str, config: dict, workdir: str, fix: bool = False) -> list[Finding]:
    """Funkcja wykonuje pełną kontrolę w przeglądarce dla repozytorium i zwraca ustalenia; --fix zapisuje brakujące zrzuty wzorcowe."""
    settings = config.get("runtime", {})
    site = site_directory(root, settings)
    prefix = "" if os.path.realpath(site) == os.path.realpath(root) else os.path.relpath(site, root)
    if settings.get("build"):
        _, site, failure = build_copy(root, settings, workdir)
        if failure is not None:
            return [failure]
        prefix = settings.get("output", "dist")
    routes = discover_routes(site, settings, "" if settings.get("build") or settings.get("site") else root)
    if not routes:
        return []
    port = int(settings.get("port") or free_port())
    server, thread = serve(site, port)
    try:
        base = f"http://127.0.0.1:{port}"
        baseline = os.path.join(root, settings.get("baseline", "tests/visual-baseline"))
        records, failure = run_probe(settings, base, routes, workdir, baseline, site)
        if failure is not None:
            return [failure]
        found = convert(records, Locator(root, site, prefix), site, base + "/")
        if fix:
            update_baseline(workdir, baseline)
        return found
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def run(root: str, config: dict, files: list[str] | None, fix: bool, workdir: str) -> list[Step]:
    """Funkcja zwraca krok weryfikacji `runtime` z ustaleniami i czasem; projekt bez stron HTML daje krok pominięty z opisem."""
    started = time.perf_counter()
    scratch = tempfile.mkdtemp(prefix="runtime-", dir=workdir)
    try:
        found = analyze(root, config, scratch, fix)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    runtime = config.get("runtime", {})
    if not found and not discover_routes(site_directory(root, runtime), runtime, "" if runtime.get("site") else root) and not runtime.get("build"):
        return [Step("web", "runtime w przeglądarce", "skipped", time.perf_counter() - started, ["brak stron HTML ani konfiguracji budowy: nic do sprawdzenia"], [])]
    detail = [item.render() for item in found[:25]] + ([f"… oraz {len(found) - 25} kolejnych ustaleń"] if len(found) > 25 else [])
    return [Step("web", "runtime w przeglądarce", "fail" if found else "ok", time.perf_counter() - started, detail, found)]

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
