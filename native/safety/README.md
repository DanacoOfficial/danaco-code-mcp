<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# Warstwa bezpieczeństwa zmian (`native/safety`)

Biblioteka wspólna narzędzi zmieniających i usuwających treść (`Edit`, `Write`, `NotebookEdit`, zamiana masowa, `CodeRename`, `Delete`, strażnice `Bash` i `PowerShell`) oraz narzędzie `Undo`. Dokument wystarcza do użycia biblioteki bez czytania kodu. Wszystkie symbole importuje się z `../safety/index.ts`. Biblioteka zapisuje wyłącznie w `$DANACO_SESSION/native/safety/` i w plikach wskazanych przez narzędzie wywołujące; nie sprawdza ścieżek strażnicą — `context.guard.check` wywołuje narzędzie przed przekazaniem ścieżki.

## 1. Skrót: pełny przebieg zmiany

```ts
import { applyChanges, openSafety, contextRunner } from "../safety/index.ts";

const safety = openSafety(context);                       // context: ToolContext
const outcome = await applyChanges(safety.changes, {
  summary: "zmiana funkcji alpha",
  edits: [{ path, content: newText, target: ["alpha"] }], // pełna nowa treść; content: null usuwa do kosza
  intended: input.intended,                                // elementy potwierdzone przez agenta
  runner: contextRunner(context),                          // programy sprawdzające składnię (python3, bash, gofmt…)
});
return { text: outcome.text, isError: outcome.status === "blocked" || outcome.status === "rolled_back", data: outcome };
```

`applyChanges(changes, request)` wykonuje kolejno: odczyt treści bieżącej, analizę wpływu każdego pliku, kontrolę zakresu, alarm (bez zapisu), transakcję wieloplikową z migawkami, kontrolę składni i diagnostyki po zapisie, samoczynne wycofanie przy nowym błędzie.

| Pole `ChangeRequest` | Znaczenie | Domyślnie |
|---|---|---|
| `summary` | opis operacji w dzienniku | wymagane |
| `edits` | `{ path, content, target? }[]`; `content` to pełna nowa treść albo `null` (usunięcie do kosza); `target` to elementy wskazane przez agenta | wymagane |
| `tool` | nazwa narzędzia w dzienniku | `context.call.tool` |
| `intended` | elementy spoza celu potwierdzone jako zamierzone (ścieżka elementu, `plik::ścieżka` albo ścieżka pliku spoza zakresu) | brak |
| `scope` | katalogi i pliki zakresu; plik spoza zakresu wymaga potwierdzenia | brak kontroli |
| `extra` | dodatkowe grupy alarmu narzędzia (`AlarmGroup[]`, na przykład miejsca użycia symbolu z efektem `reference`) | brak |
| `targetLabel`, `parameter` | opis celu w alarmie; nazwa parametru potwierdzenia | cel z `target`; `intended` |
| `preview` | podgląd bez zapisu (`status: "preview"`, `diff`) | `false` |
| `verify` | kontrola po zapisie z wycofaniem | `true` |
| `runner` | uruchamianie programów sprawdzających | tylko parsery wbudowane |
| `diagnose` | `(path) => Promise<SyntaxProblem[]>` — diagnostyka zewnętrzna (serwer języka) wołana przed zapisem i po nim | brak |

`ChangeOutcome`: `status` (`applied`, `blocked`, `rolled_back`, `preview`, `unchanged`), `text` (gotowa, zwięzła treść wyniku), `alarm`, `operation` (`OperationRecord` albo `null`), `impact` (raport na plik), `problems` (nowe błędy z plikiem i miejscem), `diff` (unified).

| `status` | Stan plików | `text` |
|---|---|---|
| `applied` | zapisane, operacja `op-N` w dzienniku | `op-3 zapisano: plików 1, +2 −1 /ścieżka` |
| `blocked` | nietknięte | blok alarmu zaczynający się od `!!! ALARM` |
| `rolled_back` | przywrócone, operacja w stanie `rolled_back` | `WYCOFANO op-3: …` i wiersze `plik:wiersz:kolumna komunikat [kontroler]` |
| `preview` | nietknięte | różnica unified |
| `unchanged` | nietknięte, bez operacji | `Bez zmian: …` |

## 2. Magazyn operacji (`ChangeStore`): migawki, dziennik, transakcja

`openSafety(host)` zwraca `{ changes: ChangeStore, plans: PlanStore }`. `host` to `ToolContext` albo obiekt `{ session, clock, call?, env?, audit? }` (`SafetyHost`).

