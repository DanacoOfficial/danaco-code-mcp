---
name: search-file
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu search"
metadata:
  tool: SearchFile
  plugin: search
  version: "1.1.0"
---

# SearchFile

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `pattern` | string | nie | Wzorzec glob: *, ** (podkatalogi), ?, [abc], {a,b}. Domyślnie brak (wymagany, gdy patterns i query są pominięte). |
| `patterns` | array<string> | nie | Kilka wzorców glob w jednym wywołaniu; wynik pogrupowany według wzorca. Domyślnie brak. |
| `query` | string | nie | Fragment nazwy do dopasowania rozmytego; zostawia wpisy pasujące i włącza sort=rank. Domyślnie brak. |
| `path` | string | nie | Katalog startowy wyszukiwania. Domyślnie katalog roboczy. |
| `sort` | `mtime`, `name`, `size`, `rank` | nie | Klucz sortowania: mtime, name, size albo rank (trafność względem query). Domyślnie mtime; rank, gdy podano query. |
| `order` | `asc`, `desc` | nie | Kierunek sortowania: asc albo desc. Domyślnie desc dla mtime, size i rank, asc dla name. |
| `limit` | integer | nie | Najwyższa liczba wpisów na stronie; 0 oznacza brak limitu. Domyślnie 1000. |
| `offset` | integer | nie | Liczba pominiętych wpisów. Domyślnie 0. |
| `cursor` | string | nie | Wartość cursor z pierwszego wiersza poprzedniego wyniku; zwraca kolejną stronę. Domyślnie brak. |
| `type` | `f`, `d`, `l` | nie | Typ wpisu: f (plik), d (katalog) albo l (dowiązanie). Domyślnie f. |
| `max_depth` | integer | nie | Największa głębokość podkatalogów; 0 oznacza brak limitu. Domyślnie 0. |
| `newer_than` | string | nie | Tylko wpisy nowsze niż: data ISO, czas względny (2h, 7d) albo ścieżka pliku wzorcowego. Domyślnie brak. |
| `older_than` | string | nie | Tylko wpisy starsze niż: data ISO, czas względny (2h, 7d) albo ścieżka pliku wzorcowego. Domyślnie brak. |
| `include_hidden` | boolean | nie | Uwzględnia wpisy ukryte (nazwa z kropką). Domyślnie false. |
| `respect_gitignore` | boolean | nie | Pomija pliki ignorowane przez git (tylko type f, w repozytorium git). Domyślnie true. |
| `exclude` | array<string> | nie | Wzorce wykluczeń w składni gitignore (wzorzec z ! przywraca wpis; rozstrzyga ostatni pasujący); najwyżej 50. Domyślnie brak. |
| `exclude_preset` | array<string> | nie | Zestawy wykluczeń: vcs, deps, build, cache albo none. Domyślnie vcs. |
| `count_only` | boolean | nie | Zwraca samą liczbę wpisów. Domyślnie false. |
| `group_by` | `dir`, `ext`, `none` | nie | Liczniki zamiast listy: dir albo ext; none zwraca listę. Domyślnie brak. |
| `group_depth` | integer | nie | Głębokość grupowania katalogów. Domyślnie 1. |
| `columns` | array<string> | nie | Kolumny po ścieżce, rozdzielone tabulatorem: size, mtime, mode, type, lines. Domyślnie same ścieżki. |
| `path_style` | `absolute`, `relative`, `factored` | nie | Ścieżki: absolute, relative (wobec katalogu startowego) albo factored (wspólny katalog raz w pierwszym wierszu). Domyślnie factored. |
| `view` | `list`, `tree`, `sizes` | nie | Widok: list, tree (drzewo z licznikami) albo sizes (katalogi z sumą rozmiarów i liczbą plików do głębokości group_depth, od największych). Domyślnie list. |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet, normal albo verbose. Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json. Domyślnie text. |
| `fields` | array<string> | nie | Nazwy pól wyniku w postaci json; reszta jest pomijana. Domyślnie wszystkie. |
| `unchanged_since` | string | nie | Etag poprzedniego wyniku; zgodny daje potwierdzenie bez treści. Domyślnie brak. |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
