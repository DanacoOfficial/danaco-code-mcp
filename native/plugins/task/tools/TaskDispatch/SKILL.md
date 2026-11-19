---
name: task-dispatch
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu task"
metadata:
  tool: TaskDispatch
  plugin: task
  version: "1.1.0"
---

# TaskDispatch

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

Polecenie wybiera parametr `action` (domyślnie `plan`).

### `plan`

pokazuje, które zadania zostaną przekazane i które odroczone, bez uruchamiania agentów

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `tasks` | array<string> | nie | Numery zadań do przekazania; zadanie niegotowe trafia do odroczonych z powodem. Domyślnie wszystkie gotowe zadania. |
| `tags` | array<string> | nie | Przekazuje wyłącznie zadania z co najmniej jednym z tagów. Domyślnie brak filtra. |
| `min_priority` | `low`, `normal`, `high`, `urgent` | nie | Najniższy priorytet przekazywanych zadań. Domyślnie low. |
| `max_agents` | integer | nie | Najwyższa liczba zadań przekazanych w jednej fali, przycinana do limitu Operatora. Domyślnie limit Operatora (4). |
| `budget_usd` | number | nie | Budżet w USD agenta zadania, które nie ma własnego budżetu, przycinany do limitu Operatora. Domyślnie 0 (bez budżetu). |
| `budget_total_usd` | number | nie | Budżet łączny przekazania w USD; zadania ponad kwotę są odraczane. Domyślnie 0 (limit Operatora albo brak limitu). |
| `default_scope` | array<string> | nie | Zakres zapisu (ścieżki bezwzględne) dla zadań bez własnego write_scope. Domyślnie brak: zadanie bez zakresu jest odraczane, o ile typ agenta nie jest tylko do odczytu. |
| `type` | `ogolny`, `orkiestrator`, `planowanie`, `rozpoznanie`, `weryfikator`, `wykonawca` | nie | Typ agentów; rozpoznanie, weryfikator i planowanie nie wymagają zakresu zapisu. Domyślnie typ z roli albo konta. |
| `role` | `researcher`, `executor`, `controller`, `debugger` | nie | Rola ustawiająca wartości domyślne agentów. Domyślnie brak roli. |
| `model` | string | nie | Model agentów. Domyślnie model roli, konta albo typu. |
| `effort` | `low`, `medium`, `high`, `xhigh`, `max` | nie | Wysiłek modelu agentów. Domyślnie wartość z roli albo konta. |
| `directory` | string | nie | Katalog roboczy agentów jako ścieżka bezwzględna. Domyślnie katalog roboczy sesji. |
| `max_turns` | integer | nie | Limit tur każdego agenta. Domyślnie wartość z roli. |
| `worktree` | boolean | nie | Przydziela każdemu agentowi własny git worktree. Domyślnie wartość z roli. |
| `instructions` | string | nie | Tekst dopisywany do zadania każdego agenta (zakazy, standardy, oczekiwany wynik). Domyślnie brak. |
| `on_done` | `review`, `complete` | nie | Skutek deklaracji WYKONANE: review zostawia zadanie w toku do przeglądu, complete zamyka zadanie. Domyślnie review. |
| `waves` | integer | nie | Najwyższa liczba fal; kolejna fala przekazuje zadania odblokowane zamknięciem poprzednich i wymaga on_done=complete. Domyślnie 1. |

### `run`

przekazuje zadania agentom

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `tasks` | array<string> | nie | Numery zadań do przekazania; zadanie niegotowe trafia do odroczonych z powodem. Domyślnie wszystkie gotowe zadania. |
| `tags` | array<string> | nie | Przekazuje wyłącznie zadania z co najmniej jednym z tagów. Domyślnie brak filtra. |
| `min_priority` | `low`, `normal`, `high`, `urgent` | nie | Najniższy priorytet przekazywanych zadań. Domyślnie low. |
| `max_agents` | integer | nie | Najwyższa liczba zadań przekazanych w jednej fali, przycinana do limitu Operatora. Domyślnie limit Operatora (4). |
| `budget_usd` | number | nie | Budżet w USD agenta zadania, które nie ma własnego budżetu, przycinany do limitu Operatora. Domyślnie 0 (bez budżetu). |
| `budget_total_usd` | number | nie | Budżet łączny przekazania w USD; zadania ponad kwotę są odraczane. Domyślnie 0 (limit Operatora albo brak limitu). |
| `default_scope` | array<string> | nie | Zakres zapisu (ścieżki bezwzględne) dla zadań bez własnego write_scope. Domyślnie brak: zadanie bez zakresu jest odraczane, o ile typ agenta nie jest tylko do odczytu. |
| `type` | `ogolny`, `orkiestrator`, `planowanie`, `rozpoznanie`, `weryfikator`, `wykonawca` | nie | Typ agentów; rozpoznanie, weryfikator i planowanie nie wymagają zakresu zapisu. Domyślnie typ z roli albo konta. |
| `role` | `researcher`, `executor`, `controller`, `debugger` | nie | Rola ustawiająca wartości domyślne agentów. Domyślnie brak roli. |
| `model` | string | nie | Model agentów. Domyślnie model roli, konta albo typu. |
| `effort` | `low`, `medium`, `high`, `xhigh`, `max` | nie | Wysiłek modelu agentów. Domyślnie wartość z roli albo konta. |
| `directory` | string | nie | Katalog roboczy agentów jako ścieżka bezwzględna. Domyślnie katalog roboczy sesji. |
| `max_turns` | integer | nie | Limit tur każdego agenta. Domyślnie wartość z roli. |
| `worktree` | boolean | nie | Przydziela każdemu agentowi własny git worktree. Domyślnie wartość z roli. |
| `instructions` | string | nie | Tekst dopisywany do zadania każdego agenta (zakazy, standardy, oczekiwany wynik). Domyślnie brak. |
| `on_done` | `review`, `complete` | nie | Skutek deklaracji WYKONANE: review zostawia zadanie w toku do przeglądu, complete zamyka zadanie. Domyślnie review. |
| `waves` | integer | nie | Najwyższa liczba fal; kolejna fala przekazuje zadania odblokowane zamknięciem poprzednich i wymaga on_done=complete. Domyślnie 1. |
| `plan_id` | string | nie | Identyfikator planu z polecenia plan; wykonuje dokładnie ten plan i wyklucza parametry wyboru. Domyślnie brak (plan z parametrów wywołania). |

### `resume`

wznawia przekazanie przerwane końcem procesu: rozlicza agentów i prowadzi dalsze fale

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `dispatch_id` | string | tak | Identyfikator przekazania z wyniku polecenia run albo plan. Domyślnie brak. |

### `status`

zwraca stan przekazania albo wykaz przekazań sesji

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `dispatch_id` | string | nie | Identyfikator przekazania z wyniku polecenia run albo plan. Domyślnie brak. |

### `list`

zwraca wykaz przekazań sesji, po wierszu na przekazanie

Bez parametrów.

### `stop`

zatrzymuje agentów przekazania i zwalnia ich zadania

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `dispatch_id` | string | tak | Identyfikator przekazania z wyniku polecenia run albo plan. Domyślnie brak. |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
