# Plugin evidence — Dowody wykonania

Dowody wykonania pracy: zapis twierdzenia z poleceniem kontrolnym wykonanym przez narzędzie oraz ocena aktualności dowodów i kryteriów ukończenia zadania względem bieżącego kodu. EvidenceRecord zapisuje i odwołuje dowody, EvidenceVerify sprawdza je po zmianach kodu.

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
| `EvidenceRecord` | `verify` | `record`, `list`, `revoke` | Zapisuje twierdzenie o wykonanej pracy z dowodem, którego nie da się podać z pamięci: samo wykonuje polecenie kontrolne i utrwala jego kod wyjścia, skrót wyjścia i stan kodu albo wskazuje zapisany przebieg testów, bramkę jakości lub analizę kodu. Użyj, aby udokumentować spełnienie kryterium zadania; aktualność dowodów po zmianach kodu sprawdza EvidenceVerify. |
| `EvidenceVerify` | `verify` | `check`, `refresh` | Sprawdza, czy zapisane dowody nadal odpowiadają bieżącemu kodowi, wskazuje pliki zmienione od zapisu i ocenia, czy kryteria ukończenia zadania są spełnione; na żądanie ponawia polecenia dowodów nieaktualnych. Użyj przed zamknięciem zadania i po każdej zmianie kodu następującej po zapisie dowodu; nowe dowody zapisuje EvidenceRecord. |

Każde narzędzie ma katalog `tools/<Narzędzie>/` z plikami `tool.json`, `schema.json` i `SKILL.md`.

## Zmienne środowiska

Programy pluginu nie deklarują zmiennych w tabelach README.

Plik generowany poleceniem `bun core/scripts/plugins.ts`; zmiany wprowadza się w `plugin.source.json`, `tool.json` i `SKILL.md`.