```ts
const transaction = safety.changes.begin({ summary: "opis", tool: "Edit" });
transaction.write(pathA, "nowa treść");        // napis albo Uint8Array; trzeci argument: prawa nowego pliku
transaction.write(pathB, bytes);
transaction.remove(pathC);                      // plik albo katalog do kosza sesji
const record = transaction.commit();            // OperationRecord albo null (brak różnic)
transaction.rollback("przyczyna");              // po commit: przywraca wszystko, stan operacji rolled_back
```

- `commit()` jest atomowe dla całej transakcji: przed każdą zmianą powstaje migawka; błąd dowolnego kroku przywraca pliki już zmienione i zgłasza `ERR write_failed` (albo `is_directory`, `not_found`, `conflict`). Zapis pliku jest atomowy (plik tymczasowy i zmiana nazwy), prawa pliku są zachowane, zapis przez dowiązanie trafia do pliku docelowego.
- `OperationRecord`: `id` (`op-N`), `at`, `tool`, `work` (`work-N`), `summary`, `state` (`committed`, `rolled_back`), `reason`, `undoes`, `diffPath`, `files`.
- `FileChange`: `path`, `action` (`create`, `modify`, `delete`), `directory`, `beforeHash`, `afterHash`, `mode`, `snapshot` (ścieżka migawki), `trash` (ścieżka w koszu), `added`, `removed`, `undoneBy`.
- `changes.list({ path?, limit?, deleted? })` (od najnowszej), `changes.get(id)`, `changes.diff(id)`, `changes.last()` (najnowsza operacja możliwa do cofnięcia).

Układ w katalogu sesji:

```
$DANACO_SESSION/native/safety/
├─ journal.jsonl                     dziennik: commit, rollback, undo (id, czas, narzędzie, pliki, przyczyna)
├─ operations/op-N/operation.json    stan operacji
├─ operations/op-N/before-<i>        migawka treści sprzed zmiany
├─ operations/op-N/trash-<i>/<nazwa> kosz sesji: usunięty plik albo katalog
├─ operations/op-N/change.diff       różnica unified operacji
└─ plans/plan-N.json                 plan dwukrokowy (po wykonaniu plan-N.used.json)
```

### 2.1 Cofanie

```ts
safety.changes.planUndo({ kind: "last" });                              // UndoPlan bez zmiany plików
safety.changes.undo({ kind: "operation", id: "op-4" });                 // UndoOutcome { plan, operation }
safety.changes.undo({ kind: "file", path, since: "op-2" }, { force: true, tool: "Undo" });
```

`UndoPlan`: `operations`, `steps` (`{ path, restore: "write" | "remove" | "revive" | "none", source, mode }`), `conflicts` (`{ path, reason }`), `marks`, `chain`. Konflikt (plik różni się od stanu pozostawionego przez operację) daje `ERR conflict`, o ile nie podano `force`. Cofnięcie jest transakcją i nową operacją (`undoes`), więc daje się cofnąć; cofnięcie operacji cofającej przywraca aktywność operacji pierwotnej. Selektor `file` cofa cały łańcuch zmian pliku od momentu `since` (`op-N`, czas ISO 8601 albo milisekundy) do stanu sprzed najstarszej zmiany łańcucha.

### 2.2 Obserwacja poleceń zewnętrznych (strażnica terminala)

```ts
const inspection = inspectCommand(command, "bash");
const observation = safety.changes.observe(resolvedTargets, { tool: "Bash", summary: command });
// … uruchomienie polecenia …
const record = observation.finish();   // operacja z plikami zmienionymi, usuniętymi i utworzonymi albo null
```

`observe(ścieżki, meta)` robi migawkę plików (katalogi rekurencyjnie) przed poleceniem; `finish()` porównuje stan i zapisuje operację, którą cofa `Undo`. `observation.incomplete` wymienia pliki pominięte po przekroczeniu limitów (`DANACO_TOOLS_SAFETY_OBSERVE_MAX_FILES`, domyślnie 2000; `DANACO_TOOLS_SAFETY_OBSERVE_MAX_BYTES`, domyślnie 64 MiB); `observation.tracked` podaje liczbę plików w migawce; `discard()` porzuca obserwację.

## 3. Plany dwukrokowe (`PlanStore`)

```ts
const plan = safety.plans.create({ tool: "Delete", kind: "delete", summary: "usunięcie 3 plików", files: paths, payload: { paths } });
// podgląd zwraca plan.id („plan-7”); drugie wywołanie:
const ready = safety.plans.redeem<{ paths: string[] }>(input.plan_id, "Delete");   // sprawdza i oznacza jako wykonany
```

