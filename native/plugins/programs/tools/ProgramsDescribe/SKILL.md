---
name: programs-describe
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu programs"
metadata:
  tool: ProgramsDescribe
  plugin: programs
  version: "1.1.0"
---

# ProgramsDescribe

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `name` | string | nie | Dokładna nazwa programu, wrappera albo skilla z wyniku wyszukiwania lub katalogu. Domyślnie brak (wymagany, gdy brak names). |
| `names` | array<string> | nie | Nazwy kilku programów; karty skrócone wszystkich stoją na początku wyniku. Domyślnie brak. |
| `include_skill` | boolean | nie | Dołącza spis sekcji i treść SKILL.md; wartość false wystarcza dla skilla wspólnego odczytanego w tej sesji. Domyślnie true. |
| `section` | string | nie | Nagłówek sekcji skilla albo etykieta karty (np. Pułapki); wynik zawiera tylko tę sekcję. Domyślnie brak. |
| `query` | string | nie | Słowa zadania; wynik zawiera najwyżej trzy najlepiej pasujące sekcje skilla i karty. Domyślnie brak. |
| `unchanged_since` | string | nie | Etag z poprzedniego odczytu; zgodny daje potwierdzenie bez treści. Domyślnie brak. |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
