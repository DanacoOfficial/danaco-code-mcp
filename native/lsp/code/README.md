<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Narzędzia `CodeRename` i `CodeProfile` (`native/lsp/code`)

Oba narzędzia działają w tle; wynik trafia do kontekstu agenta sam, ucięty do 1000 znaków (parametr `max_chars`), a pełny wynik leży w `$DANACO_SESSION/native/results/work-N.txt`. Polecenie wybiera parametr `action`.

## `CodeRename`

### Cel

Zmienia nazwę symbolu wraz ze wszystkimi odwołaniami w projekcie. Odwołania wyznacza serwer języka (interfejs `lsp` z kontekstu). Zmiana ma dwa kroki: `plan` zwraca podgląd z identyfikatorem planu, `apply` zapisuje wszystkie pliki jedną operacją dziennika (wszystko albo nic), sprawdza składnię i diagnostykę po zapisie i wycofuje całość przy nowym błędzie. Operację cofa `Undo`.

### `plan` — podgląd (polecenie domyślne)

| Parametr | Typ | Znaczenie | Domyślnie |
|---|---|---|---|
| `file` * | napis | plik kodu z symbolem | brak (wymagany) |
| `new_name` * | napis | nowa nazwa symbolu (poprawny identyfikator) | brak (wymagany) |
| `symbol` | napis | nazwa albo ścieżka kwalifikowana (`Klasa.metoda`); narzędzie samo wyznacza pozycję | brak |
| `line`, `column` | liczby od 1 | pozycja symbolu, gdy nie podano `symbol` | `column`: 1 |
| `root` | napis | korzeń projektu | najbliższy katalog z `.git`, a bez niego z manifestem projektu |
| `scope` | tablica napisów | katalogi i pliki zakresu; plik spoza zakresu wymaga potwierdzenia | korzeń projektu |
| `analysis` | `auto`, `semantic`, `text` | sposób wyznaczenia odwołań | `auto` |
| `include_comments`, `include_strings` | boolean | zamiana także w komentarzach i napisach plików tej samej rodziny języka | `false` |
| `diff_lines` | 0–2000 | liczba wierszy próbki różnic | 30 |
| `timeout_s` | 1–600 | limit pracy serwera języka w sekundach | 20 |

Podgląd zawiera: identyfikator planu, liczbę plików i zmian, źródło analizy (nazwa serwera języka albo analiza tekstowa), liczbę zmian na plik, próbkę różnic, ścieżkę pełnej różnicy (`$DANACO_SESSION/native/lsp/rename/plan-N.diff`) i kontrolę kompletności. Wynik zachowuje początek i koniec, więc wiersz `Wykonanie:` jest widoczny także po ucięciu.

Tryby `analysis`:

- `semantic` — wyłącznie serwer języka; jego brak daje `ERR language_server_unavailable`.
- `text` — zamiana całego identyfikatora w kodzie (bez komentarzy i napisów, `total` nie trafia w `totalCount`) w plikach tej samej rodziny języka co plik źródłowy.
- `auto` — serwer języka, a gdy nie obsługuje pliku albo upłynął limit — `text`. Podgląd zawsze podaje, która analiza została użyta.

### `apply` — wykonanie

| Parametr | Typ | Znaczenie | Domyślnie |
|---|---|---|---|
| `plan_id` * | `plan-N` | identyfikator planu z podglądu | brak (wymagany) |
| `intended` | tablica napisów | elementy z alarmu potwierdzone jako zamierzone | brak |

Plan jest jednorazowy, ważny 900 s i traci ważność po zmianie któregokolwiek pliku planu (`ERR plan_stale` z nazwą pliku). Po zapisie narzędzie porównuje składnię każdego pliku i diagnostykę serwera języka sprzed zmiany i po zmianie; nowy błąd wycofuje wszystkie pliki (`WYCOFANO op-N` z plikiem, wierszem, kolumną i komunikatem).

### Alarm przed zapisem

