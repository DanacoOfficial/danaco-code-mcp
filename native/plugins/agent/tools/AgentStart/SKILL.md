---
name: agent-start
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu agent"
metadata:
  tool: AgentStart
  plugin: agent
  version: "1.1.0"
---

# AgentStart

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `task` | string | tak | Pełne zadanie: cel, zakres, zakazy, ścieżki bezwzględne i oczekiwany wynik. Domyślnie brak (wymagany). |
| `description` | string | nie | Krótki opis celu do wykazu agentów. Domyślnie początek task. |
| `type` | `ogolny`, `orkiestrator`, `planowanie`, `rozpoznanie`, `weryfikator`, `wykonawca` | nie | Typ agenta i jego uprawnienia. Domyślnie typ z roli, bez roli typ domyślny konta. |
| `notify` | `none`, `finish`, `error` | nie | Samoczynne doręczenie wyniku tury: finish (zawsze), error (tylko błąd) albo none. Domyślnie wartość Operatora (finish). |
| `role` | `researcher`, `executor`, `controller`, `debugger` | nie | Rola ustawiająca wartości domyślne pozostałych pól. Domyślnie brak roli. |
| `model` | string | nie | Model agenta: nazwa krótka albo pełny identyfikator z listy konta. Domyślnie model roli, bez roli model konta. |
| `effort` | `low`, `medium`, `high`, `xhigh`, `max` | nie | Wysiłek modelu: low, medium, high, xhigh albo max. Domyślnie wartość roli, bez roli wartość konta. |
| `directory` | string | nie | Katalog roboczy agenta jako ścieżka bezwzględna. Domyślnie katalog roboczy tej sesji. |
| `max_turns` | integer | nie | Limit tur agenta łącznie ze wznowieniami. Domyślnie 0 (wartość roli, bez roli brak limitu). |
| `budget_usd` | number | nie | Budżet w USD łącznie ze wznowieniami; po przekroczeniu agent zostaje zatrzymany, a wynik częściowy doręczony. Domyślnie 0 (wartość roli, bez roli brak budżetu własnego). |
| `write_scope` | array<string> | nie | Jedyne katalogi zapisu agenta, rozłączne z zakresami pracujących agentów. Domyślnie zakres roli, bez roli brak zakresu. |
| `worktree` | boolean | nie | Przydziela agentowi własny git worktree na osobnej gałęzi. Domyślnie wartość z roli (executor i debugger: true), bez roli false. |
| `result_schema` | object | nie | Schemat JSON wyniku wymagany od agenta; wynik jest sprawdzany przed doręczeniem. Domyślnie brak (wynik tekstowy). |
| `tasks` | array<string> | nie | Numery zadań listy sesji przekazanych agentowi; przypisanie i status ustawiane automatycznie. Domyślnie brak. |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
