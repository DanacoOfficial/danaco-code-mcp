<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Ponowne wykonanie tury (`native/session/rewind`)

Narzędzie `SessionRewind` programu `session`: „powtórz inaczej” (`retry`) i „rewind and change” (`change`). Cofa pliki do punktu kontrolnego sprzed tury, obcina rozmowę i przekazuje wiadomość Operatora do ponownego wykonania. Uruchamia je wyłącznie Operator; agent nie może cofać ani powtarzać własnych tur. Manifest: `PROGRAM.md`, licencja: `LICENSE`. Magazyn punktów opisuje `native/session/checkpoint/README.md`.

## 1. Model

| Pojęcie | Znaczenie |
|---|---|
| tura | numer kolejny wiadomości Operatora w bieżącej rozmowie, od 1; po obcięciu rozmowy do tury N następna tura ma znowu numer N |
| punkt sprzed tury | dla tury 1 stan początkowy `cp-0`, dla tury N najnowszy punkt `auto` tury N−1; brak punktu daje `ERR point_missing` (wymagany tryb `turn` narzędzia `SessionCheckpoint`) |
| próba `N.k` | stan plików sprzed cofnięcia tury N zapisany jako punkt rodzaju `próba` (nie podlega usuwaniu ponad limit) razem z odciętą częścią rozmowy; służy do porównania i przyjęcia |
| próba przyjęta | próba wybrana poleceniem `adopt` jako obowiązująca; stan dotychczasowy staje się kolejną próbą |

## 2. Polecenia i parametry

Parametr wyboru: `action` (domyślnie `list`). Każde polecenie wymaga roli Operatora: wywołanie bez roli rdzeń odrzuca w potwierdzeniu (`ERR operator_required`) i nie tworzy zadania.

| Polecenie | Parametr | Znaczenie | Domyślnie |
|---|---|---|---|
| `retry` | `hint` | wskazówka albo wariant podejścia; wymagana w podglądzie | brak |
| | `plan_id`, `confirm_external` | wykonanie planu; potwierdzenie alarmu | brak; `false` |
| `change` | `turn`, `message` | tura docelowa i nowa treść polecenia; wymagane w podglądzie | brak |
| | `plan_id`, `confirm_external` | jak w `retry` | brak; `false` |
| `list` | — | tury, punkty i próby | — |
| `compare` | `attempt`, `against`, `patch` | próba, druga próba, różnice treści | wymagany; stan bieżący; `false` |
| `adopt` | `attempt` | próba do przyjęcia; wymagana w podglądzie | brak |
| | `plan_id`, `confirm_external` | jak w `retry` | brak; `false` |
| `preview` | `turn` | tura, do której nastąpiłby powrót | ostatnia tura |

## 3. Przebieg

`retry` dotyczy zawsze ostatniej tury (także tury w toku), `change` dowolnej tury od 1 do ostatniej. Oba polecenia mają ten sam przebieg.

Podgląd (bez `plan_id`):

```text
!!! ALARM: plików zmienionych po punkcie poza narzędziami sesji: 1 — cofnięcie nadpisze te zmiany; wykonanie wymaga confirm_external=true !!!
plan-4 cofnięcie tury 3 do cp-5: zmienione 2, utworzone 0, usunięte 1 | zadania w tle do zatrzymania 1
wykonanie: SessionRewind action=retry plan_id=plan-4 confirm_external=true
nowa wiadomość: popraw walidację Wskazówka Operatora do ponownego wykonania: bez zmiany schematu
wiadomość tury 3: popraw walidację
zadania: work-12 Bash
! M /repo/src/form.ts
M /repo/src/schema.ts
D /repo/src/extra.ts
```

Wykonanie (z `plan_id`), w tej kolejności:

1. Kontrola planu: rodzaj polecenia (`ERR plan_mismatch`), potwierdzenie alarmu (`ERR external_changes`), zgoda bramki uprawnień, niezmienność plików od podglądu (`ERR plan_stale`).
2. Zatrzymanie tury w toku (`ConversationControl.stop`) i zadań w tle zleconych od początku cofanej tury (`context.work.stop`); bez znanego początku tury zatrzymywane są wszystkie zadania niezakończone poza poleceniami sterującymi.
3. Zapis stanu bieżącego jako próby `N.k` (punkt rodzaju `próba`).
4. Przywrócenie plików do punktu sprzed tury na warstwie `native/safety` (kosz sesji, migawki, operacje `op-N`), z kontrolą zgodności po zapisie.
5. Punkty `auto` cofniętych tur zmieniają rodzaj na `bezpieczeństwa` z dopiskiem „(cofnięta)”: przestają wyznaczać tury, pozostają do przywrócenia.
6. Obcięcie rozmowy: `ConversationControl.truncate(N)` usuwa turę N i późniejsze; identyfikator odciętej części trafia do próby.
7. Przekazanie wiadomości: `ConversationControl.inject(treść)`. W `retry` treścią jest pierwotna wiadomość tury, pusty wiersz i `Wskazówka Operatora do ponownego wykonania: <hint>`; w `change` treść z parametru `message`.

```text
cofnięto tury 3 do cp-5: zmienione 2, utworzone 0, usunięte 1 | zgodność pełna
poprzednia próba 3.1 zachowana w cp-9 | porównanie: SessionRewind action=compare attempt=3.1 | przywrócenie: SessionRewind action=adopt attempt=3.1
rozmowa: usunięte tury: 1; wiadomość przekazana do wykonania
zatrzymane zadania: work-12
```

`retry` cofa wyłącznie zmiany ostatniej tury: stanem docelowym jest punkt `auto` tury poprzedniej, więc zmiany tur wcześniejszych zostają.

`adopt` przywraca pliki do punktu próby (dwa kroki jak wyżej), zapisuje stan dotychczasowy jako kolejną próbę, tworzy punkt `auto` ostatniej tury próby, przywraca punkty `auto` tur pośrednich próby wycofane przy jej zachowaniu (pole `retired` próby), dzięki czemu po przyjęciu próby obejmującej kilka tur można cofnąć ostatnią turę i każdą turę wewnątrz zakresu, a także, gdy próba ma zachowaną część rozmowy, a interfejs ma metodę `restore`, przywraca tę część rozmowy. `compare` podaje zestawienie i pliki (`M +3 −1 /ścieżka`) oraz opis prób: rodzaj cofnięcia, zakres tur, wskazówkę.

## 4. Interfejs sterowania rozmową

Obcięcie rozmowy i ponowne wykonanie tury należą do pętli rozmowy Code CLI. Narzędzie zna wyłącznie wąski interfejs pobierany przez `context.service<ConversationControl>("conversation")` (typy eksportuje `index.ts`):

```ts
interface ConversationTurn { number: number; message: string; startedAt: number; endedAt: number | null }

interface ConversationControl {
  turns(): readonly ConversationTurn[];
  stop(reason: string): Promise<void>;
  truncate(turn: number): Promise<{ branch: string | null; removed: number }>;
  inject(message: string): Promise<void>;
  restore?(branch: string): Promise<{ restored: boolean; branch: string | null }>;
}
```

| Metoda | Kontrakt po stronie Code CLI |
|---|---|
| `turns()` | tury bieżącej rozmowy rosnąco; `startedAt` w ms zegara wykonawcy (porównywane z `WorkRecord.acceptedAt`), `endedAt: null` dla tury w toku |
| `stop(reason)` | przerywa generowanie tury agenta głównego i zatrzymuje jej zadania w tle; nie zatrzymuje wywołania `SessionRewind`, które o to prosi; obietnica spełnia się po zatrzymaniu |
| `truncate(turn)` | usuwa z rozmowy wiadomość Operatora tury `turn` i wszystko po niej; `removed` to liczba usuniętych tur; `branch` to identyfikator zachowanej odciętej części albo `null`, gdy Code CLI jej nie zachowuje |
| `inject(message)` | wstawia wiadomość jako wiadomość Operatora i rozpoczyna turę o numerze `turn`; po jej zakończeniu sygnał końca tury tworzy punkt `auto` |
| `restore(branch)` | opcjonalna: zastępuje koniec rozmowy zachowaną częścią; zwraca identyfikator części zastąpionej |

