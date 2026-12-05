# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           packages/core/src/danaco_core/groups.py
# Responsibility:   Pozycje startowe serwera Danaco.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Pozycje startowe serwera Danaco: grupy narzędzi ładowane na żądanie (trzy poziomy).

Poziom 1 (start sesji): `tools/list` zawiera wyłącznie 29 pozycji grup: 9 grup narzędzi, 16 kategorii programów i 4 maszyny
wirtualne; każda pozycja ma nazwę `Danaco<Grupa>` i opis do `DESCRIPTION_LIMIT` znaków.
Poziom 2 (wywołanie pozycji): grupa narzędzi albo maszyna zwraca wykaz swoich narzędzi z opisami do `DESCRIPTION_LIMIT` znaków;
wywołanie z polem `tool` udostępnia tylko to narzędzie (`notifications/tools/list_changed`, pełny schemat jednego narzędzia). Kategoria
programów zwraca wykaz programów kategorii i udostępnia narzędzia katalogu (`ProgramsDescribe`, `ProgramsRun`, `SearchPrograms`,
`ProgramsCatalog`).
Poziom 3: pełny schemat parametrów narzędzia albo karta programu z `ProgramsDescribe` (z informacją o obowiązkowym skillu).

Tryb grup działa po `initialize` klienta z `clientInfo` innym niż `render`. `DANACO_CODE_MCP_CORE_GROUPS=0` albo `initialize` bez
`clientInfo` (kontrola nazw, program wdrożenia) daje pełną, płaską listę narzędzi razem z pozycjami grup.
"""
from __future__ import annotations

import dataclasses
import re
from collections.abc import Iterable

from danaco_core import mcp_core

DESCRIPTION_LIMIT = 450
#: Klienci, którzy zawsze dostają pełną listę (render profili sprawdza w `tools/list` komplet narzędzi serwera).
FLAT_CLIENTS = ("render",)
ENTRY_PATTERN = re.compile(r"^Danaco[A-Z0-9][A-Za-z0-9]*$")
EMPTY_SCHEMA = {"type": "object", "properties": {}, "additionalProperties": False}
ENTRY_ANNOTATIONS = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}
#: Stała wymienia narzędzia katalogu programów udostępniane po wywołaniu dowolnej kategorii.
PROGRAMS_COMMON = ("ProgramsDescribe", "ProgramsRun", "SearchPrograms", "ProgramsCatalog")
PROGRAMS_COMMON_KEY = "Programs"
VM_CATALOG = "VmCatalog"


@dataclasses.dataclass(frozen=True)
class Entry:
    """Klasa opisuje pozycję startową: nazwa, tytuł, opis (do 450 znaków) i sposób doboru członków grupy."""

    name: str
    title: str
    description: str
    program: str = ""        # Klucz programu: wszystkie narzędzia programu należą do grupy.
    prefix: str = ""         # Pole zawiera przedrostek nazw narzędzi (pule maszyn).
    extra: tuple[str, ...] = ()
    category: str = ""       # Narzędzie kategorii programów (`Programs<Kategoria>`), do którego pozycja przekazuje wywołanie.
    subcategory: str = ""    # Pole zawiera klucz podkategorii katalogu; pozycja jest widoczna po otwarciu kategorii `parent`.
    parent: str = ""         # Pole wskazuje pozycję kategorii nadrzędnej (`Danaco<Kategoria>`) dla podkategorii.

    def members(self, by_program: dict[str, list[str]]) -> list[str]:
        """Narzędzia grupy obecne w serwerze; grupa bez własnych narzędzi (na przykład pula spoza przydziału) jest pusta."""
        present = {name for names_ in by_program.values() for name in names_}
        if self.category:
            return [self.category] if self.category in present else []
        if self.program:
            names = list(by_program.get(self.program, []))
        else:
            names = [name for names in by_program.values() for name in names
                     if self.prefix and name.startswith(self.prefix) and name not in self.extra]
        if not names:
            return []
        return names + [name for name in self.extra if name in present and name not in names]

    @property
    def owner_program(self) -> str:
        """Program, którego instrukcje dołącza wynik otwarcia grupy."""
        return self.program or ("vm" if self.prefix.startswith("Vm") else "")


def _tools(name: str, title: str, description: str, program: str, extra: tuple[str, ...] = ()) -> Entry:
    return Entry(name, title, description, program=program, extra=extra)


def _machine(name: str, title: str, description: str, pool: str) -> Entry:
    return Entry(name, title, description, prefix=f"Vm{pool}", extra=(VM_CATALOG,))


def _category(name: str, title: str, description: str, tool: str) -> Entry:
    return Entry(name, title, description, category=tool)


ENTRIES: tuple[Entry, ...] = (
    _tools("DanacoShell", "Powłoka i procesy",
        "Wykonuje działania na plikach, treści, programach i procesach narzędziem Nurt, które zapisuje każdą zmianę w "
        "dzienniku i pozwala ją cofnąć; Nurt jest pierwszym wyborem. Zapasowo uruchamia polecenia w powłoce bash i "
        "PowerShell oraz pozwala śledzić i zatrzymywać procesy działające w tle. Udostępnia też karty programów "
        "katalogu, które trzeba odczytać przed ich użyciem w powłoce.", "shell", extra=("ProgramsDescribe", "SearchPrograms")),
    _tools("DanacoFiles", "Pliki",
        "Czyta, tworzy i zmienia pliki oraz wyszukuje je po nazwie i po treści. Odczytuje także obrazy, dokumenty PDF i "
        "notatniki Jupyter, a na żądanie podaje metadane plików. Użyj jej do każdej pracy na plikach tekstowych i "
        "kodzie źródłowym.", "files"),
    _tools("DanacoGit", "Repozytorium git",
        "Pokazuje stan, zmiany i historię repozytorium git, zarządza gałęziami, tworzy rewizje i zakłada nowe projekty wraz z "
        "repozytorium GitHub. Rewizja nie powstanie na gałęzi chronionej, pliki z poświadczeniami są pomijane, a zmiany nie "
        "są wysyłane do repozytorium zdalnego.", "git"),
    _tools("DanacoLsp", "Analiza kodu",
        "Pomaga poruszać się po kodzie źródłowym. Wskazuje definicje symboli i odwołania do nich, podaje błędy "
        "kompilacji oraz wyszukuje klasy, funkcje i stałe po nazwie w całym repozytorium. Użyj jej, gdy trzeba "
        "zrozumieć nieznany kod albo znaleźć miejsca użycia symbolu.", "lsp"),
    _tools("DanacoWeb", "Sieć",
        "Pobiera zawartość stron internetowych spod podanego adresu i wyszukuje informacje w internecie. Adresy "
        "prywatne i lokalne są zablokowane. Użyj jej, gdy potrzebne są aktualne informacje spoza repozytorium albo "
        "treść konkretnej strony.", "web"),
    _tools("DanacoTasks", "Zadania sesji",
        "Prowadzi listę zadań sesji, widoczną dla Danaco Official jako tablica. Pozwala tworzyć zadania z zależnościami "
        "i priorytetami, przeglądać je, zmieniać ich status oraz usuwać. Użyj jej do planowania i śledzenia postępu "
        "pracy złożonej z wielu etapów.", "tasks"),
    _tools("DanacoSession", "Sesja",
        "Pokazuje stan bieżącej sesji, w tym otwarte zadania, procesy w tle i pracujących agentów. Składa także raport "
        "z wykonanych prac, problemów i decyzji oraz zapisuje go do pliku. Użyj jej na koniec zadania albo gdy trzeba "
        "sprawdzić, co jeszcze trwa.", "session"),
    _tools("DanacoCron", "Harmonogram",
        "Planuje zadania powtarzane w stałych odstępach czasu albo o wyznaczonych porach. Zadanie wykonuje polecenie w "
        "tle albo przekazuje komunikat do sesji. Pozwala też przeglądać i usuwać zaplanowane zadania. Nie uruchamia "
        "agentów AI.", "cron"),
    _tools("DanacoAgents", "Agenci w tle",
        "Uruchamia agentów pracujących w tle jako osobne procesy i pozwala nimi zarządzać. Użyj jej, aby zlecić "
        "samodzielne zadanie bez przerywania własnej pracy, odebrać wynik, wysłać agentowi wiadomość albo go zatrzymać. "
        "Agent nie zna rozmowy, więc opis zadania musi zawierać wszystkie potrzebne informacje.", "agents"),
    _category("Danaco3d", "Programy 3D",
        "Modelowanie i renderowanie scen 3D w Blenderze, odtwarzanie modeli ze zdjęć w COLMAP, projektowanie CAD w "
        "FreeCAD i OpenSCAD oraz przygotowanie modeli do stron internetowych i druku. Renderowanie i rekonstrukcja są "
        "liczone na procesorze, więc trwają minuty.", "Programs3d"),
    _category("DanacoAi", "Programy AI",
        "Generuje i edytuje obrazy oraz wideo, uruchamia lokalne modele językowe Bielik i PLLuM, porównuje teksty "
        "polskie pod względem znaczenia i obsługuje narzędzia Hugging Face. Modele lokalne wybieraj tylko do pracy bez "
        "sieci albo dla danych poufnych, bo pisanie, analizę tekstu i kodu oraz opis obrazów wykonuje model bieżącej "
        "sesji.", "ProgramsAi"),
    _category("DanacoAudio", "Programy dźwięku",
        "Obsługuje dźwięk, mowę i muzykę. Czyta teksty po polsku syntezatorem mowy, zmienia barwę głosu, zapisuje mowę "
        "jako tekst, odszumia i rozdziela nagrania, normalizuje głośność, generuje muzykę oraz koduje dźwięk do "
        "formatów MP3, FLAC i Opus.", "ProgramsAudio"),
    _category("DanacoCode", "Programy programistyczne",
        "Daje dostęp do około 300 poleceń programistycznych, między innymi kompilatorów i środowisk języków Python, "
        "Node.js, Go, Rust, Java, .NET, PHP, C i C++, menedżerów pakietów, linterów, analizy statycznej i debugerów. "
        "Użyj jej do budowania, sprawdzania i pakowania kodu.", "ProgramsCode"),
    _category("DanacoData", "Programy danych",
        "Obsługuje bazy danych i analizę danych. Pozwala pracować z PostgreSQL, MariaDB, SQLite, DuckDB, Valkey, Qdrant "
        "i Meilisearch, wykonywać zapytania SQL na plikach CSV, JSON i Parquet, prowadzić notatniki analityczne, "
        "pobierać dane ze stron oraz przetwarzać dane geograficzne.", "ProgramsData"),
    _category("DanacoDevops", "Programy serwerowe",
        "Praca na serwerach. Obsługuje pliki i katalogi, archiwa, synchronizację danych, klucze SSH, kontenery Docker, "
        "wdrożenia Ansible, OpenTofu i Kubernetes, serwer Caddy, DNS, pocztę oraz pakiety systemowe. Diagnozę stanu "
        "serwerów prowadzi DanacoDiagnostics.", "ProgramsDevops"),
    _category("DanacoDiagnostics", "Programy diagnostyczne",
        "Pomaga ustalić, dlaczego serwer działa wolno albo wadliwie. Sprawdza obciążenie, procesy, dzienniki systemowe, "
        "dyski, macierze, pamięć, procesor, temperatury i sieć oraz śledzi pracę jądra systemu. Zacznij od programu "
        "danaco-diagnostic.", "ProgramsDiagnostics"),
    _category("DanacoDocuments", "Programy dokumentów",
        "Praca z dokumentami i tekstem polskim. Konwertuje dokumenty, obsługuje pliki PDF, rozpoznaje tekst ze skanów, "
        "składa publikacje w Typst, LaTeX i HTML, podpisuje dokumenty elektronicznie, sprawdza pisownię, tłumaczy bez "
        "dostępu do sieci oraz redaguje teksty pod względem stylu i typografii.", "ProgramsDocuments"),
    _category("DanacoGraphics", "Programy graficzne",
        "Tworzenie i przerabianie grafiki wektorowej i rastrowej. Obsługuje Inkscape, GIMP, Kritę i Scribusa, ikony i "
        "favicony, kroje pisma, palety barw i kontrast, profile do druku, kody QR i kreskowe, diagramy oraz zdjęcia "
        "stockowe z serwisów Unsplash i Pixabay.", "ProgramsGraphics"),
    _category("DanacoImages", "Programy zdjęć",
        "Obrabia i optymalizuje zdjęcia. Skaluje i konwertuje obrazy, powiększa je, usuwa tło i niechciane obiekty, "
        "odtwarza twarze, koloryzuje, wywołuje pliki RAW, składa panoramy i HDR, odczytuje metadane EXIF oraz "
        "kompresuje do formatów JPEG XL, AVIF, WebP i PNG. Modele AI są liczone na procesorze, więc działają wolno.", "ProgramsImages"),
    _category("DanacoMobile", "Programy mobilne",
        "Budowa, podpisywanie i publikacja aplikacji na Androida i iOS. Obsługuje emulator Androida, Fluttera, .NET "
        "MAUI, pakiety APK i AAB oraz aplikacje PWA w Google Play. Część programów wymaga emulatora, urządzenia, kont w "
        "sklepach albo kluczy podpisu.", "ProgramsMobile"),
    _category("DanacoOwn", "Programy własne Danaco",
        "Zawiera programy własne Danaco oraz polskie interfejsy urzędowe. Pozwala wyszukiwać ikony, kroje pisma i "
        "składniki stron, sprawdzać firmy w rejestrach REGON, KRS i CEIDG oraz w białej liście VAT, obsługiwać "
        "e-faktury KSeF i pobierać kursy walut NBP. Część interfejsów wymaga kluczy, a środowiska testowe zwracają dane "
        "fikcyjne.", "ProgramsOwn"),
    _category("DanacoSecurity", "Programy bezpieczeństwa",
        "Wykrywa podatności i błędy bezpieczeństwa w kodzie, zależnościach, kontenerach i stronach internetowych. Szuka "
        "sekretów w kodzie, sprawdza konfigurację TLS, SPF i DMARC, odczytuje reguły zapory, szyfruje i podpisuje "
        "pliki, przechwytuje ruch HTTP oraz analizuje pliki binarne i makra Office.", "ProgramsSecurity"),
    _category("DanacoTests", "Programy testowe",
        "Testowanie aplikacji i stron. Uruchamia testy jednostkowe i testy całego działania aplikacji, testy API, "
        "fuzzing, testy mutacyjne i obciążeniowe, mierzy pokrycie kodu, sprawdza dostępność według WCAG oraz porównuje "
        "zrzuty ekranu. Wiele programów wymaga działającej aplikacji albo serwera.", "ProgramsTests"),
    _category("DanacoVideo", "Programy wideo",
        "Koduje, montuje i animuje wideo. Pozwala dobierać jakość kodowania FFmpeg i AV1, usuwać ciszę, tworzyć "
        "animacje z kodu, dodawać napisy SRT, przygotowywać strumienie DASH i HLS, stabilizować obraz, kadrować do "
        "formatu pionowego, pobierać wideo z serwisów i tworzyć mówiące awatary ze zdjęcia. Render trwa długo.", "ProgramsVideo"),
    _category("DanacoWebsites", "Programy stron WWW",
        "Budowa i sprawdzanie stron oraz aplikacji WWW. Obsługuje generatory stron, frameworki i systemy CMS, takie jak "
        "Laravel, Django i WordPress, komponenty shadcn/ui, przeglądarki bez interfejsu i zrzuty stron, analizę SEO, "
        "walidację HTML i CSS, kontrolę odnośników oraz szablony wiadomości e-mail.", "ProgramsWeb"),
    _machine("DanacoVmWindows", "Maszyna Windows",
        "Udostępnia system Windows 11 do uruchamiania programów i poleceń, których nie da się wykonać na serwerze "
        "Linux. Maszyna startuje z czystego systemu, a po zatrzymaniu znika razem z danymi, więc wyniki trzeba pobrać "
        "wcześniej. Przed startem należy odczytać skill maszyny.", "Windows"),
    _machine("DanacoVmAndroid", "Maszyna Android",
        "Udostępnia emulator Androida 15 w wersji telefonu albo tabletu do instalowania, uruchamiania i testowania "
        "aplikacji mobilnych. Emulator startuje z czystego systemu, a po zatrzymaniu znika razem z danymi, więc wyniki "
        "trzeba pobrać wcześniej. Przed startem należy odczytać skill maszyny.", "Android"),
    _machine("DanacoVmLinux", "Maszyna Linux",
        "Udostępnia system Debian 13 bez środowiska graficznego, z sudo bez hasła, do poleceń i prób w odizolowanym "
        "systemie Linux. Maszyna startuje z czystego systemu, a po zatrzymaniu znika razem z danymi, więc wyniki trzeba "
        "pobrać wcześniej. Przed startem należy odczytać skill maszyny.", "Linux"),
    _machine("DanacoVmDesignStudio", "Sandbox projektowy",
        "Udostępnia odizolowane środowisko z ekranem do prac graficznych, stron internetowych, modeli 3D, animacji i "
        "wideo. Pliki projektu są dostępne tylko do odczytu. Środowisko startuje z czystego systemu, a po zatrzymaniu "
        "znika razem z danymi, więc wyniki trzeba pobrać wcześniej. Przed startem należy odczytać skill maszyny.", "DesignStudio"),
)
ENTRY_NAMES = tuple(entry.name for entry in ENTRIES)
INSTRUCTIONS = (
    "Serwer Danaco udostępnia narzędzia na żądanie. Na starcie sesji widoczne są wyłącznie pozycje grup: grupy narzędzi, "
    "kategorie programów i maszyny wirtualne. Wywołanie pozycji bez argumentów zwraca wykaz jej narzędzi albo programów "
    "z opisami; wywołanie grupy z polem tool udostępnia tylko to narzędzie jako mcp__Danaco__<Narzędzie>. Kartę programu zwraca "
    "ProgramsDescribe, a uruchomienie programu wykonuje ProgramsRun.")


def enabled() -> bool:
    """Zwraca tryb grup: `DANACO_CODE_MCP_CORE_GROUPS` (domyślnie włączony)."""
    return mcp_core.setting("CORE", "GROUPS", default=True, kind="bool") is not False


def problems(name: str) -> list[str]:
    """Zwraca naruszenia nazwy pozycji grupy: wzorzec `Danaco<Grupa>` (klasa nazw poza słownikiem rodzin narzędzi) i długość."""
    found: list[str] = []
    if not ENTRY_PATTERN.match(name):
        found.append(f"{name}: pozycja grupy musi pasować do {ENTRY_PATTERN.pattern}")
    if len(name) > 64 - len("mcp__Danaco__"):
        found.append(f"{name}: nazwa pozycji za długa")
    return found


def shorten(text: str, limit: int = DESCRIPTION_LIMIT) -> str:
    """Zwraca opis skrócony do `limit` znaków: część przed `# Instrukcje` (pierwszy akapit), cięcie na końcu zdania albo słowa."""
    head = re.split(r"\n\s*#\s*Instrukcje|\n\s*\n", str(text or "").strip(), maxsplit=1)[0]
    head = re.sub(r"\s+", " ", head).strip()
    if len(head) <= limit:
        return head
    cut = head[:limit - 1]
    sentence = max(cut.rfind(". "), cut.rfind("; "))
    if sentence >= limit // 2:
        return cut[:sentence + 1]
    return cut[:cut.rfind(" ")].rstrip(",;:") + "…" if " " in cut else cut + "…"


def is_category(name: str) -> bool:
    """Zwraca narzędzie kategorii programów (`Programs<Kategoria>`), które jest ukryte za pozycją `Danaco<Kategoria>`."""
    return name.startswith(PROGRAMS_COMMON_KEY) and name not in PROGRAMS_COMMON


def tool_group_schema() -> dict:
    """Zwraca schemat pozycji grupy narzędzi: bez pola wykaz narzędzi grupy, z polem `tool` udostępnienie tylko tego narzędzia."""
    return {"type": "object", "properties": {"tool": {"type": "string", "description": (
        "Nazwa narzędzia grupy z wykazu; udostępnia wyłącznie to narzędzie z pełnym schematem parametrów. Domyślnie brak: "
        "wynikiem jest wykaz narzędzi grupy.")}}, "additionalProperties": False}


def entry_definition(entry: Entry) -> dict:
    schema = dict(EMPTY_SCHEMA) if entry.category or entry.parent else tool_group_schema()
    return {"name": entry.name, "title": entry.title, "description": entry.description, "inputSchema": schema,
            "annotations": {"title": entry.title, **ENTRY_ANNOTATIONS}}


def entry(name: str) -> Entry | None:
    for item in ENTRIES + sub_entries():
        if item.name == name:
            return item
    return None


#: Mapa przypisuje pozycji kategorii klucz kategorii katalogu (`subcategories.json` programu programs).
CATEGORY_KEYS = {"Danaco3d": "3d", "DanacoAi": "ai", "DanacoAudio": "audio", "DanacoCode": "code", "DanacoData": "data",
                 "DanacoDevops": "devops", "DanacoDiagnostics": "diagnostics", "DanacoDocuments": "documents",
                 "DanacoGraphics": "graphics", "DanacoImages": "images", "DanacoMobile": "mobile", "DanacoOwn": "danaco",
                 "DanacoSecurity": "security", "DanacoTests": "tests", "DanacoVideo": "video", "DanacoWebsites": "web"}
_SUBCATEGORIES: dict[str, tuple[Entry, ...]] = {}


def subcategories_file() -> str:
    """Ścieżka `subcategories.json` pakietu `danaco_programs` (rdzeń nie importuje programu, tylko odczytuje jego plik danych)."""
    import importlib.util
    import os
    spec = importlib.util.find_spec("danaco_programs")
    locations = list(spec.submodule_search_locations or []) if spec else []
    return os.path.join(locations[0], "subcategories.json") if locations else ""


def sub_entries() -> tuple[Entry, ...]:
    """Pozycje podkategorii (poziom 2 kategorii programów): widoczne po otwarciu kategorii nadrzędnej, wywołanie zwraca programy."""
    import json
    path = subcategories_file()
    if path in _SUBCATEGORIES:
        return _SUBCATEGORIES[path]
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        data = {}
    parents = {CATEGORY_KEYS[item.name]: item for item in ENTRIES if item.name in CATEGORY_KEYS}
    found: list[Entry] = []
    for key, items in (data.items() if isinstance(data, dict) else ()):
        parent = parents.get(key)
        if parent is None or not isinstance(items, list):
            continue
        for item in items:
            if isinstance(item, dict) and item.get("tool") and item.get("key"):
                found.append(Entry(str(item["tool"]), str(item["tool"]), shorten(str(item.get("description", ""))),
                                   category=parent.category, subcategory=str(item["key"]), parent=parent.name))
    _SUBCATEGORIES[path] = tuple(found)
    return _SUBCATEGORIES[path]


def membership(by_program: dict[str, list[str]]) -> dict[str, list[str]]:
    """Zwraca mapę klucza grupy na narzędzia: pozycje `Danaco*` z członkami oraz klucz `Programs` (narzędzia katalogu)."""
    groups = {item.name: item.members(by_program) for item in ENTRIES}
    groups = {key: names for key, names in groups.items() if names}
    common = [name for names in by_program.values() for name in names if name in PROGRAMS_COMMON]
    if common:
        groups[PROGRAMS_COMMON_KEY] = common
    return groups


def grouped_names(by_program: dict[str, list[str]]) -> set[str]:
    """Narzędzia należące do jakiejkolwiek grupy (ukryte na starcie do otwarcia grupy); obejmuje narzędzia kategorii."""
    return {name for names in membership(by_program).values() for name in names}


#: Stała zawiera opisy poziomu drugiego (do 450 znaków) narzędzi w wykazie otwartej grupy; brak wpisu oznacza pierwszy akapit opisu narzędzia.
LEVEL2: dict[str, str] = {
    "Nurt": "Wykonuje programy języka Danaco Nurt: odczyt, wyszukiwanie i zmiany plików, uruchamianie programów bez powłoki, procesy, git i sieć. Każda zmiana trafia do dziennika i daje się cofnąć poleceniem undo. To podstawowe narzędzie pracy agenta w systemie.",
    "Bash": "Wykonuje polecenia powłoki bash, zachowując katalog roboczy, zmienne i aktywowane środowiska między kolejnymi wywołaniami. Polecenie dłuższe niż limit czasu nie jest przerywane, lecz działa dalej w tle. Do czytania, wyszukiwania i edycji plików służą narzędzia plikowe.",
    "PowerShell": "Uruchamia polecenia PowerShell na serwerze sesji, każde w osobnym procesie bez zachowania stanu między wywołaniami. Polecenie dłuższe niż limit czasu działa dalej w tle. Polecenia bash wykonuje Bash, a polecenia w maszynie Windows VmWindowsExec.",
    "Jobs": "Obsługuje zadania działające w tle: polecenia Bash i PowerShell oraz wywołania innych narzędzi przeniesione w tło po 3 s. Pokazuje ich stan i wynik, zatrzymuje je, ponawia polecenia i usuwa zakończone, ale nie uruchamia nowych poleceń.",
    "Monitor": "Śledzi na żywo wyjście jednego albo wszystkich zadań w tle i zwraca nowe wiersze oraz informacje o zakończeniu zadań, także z filtrem wierszy. Należy go użyć do obserwacji długiego polecenia, a zadanie zatrzymuje Jobs.",
    "ProgramsDescribe": "Zwraca kartę programu z katalogu Danaco wraz z jego skillem, czyli ścieżkę, wersję, opis szczegółowy oraz przykłady i pułapki. Odczyt karty jest obowiązkowy przed pierwszym użyciem programu w sesji, a bez niego uruchomienie programu jest blokowane, chyba że program ma skill opcjonalny.",
    "SearchPrograms": "Wyszukuje programy i skille katalogu Danaco według opisu zadania, tematu albo nazwy, wyłącznie spośród programów przydzielonych profilowi. Gdy nazwa programu jest znana, właściwe jest ProgramsDescribe.",
    "Read": "Czyta plik tekstowy, obraz, dokument PDF albo notebook Jupyter i zwraca treść z numerami wierszy, także wybrany fragment. Odczyt jest wymagany przed zmianą pliku przez Write lub Edit, a pliki i ich treść wyszukują SearchFile i SearchContent.",
    "Write": "Zapisuje cały plik, tworząc go, nadpisując albo dopisując treść na początku lub na końcu. Nadpisanie istniejącego pliku wymaga jego wcześniejszego odczytu, a do zmiany fragmentu pliku właściwe jest Edit.",
    "Edit": "Zmienia fragment pliku przez zamianę tekstu, zastąpienie zakresu wierszy albo wstawienie treści, także kilka zmian naraz w trybie wszystko albo nic. Przed edycją plik musi zostać odczytany, a wykonaną zmianę można cofnąć.",
    "SearchFile": "Wyszukuje pliki i katalogi według wzorca nazwy i zwraca ścieżki od najnowszych, także z rozmiarem i czasem zmiany. Treść plików przeszukuje SearchContent.",
    "SearchContent": "Przeszukuje treść plików wyrażeniem regularnym i zwraca pasujące wiersze z kontekstem, nazwy plików albo liczby trafień. Pliki według nazwy wyszukuje SearchFile.",
    "Stat": "Podaje dane o wielu ścieżkach naraz bez czytania ich treści, takie jak istnienie, typ, rozmiar, czas zmiany i suma kontrolna. Treść pliku odczytuje Read.",
    "NotebookEdit": "Odczytuje i zmienia notebooki Jupyter, czyli wstawia, zastępuje, przenosi i usuwa komórki, czyści wyjścia oraz eksportuje notebook do skryptu Python albo pliku markdown. Nie uruchamia komórek i nie obsługuje plików innych niż notebooki.",
    "GitStatus": "Pokazuje stan repozytorium git, czyli bieżącą gałąź i jej przesunięcie względem gałęzi zdalnej, zmiany zaindeksowane i niezaindeksowane, pliki nieśledzone oraz konflikty. Treść zmian pokazuje GitDiff, a historię rewizji GitLog.",
    "GitDiff": "Zwraca różnice zmian roboczych, zaindeksowanych albo między dwiema rewizjami jako pełny diff lub zestawienie liczby zmienionych wierszy. Pliki nieśledzone wykazuje GitStatus, a zawartość pojedynczej rewizji pokazuje GitShow.",
    "GitLog": "Przedstawia historię rewizji z autorem, datą, tematem oraz gałęziami i znacznikami, z możliwością zawężenia do zakresu, ścieżek, autora, dat lub fragmentu komunikatu. Treść zmian rewizji pokazuje GitShow albo GitDiff.",
    "GitShow": "Wyświetla zawartość jednej rewizji, czyli jej metadane, pełny komunikat i diff wprowadzonych zmian, z możliwością zawężenia do wybranych plików. Wykaz wielu rewizji daje GitLog, a zmiany niezatwierdzone pokazuje GitDiff.",
    "GitBranch": "Wykazuje lokalne gałęzie repozytorium git, tworzy nową gałąź i przełącza na istniejącą. Usuwanie gałęzi, wysyłanie zmian do repozytorium zdalnego i wymuszanie zmian nie są dostępne.",
    "GitCommit": "Tworzy rewizję ze wskazanych plików albo ze wszystkich zmian, z komunikatem w formacie Conventional Commits i stopką autorstwa Danaco Agent. Rewizja nie powstanie na gałęzi chronionej ani z plikami zawierającymi poświadczenia, a zmiany nie są wysyłane do repozytorium zdalnego.",
    "GitRepositoryCreate": "Zakłada nowy projekt: drzewo katalogów pod podaną lokalizacją, repozytorium git z szablonu Danaco i repozytorium GitHub z ustawieniami, zestawem reguł i pierwszym wypchnięciem. Wywołanie z dry_run pokazuje plan, a ustawień istniejącego repozytorium nie zmienia.",
    "ProjectVerify": "Weryfikuje projekt Danaco silnikiem weryfikacji: znajduje błędy w kodzie, testach, konfiguracji, dokumentacji i strukturze, podaje plik, wiersz i kolumnę z wyjaśnieniem, a w trybie fix stosuje poprawki bezpieczne. Uruchamianie testów projektu poleceniem projektu i commity wykonują Nurt i GitCommit.",
    "Lsp": "Wykonuje na pliku kodu operację serwera języka, taką jak przejście do definicji, wyszukanie odwołań, opis symbolu, wykaz symboli lub diagnostyka błędów. Bez dostępnego serwera języka wynik pochodzi z analizy lokalnej, a symbol według nazwy w całym repozytorium wyszukuje SearchCode.",
    "SearchCode": "Wyszukuje w repozytorium definicje klas, funkcji, metod, stałych i typów według nazwy lub jej fragmentu i zwraca plik, wiersz oraz rodzaj symbolu. Zwykły tekst w plikach wyszukuje SearchContent, a odwołania i definicje w miejscu użycia Lsp.",
    "Fetch": "Pobiera stronę lub dane spod adresu internetowego i zwraca treść jako markdown, tekst, tabele, odnośniki, nagłówki HTTP albo metadane. Adresy prywatne i lokalne są zablokowane, a strony według tematu wyszukuje SearchWeb.",
    "SearchWeb": "Wyszukuje informacje w internecie i zwraca listę wyników z tytułem, adresem i fragmentem strony, z możliwością zawężenia do jednej domeny. Pełną treść znalezionej strony pobiera Fetch.",
    "TaskCreate": "Tworzy jedno zadanie albo wsad zadań na liście bieżącej sesji z zależnościami, priorytetem, terminem i tagami. Istniejące zadanie zmienia TaskUpdate, a czynności wykonywanej jednym wywołaniem nie zapisuje się jako zadania.",
    "TaskGet": "Zwraca kartę jednego lub kilku zadań z opisem, zadaniami blokującymi i historią zmian. Przegląd wszystkich zadań sesji daje TaskList.",
    "TaskList": "Wypisuje zadania sesji z filtrami statusu, tagu, przypisania i terminu w widoku listy, podsumowania, tablicy, drzewa albo osi terminów. Pełną kartę pojedynczego zadania zwraca TaskGet.",
    "TaskUpdate": "Zmienia status, pola i zależności jednego lub wielu zadań albo usuwa zadanie. Zadanie zamyka się dopiero po spełnieniu jego kryterium ukończenia, a nowe zadania tworzy TaskCreate.",
    "Status": "Zwraca pulpit sesji z otwartymi zadaniami, zadaniami w tle, agentami, ostatnimi zdarzeniami dziennika i ostrzeżeniami. Należy go użyć przed podsumowaniem dla użytkownika, po dłuższej pracy i po powrocie do sesji, a wyjście zadania w tle odczytuje Jobs.",
    "Report": "Składa raport sesji z wykonanych prac, problemów, decyzji i następnych kroków na podstawie dziennika aktywności, zadań i wpisów ręcznych. Pozwala dopisać wpisy, zapisać raport do pliku oraz odczytać liczniki i zdarzenia dziennika aktywności.",
    "CronCreate": "Tworzy zadanie cykliczne według wyrażenia cron albo interwału, które wykonuje w tle polecenie bash albo dopisuje komunikat do skrzynki sesji. Nie uruchamia agentów AI, a jednorazowe polecenie wykonuje się narzędziem Bash.",
    "CronList": "Wypisuje zadania cykliczne sesji z harmonogramem, akcją, terminem następnego i ostatniego uruchomienia, liczbą uruchomień oraz stanem. Pozwala zawęzić wykaz do zadań aktywnych, zakończonych albo wygasłych.",
    "CronDelete": "Usuwa zadanie cykliczne o podanym identyfikatorze i kończy jego działający proces. Kolejne terminy zadania nie są już uruchamiane.",
    "AgentStart": "Uruchamia agenta w tle jako osobny proces Danaco Code CLI do pracy niezależnej, równoległej albo długiej i zwraca jego numer. Agent nie widzi rozmowy, więc zadanie musi określać cel, zakres, zakazy, ścieżki bezwzględne i oczekiwany wynik.",
    "AgentResult": "Zwraca stan i wynik agenta w tle, skrócony do początkowego fragmentu, wraz ze ścieżką pliku z pełną treścią. Należy go użyć po zdarzeniu o końcu tury agenta albo przed decyzją zależną od jego wyniku, bez cyklicznego odpytywania.",
    "AgentSend": "Przesyła agentowi w tle wiadomość z decyzją, korektą zadania albo kolejnym etapem tej samej pracy. Działający agent otrzymuje ją przy najbliższym kroku, a zakończony zostaje wznowiony z zachowaniem kontekstu.",
    "AgentStop": "Zatrzymuje agenta w tle, gdy jego praca jest zbędna, wykracza poza zadanie albo przekracza budżet. Sesja agenta zostaje zachowana i można ją wznowić wiadomością wysłaną przez AgentSend.",
    "AgentList": "Wypisuje agentów w tle uruchomionych w tej sesji z numerem, stanem, celem, modelem, czasem i kosztem. Należy go użyć po wznowieniu sesji, przed uruchomieniem kolejnego agenta albo gdy numer agenta jest nieznany.",
    "VmCatalog": "Podaje wykaz pul maszyn wirtualnych Danaco z systemem, liczbą miejsc i skillem, a dla wskazanej puli jej zasoby, uprawnienia, limity, zainstalowane programy i skill maszyny. Należy go użyć przed pracą na maszynie Windows, Android lub Linux albo w sandboksie design-studio, a operacje na maszynie wykonują narzędzia danej puli.",
    "VmWindowsInfo": "Zwraca opis maszyny wirtualnej z systemem Windows 11 oraz skill maszyny z instrukcją obsługi. Skill należy odczytać przed pierwszym uruchomieniem maszyny i przed pierwszym poleceniem wykonanym w niej w danej sesji.",
    "VmWindowsStatus": "Pokazuje stan puli maszyn Windows, czyli zajęte i wolne miejsca, działające sesje, kolejkę oczekujących oraz wolną przestrzeń. Nie uruchamia maszyny, dlatego służy do sprawdzenia dostępności przed startem.",
    "VmWindowsStart": "Uruchamia nową maszynę Windows w stanie początkowym. Gdy wszystkie miejsca są zajęte, czeka w kolejce, a uruchomiona maszyna zajmuje miejsce aż do jej zatrzymania. Nie należy go używać, gdy sesja już działa.",
    "VmWindowsStop": "Kończy pracę maszyny Windows i bezpowrotnie usuwa ją wraz ze wszystkimi danymi. Przed zatrzymaniem należy pobrać wyniki narzędziem VmWindowsGet.",
    "VmWindowsExec": "Wykonuje polecenie PowerShell w katalogu pracy maszyny Windows, także w oknie sesji pulpitu, i zwraca kod wyjścia oraz wyjście polecenia. Do przesyłania plików na maszynę służy VmWindowsUpload.",
    "VmWindowsUpload": "Przesyła zawartość katalogu z serwera do katalogu pracy maszyny Windows z pominięciem dowiązań symbolicznych. Wyniki pobiera z powrotem VmWindowsGet.",
    "VmWindowsGet": "Pobiera wskazane pliki z katalogu pracy maszyny Windows do katalogu na serwerze. Należy go użyć przed zatrzymaniem maszyny, ponieważ po zatrzymaniu jej dane przestają istnieć.",
    "VmWindowsScreenshot": "Zapisuje zrzut ekranu maszyny Windows do pliku PNG i zwraca go jako obraz. Służy do sprawdzenia, co widać na ekranie, a do sterowania maszyną służy VmWindowsInput.",
    "VmWindowsInput": "Steruje ekranem maszyny Windows, wysyłając ruchy i kliknięcia myszy, tekst oraz klawisze, do 50 akcji w jednym wywołaniu. Polecenia powłoki wykonuje VmWindowsExec.",
    "VmLinuxInfo": "Zwraca opis maszyny wirtualnej z systemem Debian 13 oraz skill maszyny z instrukcją obsługi. Skill należy odczytać przed pierwszym uruchomieniem maszyny i przed pierwszym poleceniem wykonanym w niej w danej sesji.",
    "VmLinuxStatus": "Pokazuje stan puli maszyn Linux, czyli zajęte i wolne miejsca, działające sesje, kolejkę oczekujących oraz wolną przestrzeń. Nie uruchamia maszyny, dlatego służy do sprawdzenia dostępności przed startem.",
    "VmLinuxStart": "Uruchamia nową maszynę z systemem Debian 13 w stanie początkowym. Gdy wszystkie miejsca są zajęte, czeka w kolejce, a uruchomiona maszyna zajmuje miejsce aż do jej zatrzymania. Nie należy go używać, gdy sesja już działa.",
    "VmLinuxStop": "Kończy pracę maszyny Linux i bezpowrotnie usuwa ją wraz ze wszystkimi danymi. Przed zatrzymaniem należy pobrać wyniki narzędziem VmLinuxGet.",
    "VmLinuxExec": "Wykonuje polecenie bash w katalogu pracy maszyny Linux i zwraca kod wyjścia oraz wyjście polecenia. Maszyna nie ma środowiska graficznego, a sudo nie wymaga hasła. Do przesyłania plików na maszynę służy VmLinuxUpload.",
    "VmLinuxUpload": "Przesyła zawartość katalogu z serwera do katalogu pracy maszyny Linux z pominięciem dowiązań symbolicznych. Wyniki pobiera z powrotem VmLinuxGet.",
    "VmLinuxGet": "Pobiera wskazane pliki z katalogu pracy maszyny Linux do katalogu na serwerze. Należy go użyć przed zatrzymaniem maszyny, ponieważ po zatrzymaniu jej dane przestają istnieć.",
    "VmAndroidInfo": "Zwraca opis maszyny wirtualnej z systemem Android 15 oraz skill maszyny z instrukcją obsługi. Skill należy odczytać przed pierwszym uruchomieniem maszyny i przed pierwszym poleceniem wykonanym w niej w danej sesji.",
    "VmAndroidStatus": "Pokazuje stan puli maszyn z Androidem, czyli zajęte i wolne miejsca, działające sesje, kolejkę oczekujących oraz wolną przestrzeń. Nie uruchamia maszyny, dlatego służy do sprawdzenia dostępności przed startem.",
    "VmAndroidStart": "Uruchamia nową maszynę z Androidem w stanie początkowym, w profilu telefonu albo tabletu. Gdy wszystkie miejsca są zajęte, czeka w kolejce, a uruchomiona maszyna zajmuje miejsce aż do jej zatrzymania. Nie należy go używać, gdy sesja już działa.",
    "VmAndroidStop": "Kończy pracę maszyny z Androidem i bezpowrotnie usuwa ją wraz ze wszystkimi danymi. Przed zatrzymaniem należy pobrać wyniki narzędziem VmAndroidGet.",
    "VmAndroidExec": "Wykonuje polecenie w powłoce urządzenia z Androidem z uprawnieniami administratora i zwraca kod wyjścia oraz wyjście polecenia. Do przesyłania plików na maszynę służy VmAndroidUpload.",
    "VmAndroidUpload": "Przesyła zawartość katalogu z serwera do katalogu pracy maszyny z Androidem z pominięciem dowiązań symbolicznych, na przykład pakiety aplikacji do instalacji. Wyniki pobiera z powrotem VmAndroidGet.",
    "VmAndroidGet": "Pobiera wskazane pliki z katalogu pracy maszyny z Androidem do katalogu na serwerze. Należy go użyć przed zatrzymaniem maszyny, ponieważ po zatrzymaniu jej dane przestają istnieć.",
    "VmAndroidScreenshot": "Zapisuje zrzut ekranu urządzenia z Androidem do pliku PNG i zwraca go jako obraz. Służy do sprawdzenia, co widać na ekranie, a do sterowania urządzeniem służy VmAndroidInput.",
    "VmAndroidInput": "Steruje ekranem urządzenia z Androidem, wysyłając dotknięcia, przesunięcia palcem, tekst złożony ze znaków ASCII i klawisze nawigacji, do 50 akcji w jednym wywołaniu. Współrzędne elementów podaje VmAndroidUi, a polecenia powłoki wykonuje VmAndroidExec.",
    "VmAndroidInstall": "Instaluje na urządzeniu aplikację z pliku APK albo AAB przesłanego wcześniej narzędziem VmAndroidUpload. Zainstalowaną aplikację uruchamia VmAndroidRun.",
    "VmAndroidRun": "Otwiera zainstalowaną aplikację na urządzeniu z Androidem według nazwy pakietu, domyślnie od aktywności startowej. Plik aplikacji instaluje VmAndroidInstall.",
    "VmAndroidUi": "Odczytuje elementy interfejsu widoczne na ekranie urządzenia z Androidem wraz ze współrzędnymi ich środków. Służy do wskazania miejsc dotknięcia dla VmAndroidInput, a dziennik systemowy zwraca VmAndroidLogcat.",
    "VmAndroidLogcat": "Dostarcza dziennik systemowy logcat i zapis awarii urządzenia z Androidem, w razie potrzeby zawężony do jednej aplikacji. Służy do diagnozy błędów i awarii aplikacji, a elementy interfejsu odczytuje VmAndroidUi.",
    "VmDesignStudioInfo": "Zwraca opis sandboxa projektowego design-studio oraz skill maszyny z instrukcją obsługi. Skill należy odczytać przed pierwszym uruchomieniem sandboxa i przed pierwszym poleceniem wykonanym w nim w danej sesji.",
    "VmDesignStudioStatus": "Pokazuje stan puli sandboxów projektowych, czyli zajęte i wolne miejsca, działające sesje, kolejkę oczekujących oraz wolną przestrzeń. Nie uruchamia sandboxa, dlatego służy do sprawdzenia dostępności przed startem.",
    "VmDesignStudioStart": "Uruchamia nowy sandbox projektowy w stanie początkowym dla wybranego rodzaju pracy projektowej, z katalogiem projektu udostępnionym tylko do odczytu. Gdy wszystkie miejsca są zajęte, czeka w kolejce, a sandbox zajmuje miejsce aż do zatrzymania. Nie należy go używać, gdy sesja już działa.",
    "VmDesignStudioStop": "Kończy pracę sandboxa projektowego i bezpowrotnie usuwa go wraz ze wszystkimi danymi. Przed zatrzymaniem należy pobrać wyniki narzędziem VmDesignStudioGet.",
    "VmDesignStudioExec": "Wykonuje polecenie bash w katalogu pracy sandboxa projektowego i zwraca kod wyjścia oraz wyjście polecenia. Do przesyłania plików do sandboxa służy VmDesignStudioUpload.",
    "VmDesignStudioUpload": "Przesyła zawartość katalogu z serwera do katalogu pracy sandboxa projektowego z pominięciem dowiązań symbolicznych. Wyniki pobiera z powrotem VmDesignStudioGet.",
    "VmDesignStudioGet": "Pobiera wskazane pliki z katalogu pracy sandboxa projektowego do katalogu na serwerze. Wymaga wcześniejszego obejrzenia arkusza podglądu narzędziem VmDesignStudioSheet i musi nastąpić przed zatrzymaniem sandboxa, ponieważ potem jego dane przestają istnieć.",
    "VmDesignStudioScreenshot": "Zapisuje zrzut ekranu sandboxa projektowego do pliku PNG i zwraca go jako obraz. Służy do sprawdzenia, co widać na ekranie, a do sterowania sandboxem służy VmDesignStudioInput.",
    "VmDesignStudioInput": "Steruje ekranem sandboxa projektowego, wysyłając ruchy i kliknięcia myszy, wpisywany lub wklejany tekst, klawisze i pauzy, do 50 akcji w jednym wywołaniu. Polecenia powłoki wykonuje VmDesignStudioExec.",
    "VmDesignStudioSheet": "Dostarcza bieżący arkusz podglądu wyników sandboxa projektowego jako plik PNG albo sam jego stan z oceną. Obejrzenie arkusza jest wymagane przed pobraniem wyników narzędziem VmDesignStudioGet.",
    "VmDesignStudioRender": "Zleca render finalny projektu bez zajmowania miejsca w puli sandboxów, a także wypisuje, anuluje i odbiera zlecone rendery. Obsługuje sceny Blendera, kompozycje HyperFrames i projekty Kdenlive, a do podglądu roboczego służy VmDesignStudioPreview.",
    "VmDesignStudioPreview": "Podaje tunel SSH i adres noVNC do podglądu ekranu sandboxa projektowego w przeglądarce. Służy do podglądu roboczego, a render finalny zleca VmDesignStudioRender.",
    "VmDesignStudioProfile": "Zmienia narzędzie główne sandboxa projektowego na inne w obrębie jego rodzaju, zachowując pliki w katalogu pracy. Praca nad innym projektem wymaga nowego uruchomienia narzędziem VmDesignStudioStart.",
}


def listing(name: str, tools: Iterable[dict], instructions: str = "") -> str:
    """Zwraca wynik otwarcia grupy (poziom 2): narzędzia z opisami do 450 znaków i sposób wywołania."""
    rows = [f"Narzędzia grupy {name}. Wybrane narzędzie udostępnia wywołanie {name} z polem tool (np. tool=\"Read\"); "
            "potem jest ono dostępne jako mcp__Danaco__<Narzędzie> z pełnym schematem parametrów.", ""]
    for tool in tools:
        rows.append(f"- {tool['name']}: {LEVEL2.get(tool['name']) or shorten(tool.get('description', ''))}")
    if instructions.strip():
        rows += ["", re.sub(r"\s+", " ", instructions.strip())]
    return "\n".join(rows)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
