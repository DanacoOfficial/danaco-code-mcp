<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Przestrzeń robocza sesji (`SessionWorkspace`)

Katalog `/danaco-nexus/danaco-projects/danaco-code-mcp/native/session/workspace` zawiera narzędzie natywne `SessionWorkspace` programu `session` oraz interfejs przestrzeni roboczej dla strażnicy rdzenia i innych programów. Przestrzeń robocza łączy w jednej sesji dwa lub więcej repozytoriów albo katalogów. Każdy korzeń ma alias, tryb (`write` — zapis, `read` — tylko odczyt) i opcjonalny zakres zapisu. Skład i tryby zmienia wyłącznie Operator; agent czyta.

## 1. Pliki

| Plik | Zawartość |
|---|---|
| `index.ts` | eksport `tools`, `createWorkspaceAccess` i typy interfejsów |
| `workspace.ts` | definicja narzędzia i dziewięć poleceń |
| `access.ts` | interfejs `WorkspaceAccess`: rozwiązanie adresu, odmowa zapisu, zmienne terminala |
| `state.ts` | stan trwały w katalogu sesji |
| `repo.ts` | stan i zmiany repozytorium przez `git` uruchamiany z `context.spawn` |
| `cli.ts` | polecenie konsolowe Operatora |
| `tests/` | testy z kanałem w pamięci |

## 2. Stan w katalogu sesji

```
$DANACO_SESSION/native/session/workspace/
├─ state.json             { primary, roots: [{ alias, path, mode, kind, scope, added_at }] }
└─ checkpoints/wcp-N.json wspólny punkt: { id, label, at, points: [{ alias, path, checkpoint, error }] }
```

Plik `state.json` uszkodzony albo z wpisami niepoprawnymi daje przestrzeń bez tych wpisów. Przestrzeń bez korzeni niczego nie ogranicza.

## 3. Polecenia

| Polecenie | Rola | Parametry | Wynik |
|---|---|---|---|
| `add` | Operator | `path`, `alias` (domyślnie nazwa katalogu), `mode` (domyślnie `read`), `primary` | `Dodano korzeń alias* [tryb] rodzaj /ścieżka`, adres i zmienna terminala |
| `remove` | Operator | `alias` | `Odłączono korzeń …`; korzeń główny przy innych korzeniach daje `ERR primary_root` |
| `list` | każdy | — | wiersz podsumowania i wiersz na korzeń; gwiazdka oznacza korzeń główny |
| `status` | każdy | `aliases` | `alias [tryb] gałąź (przed N, za M): w poczekalni A, zmienione B, nieśledzone C, konflikty D` albo `czysto` |
| `set` | Operator | `alias`, `mode`, `primary`, `write_scope` | `Zmieniono alias: …` i wiersz korzenia |
| `resolve` | każdy | `address` | ścieżka bezwzględna, korzeń, `zapis dozwolony` albo `zapis niedozwolony (kod)` |
| `search` | każdy | `pattern` (treść), `name` (wzorzec nazw), `limit` (domyślnie 5 na korzeń), `aliases` | `alias: trafień N` i wiersze `alias:ścieżka:wiersz treść` |
| `diff` | każdy | `aliases` | `Zmiany w K z N korzeni: plików P, +A −R` oraz na korzeń liczniki i trzy największe pliki |
| `checkpoint` | każdy | `label`, `aliases` | `wcp-N „etykieta”: punktów K z N` i identyfikator punktu każdego korzenia |

Pierwszy dodany korzeń jest repozytorium głównym. Rodzaj (`repository`, `directory`) rozstrzyga `git rev-parse` w chwili dodania. Korzenie mogą być zagnieżdżone; o trybie decyduje korzeń najgłębszy. Polecenia `status` i `diff` czytają repozytoria równolegle; katalog bez repozytorium ma wiersz `katalog bez repozytorium`. Polecenie `diff` porównuje drzewo robocze z ostatnią rewizją (`git diff --numstat HEAD`) i liczy pliki nieśledzone.