Podłączenie przez integratora:

```ts
import { tools as rewindTools } from "./session/rewind/index.ts";

registry.registerAll("session", rewindTools);
new Executor({ registry, services: { conversation: conversationControl, workspace: workspaceRoots }, … });
executor.submit("SessionRewind", { action: "retry", hint }, { role: "operator" });
```

- Rolę Operatora nadaje wyłącznie kod Code CLI przy wywołaniu z panelu albo z klawiatury Operatora (przycisk „powtórz inaczej”, polecenie cofnięcia do tury). Wynik wywołania z rolą Operatora rdzeń zapisuje w obszarze `operator-results` katalogu sesji.
- Klient okienkowy pokazuje podgląd (pierwsze wywołanie), a po potwierdzeniu Operatora wysyła drugie wywołanie z `plan_id` i, gdy podgląd zaczyna się alarmem, z `confirm_external=true`.
- Bez interfejsu `conversation` narzędzie cofa pliki, zachowuje próbę i zwraca wiadomość do ponownego wysłania; `list` podaje `rozmowa niepodłączona`, a tury są wyznaczane z punktów `auto`.
- Symulacja interfejsu do testów: `tests/support.ts` (`FakeConversation`).

## 5. Polecenie konsolowe Operatora

Do czasu podłączenia w kliencie okienkowym oba narzędzia obsługuje polecenie:

```bash
cd /danaco-nexus/danaco-projects/danaco-code-mcp
bun native/session/rewind/cli.ts [--session KATALOG] checkpoint|rewind POLECENIE [parametr=wartość ...]
bun native/session/rewind/cli.ts checkpoint create label="przed zmianą"
bun native/session/rewind/cli.ts checkpoint restore checkpoint_id=cp-3
bun native/session/rewind/cli.ts rewind retry hint="inne podejście"
bun native/session/rewind/cli.ts rewind retry plan_id=plan-2 confirm_external=true
```

Wartość parametru jest czytana jako JSON, a gdy nie jest poprawnym JSON, jako napis. Korzenie pochodzą ze zmiennej `DANACO_TOOLS_SESSION_CHECKPOINT_ROOTS` albo z katalogu roboczego. Polecenie działa z rolą Operatora, dlatego wymaga terminala i odmawia pracy, gdy uruchomiło je narzędzie agenta (`launchedByTool` rdzenia): `ERR operator_required`. Kody wyjścia: 0 sukces, 1 błąd polecenia, 2 błędne użycie.

## 6. Dane w katalogu sesji

`$DANACO_SESSION/native/session/rewind/ledger.json`: `attempts` (`id`, `turn`, `number`, `through` — ostatnia tura objęta próbą, `point`, `at`, `reason` — `retry`, `change`, `adopt`, `message`, `hint`, `branch`, `retired` — wycofane punkty automatyczne tur próby: `turn`, `point`) oraz `adopted` (numer tury → próba przyjęta). Dziennik audytu rdzenia dostaje wpisy `rewind_retry`, `rewind_change`, `rewind_adopt`.

## 7. Testy

```bash
cd /danaco-nexus/danaco-projects/danaco-code-mcp/native
bun test session/rewind
```

`tests/rewind.test.ts`: `retry` cofa wyłącznie ostatnią turę i zachowuje próbę, `compare`, `adopt` w obie strony, `change` obcina rozmowę od wybranej tury (także od tury 1), odmowa bez roli Operatora dla każdego polecenia, zatrzymanie zadań w tle, praca bez sterowania rozmową, błędy wejścia. `tests/cli.test.ts`: polecenie konsolowe z rolą Operatora, odmowa bez terminala, błędy użycia.
