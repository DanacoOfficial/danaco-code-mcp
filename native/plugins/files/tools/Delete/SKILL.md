---
name: delete
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu files"
metadata:
  tool: Delete
  plugin: files
  version: "1.1.0"
---

# Delete

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

Polecenie wybiera parametr `action` (domyślnie `plan`).

### `plan`

podgląd usunięcia z identyfikatorem planu; niczego nie usuwa

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `paths` | array<string> | tak | Ścieżki plików i katalogów; w poleceniu plan także wzorce nazw (*, **, ?, {a,b}) względem katalogu roboczego, w poleceniu restore pozycje do przywrócenia. Domyślnie brak (plan: wymagany; restore: wszystkie pozycje operacji). |
| `recursive` | boolean | nie | Zezwala na usunięcie katalogu niepustego razem z zawartością. Domyślnie false. |
| `on_missing` | `error`, `skip` | nie | Zachowanie przy nieistniejącej ścieżce: error albo skip. Domyślnie error. |
| `root` | string | nie | Katalog przeszukiwany w kontroli pozostawionych odwołań. Domyślnie korzeń repozytorium git pierwszej ścieżki albo katalog roboczy. |
| `check_references` | boolean | nie | Wyszukuje odwołania do usuwanych pozycji pozostające w innych plikach. Domyślnie true. |

### `apply`

wykonuje plan: przenosi pozycje do kosza sesji jedną operacją

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `plan_id` | string | tak | Identyfikator planu z podglądu. Domyślnie brak (wymagany). |
| `intended` | array<string> | nie | Pliki z pozostawionymi odwołaniami potwierdzone jako zamierzone; nazwy podaje alarm. Domyślnie brak. |

### `restore`

przywraca z kosza sesji pozycje operacji usunięcia, wszystkie albo wskazane

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `operation_id` | string | tak | Identyfikator operacji usunięcia z wyniku albo z wykazu kosza (op-N). Domyślnie brak (wymagany). |
| `paths` | array<string> | nie | Ścieżki plików i katalogów; w poleceniu plan także wzorce nazw (*, **, ?, {a,b}) względem katalogu roboczego, w poleceniu restore pozycje do przywrócenia. Domyślnie brak (plan: wymagany; restore: wszystkie pozycje operacji). |
| `force` | boolean | nie | Przywraca mimo konfliktu z pozycją utworzoną później pod tą samą ścieżką; pozycja bieżąca trafia do migawki. Domyślnie false. |

### `list`

wykaz kosza sesji od najnowszej operacji

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `limit` | integer | nie | Najwyższa liczba pozycji w wykazie. Domyślnie 20. |
| `restored` | boolean | nie | Dołącza pozycje już przywrócone. Domyślnie false. |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
