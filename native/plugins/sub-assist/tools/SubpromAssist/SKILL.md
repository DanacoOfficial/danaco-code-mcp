---
name: subprom-assist
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu sub-assist"
metadata:
  tool: SubpromAssist
  plugin: sub-assist
  version: "1.1.0"
---

# SubpromAssist

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

Polecenie wybiera parametr `action` (domyślnie `status`).

### `status`

stan okna, propozycji i pytań

Bez parametrów.

### `open`

otwiera okno boczne

Bez parametrów.

### `close`

zamyka okno boczne; stan pozostaje

Bez parametrów.

### `compose`

przekazuje treść do redakcji i tworzy propozycję

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `content` | string | tak | Treść Operatora: materiał do redakcji (compose) albo nowe brzmienie propozycji (edit). Domyślnie brak (wymagany). |

### `revise`

przycisk Popraw: nowa wersja propozycji według uwag albo ponowienie redakcji po błędzie

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `proposal_id` | string | nie | Identyfikator propozycji. Domyślnie jedyna propozycja otwarta. |
| `remarks` | string | nie | Uwagi Operatora do propozycji. Domyślnie brak (wymagany dla propozycji gotowej). |

### `edit`

przycisk Zmień: Operator podaje własne brzmienie propozycji jako nową wersję

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `proposal_id` | string | nie | Identyfikator propozycji. Domyślnie jedyna propozycja otwarta. |
| `content` | string | tak | Treść Operatora: materiał do redakcji (compose) albo nowe brzmienie propozycji (edit). Domyślnie brak (wymagany). |
| `handoff` | boolean | nie | Wartość true oddaje nową wersję asystentowi do ponownej redakcji. Domyślnie false. |

### `approve`

przycisk Zatwierdź: zatwierdza propozycję i wysyła ją do kolejki albo od razu do agenta głównego

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `proposal_id` | string | nie | Identyfikator propozycji. Domyślnie jedyna propozycja otwarta. |
| `target` | `queue`, `main` | tak | Cel wysyłki: queue (kolejka promptów) albo main (od razu do agenta głównego). Domyślnie brak (wymagany). |
| `position` | integer | nie | Pozycja docelowa w kolejce, tylko dla target queue. Domyślnie koniec kolejki. |

### `reject`

przycisk Odrzuć: zamyka propozycję bez wysyłki

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `proposal_id` | string | nie | Identyfikator propozycji. Domyślnie jedyna propozycja otwarta. |
| `reason` | string | nie | Powód odrzucenia. Domyślnie brak. |

### `answer`

odpowiada na pytanie asystenta i wznawia redakcję po ostatniej odpowiedzi

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `question_id` | string | nie | Identyfikator pytania. Domyślnie jedyne pytanie bez odpowiedzi. |
| `answer` | string | tak | Odpowiedź Operatora. Domyślnie brak (wymagany). |

### `list`

wykaz propozycji

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `scope` | `all`, `open`, `closed` | nie | Zakres wykazu: all, open (otwarte) albo closed (wysłane i odrzucone). Domyślnie all. |

### `show`

podgląd propozycji z wersjami

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `proposal_id` | string | nie | Identyfikator propozycji. Domyślnie jedyna propozycja otwarta. |
| `version` | integer | nie | Numer wersji do pokazania. Domyślnie ostatnia. |

### `events`

zdarzenia okna bocznego od wskazanego numeru

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `after` | integer | nie | Numer ostatniego znanego zdarzenia. Domyślnie 0. |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