Podgląd i `apply` zaczynają się blokiem `!!! ALARM`, a zapis jest wstrzymany, gdy zmiana obejmuje:

| Element | Nazwa w `intended` |
|---|---|
| plik spoza `scope` | ścieżka pliku |
| kolizję: nowa nazwa już występuje w kodzie zmienianego pliku | nowa nazwa (`plik::nazwa` przy wielu plikach) |
| inną definicję o tej samej nazwie (analiza tekstowa) | ścieżka elementu (`plik::element`) |
| zmianę serwera języka inną niż zamiana nazwy | `L<wiersz>` (`plik::L<wiersz>`) |

Alarm podaje gotową wartość `intended`. Plan po alarmie pozostaje ważny.

### Kontrola kompletności

Podgląd i wynik wymieniają odwołania do starej nazwy, które pozostają po zmianie: kod, importy, konfiguracja, dokumentacja, testy, nazwy plików, z oznaczeniem komentarzy i napisów.

### Sterowanie Operatora

| Zmienna | Znaczenie | Domyślnie |
|---|---|---|
| `DANACO_TOOLS_LSP_RENAME_TEXT` | `0` wyłącza analizę tekstową (pozostaje wyłącznie serwer języka) | włączona |
| `DANACO_TOOLS_LSP_RENAME_MAX_FILES` | najwyższa liczba plików jednej zmiany | 500 |
| `DANACO_TOOLS_LSP_RENAME_TIMEOUT_S` | domyślny limit pracy serwera języka | 20 |

### Przykład

```json
{ "file": "/srv/app/src/math.ts", "symbol": "total", "new_name": "sumAll" }
```

```
PODGLĄD plan-1: total → sumAll, plików 3, zmian 6 (serwer języka: typescript-language-server)
  src/app.ts 2
  src/math.ts 2
  tests/math.test.ts 2
--- src/app.ts
+++ src/app.ts
@@ -1,1 +1,1 @@
-import { total } from "./math.ts";
+import { sumAll } from "./math.ts";
Kontrola kompletności: pozostałe odwołania do „total”: 1 (dokumentacja 1)
  dokumentacja: /srv/app/README.md:1 Funkcja `total` sumuje wartości.
Wykonanie: CodeRename action=apply plan_id=plan-1 (plan traci ważność po zmianie plików).
```

```json
{ "action": "apply", "plan_id": "plan-1" }
```

```
op-1 total → sumAll: plików 3, zmian 6
Kontrola kompletności: pozostałe odwołania do „total”: 1 (dokumentacja 1)
  dokumentacja: /srv/app/README.md:1 Funkcja `total` sumuje wartości.
Cofnięcie: Undo action=operation operation_id=op-1
```

## `CodeProfile`

### Cel

Zwraca profil projektu potrzebny przed pierwszą zmianą w nieznanym repozytorium: języki z udziałem, moduły, punkty wejścia, polecenia budowania, testów i kontroli, instrukcje projektu i ogniska zmian. Każde polecenie i każdy punkt wejścia ma pochodzenie: plik i klucz albo wiersz, z którego je odczytano. Narzędzie niczego nie uruchamia i nie zmienia w projekcie.

### Polecenia i parametry

`show` (domyślne) zwraca profil z pamięci podręcznej sesji, a gdy jej brak albo jest nieaktualna — odczytuje projekt. `refresh` zawsze odczytuje projekt.

| Parametr | Typ | Znaczenie | Domyślnie |
|---|---|---|---|
| `root` | napis | korzeń projektu | najbliższy katalog ze znacznikiem projektu nad katalogiem roboczym |
| `sections` | tablica: `languages`, `modules`, `entry_points`, `commands`, `instructions`, `hotspots` | sekcje wyniku | wszystkie |
| `limit` | 1–100 | najwyższa liczba pozycji w sekcji | 6 |
| `days` | 1–3650 | okres historii dla ognisk zmian | 90 |

### Źródła danych

