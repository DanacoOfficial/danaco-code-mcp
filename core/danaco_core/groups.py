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
        "Wykonywanie poleceń i obsługa procesów. Bash wykonuje polecenia powłoki bash; katalog roboczy, zmienne i "
        "aktywowane środowiska przechodzą do kolejnych wywołań, a polecenie przekraczające limit czasu działa dalej w "
        "tle. PowerShell wykonuje polecenia pwsh. Jobs podaje stan i wyjście procesów w tle oraz je zatrzymuje, a "
        "Monitor śledzi ich wyjście na bieżąco. Dostępne są też ProgramsDescribe i SearchPrograms, "
        "wymagane przed użyciem programu katalogu.", "shell", extra=("ProgramsDescribe", "SearchPrograms")),
    _tools("DanacoFiles", "Pliki",
        "Odczyt, zapis i wyszukiwanie plików. Read odczytuje pliki tekstowe, obrazy, dokumenty PDF i notatniki Jupyter "
        "z numeracją wierszy. Write zapisuje plik w całości, a Edit zastępuje fragment albo zakres wierszy lub wstawia "
        "tekst z możliwością cofnięcia. SearchFile wyszukuje pliki według wzorca nazwy, SearchContent "
        "przeszukuje ich treść wyrażeniem regularnym, Stat zwraca metadane wielu ścieżek, a NotebookEdit zmienia "
        "komórki notatników Jupyter.", "files"),
    _tools("DanacoGit", "Repozytorium git",
        "Stan, historia i rewizje repozytorium git. GitStatus podaje bieżącą gałąź i zmienione pliki, GitDiff zwraca "
        "różnice w katalogu roboczym, w indeksie albo między rewizjami, GitLog przedstawia historię z filtrami, a "
        "GitShow zawartość wskazanej rewizji. GitBranch wyświetla, tworzy i przełącza gałęzie. GitCommit tworzy rewizję "
        "zgodną z Conventional Commits; nie zapisuje na gałęziach chronionych, pomija pliki z poświadczeniami i nie "
        "wysyła zmian.", "git"),
    _tools("DanacoLsp", "Analiza kodu",
        "Nawigacja po kodzie źródłowym. Lsp przez serwery języka podaje definicję symbolu, jego odwołania i opis, wykaz "
        "symboli pliku i projektu oraz błędy kompilacji dla języków Python, TypeScript, JavaScript, Go, Rust, C i C++; "
        "bez serwera języka korzysta z analizy lokalnej. SearchCode znajduje definicje klas, funkcji, metod i stałych "
        "według nazwy w całym repozytorium.", "lsp"),
    _tools("DanacoWeb", "Sieć",
        "Pobieranie stron i wyszukiwanie w internecie. Fetch pobiera stronę albo dane spod adresu http lub https i "
        "zwraca treść jako markdown, tekst, nagłówki, odnośniki, tabele albo metadane; adresy prywatne i lokalne są "
        "zablokowane, a ponowne pobranie tego samego adresu korzysta z pamięci podręcznej. SearchWeb zwraca tytuły, "
        "adresy i fragmenty wyników wyszukiwania.", "web"),
    _tools("DanacoTasks", "Zadania sesji",
        "Lista zadań sesji, widoczna dla Danaco Official jako tablica. TaskCreate tworzy zadanie albo wiele zadań "
        "naraz, z zależnościami, priorytetem i tagami. TaskGet zwraca kartę zadania wraz z historią zmian. TaskList "
        "wyświetla zadania z filtrami jako listę, tablicę, drzewo albo oś czasu. TaskUpdate zmienia status, pola i "
        "zależności zadania albo je usuwa.", "tasks"),
    _tools("DanacoSession", "Sesja",
        "Stan i raport bieżącej sesji. Status zwraca pulpit: otwarte zadania, procesy w tle, agentów, ostatnie "
        "zdarzenia dziennika, katalog wyników i ostrzeżenia. Report składa raport z części: wykonane, problemy, decyzje "
        "i następne kroki, oraz zapisuje go w formacie Markdown, HTML albo JSON.", "session"),
    _tools("DanacoCron", "Harmonogram",
        "Zadania wykonywane według harmonogramu. CronCreate tworzy zadanie powtarzane według wyrażenia cron albo "
        "stałego odstępu czasu; zadanie wykonuje polecenie bash w tle albo dopisuje komunikat do skrzynki sesji. "
        "CronList wyświetla zadania wraz z terminami i wynikiem ostatniego wykonania. CronDelete usuwa zadanie i kończy "
        "jego proces. Harmonogram nie uruchamia agentów AI.", "cron"),
    _tools("DanacoAgents", "Agenci w tle",
        "Agenci pracujący w tle jako osobne procesy Danaco Code CLI. AgentStart uruchamia agenta z kompletnym opisem "
        "zadania, typem, rolą, modelem i katalogami zapisu. AgentResult zwraca stan i wynik agenta, AgentSend "
        "przekazuje mu wiadomość albo wznawia jego pracę, AgentStop go zatrzymuje, a AgentList wyświetla agentów sesji. "
        "Agent nie zna treści rozmowy, dlatego zadanie musi zawierać wszystkie potrzebne informacje.", "agents"),
    _category("Danaco3d", "Programy 3D",
        "Blender z rendererem Cycles i dodatkami (sceny, logotypy 3D, makiety), rekonstrukcja modeli ze zdjęć w COLMAP "
        "i OpenMVS, projektowanie CAD w FreeCAD i OpenSCAD, render Mitsuba, podgląd modeli w f3d oraz optymalizacja i "
        "kompresja plików glTF programami gltfpack i gltf-transform. Render i rekonstrukcja są liczone na procesorze i "
        "trwają minuty.", "Programs3d"),
    _category("DanacoAi", "Programy AI",
        "Generowanie i edycja obrazu oraz wideo (stable-diffusion.cpp, ComfyUI, FLUX Kontext), lokalne modele językowe "
        "Bielik i PLLuM uruchamiane w llama.cpp, osadzenia i reranking tekstów polskich, narzędzia Hugging Face oraz "
        "serwery MCP. Modele lokalne służą do pracy bez sieci i do danych poufnych; pisanie, analizę tekstu i kodu oraz "
        "opis obrazów wykonuje model bieżącej sesji.", "ProgramsAi"),
    _category("DanacoAudio", "Programy dźwięku",
        "Synteza mowy polskiej (VoxCPM, Chatterbox, Piper), zmiana barwy głosu, transkrypcja WhisperX, odszumianie i "
        "rozdzielanie ścieżek, normalizacja głośności i mastering, wtyczki LV2, zmiana tempa i wysokości dźwięku, "
        "generowanie muzyki (ACE-Step, Stable Audio), MIDI i zapis nutowy oraz kodowanie do formatów MP3, FLAC i Opus.", "ProgramsAudio"),
    _category("DanacoCode", "Programy programistyczne",
        "Około 300 poleceń do programowania: kompilatory i środowiska języków Python, Node.js, Go, Rust, Java, .NET, "
        "PHP, C i C++, menedżery pakietów, serwery języka, lintery i formatery, analiza statyczna, debugery i "
        "profilery, wyszukiwanie w kodzie, git i GitHub oraz budowa pakietów i instalatorów (Tauri, Electron, pakiety "
        "deb, instalatory Windows).", "ProgramsCode"),
    _category("DanacoData", "Programy danych",
        "Bazy danych PostgreSQL (z narzędziami kopii i replikacji), MariaDB, SQLite, DuckDB, Valkey, Qdrant i "
        "Meilisearch, zapytania SQL na plikach CSV, JSON i Parquet, notatniki Jupyter, marimo i R, raporty i pulpity, "
        "pobieranie danych ze stron, dane geograficzne (GDAL, QGIS, OpenStreetMap) oraz przetwarzanie danych w potokach "
        "(jq, qsv, Miller).", "ProgramsData"),
    _category("DanacoDevops", "Programy serwerowe",
        "Operacje na plikach i katalogach (usuwanie przez kosz), archiwa i kompresja, synchronizacja rsync i rclone, "
        "SSH i klucze, kontenery Docker, wdrożenia Ansible, OpenTofu i Kubernetes, serwer Caddy i certyfikaty, DNS i "
        "Cloudflare, kolejki, poczta, pakiety systemowe oraz harmonogramy. Programy do diagnozy stanu serwerów znajdują "
        "się w DanacoDiagnostics.", "ProgramsDevops"),
    _category("DanacoDiagnostics", "Programy diagnostyczne",
        "Diagnoza stanu i wydajności serwerów, zaczynana od programu danaco-diagnostic: obciążenie i procesy (top, ps, "
        "sar), dzienniki systemowe (journalctl, dmesg, lnav), dyski, macierze RAID i SMART (smartctl, nvme, mdadm), "
        "pamięć i NUMA, procesor i temperatury, sieć (ss, ip, mtr, tcpdump, ethtool) oraz śledzenie jądra (bpftrace, "
        "bcc, perf, strace).", "ProgramsDiagnostics"),
    _category("DanacoDocuments", "Programy dokumentów",
        "Konwersja dokumentów (Pandoc, LibreOffice, Docling), operacje na PDF (łączenie, naprawa, PDF/A, kontrola przed "
        "drukiem), OCR skanów i rękopisów, skład w Typst, LaTeX i HTML, publikacje elektroniczne, podpisy PAdES i "
        "XAdES, XML, kontrola pisowni polskiej (Hunspell, LanguageTool), tłumaczenie bez sieci oraz redakcja tekstu: "
        "styl, synonimy, odmiana i typografia.", "ProgramsDocuments"),
    _category("DanacoGraphics", "Programy graficzne",
        "Inkscape, GIMP, Krita i Scribus, wektoryzacja bitmap, ikony i favicony, kroje pisma (FontForge, fonttools, "
        "podzbiory WOFF2), palety barw i kontrast APCA, profile ICC i CMYK do druku, kody QR i kreskowe, diagramy (D2, "
        "Mermaid, draw.io, Graphviz) oraz zdjęcia stockowe z serwisów Unsplash i Pixabay.", "ProgramsGraphics"),
    _category("DanacoImages", "Programy zdjęć",
        "Skalowanie i konwersja zdjęć (ImageMagick, libvips, sharp), powiększanie, usuwanie tła i obiektów, "
        "rekonstrukcja twarzy, koloryzacja, mapy głębi, wywoływanie plików RAW, panoramy i HDR, metadane EXIF, "
        "kompresja do JPEG XL, AVIF, WebP i PNG oraz pomiar jakości metrykami ssimulacra2 i butteraugli. Modele AI są "
        "liczone na procesorze.", "ProgramsImages"),
    _category("DanacoMobile", "Programy mobilne",
        "Aplikacje na Androida i iOS: adb i emulator Androida, Flutter i Dart, .NET MAUI, budowa i analiza pakietów APK "
        "i AAB, publikacja aplikacji PWA w Google Play (Bubblewrap), ikony i zrzuty ekranu do sklepów, fastlane oraz "
        "podpisywanie aplikacji Apple w systemie Linux. Część programów wymaga emulatora, urządzenia, kont w sklepach "
        "albo kluczy podpisu.", "ProgramsMobile"),
    _category("DanacoOwn", "Programy własne Danaco",
        "Programy opracowane przez Danaco i polskie interfejsy urzędowe: wyszukiwanie ikon, krojów pisma i zasobów "
        "graficznych, składniki stron, kosz FUSE, maszyny wirtualne, dane podmiotów z rejestrów REGON, KRS i CEIDG, "
        "biała lista VAT, e-faktury KSeF oraz kursy walut NBP. Część interfejsów wymaga kluczy, a środowiska testowe "
        "zwracają dane fikcyjne.", "ProgramsOwn"),
    _category("DanacoSecurity", "Programy bezpieczeństwa",
        "Analiza bezpieczeństwa kodu (Semgrep, CodeQL, Bandit), podatności zależności i kontenerów (Trivy, "
        "OSV-Scanner), wykrywanie sekretów, skanowanie stron (ZAP, Nuclei), audyt TLS, SPF i DMARC, odczyt reguł zapory "
        "(ufw, nftables), szyfrowanie i podpisy, przechwytywanie ruchu HTTP, analiza plików binarnych oraz makr pakietu "
        "Office.", "ProgramsSecurity"),
    _category("DanacoTests", "Programy testowe",
        "Testy jednostkowe i end-to-end (pytest, Vitest, Jest, Playwright, WebdriverIO, Appium, Maestro), testy API "
        "(Hurl, Newman, Schemathesis), fuzzing AFL++, testy mutacyjne, pomiar pokrycia kodu, testy obciążeniowe (k6, "
        "Locust), audyty dostępności WCAG i Lighthouse oraz porównywanie zrzutów ekranu. Wiele programów wymaga "
        "działającej aplikacji albo serwera.", "ProgramsTests"),
    _category("DanacoVideo", "Programy wideo",
        "Kodowanie FFmpeg i AV1 z doborem jakości według VMAF, usuwanie ciszy i montaż (melt, auto-editor), animacja z "
        "kodu (HyperFrames, Remotion, Manim, Lottie), napisy SRT, kontenery MP4 i MKV, strumienie DASH i HLS, "
        "stabilizacja, kadrowanie do formatu pionowego, pobieranie z serwisów wideo oraz mówiące awatary tworzone ze "
        "zdjęcia. Render trwa długo.", "ProgramsVideo"),
    _category("DanacoWebsites", "Programy stron WWW",
        "Budowa stron i aplikacji WWW: generatory stron (Hugo, Zola, Starlight), frameworki i systemy CMS (Laravel, "
        "Symfony, Django, Wagtail, WordPress, Ghost, Odoo), komponenty shadcn/ui i Storybook, przeglądarki bez "
        "interfejsu i zrzuty stron, SEO i analiza treści konkurencji, walidacja HTML i CSS, kontrola odnośników oraz "
        "szablony wiadomości e-mail.", "ProgramsWeb"),
    _machine("DanacoVmWindows", "Maszyna Windows",
        "Windows 11 uruchamiany z czystego obrazu na czas pracy; zatrzymanie usuwa maszynę razem z danymi. Operacje: "
        "Info (skill maszyny, obowiązkowy przed Start i Exec), Status, Start, Exec (polecenia PowerShell w katalogu "
        "C:\\praca), Upload, Get (pobranie wyników przed Stop), Screenshot, Input (mysz i klawiatura) oraz Stop. "
        "Otwarcie udostępnia narzędzia VmWindows* i VmCatalog.", "Windows"),
    _machine("DanacoVmAndroid", "Maszyna Android",
        "Android 15 w wariancie telefonu albo tabletu, uruchamiany z czystego obrazu na czas pracy. Operacje: Info "
        "(skill maszyny, obowiązkowy), Status, Start, Exec (powłoka urządzenia z uprawnieniami root), Upload, Install "
        "(pliki APK i AAB), Run, Ui (elementy ekranu ze współrzędnymi), Input (dotyk, tekst, klawisze), Screenshot, "
        "Logcat, Get i Stop. Otwarcie udostępnia narzędzia VmAndroid* i VmCatalog.", "Android"),
    _machine("DanacoVmLinux", "Maszyna Linux",
        "Debian 13 bez środowiska graficznego, z sudo bez hasła, uruchamiany z czystego obrazu na czas pracy; "
        "zatrzymanie usuwa maszynę razem z danymi. Operacje: Info (skill maszyny, obowiązkowy), Status, Start, Exec "
        "(bash w katalogu /home/danaco/praca), Upload, Get (pobranie wyników przed Stop) oraz Stop. Otwarcie udostępnia "
        "narzędzia VmLinux* i VmCatalog.", "Linux"),
    _machine("DanacoVmDesignStudio", "Sandbox projektowy",
        "Środowisko projektowe z ekranem w wariantach graphics, web, 3d, animation i video; katalog projektu jest "
        "dostępny tylko do odczytu. Operacje: Info (skill, obowiązkowy), Status, Start, Exec (bash w katalogu /praca), "
        "Upload, Input, Screenshot, Preview (podgląd przez noVNC), Profile, Sheet (arkusz podglądu, wymagany przed "
        "Get), Render (render końcowy), Get i Stop. Otwarcie udostępnia narzędzia VmDesignStudio* i VmCatalog.", "DesignStudio"),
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
