<!-- Copyright (c) @@YEAR@@ Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           SECURITY.md -->
<!-- Responsibility:   Describes reporting of vulnerabilities in @@TITLE@@. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          @@VERSION@@, @@DATE@@ -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->

# Polityka bezpieczeństwa

## Zgłaszanie podatności

Podatność zgłasza się prywatnie:

1. W repozytorium: **Report a vulnerability** w zakładce Security (prywatne zgłoszenie do opiekunów).
2. Gdy repozytorium nie oferuje tej opcji: wiadomość na adres support@danaco-group.pl z tematem `[security] @@PROJECT@@`.

Nie zakłada się publicznego zgłoszenia (issue) ani pull requesta z opisem podatności.

Zgłoszenie zawiera wersję lub commit, system, kroki odtworzenia, skutek i, opcjonalnie, proponowaną poprawkę.

## Terminy

| Etap | Termin |
|---|---|
| Potwierdzenie przyjęcia | 3 dni robocze |
| Ocena i klasyfikacja (CVSS 4.0) | 10 dni roboczych |
| Poprawka podatności krytycznych i wysokich | 30 dni |
| Ujawnienie (ostrzeżenie i CVE) | po wydaniu poprawki, w uzgodnieniu ze zgłaszającym |

## Wspierane wersje

Poprawki bezpieczeństwa obejmują najnowsze wydanie projektu `@@PROJECT@@`. Do pierwszego wydania obowiązuje
gałąź `main`.

## Kontrole w repozytorium

- gitleaks w haku `pre-commit`, w haku `pre-push` i w pełnej weryfikacji (`tools/git-test/git-test.py`);
- audyt zależności lokalnie (osv-scanner z bazy lokalnej) w poziomie `release` pełnej weryfikacji;
- konfiguracja bezpieczeństwa organizacji GitHub dla widoczności repozytorium: graf zależności, alerty Dependabot
  i aktualizacje zabezpieczeń Dependabot są włączone; w repozytorium publicznym włączone są także skanowanie
  sekretów z blokadą wypychania (push protection) i prywatne zgłaszanie podatności;
- skanowanie kodu CodeQL i GitHub Actions są wyłączone: testy i kontrole jakości działają wyłącznie lokalnie.

<!-- Copyright (c) @@YEAR@@ Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
