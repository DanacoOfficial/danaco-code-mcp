---
name: session-checkpoint
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu session"
metadata:
  tool: SessionCheckpoint
  plugin: session
  version: "1.1.0"
---

# SessionCheckpoint

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

Polecenie wybiera parametr `action` (domyślnie `list`).

### `create`

tworzy punkt kontrolny bieżącego stanu plików

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `label` | string | nie | Etykieta punktu kontrolnego. Domyślnie „punkt ręczny” albo „tura N”. |
| `pinned` | boolean | nie | Przypina punkt: nie podlega usuwaniu ponad limit. Domyślnie true w poleceniu pin, false w poleceniu create. |
| `automatic` | boolean | nie | Punkt automatyczny końca tury; ustawia wyłącznie sygnał końca tury Code CLI z rolą Operatora. Domyślnie false. |
| `turn` | integer | nie | Numer tury punktu; 0 z automatic=true zapisuje sam stan początkowy. Domyślnie tura w toku. |

### `list`

wykaz punktów od najnowszego: numer tury, czas, etykieta, liczba plików, rozmiar

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `limit` | integer | nie | Najwyżej tyle punktów. Domyślnie 20. |

### `show`

szczegóły punktu i pliki zmienione w sesji

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `checkpoint_id` | string | nie | Identyfikator punktu kontrolnego (cp-N; cp-0 to stan początkowy sesji). Domyślnie najnowszy punkt. |

### `diff`

różnica od punktu do stanu bieżącego albo do innego punktu: zestawienie i pliki

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `checkpoint_id` | string | nie | Identyfikator punktu kontrolnego (cp-N; cp-0 to stan początkowy sesji). Domyślnie najnowszy punkt. |
| `against` | string | nie | Drugi punkt porównania. Domyślnie bieżący stan plików. |
| `paths` | array<string> | nie | Pliki i katalogi zawężające operację (ścieżki bezwzględne albo względem katalogu roboczego). Domyślnie wszystkie pliki punktu. |
| `patch` | boolean | nie | Dołącza różnice treści plików tekstowych. Domyślnie false (zestawienie i wykaz plików). |

### `restore`

przywraca pliki do stanu punktu: bez plan_id podgląd plików zmienianych, tworzonych i usuwanych, z plan_id wykonanie

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `checkpoint_id` | string | nie | Identyfikator punktu kontrolnego (cp-N; cp-0 to stan początkowy sesji). Domyślnie najnowszy punkt. |
| `paths` | array<string> | nie | Pliki i katalogi zawężające operację (ścieżki bezwzględne albo względem katalogu roboczego). Domyślnie wszystkie pliki punktu. |
| `plan_id` | string | nie | Identyfikator planu z podglądu; wykonuje zaplanowaną operację. Domyślnie brak (podgląd). |
| `confirm_external` | boolean | nie | Potwierdza nadpisanie plików zmienionych po punkcie poza narzędziami sesji, wymienionych w alarmie podglądu. Domyślnie false. |

### `pin`

przypina punkt albo zdejmuje przypięcie

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `checkpoint_id` | string | nie | Identyfikator punktu kontrolnego (cp-N; cp-0 to stan początkowy sesji). Domyślnie najnowszy punkt. |
| `pinned` | boolean | nie | Przypina punkt: nie podlega usuwaniu ponad limit. Domyślnie true w poleceniu pin, false w poleceniu create. |

### `label`

zmienia etykietę punktu

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `checkpoint_id` | string | nie | Identyfikator punktu kontrolnego (cp-N; cp-0 to stan początkowy sesji). Domyślnie najnowszy punkt. |
| `label` | string | tak | Etykieta punktu kontrolnego. Domyślnie „punkt ręczny” albo „tura N”. |

### `remove`

usuwa punkty: z checkpoint_ids podgląd, z plan_id wykonanie

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `checkpoint_ids` | array<string> | nie | Identyfikatory punktów do usunięcia. Domyślnie brak. |
| `plan_id` | string | nie | Identyfikator planu z podglądu; wykonuje zaplanowaną operację. Domyślnie brak (podgląd). |

### `settings`

pokazuje ustawienia punktów; zmiana wymaga roli Operatora

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `mode` | `turn`, `manual`, `off` | nie | Tryb punktów: turn (po każdej turze), manual (tylko ręcznie), off (wyłączone). Domyślnie bez zmiany. |
| `max_points` | integer | nie | Limit liczby punktów. Domyślnie bez zmiany. |
| `max_size_mb` | integer | nie | Limit rozmiaru magazynu w MiB. Domyślnie bez zmiany. |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
