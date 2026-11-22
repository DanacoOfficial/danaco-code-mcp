<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Plugin files — Pliki

Praca na plikach projektu: Read czyta treść i jej fragmenty, Stat podaje metadane, Write zapisuje całą treść, Edit zmienia fragment, NotebookEdit komórki notatnika, a Delete usuwa do kosza sesji. Każda zmiana ma alarm przed naruszeniem treści poza celem, samoczynne wycofanie po nowym błędzie składni i cofanie narzędziem Undo.

| | |
|---|---|
| **Nazwa** | `files` |
| **Wersja** | 1.1.0 |
| **Zakres** | program `files` |
| **Programy** | `files` |
| **Licencja** | `LICENSE` |

## Dobór narzędzia

| Zadanie | Narzędzie |
|---|---|
| odczyt treści znanego pliku, zakresu wierszy, symbolu albo sekcji | Read |
| metadane ścieżek bez czytania treści: istnienie, rozmiar, skrót, stan git | Stat |
| nowy plik albo wymiana całej treści pliku | Write |
| zmiana fragmentu istniejącego pliku, także w wielu plikach | Edit |
| zmiana komórek notatnika .ipynb | NotebookEdit |
| usunięcie pliku albo katalogu do kosza sesji i przywrócenie z kosza | Delete |
| cofnięcie zapisu, edycji albo usunięcia | Undo |
| plik o nieznanej ścieżce albo miejsce w treści | SearchFile, SearchContent |

## Zasady wspólne

1. Każde wywołanie działa w tle: potwierdzenie work-N wraca od razu, a wynik przychodzi zdarzeniem; żadne narzędzie nie ma parametru oczekiwania.
2. Do kontekstu trafia najwyżej 1000 znaków wyniku (parametr max_chars); pełny wynik leży w $DANACO_SESSION/native/results/work-N.txt.
3. Zmiana wielu plików i usunięcie przebiegają w dwóch krokach: podgląd zwraca plan, a wykonanie wymaga identyfikatora planu.
4. Zapis, który usunąłby elementy pliku (funkcje, klucze, sekcje), jest wstrzymywany alarmem do jawnego potwierdzenia parametrem intended.
5. Każda operacja zapisu ma migawkę: cofa ją Undo, a pozycje usunięte leżą w koszu sesji.

## Narzędzia

| Narzędzie | Program | Polecenia | Opis krótki |
|---|---|---|---|
| `Delete` | `files` | `plan`, `apply`, `restore`, `list` | Usuwa pliki i katalogi do kosza sesji w dwóch krokach: podgląd z wykazem pozycji i odwołań pozostających w innych plikach, potem wykonanie; pokazuje też kosz i przywraca z niego pozycje. Użyj zamiast rm w terminalu, gdy plik albo katalog ma zniknąć z możliwością przywrócenia; fragment treści pliku usuwa Edit, a zmianę treści cofa Undo. |
| `Edit` | `files` | `edit`, `plan`, `apply` | Zmienia fragment istniejącego pliku: zamienia tekst dopasowany odpornie na różnice wcięć, zastępuje zakres wierszy, wstawia przy kotwicy albo zmienia funkcję, klucz lub sekcję; zmiana wielu plików i usunięcie elementu mają podgląd. Użyj do poprawek w pliku; całość zapisuje Write, notatnik NotebookEdit, a nazwę symbolu z odwołaniami CodeRename. |
| `NotebookEdit` | `files` | `read`, `replace`, `insert`, `delete`, `move`, `copy`, `clear_outputs`, `normalize`, `export`, `ops`, `apply` | Czyta i zmienia notatnik Jupyter na poziomie komórek: zarys, źródła, zamiana treści, wstawienie, usunięcie, przeniesienie, kopia, czyszczenie wyjść, eksport do skryptu albo Markdown. Użyj do zmian pliku .ipynb zamiast Edit i Write, bo nietknięte komórki wracają znak w znak; zmiany wielu komórek i usunięcia mają podgląd, a operacje cofa Undo. |
| `Read` | `files` | — | Czyta plik tekstowy, obraz, PDF albo notatnik i zwraca treść z numerami wierszy i skrótem sha256; zakres wskazują wiersze, symbol kodu, sekcja Markdown, klucz konfiguracji albo komórka, także w wielu plikach. Użyj do odczytu znanego pliku i przed jego zmianą; nieznaną ścieżkę znajdzie SearchFile, miejsce w treści SearchContent, a metadane Stat. |
| `Stat` | `files` | — | Zwraca metadane wielu ścieżek jednym wywołaniem: istnienie, typ, rozmiar, czas zmiany, prawa, skrót sha256, liczbę wierszy i stan git, bez czytania treści do kontekstu. Użyj, aby sprawdzić, czy plik istnieje i jak jest duży przed odczytem albo czy zmienił się od ostatniego odczytu. |
| `Write` | `files` | `write`, `plan`, `apply` | Zapisuje całą treść pliku: tworzy nowy, nadpisuje istniejący, dopisuje na początku albo końcu, zastępuje wartość klucza, sekcję albo symbol, a wsad plików jedną transakcją, zmianę istniejących po podglądzie z planem. Użyj do nowych plików i wymiany całej treści; fragment zmienia Edit. Usunięcie elementów pliku wstrzymuje alarm; operacje cofa Undo. |

