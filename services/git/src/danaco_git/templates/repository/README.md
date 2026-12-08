<!-- Copyright (c) @@YEAR@@ Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           README.md -->
<!-- Responsibility:   Documents @@TITLE@@. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          @@VERSION@@, @@DATE@@ -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->

<p align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset=".github/assets/banner-dark.png">
  <img src=".github/assets/banner.png" alt="@@TITLE@@" width="100%">
</picture>
</p>

> **O projekcie.** @@DESCRIPTION@@ Część [Danaco Official](https://github.com/DanacoOfficial), własność Danaco Holding Group Sp. z o.o. Dokumentacja jest po polsku.

# @@TITLE@@

@@DESCRIPTION@@

## Status

Wersja `@@VERSION@@`, przed pierwszym wydaniem. Profil projektu: `@@PROFILE@@`. Projekt jest prowadzony według
standardu projektów Danaco.

## Układ repozytorium

Katalogi wymagane przez profil `@@PROFILE@@`: `@@REQUIRED_DIRECTORIES@@`. Katalogi dodaje się, gdy projekt ich używa;
pustych katalogów się nie zakłada.

| Ścieżka | Przeznaczenie |
|---|---|
| `docs/` | dokumentacja; zasady pracy w `docs/conventions/` |
| `tests/` | testy przekrojowe; test układu repozytorium w `tests/repository/` |
| `tools/ci/` | skrypty kontroli używane przez haki git i pełną weryfikację |
| `tools/git-test/` | pełna weryfikacja lokalna: skrypt `git-test.py` z poziomami przekazuje wywołanie pakietowi `danaco_git_test` serwera MCP Danaco (`tools/git-test/README.md`) |
| `.github/` | szablony zgłoszeń i PR, plik CODEOWNERS, konfiguracja weryfikacji (`git-test.json`, `git-test-exceptions.tsv`) |
| `.githooks/` | haki `pre-commit` i `pre-push` |
| `.env.example` | wzór zmiennych środowiska bez wartości |

## Kontrole

- Hak `pre-commit`: nagłówki plików, `tools/git-test/git-test.py --level pre-commit` (analiza statyczna zmienionych plików, konfigurowalność, standard projektu, gitleaks na zmianach w indeksie).
- Hak `pre-push`: gitleaks na wypychanym zakresie, `tools/git-test/git-test.py --level pre-push` (testy dotknięte zmianą) i `tests/run-all.sh`.
- Przed dodaniem pull requestu do kolejki scalania: gałąź aktualna względem `main` i `tools/git-test/git-test.py --level full` z kodem 0. Kontrole działają wyłącznie lokalnie: GitHub Actions jest wyłączony, a zestaw reguł nie wymaga statusów commitów.
- Haki włącza polecenie `git config core.hooksPath .githooks` (narzędzie `GitRepository` robi to w `repository/`).

## Praca na kodzie

Gałęzie, commity, wydania i nazewnictwo opisują dokumenty w `docs/conventions/`, a zasady wkładu `CONTRIBUTING.md`.
Zmiany trafiają do `main` wyłącznie przez pull request i kolejkę scalania.

## Bezpieczeństwo

Podatności zgłasza się prywatnie według `SECURITY.md`; nie zakłada się w tym celu publicznego zgłoszenia.

## Licencja

Wszelkie prawa zastrzeżone, Danaco Holding Group Sp. z o.o. Warunki zawiera plik `LICENSE`.

<!-- Copyright (c) @@YEAR@@ Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
