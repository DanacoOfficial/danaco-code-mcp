<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Plugin search — Wyszukiwanie

Wyszukiwanie dobierane według przedmiotu pytania: SearchFile znajduje pliki po nazwie, SearchContent tekst w treści plików, SearchCode definicje symboli kodu, SearchPrograms programy katalogu, a SearchWeb informacje w sieci. Narzędzia niczego nie zmieniają w plikach; SearchWeb wykonuje żądanie sieciowe.

| | |
|---|---|
| **Nazwa** | `search` |
| **Wersja** | 1.1.0 |
| **Zakres** | rodzina `Search` |
| **Programy** | `files`, `lsp`, `programs`, `web` |
| **Licencja** | `LICENSE` |

## Dobór narzędzia

| Zadanie | Narzędzie |
|---|---|
| plik albo katalog po nazwie, wzorcu glob albo zapytaniu rozmytym; układ katalogu | SearchFile |
| wystąpienia tekstu albo wyrażenia regularnego w treści plików | SearchContent |
| definicja funkcji, klasy, metody albo typu po nazwie | SearchCode |
| program katalogu programów według słów zadania | SearchPrograms |
| informacje w sieci, gdy adres strony nie jest znany | SearchWeb |
| treść znanego pliku albo strony o znanym adresie | Read, Fetch |

## Zasady wspólne

1. Każde wywołanie działa w tle: potwierdzenie work-N wraca od razu, a wynik przychodzi zdarzeniem; żadne narzędzie nie ma parametru oczekiwania.
2. Do kontekstu trafia najwyżej 1000 znaków wyniku (parametr max_chars); pełny wynik leży w $DANACO_SESSION/native/results/work-N.txt.
3. W SearchFile i SearchContent wynik ponad limit jest stronicowany; dalszą część zwraca cursor podany w pierwszym wierszu wyniku.
4. SearchFile i SearchContent pomijają ścieżki chronione i podają ich liczbę.

## Narzędzia

