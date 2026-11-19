---
name: agent-merge
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu agent"
metadata:
  tool: AgentMerge
  plugin: agent
  version: "1.1.0"
---

# AgentMerge

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

Polecenie wybiera parametr `action` (domyślnie `preview`).

### `preview`

kontrola zakresu i konfliktów, plan scalenia

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `number` | integer | nie | Numer agenta w tle; worktree, drzewo główne i zakres zapisu pochodzą z jego rekordu. Domyślnie brak. |
| `worktree` | string | nie | Katalog worktree ze zmianami, gdy nie podano number. Domyślnie brak. |
| `directory` | string | nie | Katalog drzewa głównego. Domyślnie katalog agenta albo katalog roboczy sesji. |
| `write_scope` | array<string> | nie | Katalogi i pliki, które wolno zmienić, gdy rekord agenta nie ma zakresu. Domyślnie brak (bez kontroli zakresu). |
| `files` | array<string> | nie | Przenosi wyłącznie wskazane pliki i katalogi. Domyślnie wszystkie zmienione. |
| `committed_only` | boolean | nie | Przenosi stan zatwierdzony w gałęzi worktree bez zmian niezatwierdzonych. Domyślnie false. |
| `on_conflict` | `stop`, `skip`, `theirs` | nie | Postępowanie z konfliktem: stop (wstrzymanie), skip (pominięcie pliku) albo theirs (wersja worktree, wymaga intended). Domyślnie stop. |
| `intended` | array<string> | nie | Pliki spoza zakresu zapisu i pliki nadpisywane, potwierdzone jako zamierzone po alarmie. Domyślnie brak. |
| `diff_lines` | integer | nie | Liczba wierszy próbki różnic w podglądzie. Domyślnie 20. |

### `apply`

wykonuje plan z podglądu

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `plan_id` | string | tak | Identyfikator planu z podglądu (plan-N). Domyślnie brak (wymagany). |

### `diff`

pełna różnica planu albo jednego pliku

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `plan_id` | string | tak | Identyfikator planu z podglądu (plan-N). Domyślnie brak (wymagany). |
| `file_path` | string | nie | Plik planu, którego różnica ma zostać zwrócona. Domyślnie wszystkie pliki planu. |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
