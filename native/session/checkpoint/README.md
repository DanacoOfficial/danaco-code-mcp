<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Punkty kontrolne sesji (`native/session/checkpoint`)

Narzędzie `SessionCheckpoint` programu `session`: zapis stanu plików sesji po każdej turze agenta głównego i na żądanie, porównanie punktów oraz przywrócenie w dwóch krokach. Działa bez git: stan odczytuje wprost z systemu plików, a treść przechowuje we własnym magazynie w katalogu sesji. Manifest: `PROGRAM.md`, licencja: `LICENSE`. Narzędzie `SessionRewind` z katalogu `native/session/rewind` korzysta z tego samego magazynu.

## 1. Model

| Pojęcie | Znaczenie |
|---|---|
| korzeń | katalog przestrzeni roboczej do zapisu; punkt obejmuje wszystkie korzenie naraz |
| stan początkowy `cp-0` | stan plików każdego korzenia z chwili pierwszego zapisu; tworzy go sygnał startu sesji (`create` z `automatic=true`, `turn=0`) albo pierwsze polecenie `create` |
| punkt `cp-N` | stan wszystkich plików zmienionych w sesji względem stanu początkowego: zmienione, utworzone, usunięte, z prawami dostępu; także pliki nieśledzone przez git |
| rodzaj punktu | `auto` (koniec tury), `ręczny` (polecenie `create`), `bezpieczeństwa` (stan sprzed przywrócenia), `próba` (stan sprzed cofnięcia tury narzędziem `SessionRewind`) |
| tura | numer kolejny wiadomości Operatora w rozmowie, od 1; punkt `auto` niesie numer tury zakończonej, punkt ręczny numer tury w toku |

Zmiany wykonane poza narzędziami sesji (terminal, procesy, edytor Operatora) są wykrywane przy tworzeniu punktu: stan korzeni jest porównywany z poprzednim punktem, a plik zmieniony, którego bieżący stan nie pochodzi z operacji warstwy `native/safety`, trafia do wykazu `external` punktu i do wyniku polecenia `create`.

## 2. Polecenia i parametry

Parametr wyboru: `action` (domyślnie `list`). Limit znaków wyniku: `max_chars` rdzenia (domyślnie 1000); pełny wynik zawsze w `$DANACO_SESSION/native/results/work-N.txt`.

| Polecenie | Parametr | Znaczenie | Domyślnie |
|---|---|---|---|
| `create` | `label` | etykieta punktu | „punkt ręczny” albo „tura N” |
| | `pinned` | przypięcie: punkt nie podlega usuwaniu ponad limit | `false` |
| | `automatic` | punkt automatyczny końca tury; wymaga roli Operatora | `false` |
| | `turn` | numer tury; `0` z `automatic=true` zapisuje sam stan początkowy | tura w toku |
| `list` | `limit` | liczba punktów w wykazie | 20 |
| `show` | `checkpoint_id` | punkt (`cp-N`, `cp-0` to stan początkowy) | najnowszy |
| `diff` | `checkpoint_id`, `against` | punkt wyjściowy i drugi punkt | najnowszy; stan bieżący |
| | `paths`, `patch` | zawężenie do plików i katalogów; różnice treści | wszystkie; `false` |
| `restore` | `checkpoint_id`, `paths` | podgląd przywrócenia całości albo wybranych plików | najnowszy; wszystkie |
| | `plan_id`, `confirm_external` | wykonanie planu; potwierdzenie alarmu | brak; `false` |
| `pin` | `checkpoint_id`, `pinned` | przypięcie albo zdjęcie przypięcia | najnowszy; `true` |
| `label` | `checkpoint_id`, `label` | nowa etykieta (wymagana) | najnowszy |
| `remove` | `checkpoint_ids`, `plan_id` | podgląd usunięcia; wykonanie planu | brak |
| `settings` | `mode`, `max_points`, `max_size_mb` | zmiana przełącznika (rola Operatora); bez parametrów odczyt | bez zmiany |

Polecenia `list`, `show` i `settings` startują poza kolejką zadań (znacznik `control`).

## 3. Postać wyniku

```text
cp-4 tura 3 ręczny 2026-11-19 18:55 plików 5 12.3 kB „przed refaktoryzacją”: zmienione 3, utworzone 1, usunięte 1 | od poprzedniego 2 | magazyn +1.2 kB
zmienione poza narzędziami sesji 1: /repo/src/app.ts
usunięto najstarsze punkty automatyczne: cp-1
```

- `create`: wiersz punktu, potem tylko wiersze niepuste: zapisany stan początkowy, pliki zmienione poza narzędziami sesji, pliki pominięte (chronione, ponad limit rozmiaru), punkty usunięte ponad limit, magazyn ponad limit.
- `list`: `punktów 5: auto 3, ręczny 1, bezpieczeństwa 1 | przypięte 1 | magazyn 1.2 MB z 2048.0 MB | tryb turn`, potem po wierszu na punkt.
- `show` i podgląd `restore`: wiersze `M` (zmieniany), `A` (tworzony), `D` (usuwany), `P` (same prawa dostępu), `?` (nieodtwarzalny); znak `!` przed wierszem oznacza plik zmieniony poza narzędziami sesji.
- `diff`: `cp-2 → stan bieżący: zmienione 2, utworzone 1, usunięte 0`, potem `M +3 −1 /ścieżka`; liczba wierszy tylko dla plików tekstowych do 1 MB (pierwszych 200 plików); `patch=true` dopisuje różnice unified.

