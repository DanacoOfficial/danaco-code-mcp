<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Plugin programs — Katalog programów

Rodzina narzędzi do pracy z katalogiem programów zainstalowanych na serwerze programów: ProgramsCatalog i 16 narzędzi kategorii pokazują, jakie programy są dostępne, ProgramsDescribe zwraca kartę i instrukcję wybranego programu, a ProgramsRun uruchamia go na plikach i zwraca wyniki. Dobór: nieznana dziedzina to ProgramsCatalog, znana dziedzina to narzędzie kategorii (także ze słowami kluczowymi), znana nazwa to ProgramsDescribe przed pierwszym użyciem i ProgramsRun do wykonania; wszystkie wywołania działają w tle, a wykazy obejmują programy przydziału profilu.

| | |
|---|---|
| **Nazwa** | `programs` |
| **Wersja** | 1.1.0 |
| **Zakres** | rodzina `Programs` |
| **Programy** | `programs` |
| **Licencja** | `LICENSE` |

## Dobór narzędzia

| Zadanie | Narzędzie |
|---|---|
| program według opisu zadania, gdy nazwa i dziedzina są nieznane | SearchPrograms |
| przegląd wszystkich kategorii i podkategorii katalogu | ProgramsCatalog |
| wykaz programów jednej dziedziny | narzędzie kategorii: Programs3d, ProgramsAi, ProgramsAudio, ProgramsCode, ProgramsData, ProgramsDevops, ProgramsDiagnostics, ProgramsDocuments, ProgramsGraphics, ProgramsImages, ProgramsMobile, ProgramsOwn, ProgramsSecurity, ProgramsTests, ProgramsVideo, ProgramsWeb |
| karta i skill programu przed pierwszym użyciem | ProgramsDescribe |
| uruchomienie programu katalogu na plikach, także długie i ciężkie | ProgramsRun |
| zwykłe polecenie systemu sesji albo git | Bash |

## Zasady wspólne

1. Każde wywołanie działa w tle: potwierdzenie work-N wraca od razu, a wynik przychodzi zdarzeniem; żadne narzędzie nie ma parametru oczekiwania.
2. Do kontekstu trafia najwyżej 1000 znaków wyniku (parametr max_chars); pełny wynik leży w $DANACO_SESSION/native/results/work-N.txt.
3. Kolejność pracy: SearchPrograms albo wykaz kategorii, ProgramsDescribe, ProgramsRun; uruchomienie programu bez odczytanej karty jest odrzucane.
4. ProgramsRun przenosi pliki utworzone przez polecenie do katalogu wyników i zwraca ich wykaz.

## Narzędzia

