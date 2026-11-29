<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Narzędzie `Delete` (`native/files/delete`)

## Cel

`Delete` usuwa pliki i katalogi do kosza sesji w dwóch krokach. Pierwsze wywołanie (`plan`) zwraca podgląd z identyfikatorem planu, drugie (`apply`) wykonuje plan jedną operacją dziennika: wszystko albo nic. Usunięte pozycje leżą w `$DANACO_SESSION/native/safety/operations/op-N/trash-<i>/` i dają się przywrócić poleceniem `restore` albo narzędziem `Undo`. Narzędzie nie usuwa niczego trwale.

Każde wywołanie działa w tle; wynik trafia do kontekstu agenta sam, ucięty do 1000 znaków (parametr `max_chars`), a pełny wynik leży w `$DANACO_SESSION/native/results/work-N.txt`. Wynik podglądu zachowuje początek i koniec, więc alarm i wiersz `Wykonanie:` z identyfikatorem planu są widoczne także po ucięciu.

## Polecenia i parametry

Polecenie wybiera parametr `action`; wartość domyślna to `plan`.

### `plan` — podgląd

| Parametr | Typ | Znaczenie | Domyślnie |
|---|---|---|---|
| `paths` * | tablica napisów (1–200) | ścieżki plików i katalogów albo wzorce nazw (`*`, `**`, `?`, `{a,b}`) względem katalogu roboczego | brak (wymagany) |
| `recursive` | boolean | zgoda na usunięcie katalogu niepustego | `false` |
| `on_missing` | `error`, `skip` | zachowanie przy nieistniejącej ścieżce | `error` |
| `root` | napis | katalog przeszukiwany w kontroli odwołań | korzeń repozytorium git pierwszej ścieżki albo katalog roboczy |
| `check_references` | boolean | kontrola odwołań pozostających w innych plikach | `true` |

Podgląd zawiera: identyfikator planu, liczbę pozycji, plików i rozmiar, wykaz pozycji (najwyżej 8) oraz wynik kontroli kompletności. Pozycje leżące wewnątrz innej wskazanej pozycji są pomijane. Dowiązanie jest usuwane jako dowiązanie; jego cel pozostaje.

### `apply` — wykonanie

| Parametr | Typ | Znaczenie | Domyślnie |
|---|---|---|---|
| `plan_id` * | `plan-N` | identyfikator planu z podglądu | brak (wymagany) |
| `intended` | tablica napisów | pliki z pozostawionymi odwołaniami potwierdzone jako zamierzone | brak |

Plan jest jednorazowy, ważny 900 s (`DANACO_TOOLS_SAFETY_PLAN_TTL_S`) i traci ważność po zmianie którejkolwiek pozycji (`ERR plan_stale` z nazwą pliku). Przed usunięciem narzędzie prosi o zgodę Code CLI.

### `restore` — przywrócenie

| Parametr | Typ | Znaczenie | Domyślnie |
|---|---|---|---|
| `operation_id` * | `op-N` | operacja usunięcia z wyniku `apply` albo z wykazu kosza | brak (wymagany) |
| `paths` | tablica napisów | pozycje do przywrócenia | wszystkie pozycje operacji |
| `force` | boolean | przywraca mimo pozycji utworzonej później pod tą samą ścieżką; pozycja bieżąca trafia do migawki | `false` |

Przywrócenie jest nową operacją dziennika i samo daje się cofnąć. Obsługuje także usunięcia zapisane przez inne narzędzia sesji.

### `list` — wykaz kosza

| Parametr | Typ | Znaczenie | Domyślnie |
|---|---|---|---|
| `limit` | 1–500 | najwyższa liczba pozycji | 20 |
| `restored` | boolean | dołącza pozycje już przywrócone | `false` |

## Alarm o pozostawionych odwołaniach

Kontrola kompletności wyszukuje w `root` odwołania do każdej usuwanej pozycji: nazwę pliku, nazwę modułu bez rozszerzenia w wierszach importu i w zapisie ścieżki oraz nazwę katalogu w zapisie ścieżki. Wynik dzieli na kod, importy, konfigurację, dokumentację, testy i nazwy plików. Słowo o tej samej nazwie użyte poza importem i ścieżką nie jest odwołaniem.

Gdy odwołania istnieją, podgląd i wynik `apply` zaczynają się blokiem `!!! ALARM`, a usunięcie jest wstrzymane. Kontynuacja wymaga `apply` z parametrem `intended` wymieniającym pliki z alarmu (ścieżki względem `root`; przy wielu pozycjach w zapisie `pozycja::plik`). Plan po alarmie pozostaje ważny.

## Odmowy

| Kod | Przyczyna |
|---|---|
| `protected_path` | ścieżka chroniona przez strażnicę albo katalog zawierający ścieżkę chronioną |
| `refused_path` | korzeń systemu plików, katalog domowy, katalog roboczy albo jego katalog nadrzędny, katalog sesji, katalog `.git`, punkt montowania, ścieżka poza katalogami dozwolonymi przez Operatora |
| `recursive_required` | katalog niepusty bez `recursive=true` |
| `too_large` | przekroczony limit liczby plików albo rozmiaru |
| `not_found` | nieistniejąca ścieżka przy `on_missing=error` |
| `plan_not_found`, `plan_used`, `plan_stale`, `plan_expired`, `plan_mismatch` | błędy planu |
| `not_deletion`, `not_in_trash`, `conflict` | błędy przywracania |
| `permission_denied` | brak zgody Code CLI |

