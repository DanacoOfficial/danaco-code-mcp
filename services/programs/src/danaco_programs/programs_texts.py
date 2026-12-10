# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/programs/src/danaco_programs/programs_texts.py
# Responsibility:   Teksty, adnotacje i schematy narzędzi programu Programs: instrukcje programu, opisy narzędzi, pola wejścia i schemat wyniku ProgramsRun.
# Dependencies:     services/programs/src/danaco_programs/programs_settings.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Teksty, adnotacje i schematy narzędzi programu Programs.

Opisy zawierają pola formatu `{search}`, `{catalog}`, `{describe}`, `{run}` i `{vm_catalog}`, które `tool_definitions` wypełnia nazwami
narzędzi z tabeli `TOOL_NAMES`; nazwa hosta programów pochodzi z modułu `programs_settings`."""
from __future__ import annotations

from danaco_programs.programs_settings import LOCAL, PROGRAMS_HOST, PROGRAMS_HOST_ROOT

WHERE_PROGRAMS = (
    "Na tym serwerze (" + PROGRAMS_HOST + ") programy uruchamia się po nazwie w narzędziu `Bash` albo narzędziem {run}."
    if LOCAL else
    "Ten serwer nie ma programów: uruchamia je narzędzie {run}. Pliki wejściowe trafiają na " + PROGRAMS_HOST + " do $INPUT_DIR, "
    "polecenie wykonuje się tam w katalogu $OUTPUT_DIR, a zawartość $OUTPUT_DIR wraca do `results_dir`."
)
INSTRUCTIONS_INTRO = (
    "Programy Danaco działają wyłącznie na " + PROGRAMS_HOST + " (" + PROGRAMS_HOST_ROOT + "). Katalog ma trzy poziomy: (1) każda "
    "kategoria ma własne narzędzie `Programs<Kategoria>` z opisem jej zawartości, które zwraca programy kategorii "
    "z krótkim opisem (pole query zawęża wykaz); {search} szuka w całym katalogu, a {catalog} bez pola category podaje "
    "wykaz kategorii; (2) {describe} daje kartę programu i skill; (3) {run} uruchamia programy. Maszyny wirtualne "
    "(Windows, Android, Linux, design-studio) opisuje {vm_catalog}: przed wejściem na maszynę obowiązkowo należy "
    "odczytać jej skill. Przed pierwszym użyciem "
    "programu w sesji obowiązkowo należy odczytać {describe} (karta i skill); bez tego uruchomienie programu jest "
    "blokowane. Dotyczy to każdego programu w poleceniu, także podstawowych z pułapkami tego serwera (grep, sed, find, rm, "
    "git, ssh), dlatego polecenie należy sprawdzić przed wysłaniem. Wyjątek: proste narzędzia o oczywistym działaniu (ls, "
    "cat, wc, sort i podobne) mają skill opcjonalny; wykazy i {describe} oznaczają je „[skill opcjonalny]”, a ich kartę "
    "odczytuje się tylko w razie potrzeby. Skill wspólny kilku programów odczytuje się raz: dla kolejnych programów z tym "
    "skillem wystarczy {describe} z include_skill równym false. Przed instalacją albo uznaniem, że programu brak, należy "
    "otworzyć właściwą kategorię. " + WHERE_PROGRAMS
)


SEARCH_TEXT = """Wyszukuje programy i skille katalogu Danaco według zadania, tematu albo nazwy; obejmuje wyłącznie programy z przydziału profilu.

# Instrukcje
- query zawiera zadanie, temat albo nazwę po polsku lub angielsku: „usuń tło ze zdjęcia”, „kodowanie av1”, „audyt wcag”.
- Wynik to lista do `limit` pozycji od najlepiej dopasowanej: nazwa, kategoria, oznaczenie „[skill opcjonalny]” i jedno zdanie przeznaczenia.
- `category` zawęża wyszukiwanie do jednej kategorii, `kind` do programów albo skilli.
- Przed użyciem znalezionego programu należy odczytać jego kartę narzędziem {describe}.

NIE należy używać, gdy nazwa programu jest znana; służy do tego {describe}. Przegląd całej kategorii zwraca {catalog} z `category`.

Przykłady: query „ocr pdf”; query „wideo av1”, kind „programs”; query „ikony”, category „graphics”."""

CATALOG_TEXT = """Przegląda katalog programów Danaco: bez `category` zwraca wykaz kategorii, z `category` wszystkie programy tej kategorii.

# Instrukcje
- Wykaz kategorii zawiera nazwę, liczbę programów i opis każdej kategorii z przydziału profilu.
- Wykaz programów kategorii zawiera nazwę programu, oznaczenie „[skill opcjonalny]” i jedno zdanie przeznaczenia.
- Należy użyć przed wyborem programu w nieznanej dziedzinie oraz przed uznaniem, że programu brak.
- Wykaz dłuższy niż granica wyniku trafia do pliku, a wynik zawiera jego ścieżkę.

NIE należy używać do wyszukiwania programu według zadania; służy do tego {search}.

Przykłady: bez argumentów (wykaz kategorii); category „video”."""

DESCRIBE_TEXT = """Zwraca kartę programu katalogu Danaco i jego skill: ścieżkę, wersję, opis szczegółowy oraz SKILL.md z przykładami i pułapkami.

