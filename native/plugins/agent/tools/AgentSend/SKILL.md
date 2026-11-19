---
name: agent-send
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu agent"
metadata:
  tool: AgentSend
  plugin: agent
  version: "1.1.0"
---

# AgentSend

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `number` | integer | nie | Numer agenta w tej sesji z wyniku uruchomienia albo wykazu. Domyślnie brak (wymagany, gdy pominięto pozostałe wskazania agenta). |
| `text` | string | tak | Treść wiadomości dla agenta. Domyślnie brak (wymagany). |
| `numbers` | array<integer> | nie | Numery wielu agentów obsługiwanych jednym wywołaniem. Domyślnie brak. |
| `work_id` | string | nie | Identyfikator zadania w tle z potwierdzenia AgentStart albo AgentSend; wskazuje agenta, gdy jego numer nie jest jeszcze znany. Domyślnie brak. |
| `interrupt` | boolean | nie | Przerywa bieżący krok pracującego agenta przed doręczeniem wiadomości. Domyślnie false. |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
