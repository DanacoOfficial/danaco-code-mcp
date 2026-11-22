<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Agent debugowania w pracy ciągłej (`native/agents/debug`)

Narzędzie `AgentDebug` uruchamia agenta, który czyta wszystkie wiersze wszystkich plików zakresu jednego repozytorium, szuka przyczyny błędu i może poprawiać odczytany kod. Reguły pracy agenta egzekwuje kod narzędzia, nie treść zadania: agent nie ma drogi, by zakończyć pracę przed pełnym pokryciem, użyć innego narzędzia albo wyjść poza repozytorium.

Agent nie jest osobnym procesem. Pętlę wykonawczą prowadzi samo narzędzie w zadaniu `work-N` polecenia `start`; kolejne kroki modelu dostarcza usługa `agent_debug_model` podłączana przez Code CLI (sekcja „Podłączenie”).

## Polecenia

Parametr wyboru: `action` (wymagany).

| Polecenie | Parametry | Wynik w kontekście |
|---|---|---|
| `start` | `repository` (katalog główny repozytorium git, wymagany), `goal` (cel debugowania albo opis błędu, 10–20000 znaków, wymagany), `scope` (do 50 wzorców glob ścieżek względnych; domyślnie wszystkie pliki tekstowe śledzone), `time_limit_s` (0 = bez limitu, domyślnie 0), `token_limit` (0 = bez limitu, domyślnie 0), `model` (nazwa przekazywana usłudze modelu) | wynik końcowy przebiegu: wiersz stanu, potwierdzenie pełnego pokrycia albo wykaz nieodczytanych wierszy, ustalenia, edycje z identyfikatorami cofnięcia, katalog przebiegu |
| `status` | `run_id` (domyślnie najnowszy przebieg) | `run-1 pracuje: pokrycie 41.6%, plików 1/4 (pozostało 3), wierszy 5/12 (pozostało 7), edycji 0, ustaleń 0, kroków 1, czas 2s, tokeny 15, limit: bez limitu` |
| `coverage` | `run_id` | `run-1 pokrycie 41.6%: nieodczytanych plików 3, wierszy 7`, potem wiersz `ścieżka: zakresy` na plik |
| `findings` | `run_id` | `run-1 ustaleń 1`, potem ustalenia z dowodem |
| `stop` | `run_id` (wymagany), `reason` | potwierdzenie; wynik końcowy z wykazem braków przychodzi zdarzeniem `result` zadania `start` |
| `list` | brak | wiersz na przebieg: identyfikator, stan, pokrycie, pliki, edycje, ustalenia, czas, uruchamiający, repozytorium |

`start` należy do puli równoległości `agent`; pozostałe polecenia są sterujące i startują od razu. Każde wywołanie wraca natychmiast z potwierdzeniem `work-N`; narzędzie nie ma parametru oczekiwania.

Stany przebiegu (`data.state` i pole `state` wpisu): `working` (pracuje), `complete` (ukończony, pełne pokrycie), `unfinished` (niedokończony, wyczerpany limit), `stopped` (zatrzymany), `failed` (błąd usługi modelu albo utrata zadania prowadzącego).

## Zdarzenia

| Zdarzenie | Kiedy | Treść |
|---|---|---|
| `notice`, temat `start` | po ustaleniu zakresu | `run-1 uruchomiony: plików 4, wierszy 12, limit: bez limitu.`; `data.run` |
| `notice`, temat `progress` | po przekroczeniu 25%, 50% i 75% pokrycia | wiersz stanu |
| `notice`, temat `stall` | co `STALL_NOTICE` kolejnych odrzuconych prób zakończenia bez postępu odczytu | liczba prób i pokrycie; przebieg trwa dalej |
| `timer`, `status` | timer długich zadań rdzenia | notatka `run-1 pokrycie 41.6% kroków 7` |
| `result` | koniec przebiegu | wynik końcowy; `data`: `run`, `state`, `complete`, `totals`, `findings`, `edits`, `unread` (do 200 plików), `directory` |

## Blokada końca tury

Odpowiedź modelu bez wywołań narzędzi jest próbą zakończenia tury. Rozstrzyga ją `DebugSession.endTurn`:

1. Rejestr jest uzgadniany z plikami na dysku (`refreshScope`).
2. Przy pokryciu poniżej 100% próba jest odrzucana. Agent dostaje wiadomość `Tura nie może się zakończyć: pokrycie 25.0% (wierszy 3 z 12, plików 1 z 4). Nieodczytane:` z wykazem do 30 plików (`ścieżka: zakresy`) i nakazem kontynuacji, a pętla wykonuje następny krok bez udziału uruchamiającego.
3. Przy pełnym pokryciu agent musi podać blok ustaleń; brak bloku albo ustalenia niezgodne ze schematem dają do trzech próśb o poprawę, po czym przebieg kończy się z adnotacją.

