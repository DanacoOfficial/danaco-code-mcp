---
name: agent-review
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu agent"
metadata:
  tool: AgentReview
  plugin: agent
  version: "1.1.0"
---

# AgentReview

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

Polecenie wybiera parametr `action` (domyślnie `start`).

### `start`

uruchamia panel i zwraca werdykt

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `revision` | string | nie | Rewizja albo zakres a..b do przeglądu. Domyślnie brak (drzewo robocze względem HEAD). |
| `staged` | boolean | nie | Przegląd zmian przygotowanych do rewizji. Domyślnie false. |
| `files` | array<string> | nie | Pliki do przeglądu w całości. Domyślnie brak. |
| `number` | integer | nie | Numer agenta w tle, którego worktree podlega przeglądowi. Domyślnie brak. |
| `directory` | string | nie | Katalog repozytorium. Domyślnie katalog roboczy sesji. |
| `checklist` | array<string> | nie | Punkty listy kontrolnej: correctness, security, coverage, naming, documentation. Domyślnie wszystkie. |
| `panel_size` | integer | nie | Liczba niezależnych recenzentów na punkt listy; zgodne ustalenia podnoszą wagę. Domyślnie 1. |
| `focus` | string | nie | Dodatkowe wskazania dla recenzentów. Domyślnie brak. |
| `model` | string | nie | Model recenzentów. Domyślnie wartość DANACO_TOOLS_AGENTS_REVIEW_MODEL albo model konta. |
| `effort` | `low`, `medium`, `high`, `xhigh`, `max` | nie | Wysiłek modelu recenzentów. Domyślnie wartość konta. |
| `max_turns` | integer | nie | Limit tur jednego recenzenta. Domyślnie 0 (bez limitu). |
| `budget_usd` | number | nie | Budżet jednego recenzenta w USD, nie większy niż udział w limicie Operatora. Domyślnie 0 (udział w limicie Operatora). |
| `weights` | object | nie | Wagi punktów listy kontrolnej w ocenie łącznej (0–10). Domyślnie correctness 3, security 3, coverage 2, naming 1, documentation 1. |
| `block_on` | `critical`, `high`, `medium` | nie | Najniższa waga ustalenia, która wymusza decyzję REQUEST_CHANGES. Domyślnie high. |
| `min_score` | integer | nie | Ocena łączna, poniżej której decyzją jest REQUEST_CHANGES. Domyślnie 0 (bez progu). |

### `combine`

scala gotowe raporty recenzentów w werdykt

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `reports` | array<object> | tak | Raporty recenzentów w schemacie ustaleń (verdict, summary, findings). Domyślnie brak (wymagany). |
| `weights` | object | nie | Wagi punktów listy kontrolnej w ocenie łącznej (0–10). Domyślnie correctness 3, security 3, coverage 2, naming 1, documentation 1. |
| `block_on` | `critical`, `high`, `medium` | nie | Najniższa waga ustalenia, która wymusza decyzję REQUEST_CHANGES. Domyślnie high. |
| `min_score` | integer | nie | Ocena łączna, poniżej której decyzją jest REQUEST_CHANGES. Domyślnie 0 (bez progu). |

### `show`

ponowny odczyt werdyktu z filtrem ustaleń

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `review_id` | string | tak | Identyfikator przeglądu z wyniku albo wykazu (review-N). Domyślnie brak (wymagany). |
| `min_severity` | `critical`, `high`, `medium`, `low`, `info` | nie | Najniższa waga pokazywanych ustaleń. Domyślnie info (wszystkie). |
| `item` | `correctness`, `security`, `coverage`, `naming`, `documentation` | nie | Ustalenia jednego punktu listy kontrolnej. Domyślnie wszystkie punkty. |
| `file` | string | nie | Fragment ścieżki pliku ustaleń. Domyślnie wszystkie pliki. |
| `detail` | boolean | nie | Dołącza dowody ustaleń. Domyślnie false. |

### `list`

wykaz przeglądów sesji

Bez parametrów.

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