Polecenie `checkpoint` tworzy punkt każdego korzenia przez usługę `workspace_checkpoint` i zapisuje rekord wspólny `wcp-N`. Błąd jednego korzenia nie przerywa pozostałych; wynik jest wtedy błędem i wymienia korzeń z przyczyną.

## 4. Adres `alias:ścieżka`

| Postać | Znaczenie |
|---|---|
| `alias:ścieżka` | ścieżka względem korzenia o tym aliasie; `alias:` to sam korzeń; ukośnik wiodący po dwukropku jest pomijany |
| ścieżka bezwzględna | bez zmian; korzeń wyznacza położenie |
| ścieżka względna | względem podanego katalogu bazowego, a bez niego względem repozytorium głównego |

Napis z dwukropkiem jest adresem tylko wtedy, gdy część przed dwukropkiem jest aliasem istniejącego korzenia. Adres wychodzący poza korzeń (`..`, dowiązanie) daje `ERR workspace_outside`.

## 5. Interfejs przestrzeni roboczej (`WorkspaceAccess`)

```ts
import { createWorkspaceAccess } from "./session/workspace/index.ts";

const workspace = createWorkspaceAccess(context);          // context: ToolContext albo { session, env, cwd }
const path = workspace.check("write", "backend:src/app.ts"); // ścieżka bezwzględna albo ToolError
```

| Metoda | Zwraca |
|---|---|
| `active()` | `true`, gdy przestrzeń ma co najmniej jeden korzeń |
| `roots()`, `primary()` | korzenie (`alias`, `path`, `mode`, `kind`, `scope`) i korzeń główny albo `null` |
| `resolve(adres, baza?)` | `{ path, root, relative }` |
| `locate(ścieżka)` | najgłębszy korzeń zawierający ścieżkę albo `null` |
| `check(op, adres, baza?)` | ścieżkę bezwzględną; `op` to `read`, `write` albo `delete` |
| `allows(op, adres, baza?)` | wartość logiczną bez wyjątku |
| `environment()` | zmienne terminala `DANACO_WORKSPACE_<ALIAS>` i `DANACO_WORKSPACE_PRIMARY` |

Reguły `check` dla `write` i `delete` w przestrzeni z korzeniami:

| Sytuacja | Wynik |
|---|---|
| ścieżka w korzeniu w trybie `write`, w zakresie zapisu | ścieżka bezwzględna |
| ścieżka w korzeniu w trybie `read` | `ERR workspace_read_only` |
| ścieżka w korzeniu poza zakresem zapisu | `ERR workspace_scope` |
| ścieżka poza korzeniami, w katalogu sesji, w `$TMPDIR` albo w katalogu z `DANACO_TOOLS_SESSION_WORKSPACE_EXTRA_WRITE` | ścieżka bezwzględna |
| ścieżka poza korzeniami | `ERR workspace_outside` |

Odczyt (`read`) nie jest ograniczany przez przestrzeń; ścieżki chronione odrzuca strażnica rdzenia. Każde wywołanie czyta stan bieżący z katalogu sesji, więc zmiana trybu przez Operatora działa od następnego wywołania.

## 6. Ustawienia Operatora

| Zmienna | Znaczenie | Domyślnie |
|---|---|---|
| `DANACO_TOOLS_SESSION_WORKSPACE_MAX_ROOTS` | najwyższa liczba korzeni | 16 |
| `DANACO_TOOLS_SESSION_WORKSPACE_EXTRA_WRITE` | katalogi zapisu pomocniczego poza korzeniami, rozdzielone dwukropkiem | brak (obowiązują katalog sesji i `$TMPDIR`) |

## 7. Usługi innych programów