Pełne pokrycie oznacza równość liczb całkowitych: liczba wierszy odczytanych równa liczbie wierszy wszystkich plików zakresu. Treść odpowiedzi agenta nie wpływa na rozstrzygnięcie.

### Rejestr pokrycia

- Do pokrycia liczą się wyłącznie wiersze, które narzędzie `Read` agenta umieściło w wyniku w całości. Wynik `SearchContent` i `SearchFile` nie zmienia pokrycia.
- Strona odczytu ma najwyżej `PAGE_LINES` wierszy i `PAGE_CHARS` znaków (domyślnie 2000 i 200 000), niezależnie od limitu 1000 znaków wyników narzędzi rejestru. Wiersz, który nie mieści się w stronie, nie jest ucinany: strona kończy się przed nim, a nagłówek wyniku podaje `dalej: offset=N`.
- Wiersz dłuższy niż strona jest czytany odcinkami (`offset`, `column`). Liczy się po dostarczeniu wszystkich odcinków po kolei; odcinek z pominięciem znaków jest zwracany z adnotacją i nie zmienia pokrycia.
- `Read` nie ma trybu nagłówka ani parametru limitu znaków.
- Zmiana pliku po odczycie (edycja agenta albo zmiana z zewnątrz, wykrywana po rozmiarze, czasie modyfikacji i skrócie SHA-256) unieważnia pokrycie: zachowują je tylko niezmienione wiersze początku i końca pliku, pozostałe wymagają ponownego odczytu.
- Plik usunięty, zamieniony poza agentem na binarny albo na dowiązanie symboliczne w trakcie pracy ma zero wierszy do odczytu; po przywróceniu wymaga odczytu w całości.
- `Edit` odrzuca zmianę wprowadzającą znak zerowy albo treść binarną (`ERR binary_content`). Plik, który mimo to przestał być tekstem po edycji agenta, pozostaje w zakresie jako nieodczytany w całości i blokuje koniec tury do przywrócenia treści.

## Narzędzia agenta

Lista `ALLOWED_TOOLS` jest stałą w `types.ts`: `SearchFile`, `SearchContent`, `Read`, `Edit`. Żadna zmienna środowiska ani parametr jej nie zmienia. Wywołanie innej nazwy (terminal, sieć, programy, podagenci, zadania, usuwanie, zapis nowych plików, git, harmonogram, także nazwa różniąca się wielkością liter) zwraca `ERR tool_blocked`, niczego nie wykonuje i trafia do dziennika audytu (`debug_tool_blocked`) oraz licznika `blockedCalls`.

| Narzędzie | Parametry | Zasady |
|---|---|---|
| `SearchFile` | `pattern`, `limit` | wzorzec glob dopasowywany do wykazu plików śledzonych ustalonego przy starcie |
| `SearchContent` | `pattern`, `glob`, `case_insensitive`, `limit` | wyrażenie regularne dopasowywane do wierszy plików śledzonych; wynik `ścieżka:wiersz: treść` |
| `Read` | `file_path`, `offset`, `limit`, `column` | wynik: nagłówek `ścieżka wiersze A-B z N; dalej: offset=B+1`, potem `numer<TAB>treść` |
| `Edit` | `file_path`, `old_string`, `new_string`, `replace_all`, `intended` | plik musi istnieć, wszystkie wiersze zastępowanego fragmentu muszą być odczytane (`ERR unread_fragment` z zakresem wierszy); zapis przez `applyChanges` warstwy `native/safety`: migawka, kontrola składni z samoczynnym wycofaniem, operacja `op-N` cofana narzędziem `Undo` |

Wyniki `Read` i `SearchContent` przechodzą przez maskowanie sekretów rdzenia; pliki chronione przez strażnicę ścieżek są pomijane w zakresie i w wyszukiwaniu oraz odrzucane przy odczycie.

## Granica repozytorium

`Boundary` (`boundary.ts`) rozstrzyga każdą ścieżkę i każdy wzorzec agenta. Odrzucane są (`ERR outside_repository`): człon `..`, ścieżka bezwzględna poza repozytorium, ścieżka zaczynająca się od `~`, znak zerowy, ścieżka prowadząca poza repozytorium po rozwiązaniu dowiązań (plik albo katalog pośredni), wzorzec bezwzględny i wzorzec z członem `..`. Wnętrze katalogu `.git` jest zablokowane (`ERR blocked_path`). Wyszukiwanie działa na wykazie plików śledzonych, więc wzorzec nie sięga poza repozytorium także wtedy, gdy przeszedłby kontrolę. `SearchContent` i uzgadnianie rejestru nie czytają pliku, którego ścieżka prowadzi przez dowiązanie symboliczne (także śledzonego albo podmienionego w trakcie pracy): treść spoza repozytorium nie trafia do agenta tą drogą.