`create` zapisuje odcisk każdej ścieżki (skrót treści pliku, skrót wykazu katalogu z rozmiarami i czasami, znacznik braku). `redeem(id, narzędzie)` zgłasza: `plan_not_found`, `plan_used` (plan jest jednorazowy), `plan_mismatch` (inne narzędzie), `plan_expired` (ważność `DANACO_TOOLS_SAFETY_PLAN_TTL_S`, domyślnie 900 s), `plan_stale` z wykazem zmienionych plików. `peek(id)` czyta plan bez wykonania, `changed(plan)` zwraca zmienione ścieżki, `fingerprint(ścieżka)` zwraca odcisk.

## 4. Elementy strukturalne (`outline`, `findElement`)

`outline(ścieżka, tekst)` zwraca `Element[]` w kolejności wystąpienia: `kind`, `name`, `path` (ścieżka kwalifikowana, unikalna w pliku), `start`, `end` (pozycje znaków, koniec wyłączny), `line`, `endLine`, `parent` (indeks albo -1), `depth`. Format nieobsługiwany i JSON o błędnej składni dają pusty wykaz; `structureFormat(ścieżka)` zwraca format albo `null`.

| Format | Rozszerzenia | Elementy (`kind`) | Ścieżka |
|---|---|---|---|
| języki z klamrami | `.ts .tsx .js .jsx .mjs .cjs .java .c .h .cpp .cs .go .rs .php .kt .swift .scala .dart .sh .bash` | `function`, `class` (także interfejs, struktura, przestrzeń nazw, `impl`), `method`, `property`, `variable`, `type` | `Klasa.metoda`; odbiornik Go: `Typ.Metoda`; metody bloku `impl X`: `X.metoda` |
| Python | `.py .pyi` | `function`, `class`, `method`, `property`, `variable` | `Klasa.metoda` |
| JSON | `.json .ipynb` | `key`, `item` (pozycje będące obiektem albo tablicą) | `a.b[0].c`; komórka notebooka: `cells[3]` |
| YAML | `.yaml .yml` | `key`, `item` | `a.b[0].c` |
| TOML | `.toml` | `table`, `key` | `tabela.klucz`, `tabela[0].klucz` |
| Markdown | `.md .markdown` | `section` | `Tytuł > Podtytuł` |

Element kodu zaczyna się od początku wiersza i obejmuje przylegające powyżej komentarze, dekoratory i atrybuty; kończy się z końcem wiersza zamykającego. Nazwa powtórzona dostaje przyrostek `#2`, `#3`. Granice JSON są dokładne co do znaku (`"klucz": wartość` bez przecinka).

- `findElement(elementy, selektor, kind?)` — po ścieżce kwalifikowanej albo po nazwie; `ERR element_not_found` (z wykazem dostępnych) i `ERR element_ambiguous` (z kandydatami i wierszami).
- `enclosingElement(elementy, pozycja)` — najgłębszy element zawierający pozycję.
- `elementsInRange(elementy, start, end)` — elementy przecinające zakres (do wyznaczenia celu z dopasowania tekstowego).
- `describeElement(element)` — `method Klasa.run (w. 10–14)`.

## 5. Analiza wpływu i alarm

```ts
const report = analyzeImpact({ path, before, after, target: ["Klasa.run"], intended: input.intended });
if (report.blocked) return { text: buildAlarm({ target: "Klasa.run", groups: [{ file: path, items: report.unconfirmed }] }), isError: true };
```

`analyzeImpact` porównuje elementy treści sprzed zmiany i po zmianie (po ścieżce i treści własnej elementu, bez treści elementów podrzędnych) i zwraca `ImpactReport`: `structured`, `touched` (wszystkie naruszone elementy), `outside` (poza celem), `unconfirmed` (poza celem i niepotwierdzone), `added`, `primary`, `blocked`.