Przywrócenie:

```text
!!! ALARM: plików zmienionych po punkcie poza narzędziami sesji: 2 — cofnięcie nadpisze te zmiany; wykonanie wymaga confirm_external=true !!!
plan-3 przywrócenie cp-2 (tura 1, „tura 1”): zmienione 2, utworzone 1, usunięte 1
wykonanie: SessionCheckpoint action=restore plan_id=plan-3 confirm_external=true
! M /repo/src/app.ts
A /repo/docs/old.md
D /repo/new/file.txt
```

```text
przywrócono cp-2: zmienione 2, utworzone 1, usunięte 1 | zgodność pełna
cofnięcie: SessionCheckpoint action=restore checkpoint_id=cp-7 (punkt bezpieczeństwa)
operacje: op-4, op-5
```

## 4. Przywrócenie krok po kroku

1. Podgląd porównuje stan bieżący korzeni punktu ze stanem punktu i zapisuje plan w magazynie planów `native/safety` z odciskami plików. Stan zgodny nie tworzy planu (`bez zmian: …`).
2. Wykonanie z `plan_id`: plan zmieniony po podglądzie daje `ERR plan_stale` z nazwami plików, plan użyty `ERR plan_used`, plan po 900 s `ERR plan_expired`. Plan z alarmem wymaga `confirm_external=true` (`ERR external_changes`). Zgodę zgłasza bramka uprawnień rdzenia (`ERR permission_denied`); odmowa nie zużywa planu.
3. Przed pierwszą zmianą powstaje punkt bezpieczeństwa ze stanem bieżącym; przywrócenie do niego cofa całą operację. Punkt docelowy jest wyłączony z usuwania ponad limit na czas operacji.
4. Zmiany wykonuje warstwa `native/safety` w dwóch transakcjach: usunięcia do kosza sesji (`op-N`), potem zapisy z migawkami (`op-N+1`). Błąd zapisu, także treść niedostępna albo uszkodzona w magazynie (`ERR content_missing`, kontrola skrótu przy odczycie), wycofuje usunięcia. Każdą ścieżkę sprawdza strażnica rdzenia.
5. Po zapisie ustawiane są prawa dostępu plików i odtwarzane dowiązania symboliczne, puste katalogi po usuniętych plikach są usuwane, puste katalogi punktu są odtwarzane (brakujące tworzone, powstałe po punkcie usuwane; tylko przy przywróceniu bez `paths`), a stan plików i pustych katalogów jest porównywany z punktem: `zgodność pełna` albo `niezgodne N` (wynik błędu). Gdy korzenie zawierają stan poza punktem (nazwy z `EXCLUDE`, ścieżki chronione), wynik brzmi `zgodność plików objętych punktem pełna | poza punktem (stan nieodtwarzany): wykluczone nazwy N (ścieżki), chronione N`; ten sam wiersz `poza punktem` podaje podgląd.

Operacje `op-N` cofa także `Undo`; `Undo` nie odtwarza praw dostępu ani dowiązań, robi to przywrócenie punktu bezpieczeństwa.

## 5. Magazyn

```
$DANACO_SESSION/native/session/checkpoint/
├─ blobs/<2 znaki>/<sha256>   treść pliku; jeden plik na skrót (deduplikacja)
├─ roots/<klucz>.json          stan początkowy korzenia: ścieżka → skrót, prawa, rozmiar
├─ points/cp-N.json            punkt: zmiany względem stanu początkowego, liczniki, pliki zewnętrzne
├─ index.json                  pamięć skrótów (rozmiar i czasy pliku → skrót)
└─ settings.json               przełącznik Operatora
```

- Magazyn jest przyrostowy: punkt dopisuje wyłącznie treść, której skrótu jeszcze nie ma. Plik o niezmienionym rozmiarze i czasach nie jest czytany ponownie.
- Stan początkowy przechowuje treść wszystkich plików korzeni w granicach limitów, bo tylko wtedy da się odtworzyć plik zmieniony poza narzędziami sesji.
- Limity: po każdym zapisie punktu najstarsze punkty `auto` i `bezpieczeństwa` są usuwane, dopóki liczba punktów przekracza `MAX_POINTS` albo rozmiar treści `MAX_SIZE_MB`. Punkty ręczne, przypięte, próby i punkt właśnie zapisany zostają. Treść bez odwołań jest usuwana od razu. Gdy sam stan początkowy przekracza limit, wynik `create` podaje `magazyn ponad limit`.
- Pomijane: wnętrze `.git` (zawsze), nazwy z `EXCLUDE`, ścieżki chronione strażnicy rdzenia (licznik `chronione`), katalog sesji leżący w korzeniu. Plik ponad `FILE_MAX_MB` jest śledzony odciskiem rozmiaru i czasu, bez treści: podgląd pokazuje go jako nieodtwarzalny (`?`). Wiersz punktu podaje `pominięte: chronione N, ponad limit rozmiaru N, wykluczone nazwy N`. Wykluczenie działa po nazwie członu ścieżki na dowolnej głębokości (także `src/target`). Punkt zapisuje wykaz pustych katalogów korzeni (pole `empty`); punkt starszego zapisu bez tego pola nie zmienia katalogów przy przywróceniu.
- Korzeń z liczbą plików ponad `MAX_FILES` daje `ERR too_many_files` i nie tworzy punktu (punkt niepełny usuwałby pliki przy przywróceniu).