| Sekcja | Źródło |
|---|---|
| wykaz plików | interfejs `files` z kontekstu, a bez niego `git ls-files -co --exclude-standard`, a poza repozytorium przejście po katalogach bez `node_modules`, `dist`, `build`, `target` i środowisk wirtualnych |
| języki | rozszerzenia plików; udział liczony wśród plików kodu, formaty danych osobno |
| moduły | katalogi z manifestem (`package.json`, `pyproject.toml`, `go.mod`, `Cargo.toml`, `pom.xml`, `build.gradle`, `composer.json`, `Gemfile`, `PROGRAM.md`), a bez manifestów poniżej korzenia katalogi najwyższego poziomu z kodem |
| punkty wejścia | `package.json` (`main`, `module`, `bin`, `exports`), `pyproject.toml` (`project.scripts`), `Cargo.toml` (`bin`), nazwy umowne (`main.py`, `main.go`, `index.ts`, `cli.ts` i podobne) |
| polecenia | `package.json` (`scripts`, menedżer pakietów z pliku blokady), `Makefile`, `justfile`, `pyproject.toml` (`tool.pytest`, `tool.ruff`, `tool.mypy`, `tool.pyright`, `build-system`), `Cargo.toml`, `go.mod`, `tsconfig.json`, `pytest.ini`, `tox.ini`, pliki CI (`.github/workflows/*.yml`, `.gitlab-ci.yml`) |
| instrukcje | `CLAUDE.md`, `AGENTS.md`, `DANACO.md`, `GEMINI.md`, `.cursorrules`, `.github/copilot-instructions.md`, `CONTRIBUTING.md`, `README.md`, `PROGRAM.md`, dokumenty `docs/*.md`; rozmiar i pierwszy nagłówek |
| ogniska zmian | `git log` z ostatnich `days` dni (liczba rewizji na plik, bez plików blokad zależności i plików wytwarzanych: `package-lock.json`, `bun.lock`, `yarn.lock`, `pnpm-lock.yaml`, `Cargo.lock`, `go.sum`, `poetry.lock`, `uv.lock`, `*.min.js`, `*.map`, `*.snap` i podobne) i `git status` (zmiany niezatwierdzone); poza repozytorium pliki kodu ostatnio modyfikowane |

Pliki chronione przez strażnicę nie są czytane i nie pojawiają się w punktach wejścia, instrukcjach ani ogniskach zmian.

### Pamięć podręczna

Profil w formacie JSON leży w `$DANACO_SESSION/native/lsp/profile/<skrót korzenia>.json`; ścieżkę podaje ostatni wiersz wyniku. Profil jest zwracany z pamięci, dopóki: nie upłynął czas ważności, rewizja git jest ta sama, okres `days` jest ten sam i żaden odczytany manifest nie zmienił czasu modyfikacji. Parametry `sections` i `limit` zmieniają tylko widok, nie unieważniają pamięci. Wykaz zmian niezatwierdzonych jest odczytywany przy każdym wywołaniu (`git status`), także gdy pozostałe sekcje pochodzą z pamięci. Nagłówek wyniku podaje `[odczyt bieżący]` albo `[z pamięci podręcznej sesji, wiek N s]`.

### Sterowanie Operatora

| Zmienna | Znaczenie | Domyślnie |
|---|---|---|
| `DANACO_TOOLS_LSP_PROFILE_TTL_S` | czas ważności pamięci podręcznej w sekundach | 600 |
| `DANACO_TOOLS_LSP_PROFILE_MAX_FILES` | najwyższa liczba plików wykazu | 50000 |
| `DANACO_TOOLS_LSP_PROFILE_HOTSPOT_DAYS` | domyślny okres historii zmian | 90 |

### Przykład

```json
{ "sections": ["languages", "commands", "hotspots"], "limit": 3 }
```