| Narzędzie | Program | Polecenia | Opis krótki |
|---|---|---|---|
| `Programs3d` | `programs` | — | Wykaz programów do grafiki 3D: sceny i rendery w Blenderze, odtwarzanie modeli ze zdjęć, parametryczny CAD we FreeCAD i OpenSCAD oraz modele do stron internetowych i druku. Użyj, gdy zadanie wymaga sceny, renderu, bryły albo modelu 3D; montaż i kodowanie filmu z renderu są w ProgramsVideo. |
| `ProgramsAi` | `programs` | — | Wykaz programów z modelami AI działającymi lokalnie: modele językowe Bielik, PLLuM i llama.cpp, generowanie, edycja i opisywanie obrazów oraz budowa agentów i serwerów MCP. Użyj, gdy potrzebny jest model lokalny albo dane nie mogą opuścić serwera; mowa i muzyka są w ProgramsAudio, a retusz zdjęć w ProgramsImages. |
| `ProgramsAudio` | `programs` | — | Wykaz programów do dźwięku: synteza mowy po polsku, rozpoznawanie mowy, generowanie muzyki, odszumianie, normalizacja głośności, konwersja kodeków, analiza nagrań oraz instrumenty i nuty. Użyj, gdy zadanie dotyczy nagrania, lektora, transkrypcji albo muzyki; montaż filmu z dźwiękiem jest w ProgramsVideo. |
| `ProgramsCatalog` | `programs` | — | Przegląda katalog programów zainstalowanych na serwerze programów: zwraca kategorie z liczbą programów, podkategorie wskazanej kategorii albo programy podkategorii, po jednym wierszu z opisem. Użyj, gdy nie wiadomo, w jakiej dziedzinie szukać, i przed uznaniem, że programu do zadania nie ma; program według opisu zadania znajduje SearchPrograms. |
| `ProgramsCode` | `programs` | — | Wykaz programów do programowania: kompilatory i środowiska języków Python, JavaScript, TypeScript, Go, Rust, Java, C, C++, Ruby i PHP, budowanie i pakowanie, lintery, formatery, git, wyszukiwanie w kodzie i debugery. Użyj, by zbudować, sprawdzić, sformatować albo zdebugować kod; testy są w ProgramsTests, a skanery podatności w ProgramsSecurity. |
| `ProgramsData` | `programs` | — | Wykaz programów do danych: przetwarzanie tekstu w potokach, JSON, YAML i CSV, PostgreSQL z kopiami i diagnostyką, pozostałe bazy i wyszukiwarki, analiza i raporty, dane geograficzne oraz pobieranie danych ze stron. Użyj, gdy zadanie dotyczy zapytania, konwersji albo analizy danych; wdrożenie i utrzymanie usług jest w ProgramsDevops. |
| `ProgramsDescribe` | `programs` | — | Zwraca kartę programu katalogu i jego skill: wersję, ścieżkę, wywołanie przykładowe, pułapki, spis sekcji i treść instrukcji, w całości albo we fragmencie. Użyj przed pierwszym użyciem programu w sesji, bo odczyt karty warunkuje jego uruchomienie, oraz przy sprawdzaniu opcji i pułapek. Wymaga dokładnej nazwy z SearchPrograms albo wykazu kategorii. |
| `ProgramsDevops` | `programs` | — | Wykaz programów do pracy na serwerach: kontenery i infrastruktura jako kod, transfer plików, zdalny dostęp, poczta, serwery aplikacji, kolejki i obserwowalność, operacje na plikach, archiwa i procesy systemu. Użyj przy wdrożeniu, utrzymaniu usługi albo plikach na serwerze; ustalanie przyczyny awarii i spowolnień jest w ProgramsDiagnostics. |
| `ProgramsDiagnostics` | `programs` | — | Wykaz programów do diagnozy serwera: obciążenie procesora, pamięci i procesów, śledzenie jądra i wywołań systemowych, dyski i sprzęt, sieć oraz dzienniki i stan usług. Użyj, gdy serwer działa wolno albo wadliwie i trzeba ustalić przyczynę; zmiany w usługach i wdrożenia są w ProgramsDevops. |
| `ProgramsDocuments` | `programs` | — | Wykaz programów do dokumentów i języka polskiego: obróbka i podpis PDF, rozpoznawanie tekstu ze skanów, skład w Typst i LaTeX, konwersja dokumentów biurowych, e-booki i XML, teksty marketingowe, korekta, tłumaczenie i analiza polszczyzny. Użyj, gdy zadanie dotyczy dokumentu albo tekstu; grafika do publikacji jest w ProgramsGraphics. |
| `ProgramsGraphics` | `programs` | — | Wykaz programów do grafiki: diagramy z tekstu, edytory wektorowe i rastrowe, skład do druku, wektoryzacja bitmap, tworzenie i użycie krojów pisma, kolor, kontrast i profile ICC, ikony, favicony, kody QR i kreskowe oraz zdjęcia stockowe. Użyj, gdy powstaje albo zmienia się projekt graficzny; obróbka i optymalizacja zdjęć są w ProgramsImages. |
| `ProgramsImages` | `programs` | — | Wykaz programów do zdjęć: skalowanie, konwersja i wywoływanie RAW, usuwanie tła i retusz modelami, kodowanie do AVIF, WebP i JPEG XL, zmniejszanie plików, metadane EXIF i ocena jakości. Użyj, gdy trzeba przetworzyć albo zoptymalizować gotowe zdjęcia; projektowanie grafiki jest w ProgramsGraphics, a generowanie obrazów z opisu w ProgramsAi. |
| `ProgramsMobile` | `programs` | — | Wykaz programów do aplikacji mobilnych na Androida i iOS: budowa we Flutterze, Capacitorze, .NET MAUI i Expo, pakiety APK i AAB, podpis, emulator Androida oraz aplikacje PWA dla sklepu. Użyj, gdy trzeba zbudować, podpisać, sprawdzić albo opublikować aplikację mobilną; maszyny do jej uruchomienia podaje VmCatalog. |
| `ProgramsOwn` | `programs` | — | Wykaz programów własnych oraz polskich interfejsów urzędowych i publicznych: odpis z KRS, wykaz podatników VAT, e-faktury KSeF, kursy walut NBP, wyszukiwanie ikon i zasobów serwera oraz kontrola opisów katalogu programów. Użyj, gdy zadanie wymaga danych z polskiego rejestru urzędowego albo zasobu własnego serwera. |
| `ProgramsRun` | `programs` | — | Wykonuje polecenie bash z programami katalogu na serwerze programów: udostępnia pliki wejściowe, nowe pliki przenosi do katalogu wyników i zwraca kod wyjścia, czas, wykaz plików i wyjście. Użyj do pracy programem katalogu na plikach, także ciężkiej (render, kodowanie, OCR, modele) i z innego serwera; polecenia systemu sesji i git wykonuje Bash. |
| `ProgramsSecurity` | `programs` | — | Wykaz programów do bezpieczeństwa: analiza kodu, sekretów i zależności, audyt infrastruktury, stron i ruchu sieciowego, szyfrowanie i podpisy oraz analiza plików binarnych bez uruchamiania. Użyj, gdy trzeba wykryć podatność, wyciek sekretu albo błąd konfiguracji lub zaszyfrować plik; zwykłe lintery jakości kodu są w ProgramsCode. |
| `ProgramsTests` | `programs` | — | Wykaz programów do testowania: testy jednostkowe i pomiar pokrycia, testy mutacyjne i fuzzing, testy API i obciążenia, testy interfejsu w przeglądarce i aplikacjach oraz kontrola jakości stron, dostępności i wyglądu. Użyj, gdy trzeba napisać, uruchomić albo ocenić testy; skanery podatności są w ProgramsSecurity, a budowa strony w ProgramsWeb. |
| `ProgramsVideo` | `programs` | — | Wykaz programów do wideo: FFmpeg i kontenery, kodowanie AV1 z pomiarem jakości, strumienie DASH i HLS, montaż i automatyczna obróbka filmów, animacje renderowane z kodu oraz generowanie wideo i mówiące awatary. Użyj, gdy zadanie dotyczy pliku filmowego albo animacji; sama ścieżka dźwiękowa jest w ProgramsAudio, a sceny 3D w Programs3d. |
| `ProgramsWeb` | `programs` | — | Wykaz programów do stron i aplikacji WWW: SEO i treść, przeglądarki bez okna i kontrola stron, witryny statyczne i systemy CMS, frameworki serwerowe oraz frontend i komponenty interfejsu. Użyj, gdy trzeba zbudować, sprawdzić albo zmierzyć stronę; testy przeglądarkowe są w ProgramsTests, a treść jednej strony pobiera Fetch. |

