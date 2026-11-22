<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Danaco PromptQuery — kolejka promptów Operatora (`native/prompt-query`)

Dokument opisuje program `prompt-query` z jednym narzędziem `PromptQuery` w katalogu `/danaco-nexus/danaco-projects/danaco-code-mcp/native/prompt-query/`: zasadę działania, polecenia, trwałość, uprawnienia, polecenie konsolowe oraz połączenie, które wykonuje Code CLI i rejestr zbiorczy. Jest samowystarczalny.

## 1. Zasada działania

Kolejka służy Operatorowi, nie agentowi. Gdy model pracuje, Operator zapisuje kolejne wiadomości. Po każdej turze modelu zakończonej raportem końcowym kolejka wydaje dokładnie jedną pozycję — pierwszą w bieżącej kolejności.

| Reguła | Realizacja |
|---|---|
| Jedna pozycja na zakończoną turę | sygnał końca tury zwraca najwyżej jedną pozycję; powtórzony sygnał tej samej tury (`turn_id`) po wydaniu zwraca `turn_used` |
| Niezależnie od czynności w tle | mechanizm nie sprawdza zadań w tle; jedynym warunkiem jest zakończenie tury raportem końcowym, więc pozycja wychodzi także wtedy, gdy zadania agenta nadal działają |
| Nigdy hurtem | kolejna pozycja wychodzi dopiero po sygnale następnej tury |
| Kolejność zmienna po fakcie | pozycja ma stały identyfikator `prompt-N` i zmienny numer kolejny; numer jest miejscem w kolejce, zawsze ciągły od 1 |
| Brak podwójnego wydania | wydanie jest transakcją pod blokadą: pozycja przechodzi do historii, zanim trafi do kanału doręczeń |

## 2. Pliki programu

| Plik | Zawartość |
|---|---|
| `index.ts` | eksport `tools` oraz interfejsy dla Code CLI |
| `tool.ts` | definicja narzędzia `PromptQuery` i jego poleceń |
| `queue.ts` | klasa `PromptQueue`: operacje na kolejce jako transakcje |
| `model.ts` | typy stanu i czyste funkcje zmian kolejności |
| `store.ts` | plik stanu w katalogu sesji: zapis atomowy, blokada, ustawienia |
| `release.ts` | mechanizm wydawania `createPromptRelease` |
| `access.ts` | rola Operatora rdzenia (`context.call.role`) i pomocnicze zgłoszenie `OperatorGate` |
| `render.ts` | wykaz numerowany i teksty wyników |
| `cli.ts` | polecenie konsolowe Operatora |
| `tests/*.test.ts` | testy (`bun test prompt-query`) |

## 3. Polecenia narzędzia

Parametr wyboru `action`, domyślnie `count`. Pozycję wskazuje parametr `item`: stały identyfikator `prompt-N` albo bieżący numer kolejny (`"3"`). Numery w jednym wywołaniu odnoszą się do kolejności sprzed zmiany.

| Polecenie | Parametry | Wynik |
|---|---|---|
| `count` | — | `oczekujące: 3, wydawanie aktywne` |
| `list` | `scope`: `queue`, `history`, `all` (domyślnie `all`) | wykaz numerowany kolejki i historia od najnowszego wpisu |
| `show` | `item` | wiersz metadanych i pełna treść |
| `add` | `content` albo `contents`; `position` (domyślnie koniec; wartość ponad długość oznacza koniec) | `dodano: prompt-5 nr 1` i wykaz kolejki |
| `edit` | `item`, `content` | zmiana treści pozycji oczekującej |
| `move` | `item`, `position` | przeniesienie na wskazane miejsce |
| `first`, `last` | `item` | przeniesienie na początek albo koniec |
| `swap` | `item`, `other` | zamiana dwóch pozycji |
| `order` | `items` — wszystkie pozycje kolejki w nowej kolejności | cała kolejność od nowa |
| `remove` | `item` albo `items` | usunięcie; wpis historii ze stanem `removed` |
| `skip` | `item` (domyślnie pierwsza pozycja) | pominięcie bez wydania; wpis historii ze stanem `skipped` |
| `requeue` | `item` (identyfikator z historii), `position` | nowa pozycja kolejki o tej samej treści i tym samym pochodzeniu (`origin`); pole `source` wskazuje pozycję źródłową |
| `clear` | `scope` (domyślnie `queue`) | wyczyszczenie kolejki (pozycje trafiają do historii jako usunięte), historii albo obu |
| `pause`, `resume` | — | wstrzymanie i wznowienie wydawania; kolejkę nadal można zmieniać |

