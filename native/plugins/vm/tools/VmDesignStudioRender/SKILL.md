---
name: vm-design-studio-render
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu vm"
metadata:
  tool: VmDesignStudioRender
  plugin: vm
  version: "1.1.0"
---

# VmDesignStudioRender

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
| `path` | string | nie | Plik albo katalog w /praca do renderu. Domyślnie brak. |
| `list` | boolean | nie | Wykaz renderów konta. Domyślnie false. |
| `all` | boolean | nie | Z list: także starsze rendery. Domyślnie false. |
| `cancel_id` | string | nie | Identyfikator renderu do anulowania. Domyślnie brak. |
| `fetch_id` | string | nie | Identyfikator renderu do odbioru; wymaga target_dir. Domyślnie brak. |
| `target_dir` | string | nie | Katalog docelowy odbioru na serwerze. Domyślnie brak. |
| `samples` | integer | nie | Liczba próbek renderu .blend. Domyślnie wartość projektu. |
| `resolution` | string | nie | Rozdzielczość WxH. Domyślnie wartość projektu. |
| `frames` | string | nie | Zakres klatek A-B. Domyślnie wartość projektu. |
| `format` | `png`, `exr`, `mp4`, `webm`, `mov` | nie | Format wyniku. Domyślnie wartość projektu. |
| `quality` | `draft`, `looks`, `delivery` | nie | Jakość HyperFrames. Domyślnie wartość projektu. |
| `fps` | integer | nie | Liczba klatek na sekundę. Domyślnie wartość projektu. |
| `crf` | integer | nie | Współczynnik jakości CRF; mniejszy daje lepszą jakość. Domyślnie wartość projektu. |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
