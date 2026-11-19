---
name: git-checkpoint
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu git"
metadata:
  tool: GitCheckpoint
  plugin: git
  version: "1.1.0"
---

# GitCheckpoint

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

Polecenie wybiera parametr `action` (domyślnie `list`).

### `create`

tworzy punkt kontrolny stanu roboczego

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `repo` | string | nie | Katalog w repozytorium git (także podkatalog). Domyślnie katalog roboczy. |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet, normal albo verbose. Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json (dane strukturalne). Domyślnie text. |
| `fields` | array<string> | nie | Nazwy pól danych do zwrócenia; podanie pól daje wynik json zawężony do nich. Domyślnie brak (wynik według format). |
| `label` | string | nie | Etykieta punktu kontrolnego. Domyślnie „punkt kontrolny”. |

### `list`

wykaz punktów kontrolnych od najnowszego

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `repo` | string | nie | Katalog w repozytorium git (także podkatalog). Domyślnie katalog roboczy. |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet, normal albo verbose. Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json (dane strukturalne). Domyślnie text. |
| `fields` | array<string> | nie | Nazwy pól danych do zwrócenia; podanie pól daje wynik json zawężony do nich. Domyślnie brak (wynik według format). |
| `limit` | integer | nie | Najwyżej tyle punktów kontrolnych. Domyślnie 20. |

### `compare`

różnica od punktu kontrolnego do stanu roboczego albo innego punktu

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `repo` | string | nie | Katalog w repozytorium git (także podkatalog). Domyślnie katalog roboczy. |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet, normal albo verbose. Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json (dane strukturalne). Domyślnie text. |
| `fields` | array<string> | nie | Nazwy pól danych do zwrócenia; podanie pól daje wynik json zawężony do nich. Domyślnie brak (wynik według format). |
| `checkpoint_id` | string | tak | Identyfikator punktu kontrolnego (cp-N). Domyślnie brak. |
| `against` | string | nie | Drugi punkt kontrolny porównania. Domyślnie bieżący stan roboczy. |
| `stat` | boolean | nie | Tylko zestawienie zmian zamiast fragmentów. Domyślnie false. |
| `context` | integer | nie | Liczba wierszy kontekstu. Domyślnie 3. |
| `paths` | array<string> | nie | Ścieżki zawężające wynik (względem repozytorium albo bezwzględne). Domyślnie całe repozytorium. |

### `restore`

przywraca pliki do stanu punktu kontrolnego: bez plan_id podgląd, z plan_id wykonanie

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `repo` | string | nie | Katalog w repozytorium git (także podkatalog). Domyślnie katalog roboczy. |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet, normal albo verbose. Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json (dane strukturalne). Domyślnie text. |
| `fields` | array<string> | nie | Nazwy pól danych do zwrócenia; podanie pól daje wynik json zawężony do nich. Domyślnie brak (wynik według format). |
| `checkpoint_id` | string | nie | Identyfikator punktu kontrolnego (cp-N). Domyślnie brak. |
| `index` | boolean | nie | Przywraca także stan indeksu zapisany w punkcie kontrolnym. Domyślnie false (indeks bez zmian). |
| `paths` | array<string> | nie | Ścieżki zawężające wynik (względem repozytorium albo bezwzględne). Domyślnie całe repozytorium. |
| `plan_id` | string | nie | Identyfikator planu z podglądu; wykonuje zaplanowaną operację. Domyślnie brak (podgląd). |

### `delete`

usuwa punkty kontrolne: z checkpoint_ids albo keep podgląd, z plan_id wykonanie

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `repo` | string | nie | Katalog w repozytorium git (także podkatalog). Domyślnie katalog roboczy. |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet, normal albo verbose. Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json (dane strukturalne). Domyślnie text. |
| `fields` | array<string> | nie | Nazwy pól danych do zwrócenia; podanie pól daje wynik json zawężony do nich. Domyślnie brak (wynik według format). |
| `checkpoint_ids` | array<string> | nie | Identyfikatory punktów kontrolnych do usunięcia. Domyślnie brak. |
| `keep` | integer | nie | Zostawia tyle najnowszych punktów kontrolnych, starsze usuwa. Domyślnie brak. |
| `plan_id` | string | nie | Identyfikator planu z podglądu; wykonuje zaplanowaną operację. Domyślnie brak (podgląd). |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