| Narzędzie | Program | Polecenia | Opis krótki |
|---|---|---|---|
| `SearchCode` | `lsp` | — | Wyszukuje definicje symboli kodu po nazwie albo jej fragmencie (funkcje, klasy, metody, typy, zmienne, stałe) i zwraca rodzaj, nazwę oraz plik z wierszem, na żądanie z sygnaturą i liczbą odwołań. Użyj, gdy pytanie brzmi „gdzie jest zdefiniowane”; tekst znajduje SearchContent, pliki po nazwie SearchFile, a odwołania i typy z serwera języka Lsp. |
| `SearchContent` | `files` | — | Przeszukuje treść plików wyrażeniem regularnym albo tekstem dosłownym i zwraca pliki z trafieniami, wiersze z kontekstem albo liczniki; zawęża trafienia do kodu, komentarzy albo napisów i podaje obejmującą funkcję. Użyj do szukania tekstu w wielu plikach; pliki po nazwie znajduje SearchFile, a definicję symbolu SearchCode. |
| `SearchFile` | `files` | — | Wyszukuje pliki i katalogi po nazwie, wzorcem glob albo zapytaniem rozmytym, z filtrem czasu i typu, i zwraca ścieżki, drzewo, liczniki albo rozmiary katalogów. Użyj, gdy nie znasz ścieżki pliku albo chcesz poznać układ katalogu; treść plików przeszukuje SearchContent, definicje funkcji i klas SearchCode, a metadane znanych ścieżek podaje Stat. |
| `SearchPrograms` | `programs` | — | Wyszukuje programy i skille katalogu programów według słów kluczowych zadania po polsku albo angielsku i zwraca nazwy z kategorią i jednowierszowym przeznaczeniem. Użyj, gdy zadanie wymaga programu spoza narzędzi sesji o nieznanej nazwie; wykaz kategorii zwraca ProgramsCatalog, kartę programu ProgramsDescribe, a uruchomienie wykonuje ProgramsRun. |
| `SearchWeb` | `web` | — | Wyszukuje informacje w sieci i zwraca listę wyników: tytuł, adres i fragment, na żądanie z treścią pierwszych stron. Użyj, gdy potrzebne są aktualne informacje spoza repozytorium, a adres strony nie jest znany; stronę o znanym adresie pobiera Fetch, pliki projektu przeszukują SearchFile i SearchContent, a programy katalogu SearchPrograms. |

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
| `DANACO_TOOLS_FILES_PROGRAM_TIMEOUT_S` | 30 | limit czasu `pdfinfo`, `pdftotext`, `pdftoppm`, `git status` | `files/README.md` |
| `DANACO_TOOLS_FILES_READ_IMAGE_MAX_BYTES` | 5000000 | największy obraz dołączany jako podgląd | `files/README.md` |
| `DANACO_TOOLS_FILES_READ_LINE_MAX` | 2000 | największa długość wiersza w wyniku (minimum 20) | `files/README.md` |
| `DANACO_TOOLS_FILES_READ_MAX_BYTES` | 10000000 | największy plik czytany bez selektora | `files/README.md` |
| `DANACO_TOOLS_FILES_READ_MAX_LINES` | 2000 | domyślna wartość `limit` | `files/README.md` |
| `DANACO_TOOLS_FILES_READ_PDF_DPI` | 100 | rozdzielczość obrazów stron | `files/README.md` |
| `DANACO_TOOLS_FILES_READ_PDF_IMAGE_PAGES` | 3 | strony PDF jako obrazy na odczyt | `files/README.md` |
| `DANACO_TOOLS_FILES_READ_PDF_MAX_PAGES` | 20 | strony PDF na odczyt | `files/README.md` |
| `DANACO_TOOLS_FILES_READ_SELECT_MAX_BYTES` | 200000000 | największy plik czytany z selektorem zakresu; większy jest odrzucany (`ERR too_large`) przed wczytaniem | `files/README.md` |
| `DANACO_TOOLS_FILES_SEARCH_ADAPTIVE_THRESHOLD` | 50 | liczba trafień, od której wynik `content` dostaje liczniki | `files/README.md` |
| `DANACO_TOOLS_FILES_SEARCH_MAX_ENTRIES` | 200000 | limit przeglądanych wpisów drzewa | `files/README.md` |
| `DANACO_TOOLS_FILES_SEARCH_MAX_FILESIZE` | 5M | największy przeszukiwany plik (`rg --max-filesize`) | `files/README.md` |
| `DANACO_TOOLS_FILES_SEARCH_MAX_ROWS` | 50000 | liczba wierszy treści, po której proces `rg` jest przerywany; pierwszy wiersz wyniku dostaje notę „przerwano po limicie wierszy treści (liczniki częściowe)”, a `data.cut_short` wartość `true` | `files/README.md` |
| `DANACO_TOOLS_FILES_SEARCH_STRUCTURE_MAX_BYTES` | 1000000 | największy plik analizowany dla `scope` i `enclosing` | `files/README.md` |
| `DANACO_TOOLS_FILES_SEARCH_TIMEOUT_S` | 30 | limit czasu `rg` i `git ls-files` | `files/README.md` |
| `DANACO_TOOLS_FILES_STAT_MAX_PATHS` | 200 | największa liczba ścieżek po rozwinięciu wzorców | `files/README.md` |
| `DANACO_TOOLS_LSP_DIAGNOSTICS_QUIET_MS` | 1500 | cisza serwera bez prac w toku (ms, co najmniej 50), po której obowiązuje ostatnia publikacja diagnostyki dokumentu; skraca czas kontroli po zapisie `Edit`, `Write` i `NotebookEdit` dla szybkich serwerów języka | `lsp/README.md` |
| `DANACO_TOOLS_LSP_FILE_BYTES_MAX` | 1048576 | limit rozmiaru pliku | `lsp/README.md` |
| `DANACO_TOOLS_LSP_IDLE_S` | 600 | wygaszenie serwera po bezczynności | `lsp/README.md` |
| `DANACO_TOOLS_LSP_INDEX_MAX_FILES` | 20000 | limit plików indeksu | `lsp/README.md` |
| `DANACO_TOOLS_LSP_MAX_SERVERS` | 4 | limit serwerów w puli | `lsp/README.md` |
| `DANACO_TOOLS_LSP_RETRY_S` | 300 | czas bez ponownych prób po nieudanym uruchomieniu serwera | `lsp/README.md` |
| `DANACO_TOOLS_LSP_SERVERS` | all | `off` albo lista dozwolonych serwerów lub języków | `lsp/README.md` |
| `DANACO_TOOLS_LSP_TIMEOUT_MAX_S` | 120 | górna granica `timeout_s` | `lsp/README.md` |
| `DANACO_TOOLS_LSP_TIMEOUT_S` | 20 | domyślny limit pracy serwera | `lsp/README.md` |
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
| `DANACO_TOOLS_WEB_ALLOWED_HOSTS` | pusta | lista hostów dozwolonych (z poddomenami); niepusta blokuje pozostałe | `web/README.md` |
| `DANACO_TOOLS_WEB_BLOCKED_HOSTS` | puste | hosty i sieci (`adres/prefiks`) zablokowane | `web/README.md` |
| `DANACO_TOOLS_WEB_FETCH_BATCH_MAX` | 10 | adresy w wywołaniu i pobrania równoległe | `web/README.md` |
| `DANACO_TOOLS_WEB_FETCH_BATCH_WORKERS` | 4 | adresy w wywołaniu i pobrania równoległe | `web/README.md` |
| `DANACO_TOOLS_WEB_FETCH_CACHE_MAX_BYTES` | 67108864 | termin ważności i rozmiar pamięci podręcznej pobrań | `web/README.md` |
| `DANACO_TOOLS_WEB_FETCH_CACHE_TTL_S` | 900 | termin ważności i rozmiar pamięci podręcznej pobrań | `web/README.md` |
| `DANACO_TOOLS_WEB_FETCH_MAX_BYTES` | 2097152 | największa pobierana treść po dekompresji | `web/README.md` |
| `DANACO_TOOLS_WEB_FETCH_MAX_REDIRECTS` | 5 | ponowienia i przekierowania | `web/README.md` |
| `DANACO_TOOLS_WEB_FETCH_RETRIES` | 1 | ponowienia i przekierowania | `web/README.md` |
| `DANACO_TOOLS_WEB_FETCH_TIMEOUT_S` | 30 | limit czasu pobrania | `web/README.md` |
| `DANACO_TOOLS_WEB_FETCH_USER_AGENT` | Danaco Code CLI | nazwa klienta i dodatkowy certyfikat CA | `web/README.md` |
| `DANACO_TOOLS_WEB_HOSTS_DENIED` | puste | hosty i sieci (`adres/prefiks`) zablokowane | `web/README.md` |
| `DANACO_TOOLS_WEB_LOCAL_ALLOWED` | wyłączona | zgoda na adresy lokalne i prywatne | `web/README.md` |
| `DANACO_TOOLS_WEB_MAX_RESPONSE_BYTES` | 2097152 | największa pobierana treść po dekompresji | `web/README.md` |
| `DANACO_TOOLS_WEB_QUERY_LIMIT` | 5 | akapity wybierane przez `query` | `web/README.md` |
| `DANACO_TOOLS_WEB_SEARCH_CACHE_TTL_S` | 900 | termin ważności wyników wyszukiwania w sesji | `web/README.md` |
| `DANACO_TOOLS_WEB_SEARCH_DEFAULT_LIMIT` | 8 | liczba wyników i długość fragmentu | `web/README.md` |
| `DANACO_TOOLS_WEB_SEARCH_ENABLED` | włączone | włączenie i adres dostawcy wyszukiwania | `web/README.md` |
| `DANACO_TOOLS_WEB_SEARCH_MAX_LIMIT` | 10 | liczba wyników i długość fragmentu | `web/README.md` |
| `DANACO_TOOLS_WEB_SEARCH_MAX_SNIPPET` | 160 | liczba wyników i długość fragmentu | `web/README.md` |
| `DANACO_TOOLS_WEB_SEARCH_URL` | https://html.duckduckgo.com/html/ | włączenie i adres dostawcy wyszukiwania | `web/README.md` |
| `DANACO_TOOLS_WEB_TIMEOUT_S` | 30 | limit czasu pobrania | `web/README.md` |
| `DANACO_TOOLS_WEB_TLS_CA_FILE` | brak | nazwa klienta i dodatkowy certyfikat CA | `web/README.md` |

Plik generowany poleceniem `bun core/scripts/plugins.ts`; zmiany wprowadza się w `plugin.source.json`, `tool.json` i `SKILL.md`.