Każde narzędzie ma katalog `tools/<Narzędzie>/` z plikami `tool.json`, `schema.json` i `SKILL.md`.

## Zmienne środowiska

| Zmienna | Domyślnie | Znaczenie | Źródło |
|---|---|---|---|
| `DANACO_TOOLS_FILES_DELETE_MAX_BYTES` | 1073741824 | najwyższy łączny rozmiar planu w bajtach | `files/delete/README.md` |
| `DANACO_TOOLS_FILES_DELETE_MAX_ENTRIES` | 5000 | najwyższa liczba plików w jednym planie | `files/delete/README.md` |
| `DANACO_TOOLS_FILES_DELETE_REFERENCE_TARGETS` | 20 | liczba pozycji objętych kontrolą odwołań: pozycje planu, a po nich pliki modułów z wnętrza usuwanych katalogów | `files/delete/README.md` |
| `DANACO_TOOLS_FILES_DELETE_REFERENCES` | włączona | `0` wyłącza kontrolę odwołań | `files/delete/README.md` |
| `DANACO_TOOLS_FILES_DELETE_ROOTS` | bez ograniczenia | katalogi, w których usuwanie jest dozwolone (rozdzielone dwukropkiem) | `files/delete/README.md` |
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
| `DANACO_TOOLS_FILES_WRITE_DIAGNOSTICS_TIMEOUT_S` | 5 | ile sekund kontrola po zapisie czeka na diagnostykę serwera języka (usługa `lsp`); ciszę serwera ustawia `DANACO_TOOLS_LSP_DIAGNOSTICS_QUIET_MS` | `files/write/README.md` |
| `DANACO_TOOLS_FILES_WRITE_DIFF_LINES` | 6 | liczba wierszy różnicy w wyniku | `files/write/README.md` |
| `DANACO_TOOLS_FILES_WRITE_MASS_ELEMENTS` | 3 | liczba elementów, powyżej której `replace_all` jednym krokiem bez celu wymaga potwierdzenia elementów w `intended` albo planu | `files/write/README.md` |
| `DANACO_TOOLS_FILES_WRITE_MASS_MAX_FILES` | 500 | największa liczba plików planu | `files/write/README.md` |
| `DANACO_TOOLS_FILES_WRITE_MAX_BYTES` | 8388608 | największy plik dopuszczony do zmiany | `files/write/README.md` |
| `DANACO_TOOLS_FILES_WRITE_MAX_EDITS` | 200 | największa liczba pozycji `edits` | `files/write/README.md` |
| `DANACO_TOOLS_FILES_WRITE_PYTHON_IDLE_S` | 300 | czas bezczynności, po którym proces kontroli składni Pythona jest zatrzymywany | `files/write/README.md` |
| `DANACO_TOOLS_FILES_WRITE_PYTHON_SERVICE` | 1 | `0` wyłącza trwały proces kontroli składni Pythona; kontrola startuje wtedy interpreter przy każdej zmianie | `files/write/README.md` |
| `DANACO_TOOLS_FILES_WRITE_REQUIRE_READ` | 1 | wymóg odczytu pliku w sesji przed zmianą (działa z usługą `reads`); obejmuje `NotebookEdit` oraz polecenia `write`, `plan` i `apply` narzędzia `Write` i polecenia `edit`, `plan` i `apply` narzędzia `Edit` | `files/write/README.md` |
| `DANACO_TOOLS_FILES_WRITE_SCOPE` | brak ograniczenia | korzenie zapisu rozdzielone dwukropkiem; zapis poza nimi trafia do `context.permission` z polem `outside_scope=true` i wymaga odpowiedzi `allow` | `files/write/README.md` |
| `DANACO_TOOLS_FILES_WRITE_SCOPE_MODE` | pytanie o zgodę | `deny`: zapis poza korzeniami `SCOPE` jest odrzucany (`ERR outside_scope`) bez pytania o zgodę, o ile wywołanie nie ma roli Operatora; każda inna wartość zostawia decyzję bramce zgody | `files/write/README.md` |
| `DANACO_TOOLS_FILES_WRITE_VALIDATE` | off | najniższy poziom kontroli po zapisie (`off`, `warn`, `reject`); niższa wartość parametru `validate` jest podnoszona | `files/write/README.md` |

Plik generowany poleceniem `bun core/scripts/plugins.ts`; zmiany wprowadza się w `plugin.source.json`, `tool.json` i `SKILL.md`.
