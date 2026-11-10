# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Pozycje startowe serwera Danaco: grupy narzędzi ładowane na żądanie (trzy poziomy).

Poziom 1 (start sesji): `tools/list` zawiera wyłącznie 29 pozycji grup: 9 grup narzędzi, 16 kategorii programów i 4 maszyny
wirtualne; każda pozycja ma nazwę `Danaco<Grupa>` i opis do `DESCRIPTION_LIMIT` znaków.
Poziom 2 (wywołanie pozycji): grupa narzędzi albo maszyna zwraca wykaz swoich narzędzi z opisami do `DESCRIPTION_LIMIT` znaków,
a serwer wysyła `notifications/tools/list_changed`, po którym `tools/list` zawiera te narzędzia z pełnymi schematami. Kategoria
programów zwraca wykaz programów kategorii i udostępnia narzędzia katalogu (`ProgramsDescribe`, `ProgramsRun`, `SearchPrograms`,
`ProgramsCatalog`).
Poziom 3: pełny schemat parametrów narzędzia albo karta programu z `ProgramsDescribe` (z informacją o obowiązkowym skillu).

Tryb grup działa po `initialize` klienta z `clientInfo` innym niż `render`. `DCC_TOOLS_CORE_GROUPS=0` albo `initialize` bez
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
#: Narzędzia katalogu programów udostępniane po wywołaniu dowolnej kategorii.
PROGRAMS_COMMON = ("ProgramsDescribe", "ProgramsRun", "SearchPrograms", "ProgramsCatalog")
PROGRAMS_COMMON_KEY = "Programs"
VM_CATALOG = "VmCatalog"


@dataclasses.dataclass(frozen=True)
class Entry:
    """Pozycja startowa: nazwa, tytuł, opis (do 450 znaków) i sposób doboru członków grupy."""

    name: str
    title: str
    description: str
    program: str = ""        # klucz programu: wszystkie narzędzia programu należą do grupy
    prefix: str = ""         # przedrostek nazw narzędzi (pule maszyn)
    extra: tuple[str, ...] = ()
    category: str = ""       # narzędzie kategorii programów (`Programs<Kategoria>`), do którego pozycja przekazuje wywołanie

    def members(self, by_program: dict[str, list[str]]) -> list[str]:
        """Narzędzia grupy obecne w serwerze; grupa bez własnych narzędzi (np. pula spoza przydziału) jest pusta."""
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
        "Uruchamia polecenia w powłoce bash i PowerShell oraz pozwala śledzić i zatrzymywać procesy działające w tle. "
        "Katalog roboczy i zmienne w powłoce bash zostają zachowane między poleceniami, a polecenie trwające zbyt długo "
        "nie jest przerywane, tylko działa dalej w tle. Udostępnia też karty programów katalogu, które trzeba odczytać "
        "przed ich użyciem w powłoce.", "shell", extra=("ProgramsDescribe", "SearchPrograms")),
    _tools("DanacoFiles", "Pliki",
        "Czyta, tworzy i zmienia pliki oraz wyszukuje je po nazwie i po treści. Odczytuje także obrazy, dokumenty PDF i "
        "notatniki Jupyter, a na żądanie podaje metadane plików. Użyj jej do każdej pracy na plikach tekstowych i "
        "kodzie źródłowym.", "files"),
    _tools("DanacoGit", "Repozytorium git",
        "Pokazuje stan, zmiany i historię repozytorium git, zarządza gałęziami i tworzy rewizje. Rewizja nie powstanie "
        "na gałęzi chronionej, pliki z poświadczeniami są pomijane, a zmiany nie są wysyłane do repozytorium zdalnego.", "git"),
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
    "z opisami i udostępnia narzędzia grupy do wywołania jako mcp__Danaco__<Narzędzie>. Kartę programu zwraca "
    "ProgramsDescribe, a uruchomienie programu wykonuje ProgramsRun.")


def enabled() -> bool:
    """Tryb grup: `DCC_TOOLS_CORE_GROUPS` (domyślnie włączony)."""
    return mcp_core.setting("CORE", "GROUPS", default=True, kind="bool") is not False


def problems(name: str) -> list[str]:
    """Naruszenia nazwy pozycji grupy: wzorzec `Danaco<Grupa>` (klasa nazw poza słownikiem rodzin narzędzi) i długość."""
    found: list[str] = []
    if not ENTRY_PATTERN.match(name):
        found.append(f"{name}: pozycja grupy musi pasować do {ENTRY_PATTERN.pattern}")
    if len(name) > 64 - len("mcp__Danaco__"):
        found.append(f"{name}: nazwa pozycji za długa")
    return found


def shorten(text: str, limit: int = DESCRIPTION_LIMIT) -> str:
    """Opis skrócony do `limit` znaków: część przed `# Instrukcje` (pierwszy akapit), cięcie na końcu zdania albo słowa."""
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
    """Narzędzie kategorii programów (`Programs<Kategoria>`), ukryte za pozycją `Danaco<Kategoria>`."""
    return name.startswith(PROGRAMS_COMMON_KEY) and name not in PROGRAMS_COMMON


def entry_definition(entry: Entry) -> dict:
    return {"name": entry.name, "title": entry.title, "description": entry.description, "inputSchema": dict(EMPTY_SCHEMA),
            "annotations": {"title": entry.title, **ENTRY_ANNOTATIONS}}


def entry(name: str) -> Entry | None:
    for item in ENTRIES:
        if item.name == name:
            return item
    return None


def membership(by_program: dict[str, list[str]]) -> dict[str, list[str]]:
    """Klucz grupy -> narzędzia: pozycje `Danaco*` z członkami oraz klucz `Programs` (narzędzia katalogu)."""
    groups = {item.name: item.members(by_program) for item in ENTRIES}
    groups = {key: names for key, names in groups.items() if names}
    common = [name for names in by_program.values() for name in names if name in PROGRAMS_COMMON]
    if common:
        groups[PROGRAMS_COMMON_KEY] = common
    return groups


def grouped_names(by_program: dict[str, list[str]]) -> set[str]:
    """Narzędzia należące do jakiejkolwiek grupy (ukryte na starcie do otwarcia grupy); obejmuje narzędzia kategorii."""
    return {name for names in membership(by_program).values() for name in names}


def listing(name: str, tools: Iterable[dict], instructions: str = "") -> str:
    """Wynik otwarcia grupy (poziom 2): narzędzia z opisami do 450 znaków i sposób wywołania."""
    rows = [f"Grupa {name} została otwarta. Narzędzia grupy są dostępne do wywołania jako mcp__Danaco__<Narzędzie>; pełny "
            "schemat parametrów zawiera definicja narzędzia.", ""]
    for tool in tools:
        rows.append(f"- {tool['name']}: {shorten(tool.get('description', ''))}")
    if instructions.strip():
        rows += ["", re.sub(r"\s+", " ", instructions.strip())]
    return "\n".join(rows)
