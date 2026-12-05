<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           docs/architecture/remote-file-transfer.md -->
<!-- Responsibility:   Documents remote-file-transfer.md. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          1.0.0, 2026-12-05 -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->
# Przekazywanie plików

Przekazywanie plików przenosi pliki użytkownika między jego komputerem a maszyną wirtualną. Protokół jest zgodny z klientem w repozytorium
Code CLI (`src/programs/danaco-transfer.ts` i `src/programs/danaco-run.ts`): klient otwiera transfer, wysyła pliki wejściowe, wywołuje `ProgramsRun` z
odpowiadającymi im ścieżkami, pobiera wyniki i zamyka transfer.

## Katalog transferu

Usługa zakłada katalog na transfer (nie na użytkownika) w katalogu `transfers_dir` z konfiguracji:

```
<transfers_dir>/<id>/stage/in    pliki wejściowe użytkownika
<transfers_dir>/<id>/results     wyniki do odbioru przez klienta
<transfers_dir>/<id>/fetch       katalog tymczasowy na czas pobierania wyników z maszyny
```

Identyfikator `<id>` ma postać `tr_` i 24 losowych znaków. Katalog `stage` jest wysyłany do maszyny poleceniem `danaco-vm przeslij`, wyniki z maszyny
trafiają przez `fetch` do `results`. Ścieżki zwracane klientowi (`inputDir`, `resultsDir`) mają postać `/transfers/<id>/input` i `/transfers/<id>/results`
i nie ujawniają ścieżek dysku serwera.

## Operacje

| Operacja | Odpowiedź | Opis |
|---|---|---|
| `POST /transfers` | 201 i `{"id", "inputDir", "resultsDir", "input_dir", "results_dir"}` | otwiera transfer; limit otwartych transferów użytkownika daje 429 |
| `PUT /transfers/<id>/input/<ścieżka>` | 204 | zapisuje plik; istniejący plik jest zastępowany; pośrednie katalogi są zakładane |
| `PUT /transfers/<id>/input/<ścieżka>/` | 204 | zakłada katalog, także pusty |
| `GET /transfers/<id>/results` | 200 i `{"files": [{"path", "size"}]}` | wykaz zwykłych plików wyników; dowiązania i pliki specjalne są pomijane |
| `GET /transfers/<id>/results/<ścieżka>` | 200 | treść pliku; dowiązanie, plik specjalny i brak pliku dają 404 |
| `DELETE /transfers/<id>` | 204 | zamyka transfer i usuwa jego katalog |

Treść pliku może mieć znaną długość (`Content-Length`) albo być przesyłana fragmentami (`Transfer-Encoding: chunked`). Zapis idzie do pliku tymczasowego w tym
samym katalogu, a po poprawnym zakończeniu następuje atomowa zamiana nazwy, więc przerwane wysyłanie nie zostawia częściowego pliku.

## Kody błędów

| Kod | Przyczyna |
|---|---|
| 400 | niedozwolona ścieżka, niepoprawny nagłówek, treść krótsza od deklarowanej, brak tożsamości użytkownika |
| 401 | brak klucza usługi, zły klucz albo odrzucona tożsamość |
| 404 | nie ma transferu (także cudzego) albo pliku wyniku |
| 405 | niedozwolona metoda dla punktu |
| 409 | składnik ścieżki jest dowiązaniem albo plikiem zamiast katalogu, albo w miejscu pliku istnieje katalog |
| 413 | plik większy niż limit pliku, transfer większy niż limit transferu, za dużo pozycji w transferze, za duża treść żądania MCP |
| 429 | za dużo otwartych transferów użytkownika |
| 503, 507 | niedostępna brama (potwierdzanie tożsamości), brak miejsca na dysku |

## Ścieżki i dowiązania

Każda ścieżka względna jest dzielona na składniki przed dekodowaniem procentowym. Niedozwolone są: składnik pusty, `.`, `..`, znak zerowy, znaki sterujące,
ukośnik wsteczny, zakodowany ukośnik, nazwa zaczynająca się od `.danaco-part-`, składnik dłuższy niż 255 bajtów, ścieżka dłuższa niż 1024 bajty i
ścieżka głębsza niż 32 poziomy. Zapis i odczyt przechodzą po katalogach deskryptorami z flagą `O_NOFOLLOW`, więc dowiązanie w dowolnym składniku kończy się
odrzuceniem. Odczyt wyniku otwiera plik z flagami `O_NOFOLLOW` i `O_NONBLOCK` i sprawdza, że jest to zwykły plik.

## Limity

| Pole konfiguracji | Domyślnie | Znaczenie |
|---|---|---|
| `max_file_bytes` | 536870912 (512 MiB) | największy pojedynczy plik wejściowy |
| `max_transfer_bytes` | 2147483648 (2 GiB) | suma rozmiarów plików wejściowych transferu |
| `max_transfer_entries` | 10000 | liczba plików i katalogów wejściowych transferu |
| `max_results_bytes` | 2147483648 (2 GiB) | największy rozmiar wyników; po przekroczeniu wyniki są usuwane, a wywołanie kończy się błędem |
| `max_open_transfers_per_user` | 8 | liczba jednocześnie otwartych transferów użytkownika |
| `max_request_bytes` | 4194304 (4 MiB) | największa treść żądania MCP |

Broker maszyn stosuje własne limity przesyłania i pobierania (pola `upload_max_mb` i `results_max_mb` pul w wykazie maszyn); obowiązuje niższy z limitów.

## Usuwanie plików

- Zamknięcie transferu poleceniem `DELETE` usuwa katalog transferu razem z zawartością przed wysłaniem odpowiedzi, więc usunięcie następuje natychmiast
  (test `test_close_removes_the_transfer_directory_immediately`). Usuwanie nie podąża za dowiązaniami i odblokowuje katalogi bez uprawnień.
- Wywołanie `ProgramsRun` bez `results_dir` i bez plików tworzy transfer tymczasowy, który usługa usuwa po zakończeniu wywołania.
- Usługa nie wykonuje sprzątania po czasie: nie ma limitu ważności transferu ani zadania w tle. Identyfikatory transferów istnieją w pamięci procesu, więc
  po restarcie usługi dawne identyfikatory są nieważne, a katalogi pozostałe po poprzednim procesie są usuwane przy starcie
  (test `test_orphaned_transfer_directories_are_removed_at_start`).
- Pliki w maszynie znikają z sesją: operacja `stop` usuwa warstwę dysku i katalog wymiany sesji.
- Dziennik usługi nie zawiera nazw plików ani ich treści, a rozliczenie zużycia zapisuje tylko liczby (`docs/runbooks/remote-operations.md`).

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