Każde narzędzie ma katalog `tools/<Narzędzie>/` z plikami `tool.json`, `schema.json` i `SKILL.md`.

## Zmienne środowiska

| Zmienna | Domyślnie | Znaczenie | Źródło |
|---|---|---|---|
| `DANACO_ASSIGNMENT` | cały katalog | plik przydziału programów profilu | `programs/README.md` |
| `DANACO_CATALOG` | /danaco-nexus/danaco-programs/catalog; zdalnie $DANACO_SESSION/native/programs/catalog | katalog programów | `programs/README.md` |
| `DANACO_EXCHANGE_DIR` | /danaco-nexus/danaco-cache/system/programs-jobs | katalog wymiany zadań zdalnych (ścieżka serwera wspólna z MCP, uzasadnienie w `PROGRAM.md`) | `programs/README.md` |
| `DANACO_NEXUS_HOST` | danaco-nexus | serwer programów | `programs/README.md` |
| `DANACO_PROGRAMS_MODE` | według nazwy hosta | `local` albo `remote` | `programs/README.md` |
| `DANACO_TOOLS_CORE_WORK_POOL_LIMIT_PROGRAMS` | 16 (WORK_POOL_LIMIT) | limit rdzenia dla puli `programs` (uruchomienia działające i czekające w kolejce) | `programs/README.md` |
| `DANACO_TOOLS_PROGRAMS_CARD_GATE` | block | kontrola kart: `block`, `warn`, `off` | `programs/README.md` |
| `DANACO_TOOLS_PROGRAMS_LINE_CHARS` | 90 | długość opisu w wierszu wykazu | `programs/README.md` |
| `DANACO_TOOLS_PROGRAMS_NEXUS_CATALOG` | /danaco-nexus/danaco-programs/catalog | katalog źródłowy kopii zdalnej | `programs/README.md` |
| `DANACO_TOOLS_PROGRAMS_RUN_LOGIN` | 1 | `0` wyłącza powłokę logowania (`bash -c`) | `programs/README.md` |
| `DANACO_TOOLS_PROGRAMS_RUN_MAX_CPU_S` | 0 | limit Operatora pamięci wirtualnej (MB) i czasu CPU procesu (s) jednego uruchomienia; 0 oznacza brak limitu | `programs/README.md` |
| `DANACO_TOOLS_PROGRAMS_RUN_MAX_MEM_MB` | 0 | limit Operatora pamięci wirtualnej (MB) i czasu CPU procesu (s) jednego uruchomienia; 0 oznacza brak limitu | `programs/README.md` |
| `DANACO_TOOLS_PROGRAMS_RUN_NICE` | 0 | najmniejsze obniżenie priorytetu uruchomień (0–19) | `programs/README.md` |
| `DANACO_TOOLS_PROGRAMS_RUN_PARALLEL` | 1 | liczba równoległych uruchomień | `programs/README.md` |
| `DANACO_TOOLS_PROGRAMS_SUBCATEGORIES_FILE` | data/subcategories.json | plik podkategorii | `programs/README.md` |
| `DANACO_TOOLS_PROGRAMS_SYNC_INTERVAL_S` | 600 | odstęp odświeżeń kopii i ponowienia po błędzie | `programs/README.md` |
| `DANACO_TOOLS_PROGRAMS_SYNC_RETRY_S` | 180 | odstęp odświeżeń kopii i ponowienia po błędzie | `programs/README.md` |

Plik generowany poleceniem `bun core/scripts/plugins.ts`; zmiany wprowadza się w `plugin.source.json`, `tool.json` i `SKILL.md`.
