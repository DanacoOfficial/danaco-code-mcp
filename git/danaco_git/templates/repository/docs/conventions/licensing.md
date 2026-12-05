<!-- Copyright (c) @@YEAR@@ Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           docs/conventions/licensing.md -->
<!-- Responsibility:   License and producer headers of files. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          @@VERSION@@, @@DATE@@ -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->

# Licencja i nagłówki plików

## Licencja

Repozytorium jest własnością Danaco Holding Group Sp. z o.o.; obowiązuje zapis „All rights reserved” z pliku `LICENSE`.
Nie nadaje się żadnej licencji na kopiowanie, zmienianie ani rozpowszechnianie. Komponenty osób trzecich zachowują własne
licencje; ich nazwy, wersje i źródła wymienia `NOTICE`.

## Nagłówek pliku

Każdy plik tekstowy, który ma składnię komentarza, zaczyna się nagłówkiem producenta (po wierszu `#!` albo deklaracji
kodowania, jeśli występuje):

```text
Copyright (c) <rok> Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
https://github.com/DanacoOfficial | support@danaco-group.pl

Module:           <ścieżka pliku>
Responsibility:   <za co odpowiada plik, jedno zdanie>
Dependencies:     <zależności albo none>
Author:           Danaco Official
Version:          <wersja>, <RRRR-MM-DD>
License:          see the LICENSE file or https://www.danaco-group.pl
```

Każdy wiersz jest komentarzem w składni pliku (`#`, `<!-- -->`, `//`, `/* */`, `--`).

Pliki kodu źródłowego w językach programowania (`.py`, `.go`, `.rs`, `.ts`, `.js` i podobne) mają wyłącznie trzy pierwsze
wiersze nagłówka; rolę pliku opisuje jego komentarz otwierający. Skrypty powłoki, pliki konfiguracji, workflow i dokumenty
Markdown mają pełny nagłówek z polami.

## Stopka README

`README.md` kończy się trzema wierszami komentarza: prawa autorskie, warunki licencji i kontakt wsparcia.

## Pliki bez nagłówka

`LICENSE`, `NOTICE`, pliki binarne, pliki JSON i pliki blokad zależności nie mają nagłówka. Kontrolę wykonuje
`tools/ci/check-headers.sh` (hak `pre-commit` i workflow `ci.yml`).