```
Profil /srv/app — git 1a2b3c4, plików 212 [odczyt bieżący]
Języki: TypeScript 82% (140), Python 18% (30); dane: Markdown 21, JSON 9
Polecenia (7):
  build: bun run build ← package.json:scripts.build
  test: bun run test ← package.json:scripts.test
  test: make test ← Makefile:12
  … oraz 4 kolejnych (parametr limit)
Ogniska zmian (git, 90 dni) (38):
  src/server.ts 14
  src/routes/users.ts 9
  package.json 7
  … oraz 35 kolejnych (parametr limit)
  niezatwierdzone: 2 (src/server.ts, src/new.ts)
Pełny profil: /danaco-nexus/danaco-cache/accounts/danaco-official/sessions/s1/native/lsp/profile/5cfa52cbd814de15.json
```

## Ograniczenia

| Ograniczenie | Uzasadnienie |
|---|---|
| Przy wielu elementach alarmu `CodeRename` lista `intended` może przekroczyć 1000 znaków wyniku w kontekście. | Limit wyniku jest wymaganiem nadrzędnym; pełna treść alarmu jest w pliku wyniku `$DANACO_SESSION/native/results/work-N.txt`, a parametr `max_chars` podnosi limit jednego wywołania. |
| Serwer języka, który dopiero ładuje projekt, może zwrócić zmiany niepełne. | Program `lsp` otwiera w serwerze pliki zawierające nazwę i ponawia żądanie po zakończeniu ładowania; niezależnie od tego kontrola kompletności wypisuje pozostałe odwołania w podglądzie i w wyniku. |
| Okno czasowe pamięci podręcznej `CodeProfile` (600 s) obejmuje języki, moduły, polecenia i ogniska z historii. | Sekcje te zależą od rewizji i manifestów, które unieważniają pamięć; `refresh` wymusza odczyt bieżący. |

## Interfejsy z kontekstu

| Nazwa | Typ | Użycie |
|---|---|---|
| `lsp` | `LanguageService`: `rename(żądanie)` → `{ edits, server }` albo `null`; opcjonalnie `diagnostics(żądanie)` → problemy albo `null` | `CodeRename` |
| `files` | `ProjectFilesService`: `list({ root, limit })` → ścieżki względne albo `null` | `CodeProfile` |

Oba interfejsy są opcjonalne. Interfejs `lsp` dostarcza program `lsp` funkcją `languageService(api)` z `/danaco-nexus/danaco-projects/danaco-code-mcp/native/lsp/index.ts`; ścieżka semantyczna jest sprawdzona z rzeczywistymi serwerami `pyright-langserver` i `typescript-language-server` w `/danaco-nexus/danaco-projects/danaco-code-mcp/native/lsp/tests/real.test.ts`. Typy eksportuje `/danaco-nexus/danaco-projects/danaco-code-mcp/native/lsp/code/index.ts`; w testach podaje się zaślepki w `services` (`/danaco-nexus/danaco-projects/danaco-code-mcp/native/lsp/code/tests/support.ts`).

## Pliki

| Plik | Zawartość |
|---|---|
| `/danaco-nexus/danaco-projects/danaco-code-mcp/native/lsp/code/rename.ts` | `CodeRename`: polecenia, alarm, kontrola kompletności |
| `/danaco-nexus/danaco-projects/danaco-code-mcp/native/lsp/code/rename-edits.ts` | położenie symbolu, przeliczanie i stosowanie zmian |
| `/danaco-nexus/danaco-projects/danaco-code-mcp/native/lsp/code/profile.ts` | `CodeProfile`: polecenia, pamięć podręczna, widok |
| `/danaco-nexus/danaco-projects/danaco-code-mcp/native/lsp/code/profile-scan.ts` | wykaz plików, języki, moduły, instrukcje, ogniska zmian |
| `/danaco-nexus/danaco-projects/danaco-code-mcp/native/lsp/code/profile-manifests.ts` | polecenia i punkty wejścia z manifestów |
| `/danaco-nexus/danaco-projects/danaco-code-mcp/native/lsp/code/services.ts` | typy interfejsów z kontekstu |
| `/danaco-nexus/danaco-projects/danaco-code-mcp/native/lsp/code/tests/` | testy (`cd /danaco-nexus/danaco-projects/danaco-code-mcp/native && bun test lsp/code`) |