# Instrukcje
- Odczyt karty ze skillem jest obowiązkowy przed pierwszym użyciem programu w sesji, w `Bash` i w {run}; bez niego hook blokuje polecenie.
- Programy oznaczone „[skill opcjonalny]” nie wymagają karty.
- Skill wspólny kilku programów wystarczy odczytać raz; dla kolejnych programów z tym skillem `include_skill` wynosi false.
- Nazwa wrappera jest rozwijana do programu docelowego, co wynik zaznacza.
- Nazwa samego skilla, także skilla maszyny, zwraca ten skill.
- Treść dłuższa niż granica wyniku trafia do pliku, a wynik zawiera ścieżkę do odczytu narzędziem `Read`.

NIE należy używać do szukania programu; służy do tego {search}.

Przykłady: name „ffmpeg9”; name „rg”, include_skill false."""

RUN_TEXT = """Wykonuje polecenie bash z programami katalogu Danaco na hoście programów ({programs_host}); z innego hosta przesyła pliki wejściowe na host programów i zwraca wyniki.

# Instrukcje
- Pliki z `files` trafiają do $INPUT_DIR, polecenie wykonuje się w $OUTPUT_DIR, a zawartość $OUTPUT_DIR wraca do `results_dir`.
- Narzędzie obsługuje programy katalogu, także obliczenia długie i ciężkie: render, kodowanie, OCR, modele; wywołanie dłuższe niż 3 s działa dalej w tle jako zadanie job-N, a wynik zwraca Jobs.
- Przed użyciem każdego programu z polecenia należy odczytać jego kartę narzędziem {describe}.
- Wynik zawiera kod wyjścia, czas, stdout i stderr skrócone do granicy wyniku oraz wykaz pobranych plików; pełne wyjście leży w plikach output-stdout.txt i output-stderr.txt w `results_dir`.
- Polecenie z programem spoza przydziału profilu, brak pliku z `files` albo ścieżka chroniona w `files` lub `results_dir` kończy wywołanie komunikatem błędu bez uruchomienia polecenia.

NIE należy używać do zwykłych poleceń systemu sesji (ls, git, edycja plików); służy do tego `Bash`. NIE należy wysyłać programów spoza przydziału profilu; narzędzie je odrzuca.

Przykład: command „ffmpeg9 -i "$INPUT_DIR/film.mov" -c:v libsvtav1 film.mkv”, files [„/ścieżka/film.mov”]."""

READ_ONLY = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}
RUN_ANNOTATIONS = {"readOnlyHint": False, "destructiveHint": True, "idempotentHint": False, "openWorldHint": True}
RUN_OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "type": {"type": "string", "enum": ["success", "timeout", "blocked", "error"]},
        "message": {"type": "string"},
        "exitCode": {"type": ["integer", "null"]},
        "durationMs": {"type": "integer"},
        "bytes": {"type": "integer"},
        "truncated": {"type": "boolean"},
        "stdoutPath": {"type": ["string", "null"]},
        "stderrPath": {"type": ["string", "null"]},
        "resultsDir": {"type": ["string", "null"]},
        "files": {"type": "array", "items": {"type": "string"}},
        "job": {"type": ["string", "null"]},
    },
    "required": ["type", "message", "durationMs", "truncated"],
}


#: Słownik opisuje pola wejścia narzędzia ProgramsRun.
RUN_INPUT_PROPERTIES = {
    "command": {"type": "string", "minLength": 1, "maxLength": 20000,
                "description": "Polecenie bash wykonywane w $OUTPUT_DIR; pliki wejściowe leżą w $INPUT_DIR. Domyślnie brak (wymagany).",
                "examples": ["ffmpeg9 -i \"$INPUT_DIR/film.mov\" -c:v libsvtav1 film.mkv"]},
    "files": {"type": "array", "maxItems": 100, "items": {"type": "string", "minLength": 1},
              "description": "Pliki lub katalogi wysyłane do $INPUT_DIR. Domyślnie brak plików."},
    "results_dir": {"type": "string", "maxLength": 4096,
                    "description": "Katalog, do którego wraca zawartość $OUTPUT_DIR. Domyślnie nexus-results/<nazwa job> w katalogu roboczym."},
    "timeout_s": {"type": "integer", "minimum": 10, "maximum": 86400, "default": 3600,
                  "description": "Timeout polecenia w sekundach. Domyślnie 3600."},
    "keep_job": {"type": "boolean", "default": False,
                 "description": "Zostawia katalog zadania na hoście programów po pobraniu wyników. Domyślnie false."},
}

#: Słownik opisuje pola wejścia narzędzi kategorii `Programs<Kategoria>`.
CATEGORY_INPUT_PROPERTIES = {
    "query": {"type": "string", "minLength": 2, "maxLength": 200,
              "description": "Słowa kluczowe zawężające wykaz do programów tej kategorii. Domyślnie brak; "
                             "wtedy narzędzie zwraca wszystkie programy kategorii."},
    "subcategory": {"type": "string", "maxLength": 120,
                    "description": "Podkategoria (klucz albo nazwa Danaco<Kategoria><Podkategoria>); zwraca jej programy. "
                                   "Domyślnie brak; kategoria z podziałem zwraca wtedy wykaz podkategorii."},
}

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
