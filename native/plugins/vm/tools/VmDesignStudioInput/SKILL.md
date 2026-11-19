---
name: vm-design-studio-input
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu vm"
metadata:
  tool: VmDesignStudioInput
  plugin: vm
  version: "1.1.0"
---

# VmDesignStudioInput

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `vm_session` | string | nie | Identyfikator sesji maszyny (litery, cyfry, kropka, podkreślenie, @, łącznik); inna wartość oznacza osobną maszynę. Domyślnie 8 pierwszych znaków identyfikatora sesji Code CLI. |
| `profile` | `graphics`, `web`, `3d`, `animation`, `video` | nie | Profil sandboxa; wymagany przy starcie, przy kilku otwartych sandboxach wskazuje właściwy. Domyślnie brak. |
| `actions` | array<object> | tak | Akcje wykonywane kolejno. Domyślnie brak (wymagane). |
| `screenshot_after` | boolean | nie | Wykonuje zrzut ekranu po serii akcji. Domyślnie false. |
| `attach` | boolean | nie | Dołącza obraz do danych wyniku; bez tego wynik podaje ścieżkę, wymiary i skrót. Domyślnie false. |
| `diff_since` | string | nie | Porównanie z poprzednim obrazem: last albo ścieżka pliku PNG; wynik podaje procent zmienionych pikseli i prostokąt zmian. Domyślnie brak. |
| `region` | object | nie | Prostokąt obrazu do zachowania (x, y, width, height). Domyślnie cały obraz. |
| `scale` | number | nie | Skala zmniejszenia obrazu od 0.05 do 1. Domyślnie 1. |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
