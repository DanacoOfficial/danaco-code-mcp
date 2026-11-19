---
name: evidence-record
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu evidence"
metadata:
  tool: EvidenceRecord
  plugin: evidence
  version: "1.1.0"
---

# EvidenceRecord

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

Polecenie wybiera parametr `action` (domyślnie `record`).

### `record`

wykonuje polecenie dowodowe albo wskazuje rekord i zapisuje dowód

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `claim` | string | tak | Twierdzenie, które dowód potwierdza. Domyślnie brak (wymagany). |
| `command` | string | nie | Wiersz poleceń bash wykonywany jako dowód. Domyślnie brak (wymagany, gdy brak reference). |
| `reference` | string | nie | Zapisany rekord jako dowód: run-N (TestRun), gate-N (TestGate), an-N (CodeAnalyze). Domyślnie brak. |
| `expect_exit` | integer | nie | Oczekiwany kod wyjścia polecenia. Domyślnie 0. |
| `expect_output` | string | nie | Wyrażenie regularne, które musi wystąpić w wyjściu polecenia. Domyślnie brak. |
| `taskId` | string | nie | Identyfikator zadania z listy zadań sesji. Domyślnie brak. |
| `name` | string | nie | Nazwa dowodu, do której odwołuje się done_when {evidence}; nowszy dowód tej nazwy zastępuje starszy. Domyślnie identyfikator dowodu. |
| `path` | string | nie | Katalog projektu; ścieżka względna liczona od katalogu roboczego. Domyślnie katalog roboczy. |
| `paths` | array<string> | nie | Pliki i katalogi, których stan obejmuje odcisk dowodu; zmiana poza nimi nie unieważnia dowodu. Domyślnie cały projekt. |
| `timeout_s` | integer | nie | Limit czasu polecenia dowodowego w sekundach, najwyżej limit Operatora. Domyślnie limit Operatora (600). |

### `list`

wykaz dowodów sesji od najnowszego

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `taskId` | string | nie | Identyfikator zadania z listy zadań sesji. Domyślnie brak. |
| `name` | string | nie | Nazwa dowodu, do której odwołuje się done_when {evidence}; nowszy dowód tej nazwy zastępuje starszy. Domyślnie identyfikator dowodu. |
| `limit` | integer | nie | Liczba dowodów. Domyślnie 20. |

### `revoke`

odwołuje dowód z podaniem przyczyny; rekord pozostaje w sesji

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `evidence_id` | string | tak | Identyfikator dowodu. Domyślnie brak. |
| `reason` | string | tak | Przyczyna odwołania. Domyślnie brak (wymagany). |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
