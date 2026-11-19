---
name: session-attach
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu session"
metadata:
  tool: SessionAttach
  plugin: session
  version: "1.1.0"
---

# SessionAttach

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

Polecenie wybiera parametr `action` (domyślnie `list`).

### `add`

przyjmuje pliki od Operatora (ścieżki, treść wklejona, strumienie okna)

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `paths` | array<string> | nie | Ścieżki plików do przyjęcia. Domyślnie brak. |
| `stream_ids` | array<string> | nie | Identyfikatory strumieni danych okna rozmowy. Domyślnie brak. |
| `content_base64` | string | nie | Treść jednego pliku wklejonego w oknie, zakodowana base64. Domyślnie brak. |
| `name` | string | nie | Nazwa pliku dla content_base64. Domyślnie wklejony. |
| `note` | string | nie | Notatka Operatora dołączana do zdarzenia. Domyślnie brak. |

### `list`

wykaz załączników z typem, rozmiarem i znacznikami

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `include_removed` | boolean | nie | Pokazuje także załączniki w koszu sesji. Domyślnie false. |

### `show`

opis załącznika i ścieżka treści

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `attachment_id` | string | tak | Identyfikator załącznika (att-N). Domyślnie brak (wymagany). |

### `remove`

usuwa załączniki do kosza sesji w dwóch krokach: podgląd, potem plan_id

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `attachment_ids` | array<string> | nie | Identyfikatory załączników do usunięcia. Domyślnie brak (wymagany w podglądzie). |
| `plan_id` | string | nie | Identyfikator planu z podglądu; podanie wykonuje operację. Domyślnie brak (podgląd). |

### `export`

kopiuje załącznik do repozytorium przestrzeni roboczej w dwóch krokach: podgląd, potem plan_id

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `attachment_id` | string | nie | Identyfikator załącznika (att-N). Domyślnie brak (wymagany). |
| `target` | string | nie | Cel w zapisie alias:ścieżka albo ścieżka w przestrzeni roboczej; katalog dostaje nazwę załącznika. Domyślnie brak (wymagany w podglądzie). |
| `overwrite` | boolean | nie | Zezwala na nadpisanie istniejącego pliku docelowego. Domyślnie false. |
| `plan_id` | string | nie | Identyfikator planu z podglądu; podanie wykonuje operację. Domyślnie brak (podgląd). |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
