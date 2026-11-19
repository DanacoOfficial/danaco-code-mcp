---
name: evidence-verify
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu evidence"
metadata:
  tool: EvidenceVerify
  plugin: evidence
  version: "1.1.0"
---

# EvidenceVerify

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

Polecenie wybiera parametr `action` (domyślnie `check`).

### `check`

ocenia aktualność dowodów i spełnienie done_when

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `taskId` | string | nie | Identyfikator zadania z listy zadań sesji. Domyślnie brak. |
| `evidence_id` | string | nie | Identyfikator dowodu. Domyślnie brak. |
| `name` | string | nie | Nazwa dowodu, do której odwołuje się done_when {evidence}; nowszy dowód tej nazwy zastępuje starszy. Domyślnie identyfikator dowodu. |
| `done_when` | object albo array albo string | nie | Kryteria do oceny: {command, expect_exit}, {evidence} albo ich tablica. Domyślnie done_when zadania wskazanego przez taskId. |
| `execute` | boolean | nie | Wykonuje polecenie kryterium, gdy brakuje aktualnego dowodu, i zapisuje nowy dowód. Domyślnie true. |
| `path` | string | nie | Katalog projektu; ścieżka względna liczona od katalogu roboczego. Domyślnie katalog roboczy. |

### `refresh`

wykonuje ponownie polecenia dowodów nieaktualnych i niepotwierdzonych, zapisując nowe dowody

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `taskId` | string | nie | Identyfikator zadania z listy zadań sesji. Domyślnie brak. |
| `evidence_id` | string | nie | Identyfikator dowodu. Domyślnie brak. |
| `name` | string | nie | Nazwa dowodu, do której odwołuje się done_when {evidence}; nowszy dowód tej nazwy zastępuje starszy. Domyślnie identyfikator dowodu. |
| `timeout_s` | integer | nie | Limit czasu polecenia dowodowego w sekundach, najwyżej limit Operatora. Domyślnie limit Operatora (600). |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
