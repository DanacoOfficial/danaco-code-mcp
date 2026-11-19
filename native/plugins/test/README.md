# Plugin test — Testy

Uruchamianie testów projektu oraz bramka porównująca pokrycie i kontrole jakości z progami Operatora.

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
| `TestGate` | `verify` | `check`, `policy`, `show` | — |
| `TestRun` | `verify` | `run`, `failed`, `show`, `list` | — |

Każde narzędzie ma katalog `tools/<Narzędzie>/` z plikami `tool.json`, `schema.json` i `SKILL.md`.

## Zmienne środowiska

Programy pluginu nie deklarują zmiennych w tabelach README.

Plik generowany poleceniem `bun core/scripts/plugins.ts`; zmiany wprowadza się w `plugin.source.json`, `tool.json` i `SKILL.md`.
