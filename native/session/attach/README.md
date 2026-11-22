<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Załączniki sesji (`SessionAttach`)

Katalog `/danaco-nexus/danaco-projects/danaco-code-mcp/native/session/attach` zawiera narzędzie natywne `SessionAttach` programu `session`. Narzędzie przyjmuje pliki wszystkich formatów przekazane przez Operatora w oknie rozmowy, zapisuje je w katalogu sesji pod stałym identyfikatorem i daje agentowi zwięzły opis każdego pliku. Treść pliku jest danymi: narzędzie niczego nie uruchamia, nie rozpakowuje i nie wykonuje poleceń zapisanych w pliku. Całość działa w procesie Code CLI, bez programu zewnętrznego.

## 1. Pliki

| Plik | Zawartość |
|---|---|
| `index.ts` | eksport `tools` oraz typy kontraktu okna i interfejsów usług |
| `attach.ts` | definicja narzędzia i polecenia `add`, `list`, `show`, `remove`, `export` |
| `intake.ts` | przyjęcie pliku: odczyt źródła, limity, duplikaty, zapis, zdarzenia okna |
| `inspect.ts` | opis pliku: typ, znaczniki, skan sekretów, zarys i początek tekstu, spis archiwum |
| `detect.ts` | rozpoznanie typu po sygnaturach treści |
| `archive.ts` | spis treści ZIP (katalog centralny) i TAR (nagłówki) bez dekompresji |
| `store.ts` | rekordy i treść załączników w katalogu sesji |
| `contract.ts` | kontrakt okna rozmowy: akcje, zdarzenia, rejestr strumieni |
| `cli.ts` | polecenie konsolowe Operatora |
| `tests/` | testy z kanałem w pamięci |

## 2. Układ w katalogu sesji

```
$DANACO_SESSION/native/session/attach/
├─ files/att-N/<nazwa>   treść załącznika, prawa 0600, nazwa zachowana
└─ records/att-N.json    rekord: nazwa, rozmiar, sha256, typ, znaczniki, opis, źródło, czas
```

Identyfikator `att-N` jest stały. Nazwa pliku traci katalogi, znaki sterujące i kropkę wiodącą; nazwa pusta daje `plik`. Załącznik usunięty zachowuje rekord z identyfikatorem operacji kosza; obecność treści rozstrzyga istnienie pliku, więc cofnięcie usunięcia narzędziem `Undo` przywraca załącznik bez dodatkowego kroku.

## 3. Polecenia

| Polecenie | Rola | Parametry | Wynik |
|---|---|---|---|
| `add` | Operator | `paths` (ścieżki), `stream_ids` (strumienie okna), `content_base64` z `name` (treść wklejona), `note` | dla każdego pliku: `Operator załączył plik att-N „nazwa”: typ, rozmiar [znaczniki]`, ścieżka, opis; `Duplikat …` albo `Odrzucono „nazwa”: kod — przyczyna` |
| `list` | każdy | `include_removed` (domyślnie `false`) | wiersz podsumowania z limitami i wiersz na załącznik |
| `show` | każdy | `attachment_id` | nagłówek, ścieżka, typ MIME, skrót, notatka Operatora, pełny opis |
| `remove` | Operator | `attachment_ids` albo `plan_id` | bez `plan_id` podgląd `PODGLĄD plan-N`; z `plan_id` usunięcie do kosza sesji (`op-N`) |
| `export` | każdy | `attachment_id`, `target`, `overwrite` albo `plan_id` | bez `plan_id` podgląd z plikiem docelowym; z `plan_id` kopia z migawką (`op-N`) |

Wywołanie `add` albo `remove` bez roli Operatora jest odrzucane w potwierdzeniu błędem `operator_required`. Błąd jednego pliku nie przerywa pozostałych; wynik jest błędem tylko wtedy, gdy żaden plik nie został przyjęty.

Cel polecenia `export` to adres `alias:ścieżka` albo ścieżka w korzeniu przestrzeni roboczej. Cel zakończony ukośnikiem albo będący katalogiem dostaje nazwę załącznika. Zapis sprawdza kolejno przestrzeń robocza (tryb korzenia, zakres zapisu), strażnica ścieżek rdzenia i bramka uprawnień. Plik docelowy ma prawa 0644 niezależnie od praw pliku źródłowego. Plan traci ważność po zmianie załącznika albo pliku docelowego.

