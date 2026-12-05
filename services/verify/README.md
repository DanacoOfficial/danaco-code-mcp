<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           services/verify/README.md -->
<!-- Responsibility:   Describes the verification engine of the repository. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          1.0.0, 2026-12-05 -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->

# Silnik weryfikacji projektu (danaco_verify)

## Cel
Jedna biblioteka Pythona, która sprawdza projekt Danaco: ustalenia z plikiem i wierszem, wyjaśnieniem i statusem poprawki. Korzystają z niej narzędzie MCP `ProjectVerify` (grupa narzędzi git), polecenie `danaco-project-verify` i szablon repozytorium. Działa na każdym hoście: konfiguracja wyłącznie zmiennymi `DANACO_CODE_MCP_VERIFY_<NAZWA>`, programy zewnętrzne z PATH, katalogów ze zmiennej albo z serwera MCP po HTTPS.

## Wykaz
| Plik/katalog | Rola |
|---|---|
| `danaco_verify/area.py` | interfejs wtyczki: klasa `Area` i kontekst `AreaContext` |
| `danaco_verify/registry.py` | rejestracja i wykrywanie obszarów (wbudowane i wtyczki zewnętrzne) |
| `danaco_verify/providers.py` | dostawca programów: lokalny, zdalny, łańcuch, błąd braku programu |
| `danaco_verify/settings.py` | zmienne `DANACO_CODE_MCP_VERIFY_*` z typem, wartością domyślną i walidacją |
| `danaco_verify/engine.py` | wyznaczanie plików zakresu, uruchomienie obszarów, raport |
| `danaco_verify/report.py`, `finding.py` | raport (tekst, JSON) i model ustalenia |
| `danaco_verify/corpus.py`, `corpus/` | korpus wstrzykniętych błędów obszarów |
| `danaco_verify/areas/` | obszary wbudowane (moduł na rodzinę kontroli); wzorzec: `conflicts.py` |
| `danaco_verify/cli.py` | polecenie `danaco-project-verify` (`python3 -m danaco_verify`) |
| `plugin-interface.md` | opis interfejsu wtyczek: obszary, dostawca programów, korpus, narzędzie MCP |
| `tests/` | testy silnika (`python3 -B -m unittest discover -s tests -p 'test_*.py'`) |

Pełny opis interfejsu wtyczek: plik `plugin-interface.md` w tym katalogu.

## Kto korzysta
Agenci i hooki projektów Danaco (narzędzie MCP, polecenie), wydania na innych hostach (polecenie) i autorzy obszarów kontroli.

## Sprzątanie
Silnik tworzy katalog roboczy przebiegu w `DANACO_CODE_MCP_VERIFY_WORKDIR` i usuwa go po przebiegu; testy używają katalogów tymczasowych i nic po sobie nie zostawiają.

## Progi i ścieżki obszarów

Każdy próg i każdą ścieżkę obszaru (na przykład `max_complexity` obszaru `rules-length`, `test_timeout` obszaru `tests`, `site` obszaru `runtime`) ustawia sekcja `areas.<obszar>` pliku `.github/verify.json`
albo zmienna `DANACO_CODE_MCP_VERIFY_AREA_<OBSZAR>_<KLUCZ>` (obszar wielkimi literami, myślniki jako podkreślenia, klucz wielkimi literami; na przykład
`DANACO_CODE_MCP_VERIFY_AREA_RULES_LENGTH_MAX_COMPLEXITY=12`). Wartość to JSON (liczba, lista, napis w cudzysłowie) albo zwykły napis; zmienna ma pierwszeństwo przed plikiem. Wartości domyślne
zapisano w kodzie obszaru, a wykaz zmiennych silnika wypisuje `danaco-project-verify --list-areas`. Kod silnika nie zawiera ścieżek serwera; programy znajduje dostawca lokalny
(`DANACO_CODE_MCP_VERIFY_PROGRAMS_DIR`, PATH), a gdy ich nie ma, dostawca zdalny serwera MCP po HTTPS (`DANACO_CODE_MCP_VERIFY_REMOTE_URL`).

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
