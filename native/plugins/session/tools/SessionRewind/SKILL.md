---
name: session-rewind
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu session"
metadata:
  tool: SessionRewind
  plugin: session
  version: "1.1.0"
---

# SessionRewind

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

Polecenie wybiera parametr `action` (domyślnie `list`).

### `retry`

powtarza ostatnią turę inaczej: z hint podgląd, z plan_id wykonanie

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `hint` | string | nie | Wskazówka albo wariant podejścia dopisywany do wiadomości Operatora przy ponownym wykonaniu. Domyślnie brak (wymagany w podglądzie). |
| `plan_id` | string | nie | Identyfikator planu z podglądu; wykonuje zaplanowane cofnięcie. Domyślnie brak (podgląd). |
| `confirm_external` | boolean | nie | Potwierdza nadpisanie plików zmienionych poza narzędziami sesji, wymienionych w alarmie podglądu. Domyślnie false. |

### `change`

wraca do wybranej tury ze zmienioną treścią polecenia: z turn i message podgląd, z plan_id wykonanie

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `turn` | integer | nie | Numer tury (kolejny numer wiadomości Operatora w rozmowie). Domyślnie ostatnia tura. |
| `message` | string | nie | Nowa treść polecenia Operatora dla tury. Domyślnie brak (wymagany w podglądzie). |
| `plan_id` | string | nie | Identyfikator planu z podglądu; wykonuje zaplanowane cofnięcie. Domyślnie brak (podgląd). |
| `confirm_external` | boolean | nie | Potwierdza nadpisanie plików zmienionych poza narzędziami sesji, wymienionych w alarmie podglądu. Domyślnie false. |

### `list`

tury z punktami kontrolnymi i zachowanymi próbami

Bez parametrów.

### `compare`

różnice plików i zestawienie między próbą a stanem bieżącym albo drugą próbą

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `attempt` | string | tak | Identyfikator zachowanej próby w postaci tura.numer (np. 3.1). Domyślnie brak (wymagany). |
| `against` | string | nie | Druga próba porównania. Domyślnie bieżący stan plików. |
| `patch` | boolean | nie | Dołącza różnice treści plików tekstowych. Domyślnie false. |

### `adopt`

przyjmuje zachowaną próbę jako obowiązującą: z attempt podgląd, z plan_id wykonanie

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `attempt` | string | nie | Identyfikator zachowanej próby w postaci tura.numer (np. 3.1). Domyślnie brak (wymagany). |
| `plan_id` | string | nie | Identyfikator planu z podglądu; wykonuje zaplanowane cofnięcie. Domyślnie brak (podgląd). |
| `confirm_external` | boolean | nie | Potwierdza nadpisanie plików zmienionych poza narzędziami sesji, wymienionych w alarmie podglądu. Domyślnie false. |

### `preview`

pokazuje, co cofnie powrót do tury: pliki, tury i zadania w tle do zatrzymania

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `turn` | integer | nie | Numer tury (kolejny numer wiadomości Operatora w rozmowie). Domyślnie ostatnia tura. |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
