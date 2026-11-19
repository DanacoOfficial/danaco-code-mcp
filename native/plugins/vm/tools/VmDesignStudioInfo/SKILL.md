---
name: vm-design-studio-info
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu vm"
metadata:
  tool: VmDesignStudioInfo
  plugin: vm
  version: "1.1.0"
---

# VmDesignStudioInfo

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `include_skill` | boolean | nie | Zapisuje skill maszyny w pliku sesji i oznacza go jako odczytany. Domyślnie true. |
| `section` | string | nie | Fragment nagłówka sekcji skilla zwracanej w wyniku zamiast opisu puli. Domyślnie brak. |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