## Sterowanie Operatora

| Zmienna | Znaczenie | Domyślnie |
|---|---|---|
| `DANACO_TOOLS_FILES_DELETE_MAX_ENTRIES` | najwyższa liczba plików w jednym planie | 5000 |
| `DANACO_TOOLS_FILES_DELETE_MAX_BYTES` | najwyższy łączny rozmiar planu w bajtach | 1073741824 |
| `DANACO_TOOLS_FILES_DELETE_ROOTS` | katalogi, w których usuwanie jest dozwolone (rozdzielone dwukropkiem) | bez ograniczenia |
| `DANACO_TOOLS_FILES_DELETE_REFERENCES` | `0` wyłącza kontrolę odwołań | włączona |
| `DANACO_TOOLS_FILES_DELETE_REFERENCE_TARGETS` | liczba pozycji objętych kontrolą odwołań: pozycje planu, a po nich pliki modułów z wnętrza usuwanych katalogów | 20 |

Agent nie ma parametru, który znosi te ustawienia.

## Przykłady

```json
{ "paths": ["/srv/app/src/legacy.ts"] }
```

```
!!! ALARM: ZMIANA WYKRACZA POZA WSKAZANY CEL — ZAPIS WSTRZYMANY !!!
Cel: usunięcie /srv/app/src/legacy.ts
Elementy poza celem: 1
/srv/app/src/legacy.ts
  - odwołanie w src/app.ts (w. 3): miejsce użycia
Żaden plik nie został zmieniony. Jeżeli te zmiany są zamierzone, powtórz wywołanie z intended=["src/app.ts"]
!!!
PODGLĄD plan-4: usunięcie do kosza sesji — pozycji 1, plików 1, 2.1 kB
  plik /srv/app/src/legacy.ts
Kontrola kompletności: pozostałe odwołania do „legacy.ts”: 1 (importy 1)
  importy: /srv/app/src/app.ts:3 import { old } from "./legacy";
Wykonanie: Delete action=apply plan_id=plan-4 z parametrem intended z alarmu (plan traci ważność po zmianie plików).
```

```json
{ "action": "apply", "plan_id": "plan-4", "intended": ["src/app.ts"] }
```

```
op-9 usunięto do kosza sesji: pozycji 1, plików 1, 2.1 kB
  plik /srv/app/src/legacy.ts
Kontrola kompletności: pozostałe odwołania do „legacy.ts”: 1 (importy 1)
  importy: /srv/app/src/app.ts:3 import { old } from "./legacy";
Przywrócenie: Delete action=restore operation_id=op-9
```

```json
{ "paths": ["/srv/app/build", "/srv/app/logs/*.log"], "recursive": true, "on_missing": "skip" }
{ "action": "restore", "operation_id": "op-9" }
{ "action": "list", "restored": true }
```

## Pliki

| Plik | Zawartość |
|---|---|
| `/danaco-nexus/danaco-projects/danaco-code-mcp/native/files/delete/delete.ts` | definicja narzędzia i polecenia |
| `/danaco-nexus/danaco-projects/danaco-code-mcp/native/files/delete/targets.ts` | wyznaczanie pozycji, odmowy, pomiar, limity Operatora |
| `/danaco-nexus/danaco-projects/danaco-code-mcp/native/files/delete/references.ts` | kontrola pozostawionych odwołań i grupy alarmu |
| `/danaco-nexus/danaco-projects/danaco-code-mcp/native/files/delete/tests/delete.test.ts` | testy (`cd /danaco-nexus/danaco-projects/danaco-code-mcp/native && bun test files/delete`) |

## Zmiany po przeglądzie

- Usuwany katalog jest sprawdzany razem z plikami modułów w jego wnętrzu (najwyżej 5000 przejrzanych wpisów, bez `node_modules`, `.git`, `.venv`, `__pycache__`, `dist`, `build`, `target`): import pliku z wnętrza katalogu w pliku, który zostaje, trafia do alarmu, podglądu i wyniku. Pozycje ponad limit `REFERENCE_TARGETS` podaje wiersz „Kontrola kompletności nie objęła N pozycji (limit Operatora)”.
- Zbieżność samej nazwy pliku z nazwą usuwanego katalogu (plik `lib.ts` obok katalogu `lib`) nie jest odwołaniem; dla usuwanego pliku zbieżność nazwy pozostaje odwołaniem (na przykład test modułu).
- Scenariusze psucia treści pobocznej: `tests/sidecontent.test.ts` (katalog z odwołaniem do wnętrza, wzorzec nazw i sąsiedzi o podobnych nazwach, plik dopisany po podglądzie, przywrócenie wybranej pozycji bez naruszenia plików zmienionych później).