- `ImpactItem`: `path`, `kind`, `line`, `endLine`, `effect` (`changed`, `removed`, `out_of_scope`, `reference`), `weight`.
- Cel (`target`) to ścieżki albo nazwy elementów; element podrzędny celu należy do celu. Bez celu przyjmowany jest cel domyślny `primary` — element o największej zmianie — a każdy inny naruszony element wymaga potwierdzenia.
- Treść poza elementami (importy, kod luźny) jest pseudoelementem `OUTSIDE_ELEMENTS` = `(poza elementami)`. Gdy plik po zmianie traci strukturę (na przykład JSON przestaje się parsować), zgłaszany jest `WHOLE_STRUCTURE` = `(struktura pliku)`.
- Dodanie nowego elementu, zmiana liczby pustych wierszy między elementami oraz przecinki JSON po dodaniu klucza obok nie są ingerencją.
- Potwierdzenie: `intended` zawiera ścieżkę elementu albo `plik::ścieżka`; `unconfirmedItems(plik, pozycje, intended)` zwraca niepotwierdzone.
- `scopeViolations(pliki, korzenie)` zwraca pozycje `out_of_scope` dla plików spoza zakresu.
- `buildAlarm({ target, groups, parameter? })` buduje blok:

```
!!! ALARM: ZMIANA WYKRACZA POZA WSKAZANY CEL — ZAPIS WSTRZYMANY !!!
Cel: alpha
Elementy poza celem: 1
/ścieżka/a.ts
  - function beta (w. 5–7): zmieniony
Żaden plik nie został zmieniony. Jeżeli te zmiany są zamierzone, powtórz wywołanie z intended=["beta"]
!!!
```

Stała `ALARM_MARK` (`!!! ALARM`) jest początkiem każdego alarmu. Narzędzie deklaruje parametr `intended` (tablica napisów) i przekazuje go bez zmian.

## 6. Dopasowanie odporne i styl pliku

```ts
const outcome = replaceTolerant(text, oldString, newString, { all: false, occurrence: undefined });
// outcome: { text, mode, replaced, matches }
```

`locate(tekst, wzorzec)` zwraca dopasowania w najściślejszym trybie, który coś znalazł: `exact`, `eol` (różnica `\n` i `\r\n`), `trailing` (spacje końcowe), `indent` (wcięcia), `whitespace` (białe znaki wewnątrz wiersza, także fragment niepełnego wiersza). `replaceTolerant` zgłasza `ERR no_match` i `ERR ambiguous_match` (z numerami wierszy); `all` zamienia wszystkie, `occurrence` wskazuje numer dopasowania. `adaptReplacement` (używane wewnątrz) zachowuje styl pliku: końce wierszy pliku, wcięcie miejsca dopasowania, jednostkę wcięcia (tabulator albo spacje) i wcięcie kolejnych wierszy przy dopasowaniu zaczynającym się po wcięciu.

## 7. Zamiana świadoma składni

```ts
const result = replaceAware(text, { find: "user", replace: "account", language: languageOf(path), regions: ["code"], wholeIdentifier: true });
// result: { text, count, hits, skipped } — skipped: wystąpienia w komentarzach i napisach
```

`scanRegions(tekst, język)` dzieli tekst na strefy `code`, `comment`, `string` (komentarze wierszowe i blokowe, napisy, napisy potrójne Pythona i TOML, literały szablonowe z wyrażeniami `${…}` jako kodem, surowe napisy Go, literały znakowe Rust). `regionAt(strefy, pozycja)`, `maskNonCode(tekst, strefy)` (komentarze i napisy zastąpione spacjami), `findOccurrences(tekst, nazwa, język, wholeIdentifier)`, `languageOf(ścieżka)`. Domyślnie zamiana obejmuje wyłącznie kod i wyłącznie cały identyfikator (`user` nie trafia w `userName`).

## 8. Kontrola składni i diagnostyki

```ts
const before = await checkSyntax(path, oldText, contextRunner(context));
const after = await checkSyntax(path, newText, contextRunner(context));
const fresh = newProblems(before, after);   // tylko błędy, których nie było przed zmianą
```

| Format | Kontroler |
|---|---|
| `.json .ipynb .jsonl .ndjson` | parser wbudowany z wierszem i kolumną |
| `.toml`, `.yaml .yml` | `Bun.TOML`, `Bun.YAML` |
| `.ts .tsx .mts .cts .js .jsx .mjs .cjs` | `Bun.Transpiler` |
| `.xml .svg` | zamknięcie i zagnieżdżenie znaczników |
| `.py .pyi`, `.sh .bash`, `.go`, `.rb`, `.php` | `python3` (ast), `bash -n`, `gofmt -e`, `ruby -c`, `php -l` przez `runner`; bez `runner` albo bez programu: kontrola nawiasów dla Go i PHP |
| C, C++, Java, C#, Kotlin, Swift, Rust, CSS | zrównoważenie nawiasów poza komentarzami i napisami |

`SyntaxProblem`: `line`, `column`, `message`, `checker`. `describeProblem(plik, problem)` daje `plik:wiersz:kolumna komunikat [kontroler]`. `contextRunner(context)` buduje `runner` z `context.spawn` (limit 20 s).

