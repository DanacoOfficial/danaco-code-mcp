---
name: media-voice
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu media"
metadata:
  tool: MediaVoice
  plugin: media
  version: "1.1.0"
---

# MediaVoice

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

Polecenie wybiera parametr `action` (domyślnie `status`).

### `listen`

dyktowanie: rozpoznaje wypowiedź ze strumienia albo z pliku i przekazuje ją jako treść wiadomości Operatora

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `file_path` | string | nie | Ścieżka pliku dźwiękowego z wypowiedzią. Domyślnie brak (wtedy wymagany jest stream). |
| `stream` | string | nie | Identyfikator strumienia dźwięku z mikrofonu klienta. Domyślnie brak (wtedy wymagany jest file_path). |
| `target` | `input`, `send` | nie | Przeznaczenie treści: input wstawia ją w pole czatu, send wysyła jako wiadomość Operatora. Domyślnie input. |

### `speak`

odczytuje głosem wskazany tekst albo ostatnią odpowiedź agenta; zapisuje nagranie i wysyła strumień klientowi Operatora

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `text` | string | nie | Tekst do odczytu. Domyślnie brak (odczyt ostatniej odpowiedzi agenta). |
| `source` | `text`, `last_reply` | nie | Źródło treści: text albo last_reply (ostatnia odpowiedź agenta). Domyślnie text, a bez parametru text last_reply. |
| `voice` | string | nie | Identyfikator głosu z polecenia voices. Domyślnie głos ustawiony przez Operatora (gosia). |
| `rate` | number | nie | Tempo mowy; 1 to tempo naturalne głosu. Domyślnie 1. |
| `playback` | boolean | nie | Wysyła dźwięk klientowi do odtworzenia; wymaga roli Operatora. Domyślnie true. |

### `talk`

rozmowa głosowa: wypowiedź Operatora trafia do agenta, a odpowiedź agenta jest odczytywana; mowa w czasie odczytu przerywa odczyt

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `file_path` | string | nie | Ścieżka pliku dźwiękowego z wypowiedzią. Domyślnie brak (wtedy wymagany jest stream). |
| `stream` | string | nie | Identyfikator strumienia dźwięku z mikrofonu klienta. Domyślnie brak (wtedy wymagany jest file_path). |
| `voice` | string | nie | Identyfikator głosu z polecenia voices. Domyślnie głos ustawiony przez Operatora (gosia). |
| `rate` | number | nie | Tempo mowy; 1 to tempo naturalne głosu. Domyślnie 1. |
| `silence_ms` | integer | nie | Długość ciszy kończącej wypowiedź w milisekundach. Domyślnie wartość ustawiona przez Operatora (800). |

### `stop`

zatrzymuje czynne sesje głosowe i przerywa odczyt

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `session_id` | string | nie | Identyfikator sesji głosowej. Domyślnie wszystkie czynne sesje. |

### `status`

stan sesji głosowych i dostępność funkcji rozpoznawania oraz syntezy

Bez parametrów.

### `voices`

wykaz głosów syntezy

Bez parametrów.

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