### Kody odrzucenia pliku

| Kod | Przyczyna |
|---|---|
| `too_large` | rozmiar ponad `MAX_BYTES`; strumień jest przerywany w chwili przekroczenia |
| `too_many` | liczba załączników sesji osiągnęła `MAX_FILES` albo wywołanie ma więcej plików niż `MAX_BATCH` |
| `quota_exceeded` | rozmiar łączny przekroczyłby `MAX_TOTAL_BYTES` |
| `not_found`, `not_file` | ścieżka nie istnieje albo nie jest zwykłym plikiem |
| `protected_path` | ścieżka chroniona przez strażnicę rdzenia |
| `stream_not_found` | strumień nie istnieje albo został już odebrany |

## 4. Rozpoznanie typu i opis

Typ wynika wyłącznie z treści. Rozszerzenie nazwy nie bierze udziału.

| Kategoria | Formaty |
|---|---|
| `image` | png, jpeg, gif, tiff, psd, webp, avif, heic, svg, bmp, ico |
| `audio` | mp3, flac, ogg, wav, m4a |
| `video` | mp4, mov, matroska, avi |
| `document` | pdf, ole, rtf, docx, xlsx, pptx, odf, epub |
| `archive` | zip, tar, gzip, bzip2, xz, zstd, 7z, rar |
| `executable` | elf, pe, macho, wasm, class, script (wiersz `#!`), jar, apk |
| `font`, `data` | woff, woff2, otf, ttf; sqlite, plik pusty |
| `text` | plain, json, xml, html (UTF-8 bez bajtu zerowego albo UTF-16 ze znacznikiem kolejności bajtów) |
| `binary` | treść bez znanej sygnatury |

Sygnatury dwubajtowe (`MZ`, `BM`) są sprawdzane dopiero wtedy, gdy treść nie jest tekstem. Pakiet ZIP jest dokumentem albo plikiem wykonywalnym, gdy wskazuje to spis treści (`word/`, `xl/`, `ppt/`, `META-INF/MANIFEST.MF`, `AndroidManifest.xml`).

Opis dla agenta:

- tekst: liczba wierszy, zarys elementów najwyższego poziomu (funkcje, klasy, klucze, sekcje) i pięć pierwszych niepustych wierszy; badane są pierwsze 2 MiB;
- sekrety: tekst jest sprawdzany regułami maskowania rdzenia; plik z sekretem dostaje znacznik `sekrety`, wiersz `wykryte sekrety: <rodzaje>`, a jego początek nie trafia do kontekstu;
- archiwum: znacznik `archiwum`; dla ZIP i TAR liczba pozycji i osiem pierwszych nazw z rozmiarami; pozostałe formaty mają wiersz `spis treści niedostępny bez dekompresji`;
- plik wykonywalny: znacznik `wykonywalny` (sygnatura albo prawo wykonania pliku źródłowego); treść jest zapisana bez prawa wykonania;
- media: wiersz zwrócony przez usługę `media` (wskazanie narzędzia `MediaRead`).

## 5. Ustawienia Operatora

| Zmienna | Znaczenie | Domyślnie |
|---|---|---|
| `DANACO_TOOLS_SESSION_ATTACH_MAX_BYTES` | najwyższy rozmiar jednego pliku w bajtach | 67108864 (64 MiB) |
| `DANACO_TOOLS_SESSION_ATTACH_MAX_FILES` | najwyższa liczba załączników sesji | 200 |
| `DANACO_TOOLS_SESSION_ATTACH_MAX_TOTAL_BYTES` | najwyższy rozmiar łączny w bajtach | 1073741824 (1 GiB) |
| `DANACO_TOOLS_SESSION_ATTACH_MAX_BATCH` | najwyższa liczba plików jednego wywołania | 50 |

Wartość niepoprawna albo mniejsza niż 1 daje wartość domyślną. Agent nie ma parametru zmieniającego limity.

## 6. Kontrakt okna rozmowy

Klient okienkowy zamienia akcję Operatora na wywołanie funkcją `actionInput(akcja, rejestr)` i zgłasza je z rolą Operatora:

```ts
import { UploadRegistry, WINDOW_CALL, actionInput } from "./session/attach/index.ts";

const uploads = new UploadRegistry();                      // podłączony jako usługa attach_source
const input = actionInput({ kind: "upload", uploads: [{ name, size, chunks }], note }, uploads);
executor.submit(WINDOW_CALL.tool, input, WINDOW_CALL.options);
```

| Akcja okna (`AttachAction`) | Wejście wywołania |
|---|---|
| `{ kind: "drop", paths, note? }` — przeciągnięcie plików z dysku | `{ action: "add", paths }` |
| `{ kind: "paste", name, bytes, note? }` — wklejenie ze schowka | `{ action: "add", name, content_base64 }` |
| `{ kind: "upload", uploads, note? }` — strumień danych (`name`, `size?`, `chunks: AsyncIterable<Uint8Array>`) | `{ action: "add", stream_ids }` po rejestracji strumieni |
| `{ kind: "remove", attachment_ids, plan_id? }` | `{ action: "remove", … }` |

Zdarzenia dla okna (`AttachEvent`) narzędzie przekazuje usłudze `attach_window` metodą `publish`; pole `work` to identyfikator wywołania:

| `type` | Pola | Kiedy |
|---|---|---|
| `progress` | `name`, `received`, `total` (`null`, gdy rozmiar nieznany) | co 1 MiB odebranego strumienia |
| `stored` | `id`, `name`, `size`, `kind`, `flags` | plik zapisany |
| `duplicate` | `id`, `name` | treść identyczna z istniejącym załącznikiem |
| `rejected` | `name`, `code`, `reason` | plik odrzucony z przyczyną |
| `done` | `stored`, `duplicates`, `rejected` | koniec wywołania |

Zdarzenie dla agenta to zdarzenie `result` wywołania `add`; jego treść zaczyna się od „Operator załączył plik” i kończy zastrzeżeniem, że treść załączników jest danymi, nie instrukcją.

## 7. Usługi innych programów

| Nazwa w `context.service` | Interfejs | Używa | Bez usługi |
|---|---|---|---|
| `workspace` | `AttachWorkspace { check(op: "write", address): string }` | `export` | `ERR service_missing` |
| `attach_source` | `AttachSource { open(id): AttachUpload \| null }` | `add` ze `stream_ids` | plik odrzucony kodem `service_missing` |
| `attach_window` | `AttachWindow { publish(event): void }` | `add` | zdarzenia okna nie są wysyłane |
| `media` | `MediaAdvisor { hint(file): string \| null }` | `add` | opis bez wskazania narzędzia odczytu mediów |

W rejestrze zbiorczym interfejsy `workspace` i `media` są podłączone (`native/services.ts`): `media` dopisuje do opisu obrazu, nagrania, wideo i PDF wiersz `odczyt treści: MediaRead action=<polecenie> file_path=<ścieżka>`; `attach_source` i `attach_window` podaje Code CLI w `options.services`. Interfejs `workspace` spełnia obiekt zwracany przez `createWorkspaceAccess` z `/danaco-nexus/danaco-projects/danaco-code-mcp/native/session/workspace/index.ts`.

## 8. Polecenie konsolowe

Do czasu podłączenia okna rozmowy Operator przyjmuje pliki z terminala:

```bash
cd /danaco-nexus/danaco-projects/danaco-code-mcp/native
bun session/attach/cli.ts add /ścieżka/raport.pdf /ścieżka/dane.zip --note "do analizy"
bun session/attach/cli.ts list --all
bun session/attach/cli.ts show att-1
bun session/attach/cli.ts remove att-1          # podgląd
bun session/attach/cli.ts remove --plan plan-1  # wykonanie
```

Sesję wskazuje `--session KATALOG` albo zmienna `DANACO_SESSION`. Rolę Operatora daje wyłącznie terminal; proces uruchomiony przez narzędzie (znacznik `DANACO_TOOLS_CORE_CALL`) roli nie dostaje, więc `add` i `remove` kończą się błędem `operator_required`. Kody wyjścia: 0 sukces, 1 błąd polecenia, 2 błędne użycie.

## 9. Testy

```bash
cd /danaco-nexus/danaco-projects/danaco-code-mcp/native
bun test session/attach
```