Każde wywołanie wraca natychmiast z potwierdzeniem `work-N`; wynik nadchodzi zdarzeniem `result`. W kontekście zostaje najwyżej 1000 znaków (parametr `max_chars`), pełny wynik zapisuje rdzeń w `$DANACO_SESSION/native/results/work-N.txt`. Wykaz skraca treść pozycji do 80 znaków w jednym wierszu.

Kody błędów: `operator_required`, `not_found`, `invalid_argument`, `queue_empty`, `queue_full`, `content_too_long`, `queue_busy`, `state_corrupt`.

## 4. Uprawnienia

Decyzja: wywołanie bez roli Operatora może wyłącznie odczytać liczbę pozycji oczekujących i stan wydawania (`count`). Wykaz i podgląd ujawniają treść Operatora przed wydaniem, więc także wymagają roli. Odmowa ma postać `ERR operator_required: Polecenie add wymaga roli Operatora.` i jest zapisywana w dzienniku audytu jako `prompt_query_denied`.

Rolę rozstrzyga rdzeń: `context.call.role === "operator"` (funkcja `hasOperatorRole` rdzenia). Rolę nadaje wyłącznie kod Code CLI opcją wywołania `executor.submit("PromptQuery", wejście, { role: "operator" })`; wejście narzędzia jej nie niesie (pole `role` jest odrzucane jako nieznane). Wywołanie narzędzia przez model agenta głównego przechodzi zwykłą drogą wykonawcy i roli nie otrzymuje, więc treść pochodząca od niego nie zmienia kolejki. `OperatorGate.submit(submit, wejście)` jest pomocniczym zgłoszeniem z rolą: przekazuje funkcji `submit` trzeci argument `{ role: "operator" }`.

**Upoważnienie asystenta.** Rola Operatora nigdy nie pochodzi od modelu, także od modelu asystenta bocznego. Wywołanie zgłoszone przez model koordynatora dostaje od kodu połączeń asystentów wąskie upoważnienie rdzenia `{ role: "assistant", actor: "SubcorAssist" }` (`context.call.role === "assistant"`, `context.call.actor`). Kolejka rozpoznaje je funkcją `requireQueueAccess` (`access.ts`):

| Polecenia | Operator | Asystent z upoważnieniem | Bez roli |
|---|---|---|---|
| `count` | tak | tak | tak |
| `list`, `show` | tak | tak | nie |
| `add`, `move`, `first`, `last`, `swap`, `order` | tak | tak (`ASSISTANT_COMMANDS`) | nie |
| `edit`, `remove`, `skip`, `requeue`, `clear`, `pause`, `resume` | tak | nie (`ERR operator_required`, podpowiedź wymienia polecenia upoważnienia) | nie |

Pozycja dodana przez koordynatora ma trwałe pochodzenie `origin: "SubcorAssist"` (pozycja Operatora: `origin: "operator"`). W wykazie kolejki i historii jest oznaczona nazwą w nawiasach kwadratowych (`2. prompt-3  [SubcorAssist] …`), a podgląd `show` podaje „pochodzenie: koordynator SubcorAssist”. Operator takie pozycje usuwa, pomija i przestawia jak własne; zmiana treści poleceniem `edit` czyni autorem Operatora (`origin: "operator"`), a `requeue` zachowuje pochodzenie pozycji źródłowej. Upoważnienie bez nazwy asystenta (`actor` pusty) nie działa. Wpis audytu `prompt_query_change` zmiany wykonanej z upoważnieniem niesie pole `actor`.