## Zakres plików

Zakres powstaje przy starcie i jest zapisywany w `scope.json`: wynik `git ls-files --cached` w przypisanym repozytorium, zawężony wzorcami `scope`, bez plików binarnych, chronionych, dowiązań symbolicznych i plików nieobecnych w drzewie roboczym (liczniki w polu `skipped`). Pliki ignorowane i nieśledzone do zakresu nie należą. Plik spoza zakresu, ale wewnątrz repozytorium, agent może odczytać i po odczycie edytować; nie wpływa on na procent pokrycia. Agent nie tworzy plików, więc zakres nie rośnie.

`repository` musi być katalogiem głównym repozytorium (`git rev-parse --show-toplevel`); podkatalog jest odrzucany z podaniem katalogu głównego.

## Limity i zatrzymanie

- Bez limitu (domyślnie) przebieg trwa do pełnego pokrycia. Kolejne odrzucone próby zakończenia nie kończą pracy; po każdych `STALL_NOTICE` próbach bez postępu uruchamiający dostaje zdarzenie `stall`.
- `time_limit_s`: po upływie czasu (zegar rdzenia) bieżący krok modelu dostaje sygnał przerwania, a przebieg kończy się stanem `unfinished` z powodem `limit czasu N s`.
- `token_limit`: suma tokenów wejścia i wyjścia zgłoszonych przez usługę modelu; gdy usługa ich nie podaje, narzędzie szacuje je z liczby znaków (4 znaki na token) i oznacza `(szac.)`. Po przekroczeniu stan `unfinished` z powodem `limit tokenów N`.
- `stop`: uruchamiający (ten sam znacznik: `operator` albo `agent:<numer>` z `DANACO_TOOLS_AGENTS_NUMBER`, `DANACO_SUBAGENT_NUMBER`, w przeciwnym razie `agent:main`) albo wywołanie z rolą Operatora. Inny wywołujący dostaje `ERR not_launcher`.
- Wynik stanu `unfinished` i `stopped` zawiera wykaz nieodczytanych plików i zakresów wierszy (w tekście do 20 plików, pełny w `coverage.json`).

## Ustalenia

Agent zgłasza ustalenia w dowolnej odpowiedzi blokiem:

````
```json
{"findings":[{"place":"ścieżka/pliku:wiersz","description":"opis","evidence":"dowód z kodu","edit":"op-N albo null"}]}
```
````

Kontrola: `place` w postaci `ścieżka:wiersz` albo `ścieżka:wiersz-wiersz` wskazuje plik znany rejestrowi i wiersze w jego granicach; `description` i `evidence` niepuste, do 2000 znaków; `edit` to `null` albo identyfikator edycji wykonanej w tym przebiegu. Ustalenia odrzucone wracają do agenta z powodem. Ustalenie o tym samym miejscu i opisie zastępuje wcześniejsze.

## Pliki w katalogu sesji

```
$DANACO_SESSION/native/agents/debug/run-N/
├─ record.json       wpis przebiegu: stan, pokrycie, limity, kroki, tokeny, edycje, liczniki
├─ scope.json        wzorce, pliki zakresu (ścieżka, liczba wierszy, skrót), pliki pominięte
├─ coverage.json     nieodczytane pliki i zakresy wierszy w chwili zakończenia
├─ findings.json     ustalenia przyjęte
├─ edits.json        edycje: operacja, plik, wiersze, liczba dodanych i usuniętych
└─ transcript.jsonl  pełna rozmowa agenta (wiadomości, wywołania, wyniki narzędzi)
```

## Podłączenie

Do czasu podłączenia usługi modelu polecenie `start` kończy się błędem `ERR service_missing`; pozostałe polecenia działają.

### Usługa modelu `agent_debug_model`

```ts
import type { DebugModel } from "./agents/debug/index.ts";

const model: DebugModel = {
  async step({ run, model, messages, tools, signal }) {
    // jedno żądanie do modelu z wiadomościami i opisami czterech narzędzi
    return { text, calls: [{ id, name, input }], inputTokens, outputTokens };
  },
};
new Executor({ services: { agent_debug_model: model } });
```

