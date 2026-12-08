<!-- Copyright (c) @@YEAR@@ Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           CONTRIBUTING.md -->
<!-- Responsibility:   States the rules of contributing to @@TITLE@@. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          @@VERSION@@, @@DATE@@ -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->

# Zasady wkładu

Dokument obowiązuje każdego, kto zmienia repozytorium `@@PROJECT@@`. Szczegóły są w `docs/conventions/`.

## Przepływ zmiany

1. Gałąź krótkotrwała z `main`, nazwa `<typ>/<opis>` (typ jak w commitach), na przykład `fix/header-check`.
2. Commity według Conventional Commits 1.0.0 z podpisem DCO (`git commit -s`); zasady w `docs/conventions/commits.md`.
3. Hak `pre-commit` i `pre-push` (włączone przez `git config core.hooksPath .githooks`) muszą przechodzić; nie omija się ich
   opcją `--no-verify`.
4. Pull request z wypełnionym szablonem. Scalanie wyłącznie przez kolejkę scalania GitHub (merge commit); bezpośredni push do `main`
   i force-push są zablokowane zestawami reguł.
5. Testy i kontrole działają wyłącznie lokalnie: przed dodaniem pull requestu do kolejki scalania gałąź jest aktualna względem `main`,
   a pełna weryfikacja lokalna `tools/git-test/git-test.py --level full` kończy się kodem 0 (opis poziomów w `tools/git-test/README.md`).
   Po stronie GitHub nie wykonuje się żaden test ani analiza kodu (brak workflow, GitHub Actions wyłączone, brak wymaganych statusów).
6. Kontrola standardu projektu (`tools/standard/check-project-standard.py`) działa w hakach i w pełnej weryfikacji; jej reguły i konfigurację
   opisuje `tools/standard/README.md`. Plików kontroli nie zmienia się lokalnie.

## Podpis DCO

Każdy commit ma wiersz `Signed-off-by: Imię Nazwisko <adres e-mail>` (Developer Certificate of Origin 1.1,
https://developercertificate.org/). Dodaje go opcja `-s` polecenia `git commit`. Podpis oznacza, że wkład może być
przekazany Danaco Holding Group Sp. z o.o. na warunkach pliku `LICENSE`.

## Dokumentacja i język

- komentarze, dokumentacja i teksty interfejsu po polsku;
- nazwy plików, katalogów, identyfikatory, klucze konfiguracji, zmienne środowiska, flagi i trasy po angielsku;
- zasady nazewnictwa: `docs/conventions/naming.md`.

## Historia zmian

Zmiana widoczna dla użytkownika dostaje wpis w sekcji `[Unreleased]` pliku `CHANGELOG.md` (Keep a Changelog 1.1.0).

## Zachowanie

Obowiązuje `CODE_OF_CONDUCT.md`. Podatności zgłasza się według `SECURITY.md`.

<!-- Copyright (c) @@YEAR@@ Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