Ochrona stanu: rejestr zbiorczy (`native/index.ts`, `createNative`) dopisuje `$DANACO_SESSION/native/prompt-query` do ścieżek chronionych strażnicy (`DANACO_TOOLS_FILES_PATHS_PROTECTED`), więc narzędzia plików i polecenia terminala wymieniające tę ścieżkę kończą się `ERR protected_path`; strażnica terminala odrzuca uruchomienie `prompt-query/cli.ts` (`ERR operator_required`), także przez `ProgramsRun`. Ścieżka złożona dopiero w trakcie wykonania polecenia nie jest widoczna dla strażnicy tekstu polecenia, dlatego ochrona kolejki nie polega na rozpoznaniu ścieżki:

| Warstwa | Co zapewnia | Kiedy |
|---|---|---|
| pieczęć integralności stanu Operatora (`native/core/seal.ts`, sekcja 13 dokumentu `native/core/README.md`) | integralność: pozycja zmieniona, dopisana albo usunięta poza uprawnionym kodem nigdy nie jest wydawana; `queue.json` wraca do ostatniej wersji zapieczętowanej, a zmiana trafia do dziennika audytu (`seal_violation`) i do Operatora zdarzeniem `escalation` | zawsze |
| izolacja procesów terminala (`native/core/isolation.ts`, ustawienie `DANACO_TOOLS_TERMINAL_ISOLATION`) | poufność: polecenia `Bash` i `PowerShell` nie widzą katalogu `prompt-query` (pusty system plików w pamięci) | gdy samosprawdzenie rdzenia potwierdziło izolację i Operator jej nie wyłączył; stan podaje pulpit `Status` |
| strażnica ścieżek chronionych | odmowa narzędziom plików i poleceniom ze ścieżką widoczną w poleceniu | zawsze |

Granica: integralność zapewnia pieczęć zawsze; poufność treści kolejki wobec procesów terminala zapewnia wyłącznie izolacja. Bez izolacji proces terminala na tym samym koncie może treść kolejki odczytać, lecz jego zmiana pliku nie zostanie zastosowana.

## 5. Trwałość

Obszar: `$DANACO_SESSION/native/prompt-query/`.

| Plik | Zawartość |
|---|---|
| `queue.json` | stan: `version`, `counter`, `turn_counter`, `paused`, `pending`, `history`, `turns` |
| `queue.lock` | blokada między procesami: `{ "pid": …, "at": … }` |
| `released/prompt-N.txt` | pełna treść pozycji wydanej |

Pola pozycji: `id`, `content`, `state` (`pending`, `released`, `skipped`, `removed`), `added_at`, `updated_at`, `closed_at` (chwila wydania, pominięcia albo usunięcia), `released_turn` (tura, po której wydano), `delivered_at` (chwila przekazania do Code CLI), `origin` (pochodzenie treści: `operator` albo nazwa narzędzia asystenta), `source` (identyfikator pozycji źródłowej po `requeue` albo `null`). Czasy w milisekundach epoki. Stan zapisany przed wprowadzeniem pochodzenia jest odczytywany zgodnie: pozycje należą do Operatora, a dawna wartość `origin` staje się polem `source`.