Wymagania wobec usługi: przekazuje modelowi wyłącznie narzędzia z `tools`; treść wiadomości roli `tool` przekazuje w całości; przerywa żądanie po `signal`; nie wykonuje żadnego narzędzia sama. Wiadomości: `{ role: "user", text }`, `{ role: "assistant", text, calls }`, `{ role: "tool", callId, name, text, isError }`. Po skróceniu rozmowy (`CONTEXT_CHARS`) druga wiadomość roli `user` zawiera streszczenie stanu; usługa łączy sąsiednie wiadomości tej samej roli, jeżeli wymaga tego model.

### Interfejs blokady dla własnej pętli Code CLI

Gdy Code CLI prowadzi agenta debugowania własną pętlą, podłącza `TurnEndLock` (`DebugSession`):

| Punkt pętli Code CLI | Wywołanie |
|---|---|
| lista narzędzi agenta | `lock.tools()` |
| każde wywołanie narzędzia przez model | `await lock.call(name, input)`; wynik `{ text, isError }` trafia do modelu bez zmian |
| każda próba zakończenia tury | `lock.endTurn(text)`; przy `allowed: false` pole `text` jest dopisywane jako wiadomość użytkownika, a tura trwa dalej |

### Rejestr zbiorczy

`native/index.ts` dołącza `tools` z `native/agents/debug/index.ts` do programu `agents` (wykonane; test `native/tests/extra.test.ts`). Usługę `agent_debug_model` Code CLI podaje w `options.services` funkcji `createNative`. Strażnica rdzenia w kontekście narzędzia zna przestrzeń roboczą sesji, więc edycja agenta w korzeniu tylko do odczytu jest odrzucana (`ERR workspace_read_only`), a edycje cofa `Undo` warstwy `native/safety`. Polecenie `start` ma znacznik puli `agent`, polecenia `status`, `coverage`, `findings`, `stop`, `list` znacznik `control`. Wywołanie Operatora (panel, polecenie z klawiatury) Code CLI zleca jako `native.operator("AgentDebug", wejście)`.

## Zmienne Operatora (`DANACO_TOOLS_AGENTS_DEBUG_<NAZWA>`)

| Zmienna | Znaczenie | Domyślnie |
|---|---|---|
| `PAGE_LINES` | najwyższa liczba wierszy strony odczytu | 2000 |
| `PAGE_CHARS` | najwyższa liczba znaków strony odczytu (najmniej 200) | 200000 |
| `CONTEXT_CHARS` | rozmiar rozmowy, po którego przekroczeniu najstarsze kroki są zastępowane streszczeniem stanu (najmniej 2000) | 600000 |
| `MAX_PARALLEL` | najwyższa liczba równocześnie pracujących przebiegów sesji | 4 |
| `STALL_NOTICE` | liczba odrzuconych prób zakończenia bez postępu między zdarzeniami `stall` | 10 |

## Granice rozwiązania

- Wyrażenie regularne `SearchContent` wykonuje interpreter JavaScript w procesie Code CLI; wzorzec ma do 500 znaków, a dopasowanie obejmuje pierwsze 2000 znaków wiersza.
- Edycja agenta jest jednokrokowa (bez podglądu z identyfikatorem planu): każda ma migawkę i identyfikator `op-N` do cofnięcia narzędziem `Undo`, a zmiana poza elementem docelowym jest wstrzymywana alarmem warstwy `native/safety` do potwierdzenia parametrem `intended`.
- Stan pracującego przebiegu (rejestr pokrycia) żyje w pamięci procesu; po utracie zadania prowadzącego przebieg dostaje stan `failed` i nie jest wznawiany.

## Testy

`cd native && bun test agents/debug/tests`; pokrycie: `bun test agents/debug/tests --coverage`. Model zastępuje zaślepka `scripted` z `tests/helpers.ts` (kroki ze skryptu), repozytorium próbne powstaje w `$TMPDIR`.

| Plik | Zakres |
|---|---|
| `tests/gate.test.ts` | blokada końca tury, wykaz braków, koniec dokładnie przy 100%, praca bez limitu, obejścia pokrycia, zmiana pliku po odczycie, ustalenia |
| `tests/tools.test.ts` | odrzucenie narzędzi spoza listy, ścieżki poza repozytorium, edycja nieodczytanego fragmentu, unieważnienie pokrycia po edycji, wyszukiwanie |
| `tests/run.test.ts` | natychmiastowy zwrot, zdarzenia, limity czasu i tokenów, uruchomienie i zatrzymanie przez agenta i Operatora, polecenia, zakres, odmowy uruchomienia, skracanie rozmowy |
| `tests/units.test.ts` | rejestr pokrycia, granica repozytorium, ustawienia, pętla i blokada bez wykonawcy |
