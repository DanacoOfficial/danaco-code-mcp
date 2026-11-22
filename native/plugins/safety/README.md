<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Plugin safety — Cofanie zmian

Cofanie operacji zmieniających pliki wykonanych w sesji narzędziami zapisu, edycji i usuwania oraz poleceniami terminala: ostatniej, wskazanej albo wszystkich zmian jednego pliku, z wykazem operacji i różnicą treści. Cofnięcie wielu plików i cofnięcie utworzenia pliku ma podgląd przed wykonaniem, a każde cofnięcie samo daje się cofnąć.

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
| `Undo` | `safety` | `last`, `operation`, `file`, `list`, `show` | Cofa operacje zmieniające pliki wykonane w sesji: ostatnią, wskazaną albo wszystkie zmiany jednego pliku od podanego momentu; podaje też wykaz operacji i różnicę treści każdej. Użyj po błędnym zapisie, edycji albo usunięciu narzędziami sesji; kosz przywraca też Delete, a stan tury albo repozytorium SessionRewind i GitCheckpoint. |

Każde narzędzie ma katalog `tools/<Narzędzie>/` z plikami `tool.json`, `schema.json` i `SKILL.md`.

## Zmienne środowiska

| Zmienna | Domyślnie | Znaczenie | Źródło |
|---|---|---|---|
| `DANACO_TOOLS_SAFETY_OBSERVE_MAX_BYTES` | 67108864 | najwyższy łączny rozmiar migawek obserwacji w bajtach | `safety/PROGRAM.md` |
| `DANACO_TOOLS_SAFETY_OBSERVE_MAX_FILES` | 2000 | najwyższa liczba plików w migawce obserwacji polecenia | `safety/PROGRAM.md` |
| `DANACO_TOOLS_SAFETY_OVERWRITE_MAX_FILES` | 20 | najwyższa liczba istniejących plików nadpisywanych albo usuwanych poleceniem terminala bez podglądu w dwóch krokach | `safety/PROGRAM.md` |
| `DANACO_TOOLS_SAFETY_PLAN_TTL_S` | 900 | ważność planu dwukrokowego w sekundach | `safety/PROGRAM.md` |

Plik generowany poleceniem `bun core/scripts/plugins.ts`; zmiany wprowadza się w `plugin.source.json`, `tool.json` i `SKILL.md`.