## 6. Ustawienia Operatora

Zmienne `DANACO_TOOLS_SESSION_CHECKPOINT_<NAZWA>`; przełącznik `settings` (rola Operatora) ma pierwszeństwo przed zmienną dla `mode`, `max_points`, `max_size_mb`.

| Zmienna | Znaczenie | Domyślnie |
|---|---|---|
| `MODE` | `turn` (punkt po każdej turze), `manual` (tylko polecenie `create`), `off` (wyłączone; `create` daje `ERR checkpoint_disabled`) | `turn` |
| `MAX_POINTS` | limit liczby punktów | 100 |
| `MAX_SIZE_MB` | limit rozmiaru treści w magazynie | 2048 |
| `FILE_MAX_MB` | największy plik z treścią w magazynie | 16 |
| `MAX_FILES` | największa liczba plików korzeni | 50000 |
| `EXCLUDE` | nazwy katalogów i plików pomijanych, po przecinku | `node_modules,.venv,venv,__pycache__,.cache,dist,build,target,.next` |
| `ROOTS` | korzenie po dwukropku, gdy brak interfejsu `workspace` | katalog roboczy |

W trybie `manual` i `off` sygnał końca tury kończy się bez punktu i bez zdarzenia. Przywrócenie tworzy punkt bezpieczeństwa w każdym trybie.

## 7. Podłączenie przez integratora

Katalog importuje wyłącznie `native/core` i `native/safety`.

```ts
import { tools as checkpointTools, connectTurnSignal } from "./session/checkpoint/index.ts";

registry.registerAll("session", checkpointTools);
const disconnect = connectTurnSignal(turnSignal, executor);
```

| Element | Kontrakt |
|---|---|
| `connectTurnSignal(signal, executor)` | wywołane raz na starcie sesji, przed pierwszą turą: zleca `create` z `automatic=true`, `turn=0` (stan początkowy), a po każdym sygnale końca tury `create` z `automatic=true`, `turn=N`; każde zlecenie ma rolę Operatora i doręczanie `error` (zdarzenie trafia do agenta tylko przy błędzie); zwraca funkcję odłączającą |
| `TurnSignal` | `onTurnEnd(listener: (turn: { number: number }) => void): () => void`; Code CLI wywołuje odbiorcę po zakończeniu każdej tury agenta głównego z numerem tury |
| usługa `workspace` | `WorkspaceRoots`: `roots(): { path: string; writable: boolean }[]`; używane są korzenie z `writable: true`. Rejestr zbiorczy podaje tu korzenie narzędzia `SessionWorkspace` w trybie zapisu; przestrzeń bez korzeni (pusty wykaz) działa jak brak usługi: obowiązuje zmienna `ROOTS`, a bez niej katalog roboczy |
| bramka uprawnień | `restore` z `plan_id` zgłasza `context.permission` z `sideEffects: "write"` i celem równym wykazowi korzeni |
| `native/services.ts`, `native/index.ts` | wykonane: wpis `workspace` w usługach wykonawcy, `tools` w programie `session`, opcja `turnSignal` funkcji `createNative` wywołująca `connectTurnSignal`, magazyn `session/checkpoint` i rejestr `session/rewind` na liście ścieżek chronionych; punkt `cp-N` tworzy także `SessionWorkspace checkpoint` dla korzenia bez repozytorium |

Do czasu podłączenia sygnału w Code CLI punkty tworzy polecenie konsolowe Operatora `bun native/session/rewind/cli.ts checkpoint create automatic=true turn=N` (opis w `native/session/rewind/README.md`).

## 8. Testy

```bash
cd /danaco-nexus/danaco-projects/danaco-code-mcp/native
bun test session/checkpoint
bun test --coverage session/checkpoint session/rewind
```

`tests/checkpoint.test.ts`: punkt po każdej turze, dokładne przywrócenie (treść, pliki utworzone i usunięte, prawa), odwracalność, plan nieaktualny, alarm zmian zewnętrznych, wiele korzeni, limity liczby i rozmiaru, rola Operatora i tryby, `diff`, `pin`, `label`, `remove`, pliki chronione i duże, dowiązania, limit plików. `tests/safety.test.ts`: zwrot przed wynikiem i wynik ponad limit, kosz sesji i dziennik operacji, wycofanie po błędzie, bramka uprawnień, usunięcie katalogu narzędziem, korzenie ze zmiennej.
