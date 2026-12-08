<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           docs/conventions/commits.md -->
<!-- Responsibility:   Format of commit messages and DCO sign-off. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          0.1.0, 2026-12-05 -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->

# Commity

Komunikaty commitów mają format [Conventional Commits 1.0.0](https://www.conventionalcommits.org/en/v1.0.0/), a każdy
commit ma podpis DCO (Developer Certificate of Origin 1.1). Wszystkie testy i kontrole działają lokalnie na serwerze Danaco. Po stronie
GitHub nie wykonuje się żaden test ani analiza kodu: repozytorium nie ma workflow, GitHub Actions są wyłączone w ustawieniach repozytorium, a zestawy
reguł nie wymagają statusów commitów. Commity zakresu od `origin/main` sprawdza `tools/ci/check-commits.sh` w weryfikacji lokalnej
`tools/git-test/git-test.py` (poziomy `pre-push`, `full` i `release`).

## Miejsca kontroli

| Miejsce | Polecenie | Zakres kontroli | Skutek niepowodzenia |
|---|---|---|---|
| hak `pre-commit` | `tools/git-test/git-test.py --root <repozytorium> --level pre-commit` | pliki w indeksie (zakres `staged`); etapy poziomu wymienia `tools/git-test/README.md` | commit nie powstaje |
| hak `pre-push` | `.githooks/pre-push` | odmowa wypchnięcia do `main`, gitleaks na commitach od `origin/main`, pełna kontrola standardu (`tools/standard/check-project-standard.py --full`) | gałąź nie trafia na GitHub |
| przed dodaniem do kolejki scalania | `tools/gate.sh` na gałęzi aktualnej względem `main` | testy wszystkich programów i rdzenia, testy integracyjne, nazwy narzędzi, start serwera (`tools/list`); kod wyjścia 0 tylko przy wszystkich etapach zielonych | pull request nie trafia do kolejki scalania |
| na żądanie | `tools/git-test/git-test.py --level full` | poziom `full`, w tym commity zakresu od `origin/main` (`tools/ci/check-commits.sh`), jakość testów, testy mutacyjne, zależności | raport ustaleń do poprawy |
| GitHub | zestawy reguł: „Kolejka scalania” (repozytorium), „Ochrona main i wydań” (organizacja), „Ochrona main (przedsiębiorstwo)” | scalanie wyłącznie przez pull request i kolejkę scalania (merge commit), zakaz usunięcia i force-push `main`; bez wymaganych statusów i bez uruchamiania kontroli | scalenie poza kolejką i bezpośredni push do `main` są odrzucane |

Hak `pre-push` nie uruchamia testów: każdy program ma stan globalny procesu i własny katalog testów, więc wybór testów dotkniętych zmianą nie
działa w tym repozytorium; testy uruchamia `tools/gate.sh`. GitHub nie zna wyniku bramki: osoba albo agent dodaje pull request do kolejki
scalania dopiero po kodzie 0 bramki na gałęzi zaktualizowanej względem `main`. Opcja `--post-status` weryfikacji lokalnej zapisuje wynik jako
status commita `danaco/git-test` tylko do wglądu; żaden zestaw reguł tego statusu nie wymaga.

## Format

```text
<typ>(<zakres>)[!]: <opis>

<treść>

<stopki>
Signed-off-by: Imię Nazwisko <adres e-mail>
```

## Typ

| Typ | Zastosowanie |
|---|---|
| `feat` | nowa możliwość widoczna dla użytkowników lub integratorów |
| `fix` | poprawka błędu |
| `perf` | poprawa wydajności bez zmiany zachowania |
| `refactor` | zmiana kodu bez zmiany zachowania |
| `docs` | wyłącznie dokumentacja |
| `test` | wyłącznie testy |
| `build` | konfiguracja budowy, zależności, pakowanie |
| `ci` | workflow i skrypty kontroli |
| `style` | wyłącznie formatowanie |
| `chore` | utrzymanie niepasujące do innego typu |
| `revert` | cofnięcie wcześniejszego commita; treść wskazuje cofany commit |

## Zakres

Zakres to nazwa składnika albo obszaru repozytorium (`deps`, `ci`, `docs`, `tools`, `repository`, nazwa katalogu w
`apps/`, `services/` lub `packages/`). Zakres można pominąć, gdy zmiana obejmuje wiele obszarów.

## Opis

- tryb rozkazujący angielski (`add`, `fix`, `remove`), od małej litery, bez kropki na końcu;
- pierwszy wiersz do 72 znaków.

## Treść i stopki

- treść wyjaśnia, dlaczego zmiana jest potrzebna i jak działa;
- zmiana niekompatybilna: `!` po zakresie i stopka `BREAKING CHANGE: <opis>`;
- odwołania do zgłoszeń: `Closes: #12`, `Refs: #7`;
- podpis DCO dodaje `git commit -s`.

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