- Zapis atomowy: stan trafia do pliku tymczasowego, który zastępuje `queue.json` operacją zmiany nazwy. Przerwanie procesu zostawia poprzedni albo nowy stan, nigdy niepełny.
- Blokada: plik `queue.lock` powstaje dowiązaniem gotowego pliku, więc nigdy nie jest niepełny. Blokada procesu, który już nie istnieje, nieczytelna albo starsza niż `LOCK_STALE_MS`, jest zdejmowana. Oczekiwanie trwa najwyżej `LOCK_TIMEOUT_MS`, potem błąd `queue_busy`.
- Restart: kolejka i historia są odczytywane z pliku; pozycja wydana jest w historii i nie wraca do kolejki.
- Przerwanie między zapisem wydania a doręczeniem: pozycja pozostaje w historii jako wydana z `delivered_at: null` (wykaz: „bez potwierdzenia doręczenia”). Nie jest wydawana ponownie; Operator przywraca ją poleceniem `requeue`.
- Pieczęć: `queue.json` czyta i zapisuje wyłącznie `sealedFile` rdzenia. Każdy odczyt weryfikuje kod uwierzytelniający liczony kluczem z pamięci procesu Code CLI; plik zmieniony poza uprawnionym kodem jest odrzucany i zastępowany wersją zapieczętowaną. Po restarcie procesu kolejka zgodna z kopią wzorcową (`$DANACO_SESSION/native/seal/prompt-query__queue.json.master`) jest pieczętowana nowym kluczem; kolejka różna od kopii wzorcowej wraca do kopii wzorcowej.
- Uszkodzony `queue.json` zastany przy starcie procesu (bez kopii wzorcowej) daje błąd `state_corrupt` i nie jest nadpisywany; uszkodzenie wprowadzone poza uprawnionym kodem w trakcie pracy jest odrzucane jak każda inna zmiana.
- Jeden proces pieczętujący: kolejkę zmienia proces, który trzyma pieczęć sesji (Code CLI). Proces obok żyjącego posiadacza pieczęci dostaje przy zmianie i przy sygnale końca tury błąd `ERR seal_foreign`; blokada `queue.lock` porządkuje równoczesne zmiany w procesie posiadacza i odczyty innych procesów.

Ustawienia Operatora (zmienne `DANACO_TOOLS_PROMPT_QUERY_<NAZWA>`; wartość błędna daje domyślną):

| Zmienna | Znaczenie | Domyślnie |
|---|---|---|
| `QUEUE_MAX` | największa liczba pozycji oczekujących | 500 |
| `CONTENT_MAX` | największa długość treści pozycji w znakach | 100000 |
| `HISTORY_MAX` | liczba zachowanych wpisów historii; starsze są usuwane | 1000 |
| `LOCK_TIMEOUT_MS` | limit oczekiwania na blokadę | 5000 |
| `LOCK_STALE_MS` | wiek, po którym blokada jest uznawana za porzuconą | 30000 |

## 6. Mechanizm wydawania — połączenie z Code CLI

Podłączenia nie wykonuje ten program. Code CLI tworzy mechanizm raz na sesję i wywołuje go po każdej turze.

```ts
import { createPromptRelease } from "./prompt-query/index.ts";

const release = createPromptRelease({ env, channel, clock }); // env zawiera DANACO_SESSION; channel i clock opcjonalne

const outcome = await release.turnEnded({ turn_id: "tura-42", final_report: true });
// { released: { id, content, origin, text, turn_id, released_at, remaining, path } | null,
//   reason: "released" | "empty" | "paused" | "not_final" | "turn_used", turn_id, remaining }
```

Co i kiedy wywołuje Code CLI:

1. **Kiedy**: po każdej turze zakończonej raportem końcowym, czyli odpowiedzią modelu bez wywołań narzędzi, także po turze zaczętej zdarzeniem zadania w tle. Stan zadań w tle i zdarzenia czekające na wejście do rozmowy nie mają znaczenia. Samo nadejście zdarzenia `result`, `timer` albo `status` nie jest końcem tury i sygnału nie daje.
2. **Co**: jedno wywołanie `release.turnEnded({ turn_id })`. `turn_id` to stały identyfikator tury (do 200 znaków). Bez niego każdy sygnał liczy się jako nowa tura (`auto-N`), więc Code CLI musi wtedy samo gwarantować jeden sygnał na turę.
3. **Tura przerwana albo zakończona błędem**: sygnału nie wysyła się albo wysyła z `final_report: false`; nic nie jest wydawane. Code CLI wysyła `final_report: false` także wtedy, gdy pozycja wydana wcześniej jeszcze czeka w skrzynce doręczeń i nie weszła do rozmowy; następną pozycję wydaje koniec tury, którą zaczęła pozycja czekająca.
4. **Wynik `released`**: Code CLI podaje `released.content` modelowi jako następną wiadomość Operatora i rozpoczyna nową turę. Po tej turze wysyła kolejny sygnał — tak wychodzi następna pozycja.
5. **Wynik `released: null`**: Code CLI nic nie wstrzykuje. Powody: `empty` (kolejka pusta), `paused` (wstrzymana), `turn_used` (ta tura już wydała pozycję), `not_final`.
6. **Pozycja dodana przy bezczynnym modelu**: tura, która niczego nie wydała, nie jest zużyta. Code CLI po zmianie kolejki powtarza sygnał z `turn_id` ostatniej tury zakończonej raportem, także gdy zadania działają w tle; tura, która już wydała pozycję, daje `turn_used`, więc wychodzi najwyżej jedna pozycja na turę.

Zdarzenie kanału doręczeń rdzenia (`DeliveryChannel.deliver`), emitowane przy wydaniu, gdy podano `channel` (albo `release.attach(channel)`):

| Pole | Wartość |
|---|---|
| `type` | `result` |
| `id` | identyfikator pozycji `prompt-N` (nie `work-N`) |
| `tool`, `command` | `PromptQuery`, `release` |
| `text` | wiersz `[Wiadomość Operatora z kolejki, pozycja prompt-N]`, a dla pozycji koordynatora `[Wiadomość koordynatora SubcorAssist z kolejki, pozycja prompt-N]`, i pod nim dosłowna treść, bez limitu znaków |
| `data` | pozycja Operatora: `{ kind: "operator_message", origin: "operator", item_id, turn_id, remaining, content }`; pozycja koordynatora: `{ kind: "assistant_message", origin: "SubcorAssist", … }` (stałe `OPERATOR_MESSAGE`, `ASSISTANT_MESSAGE`) |
| `resultPath` | `$DANACO_SESSION/native/prompt-query/released/prompt-N.txt` |
| `state`, `isError`, `omitted`, `durationMs` | `done`, `false`, `0`, `0` |

Code CLI rozpoznaje wiadomość Operatora po `data.kind === "operator_message"` i wstawia ją do rozmowy jako wiadomość Operatora, a nie jako wynik narzędzia. Pozycja koordynatora (`data.kind === "assistant_message"`) nie jest wiadomością Operatora: rejestr zbiorczy doręcza ją zdarzeniem `assistant` (`executor.assistantMessage`, pole `actor`), a pozycję Operatora zdarzeniem `operator`; Code CLI wstawia ją do rozmowy z nagłówkiem koordynatora. Wystarczy jedna z dróg: wartość zwrócona przez `turnEnded` albo zdarzenie kanału.

Rola Operatora dla poleceń narzędzia:

```ts
executor.submit("PromptQuery", { action: "add", content: "…" }, { role: "operator" }); // polecenie wpisane przez Operatora
// w rejestrze zbiorczym: native.operator("PromptQuery", { action: "add", content: "…" })
```

Rolę wolno nadać wyłącznie poleceniu wpisanemu przez Operatora w interfejsie Code CLI. Wywołania narzędzi pochodzące od modelu idą przez `executor.submit` bez roli.

## 7. Połączenie w rejestrze zbiorczym

Połączenie jest wykonane w `native/index.ts`:

1. wpis `"prompt-query": promptQueryTools` w obiekcie `programs`;
2. metoda `native.operator(narzędzie, wejście)` zgłasza wywołanie z rolą Operatora rdzenia;
3. `native.promptRelease` to mechanizm `createPromptRelease({ env, clock, channel })`; jego zdarzenie wydania rejestr zbiorczy zamienia na zdarzenie `operator` rdzenia (`executor.operatorMessage({ id, text, tool: "PromptQuery", command: "release", messagePath, data })`), więc Code CLI otrzymuje wiadomość Operatora jako zdarzenie typu `operator`, a nie `result`;
4. obszar `$DANACO_SESSION/native/prompt-query` jest ścieżką chronioną strażnicy.

## 8. Polecenie konsolowe Operatora

```bash
cd /danaco-nexus/danaco-projects/danaco-code-mcp/native
bun prompt-query/cli.ts --session /ścieżka/katalogu/sesji add "Uruchom testy" "Zrób rewizję"
bun prompt-query/cli.ts list            # sesja ze zmiennej DANACO_SESSION
```

```
Kolejka: 2, wydawanie aktywne
1. prompt-1  Uruchom testy
2. prompt-2  Zrób rewizję
Historia: pusta
```

| Polecenie | Działanie |
|---|---|
| `count` | liczba pozycji oczekujących i stan wydawania |
| `list [queue\|history\|all]` | wykaz numerowany i historia |
| `show POZYCJA` | pełna treść i metadane |
| `add TREŚĆ...` | każdy argument to jedna pozycja; `-` czyta jedną treść ze standardowego wejścia |
| `edit POZYCJA TREŚĆ` | zmiana treści; `-` czyta ze standardowego wejścia |
| `move POZYCJA MIEJSCE`, `first POZYCJA`, `last POZYCJA` | przeniesienia |
| `swap POZYCJA POZYCJA`, `order POZYCJA...` | zamiana i cała kolejność od nowa |
| `remove POZYCJA...`, `skip [POZYCJA]`, `requeue POZYCJA` | usunięcie, pominięcie, ponowne wstawienie |
| `clear [queue\|history\|all]`, `pause`, `resume` | wyczyszczenie, wstrzymanie, wznowienie |

Opcje: `--session KATALOG`, `--position N` (dla `add` i `requeue`), `--json` (stan kolejki po poleceniu jako JSON; bez terminala polecenie `count` podaje w tej postaci wyłącznie liczbę pozycji i stan wydawania), `--help`; `--` kończy opcje. Kody wyjścia: 0 sukces, 1 błąd polecenia, 2 błędne użycie.

Polecenia inne niż `count` wymagają terminala: co najmniej jeden ze strumieni standardowych musi być terminalem. Proces uruchomiony przez narzędzie agenta ma strumienie przekierowane i dostaje `ERR operator_required`. Jest to zabezpieczenie pomocnicze; granicę wyznacza polityka Code CLI z sekcji 4.

Polecenie konsolowe jest osobnym procesem i nie zna klucza pieczęci procesu Code CLI. Gdy sesję obsługuje działający proces Code CLI, polecenia odczytu działają, a polecenie zmieniające kolejkę kończy się `ERR seal_foreign` (zmianę wykonuje się w Code CLI: `native.operator("PromptQuery", …)`). Bez działającego procesu Code CLI polecenie konsolowe samo pieczętuje stan, a następny proces Code CLI przyjmuje go po weryfikacji z kopią wzorcową.

## 9. Testy i kontrole

```bash
cd /danaco-nexus/danaco-projects/danaco-code-mcp/native
bun test prompt-query --coverage     # testy z pokryciem
bun run typecheck                    # kontrola typów
bun core/scripts/check.ts all        # nazwy, nagłówki, licencje
```

Testy tworzą katalogi sesji w `$TMPDIR` i usuwają je po zakończeniu. Obejmują: pięć pozycji i pięć zakończeń tur, zmianę kolejności po zapisie, wstrzymanie, brak podwójnego wydania po restarcie i przy równoczesnych sygnałach (także z osobnych procesów), odmowę bez roli Operatora, natychmiastowy powrót wywołania, limit wyniku i zapis w katalogu sesji.