| Nazwa w `context.service` | Interfejs | Używa | Bez usługi |
|---|---|---|---|
| `workspace_search` | `WorkspaceSearch { files({ root, pattern, limit }): Promise<string[]>; content({ root, pattern, glob?, limit }): Promise<{ path, line, text }[]> }` | `search` | `ERR service_missing` |
| `workspace_checkpoint` | `WorkspaceCheckpoints { create({ alias, path, label, repository }): Promise<{ id }> }` | `checkpoint` | `ERR service_missing` |

Wyniki wyszukiwania wskazujące ścieżkę chronioną są pomijane.

## 8. Podłączenie w rdzeniu i programach

Zmiany są wykonane w rejestrze zbiorczym i w rdzeniu; ten katalog ich nie zawiera. Test: `native/tests/extra.test.ts`.

| Miejsce | Zmiana |
|---|---|
| `native/index.ts` | `tools` w tablicy `session`; opcja wykonawcy `workspace: (host) => createWorkspaceAccess(host)`; obszar `session/workspace` na liście ścieżek chronionych, więc agent nie zmienia stanu narzędziami plików ani terminalem |
| `native/services.ts` | usługa `workspace` (`createWorkspaceAccess` z polem `writable` korzenia dla `SessionCheckpoint`); adapter `workspace_search` na wykazie plików programu `files` (wzorzec nazw glob albo fragment nazwy; treść wyrażeniem regularnym do 500 znaków na plikach do 1 MiB, pierwsze 2000 znaków wiersza); adapter `workspace_checkpoint`: repozytorium przez punkt kontrolny programu `git`, katalog bez repozytorium przez punkt `SessionCheckpoint` (`cp-N`) |
| `native/core/guard.ts` | opcja `workspace?: WorkspaceGate` (`check(op, adres, cwd?)`) w `GuardOptions`; `Guard.check` zamienia adres `alias:ścieżka` na ścieżkę korzenia, wykonuje własną ocenę, a dla operacji `write` i `delete` wywołuje `workspace.check`; adres `alias:ścieżka` i odmowa zapisu działają więc we wszystkich narzędziach plików |
| `native/core/executor.ts` | opcja wykonawcy `workspace?: (host: { session, env, cwd }) => WorkspaceGate` przekazywana do `new Guard({ … })` |
| `native/files` | bez zmian w kodzie narzędzi: `context.guard.check` zwraca ścieżkę rozwiązaną z adresu |
| `native/git` | bez zmian w kodzie programu: repozytorium i ścieżki przechodzą przez `context.guard.check`, więc parametr repozytorium przyjmuje alias (`alias:`), a polecenia zmieniające repozytorium są sprawdzane operacją `write` w przestrzeni roboczej |
| `native/terminal` | interfejs `workspace` pobierany przez `context.service`: środowisko polecenia uzupełnione o `workspace.environment()`; parametr `cwd` z adresu `alias:ścieżka` przez `workspace.resolve`; cele strażnicy nadpisań (`planOverwrites`) sprawdzane przez `workspace.check("write", cel)` |

## 9. Polecenie konsolowe

```bash
cd /danaco-nexus/danaco-projects/danaco-code-mcp/native
bun session/workspace/cli.ts add /repo/backend --mode write
bun session/workspace/cli.ts add /repo/docs --alias dok
bun session/workspace/cli.ts set dok --mode write --scope api,guides
bun session/workspace/cli.ts list
bun session/workspace/cli.ts status
bun session/workspace/cli.ts diff
bun session/workspace/cli.ts resolve dok:api/index.md
bun session/workspace/cli.ts remove dok
```

Sesję wskazuje `--session KATALOG` albo zmienna `DANACO_SESSION`. Rolę Operatora daje wyłącznie terminal; proces uruchomiony przez narzędzie roli nie dostaje. Kody wyjścia: 0 sukces, 1 błąd polecenia, 2 błędne użycie.

## 10. Testy

```bash
cd /danaco-nexus/danaco-projects/danaco-code-mcp/native
bun test session/workspace
```
