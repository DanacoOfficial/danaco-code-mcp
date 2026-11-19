# Plugin safety — Cofanie zmian

Cofanie operacji zmieniających pliki wykonanych w sesji, także usunięć i operacji wieloplikowych.

| | |
|---|---|
| **Nazwa** | `safety` |
| **Wersja** | 1.1.0 |
| **Zakres** | program `safety` |
| **Programy** | `safety` |
| **Licencja** | `LICENSE` |

## Narzędzia

| Narzędzie | Program | Polecenia | Opis krótki |
|---|---|---|---|
| `Undo` | `safety` | `last`, `operation`, `file`, `list`, `show` | — |

Każde narzędzie ma katalog `tools/<Narzędzie>/` z plikami `tool.json`, `schema.json` i `SKILL.md`.

## Zmienne środowiska

Programy pluginu nie deklarują zmiennych w tabelach README.

Plik generowany poleceniem `bun core/scripts/plugins.ts`; zmiany wprowadza się w `plugin.source.json`, `tool.json` i `SKILL.md`.
