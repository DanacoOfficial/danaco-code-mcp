---
name: agent-result
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu agent"
metadata:
  tool: AgentResult
  plugin: agent
  version: "1.1.0"
---

# AgentResult

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `number` | integer | nie | Numer agenta w tej sesji z wyniku uruchomienia albo wykazu. Domyślnie brak (wymagany, gdy pominięto pozostałe wskazania agenta). |
| `work_id` | string | nie | Identyfikator zadania w tle z potwierdzenia AgentStart albo AgentSend; wskazuje agenta, gdy jego numer nie jest jeszcze znany. Domyślnie brak. |
| `full` | boolean | nie | Zwraca cały tekst wyniku zamiast raportu zwięzłego. Domyślnie false. |
| `section` | `summary`, `changes`, `tests`, `questions`, `log` | nie | Część wyniku do odczytu: summary, changes, tests, questions albo log. Domyślnie brak (raport zwięzły). |
| `diff` | boolean | nie | Dodaje zestawienie zmian w katalogu agenta względem rewizji wyjściowej. Domyślnie false. |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