## 9. Kontrola kompletności

```ts
const candidates = await candidateFiles("oldName", roots, contextRunner(context));   // rg; null, gdy brak programu
const report = findReferences({ name: "oldName", roots, exclude: changedFiles, guard: context.guard, ...(candidates === null ? {} : { candidates }) });
const text = formatReferences(report, 12);
```

`findReferences` wyszukuje pozostawione odwołania do usuniętej albo przemianowanej nazwy i dzieli je na `code`, `import`, `config`, `docs`, `test`, `filename` (plik o nazwie odpowiadającej nazwie, także w zapisie z myślnikami i podkreślnikami). `ReferenceReport`: `references` (`path`, `line`, `text`, `category`, `region`), `counts`, `total`, `truncated`, `filesScanned`. Pomijane: `.git`, `node_modules`, `dist`, `build`, `target`, środowiska wirtualne, pliki binarne i większe niż 2 MiB, dowiązania, pliki chronione (`guard`). `formatReferences` zwraca jeden wiersz podsumowania i najwyżej `max` wierszy pozycji; wykaz należy podać w podglądzie i w wyniku operacji usuwającej albo zmieniającej nazwę.

## 10. Wzorce poleceń terminala

```ts
const inspection = inspectCommand("sed -i 's/a/b/' src/*.ts && rm -rf build", "bash");
// inspection.hits: [{ id: "sed-in-place", effect: "edit", mass: true, fragment, targets: ["src/*.ts"] }, { id: "rm-recursive", … }]
const alarm = commandAlarm(inspection);   // "" gdy brak trafień
```

`DESTRUCTIVE_COMMAND_PATTERNS` (pola `id`, `dialect`, `effect`, `mass`, `pattern`, `description`) obejmuje:

| Dialekt | Wzorce (`id`) |
|---|---|
| `bash` | `sed-in-place`, `perl-in-place`, `ruby-in-place`, `awk-in-place`, `find-delete`, `find-exec`, `xargs-remove`, `rm-recursive`, `rm` (także `unlink`, `shred`, `rmdir`), `truncate`, `dd-output`, `tee-overwrite`, `rsync-delete`, `git-remove`, `editor-script` (`ex -sc`, `vim -es -c`), `inline-delete` i `inline-write` (kod wbudowany interpretera: `python -c`, `node -e`, dokument wbudowany) |
| `powershell` | `remove-item`, `remove-item-recursive`, `set-content`, `replace-pipeline`, `foreach-write`, `io-file`, `move-force` |
| oba | `redirect-overwrite` (`>`, `2>`, `&>` do pliku; `>>` i urządzenia są pomijane), `git-discard` (`checkout --`, `restore`, `reset --hard`, `clean -f`, `stash drop`) |

`inspectCommand(polecenie, dialekt)` dzieli polecenie na człony poza napisami, rozpoznaje polecenia poprzedzone `sudo`, `env`, przypisaniami zmiennych oraz zagnieżdżone w napisach (`bash -c '…'`, `ssh host "…"`, do trzech poziomów) i zwraca `{ hits, mass, targets }`. `targets` to argumenty bez rozwijania wzorców nazw i zmiennych — strażnica rozwija je względem katalogu roboczego, sprawdza strażnicą ścieżek i przekazuje do `changes.observe`. `effect`: `edit`, `delete`, `overwrite`, `discard`; `mass` jest prawdą także dla wielu celów i wzorców nazw.

## 11. Pomoce tekstowe

`sha256`, `detectEol`, `toEol`, `lineStarts`, `lineAt`, `splitLines`, `keepLines`, `isBinary`, `decodeText`, `indentOf`, `indentUnit`, `lineChanges`, `diffStat`, `unifiedDiff(przed, po, etykieta, kontekst = 3)`.

## 12. Wymagania wobec narzędzia wywołującego

1. Ścieżkę sprawdza strażnicą (`context.guard.check`) przed przekazaniem do biblioteki.
2. Deklaruje parametr `intended` i przy `status: "blocked"` zwraca `outcome.text` jako początek wyniku z `isError: true`.
3. Operację masową i każde usunięcie wykonuje dwukrokowo: podgląd (`preview: true` albo własny plan) z `plans.create`, wykonanie po `plans.redeem`.
4. Po usunięciu albo zmianie nazwy dołącza `formatReferences` do podglądu i do wyniku.
5. Zgodę Code CLI (`context.permission`) pobiera przed wywołaniem `applyChanges` albo `commit`.
