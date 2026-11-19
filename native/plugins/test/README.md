# Plugin test — Testy

Uruchamianie testów projektu z wynikiem strukturalnym oraz bramka jakości porównująca pokrycie, podatności zależności i analizę kodu z progami Operatora. TestRun służy do pracy nad testami i awariami, TestGate do werdyktu przed zgłoszeniem pracy.

| | |
|---|---|
| **Nazwa** | `test` |
| **Wersja** | 1.1.0 |
| **Zakres** | rodzina `Test` |
| **Programy** | `verify` |
| **Licencja** | `LICENSE` |

## Narzędzia

| Narzędzie | Program | Polecenia | Opis krótki |
|---|---|---|---|
| `TestGate` | `verify` | `check`, `policy`, `show` | Wydaje werdykt jakości projektu: uruchamia testy z pomiarem pokrycia i audyt zależności, a wynik porównuje z progami Operatora dla pokrycia, regresji pokrycia, podatności i analizy kodu. Użyj przed zgłoszeniem pracy jako gotowej; do samej pracy nad testami i awariami służy TestRun. |
| `TestRun` | `verify` | `run`, `failed`, `show`, `list` | Uruchamia testy projektu z samoczynnym wykryciem frameworka i zwraca wynik strukturalny: werdykt, liczniki, treść awarii oraz regresje i naprawy względem poprzedniego przebiegu sesji. Użyj po zmianie kodu zamiast uruchamiania testów w terminalu, także do ponowienia samych nieudanych testów; werdykt pokrycia i progów jakości wydaje TestGate. |

Każde narzędzie ma katalog `tools/<Narzędzie>/` z plikami `tool.json`, `schema.json` i `SKILL.md`.

## Zmienne środowiska

Programy pluginu nie deklarują zmiennych w tabelach README.

Plik generowany poleceniem `bun core/scripts/plugins.ts`; zmiany wprowadza się w `plugin.source.json`, `tool.json` i `SKILL.md`.
