# Plugin evidence — Dowody wykonania

Zapis twierdzeń o wykonanej pracy razem z dowodem oraz kontrola, czy dowody są aktualne dla bieżącego stanu kodu.

| | |
|---|---|
| **Nazwa** | `evidence` |
| **Wersja** | 1.1.0 |
| **Zakres** | rodzina `Evidence` |
| **Programy** | `verify` |
| **Licencja** | `LICENSE` |

## Narzędzia

| Narzędzie | Program | Polecenia | Opis krótki |
|---|---|---|---|
| `EvidenceRecord` | `verify` | `record`, `list`, `revoke` | — |
| `EvidenceVerify` | `verify` | `check`, `refresh` | — |

Każde narzędzie ma katalog `tools/<Narzędzie>/` z plikami `tool.json`, `schema.json` i `SKILL.md`.

## Zmienne środowiska

Programy pluginu nie deklarują zmiennych w tabelach README.

Plik generowany poleceniem `bun core/scripts/plugins.ts`; zmiany wprowadza się w `plugin.source.json`, `tool.json` i `SKILL.md`.
