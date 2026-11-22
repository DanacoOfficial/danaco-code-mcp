<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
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
| `edits` | `{ path, content, target?, mode? }[]`; `content` to pełna nowa treść albo `null` (usunięcie do kosza); `target` to elementy wskazane przez agenta; `mode` to prawa nowego pliku (np. `0o755`, zapisywane w dzienniku operacji; plik istniejący zachowuje własne prawa) | wymagane |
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
- `onRestored((ścieżki, operacja) => …)` rejestruje odbiorcę wywoływanego po każdym cofnięciu (program odświeża stan zbudowany z przywróconych plików); zwraca funkcję wyrejestrowującą.
- `moveEntry(źródło, cel)` przenosi plik albo katalog; między systemami plików (`EXDEV`) kopiuje drzewo i usuwa źródło.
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

Element kodu zaczyna się od początku wiersza i obejmuje przylegające powyżej komentarze, dekoratory i atrybuty, także wielowierszowe (`@Component({ … })`, `#[derive(\n…)]`, dekorator Pythona z argumentami w kilku wierszach); kończy się z końcem wiersza zamykającego. Klamra po dwukropku przed treścią funkcji jest literałem typu (`function f(): { a: number } { … }`), a nie treścią. Pola struktury Rust oddzielone przecinkami są elementami `property`. Deklaracja C z typem zwracanym w osobnym wierszu zaczyna się od wiersza z typem; funkcja zwracająca strukturę (`struct node *make(void)`) jest elementem `function`. Granice wyznacza analiza bez parsera języka: funkcje zagnieżdżone w treści funkcji nie są osobnymi elementami. Nazwa powtórzona dostaje przyrostek `#2`, `#3`. Granice JSON są dokładne co do znaku (`"klucz": wartość` bez przecinka).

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

## 10. Strażnica poleceń terminala: rozbiór składni

Strażnica nie dopasowuje wzorców do tekstu polecenia. Polecenie jest rozbierane na polecenia proste (tokenizacja bash albo PowerShell), a reguły działają na nazwie programu i argumentach po zdjęciu cytowania. Cztery funkcje korzystają z jednego rozbioru:

| Funkcja | Wynik | Zastosowanie |
|---|---|---|
| `inspectCommand(polecenie, dialekt, opcje?)` | `{ hits, mass, targets }` | polecenia o skutku masowej edycji, nadpisania albo usunięcia (alarm, odmowa) |
| `inspectWaiting(polecenie, dialekt, opcje?)` | `WaitingFinding[]` | polecenia czekające i polecenia o nazwie programu nieustalonej statycznie |
| `planOverwrites(polecenie, dialekt, { cwd, env? })` | `OverwritePlan` | pliki, które polecenie nadpisze albo usunie inną drogą (`cp`, `mv`, `patch` …) |
| `guardOverwrites(żądanie)` | `OverwriteVerdict` | migawka tych plików przed wykonaniem, odmowa albo podgląd w dwóch krokach |

Opcje wspólne (`AnalysisOptions`): `env` — znane wartości zmiennych (rozwinięcie `$NAZWA` w pozycji nazwy programu i w celach); `stdin` — treść wejścia przekazana poleceniu przez narzędzie (`string`: treść jest rozbierana jak skrypt interpretera; `true`: wejście istnieje, treść nieznana).

### 10.1 Rozbiór (`parseCommandLine`, `analyzeCommand`)

```ts
const line = parseCommandLine("A=1 sudo rm -rf \"$DIR\" | tee log", "bash");
// line.units[0]: { words, assignments, redirects, raw, fed, piped, pipeline, loops }; line.loops: [{ kind, header, condition, body }]
const analysis = analyzeCommand("timeout 5 bash -c 'x=rm; $x -rf build'", "bash", { env });
// analysis.invocations: [{ program: "timeout" }, { program: "bash" }, { program: "rm", args, via: ["timeout", "bash"], fragment }]
// analysis.unresolved: [{ reason, fragment }]; analysis.lines: rozbiory wszystkich poziomów zagnieżdżenia
```

| Składnia | Obsługa |
|---|---|
| cytowanie bash | `'…'`, `"…"`, `$'…'` (sekwencje `\x`, `\u`, ósemkowe), ukośnik wsteczny w dowolnym miejscu słowa (`s\leep`, `sl""eep`), kontynuacja wiersza |
| cytowanie PowerShell | `'…'` (`''`), `"…"`, znak ucieczki `` ` ``, napisy wielowierszowe `@'…'@` i `@"…"@`, komentarze `#` i `<# … #>` |
| operatory | `;`, `&`, `&&`, `\|\|`, `\|`, `\|&`, koniec wiersza, podpowłoka `( … )`, grupa `{ … }`, bloki PowerShell |
| przekierowania | `>`, `>>`, `>\|`, `&>`, `N>`, `<`, `<<`, `<<-`, `<<<` (treść dokumentu wbudowanego w polu `body`), `>&N`; operatory wewnątrz `[[ … ]]` i `(( … ))` nie są przekierowaniami |
| rozwinięcia | `$x`, `${x}`, `${x:-domyślna}`, `$(…)`, `` `…` ``, `<(…)`, `>(…)`, `$((…))`, wzorce nazw `* ? […]`, rozwinięcie klamrowe; treść podstawień jest rozbierana jak polecenie |
| słowa zastrzeżone | `if then else elif fi`, `while until for select do done` (pętle w `loops`), `case … esac` (wzorce gałęzi nie są poleceniami), `function`, `nazwa()`, `time`, `!`, tablice `x=(…)` |
| słowa poprzedzające | `sudo`, `doas`, `env` (także `-S`), `nohup`, `setsid`, `command`, `builtin`, `exec`, `time`, `nice`, `ionice`, `stdbuf`, `chrt`, `taskset`, `timeout`, `chroot`, `strace`, `systemd-run`, `busybox`, `toybox`, `xargs`, `parallel`, `flock`; ścieżka bezwzględna i względna programu |
| polecenia zagnieżdżone | `bash -c`, `sh -c` (także `zsh`, `dash`, `ksh`, `ash`), `eval`, `trap`, `alias`, `su -c`, `ssh host '…'`, `watch`, `find -exec`, `pwsh -Command`, `pwsh -EncodedCommand`, `cmd /c`, `Invoke-Expression`, `Start-Process`, `& 'nazwa'`, powłoka z `-c` wśród argumentów innego programu (`docker exec … sh -c`), dokument wbudowany i napis wejściowy powłoki; głębokość do 6 poziomów |
| kod interpretera | `python -c`, `perl -e`, `ruby -e`, `node -e`, `bun -e`, `deno eval`, `php -r`, `lua -e`, program `awk`, dokument wbudowany (`python3 - <<EOF`); pole `code` wywołania; polecenia w `system("…")`, `subprocess.run("…")` są rozbierane |
| przypisania | `x=wartość`, `export`, `declare`, `local`, `readonly` — wartość statyczna rozwija późniejsze `$x` w pozycji nazwy programu |

Nazwa programu, której nie da się ustalić statycznie, trafia do `analysis.unresolved` z przyczyną: rozwinięcie zmiennej o nieznanej wartości (`$x 5`), podstawienie polecenia (`$(echo rm) f`), wzorzec nazw albo rozwinięcie klamrowe (`/bin/sl?ep`, `{rm,f}`), potok albo strumień do interpretera (`echo … | sh`, `bash <(…)`, `source /dev/stdin`), `eval "$x"`, `& $x`, `iex $x`, zagnieżdżenie ponad limit. Nazwa z katalogiem dynamicznym i stałym ostatnim członem (`$HOME/bin/tool`, `$(npm bin)/eslint`) jest ustalona. Interpreter z plikiem skryptu, modułem (`python -m`) albo wejściem z pliku (`bash < skrypt.sh`) nie jest zgłaszany.

### 10.2 Polecenia zmieniające i usuwające pliki (`inspectCommand`, `commandAlarm`)

```ts
const inspection = inspectCommand("sed -i 's/a/b/' src/*.ts && /bin/rm -rf build", "bash", { env: context.env });
// inspection.hits: [{ id: "sed-in-place", effect: "edit", mass: true, fragment, targets: ["src/*.ts"] }, { id: "rm-recursive", … }]
const alarm = commandAlarm(inspection);   // "" gdy brak trafień
```

`DESTRUCTIVE_COMMAND_PATTERNS` (pola `id`, `dialect`, `effect`, `mass`, `description`, `programs`) obejmuje:

| Dialekt | Reguły (`id`) |
|---|---|
| `bash` | `sed-in-place`, `perl-in-place`, `ruby-in-place`, `awk-in-place`, `find-delete`, `find-exec` (każde polecenie zmieniające wykonywane przez `find -exec`, także `mv` i `sh -c`), `xargs-remove` (każde polecenie zmieniające wykonywane przez `xargs`), `rm-recursive`, `rm` (także `unlink`, `shred`, `rmdir`), `truncate`, `dd-output`, `tee-overwrite`, `rsync-delete`, `git-remove`, `editor-script` (`ex -sc`, `vim -es -c`) |
| `powershell` | `remove-item` (także aliasy `rm`, `del`, `erase`, `rd`, `ri`, `rmdir`), `remove-item-recursive`, `set-content` (także `Out-File`, `Clear-Content`), `replace-pipeline`, `foreach-write`, `io-file`, `move-force` |
| oba | `redirect-overwrite` (`>`, `>\|`, `2>`, `&>` do pliku; `>>` i urządzenia są pomijane), `git-discard` (`checkout --`, `checkout -f`, `restore`, `reset --hard`, `clean -f`, `stash drop`, `switch --discard-changes`) |

Trafienia spoza wykazu: `inline-delete` i `inline-write` (kod wbudowany interpretera usuwający albo zapisujący plik) oraz `unresolved-program` (stała `UNRESOLVED_PROGRAM`, `effect: "delete"`, `mass: true`) — polecenie o nazwie programu nieustalonej statycznie; opis trafienia podaje przyczynę. `targets` to argumenty po zdjęciu cytowania, bez rozwijania wzorców nazw i zmiennych — strażnica rozwija je względem katalogu roboczego, sprawdza strażnicą ścieżek i przekazuje do `changes.observe`. `effect`: `edit`, `delete`, `overwrite`, `discard`; `mass` jest prawdą dla reguł masowych, wielu celów i wzorców nazw. `inspectAnalysis(analysis)` zwraca ten sam wynik dla gotowego rozbioru.

### 10.3 Polecenia czekające (`inspectWaiting`, `denyWaiting`)

```ts
const findings = inspectWaiting(command, dialect, { env: context.env, stdin: input.stdin, maxSeconds: 10 });
// [{ kind: "waiting", name: "sleep", fragment }, { kind: "unresolved", name: "nazwa programu nieustalona statycznie (…)", fragment }]
denyWaiting(command, dialect, options);   // ERR waiting_command albo ERR unresolved_program
```

| Grupa | Wykrywane |
|---|---|
| wstrzymanie | `sleep`, `usleep`, `snooze`, `wait`, `watch`, `inotifywait`, `fswatch`, `entr`, `pause`, `Start-Sleep`, `Wait-Process`, `Wait-Job`, `Wait-Event`, `timeout /t`, `Start-Process -Wait`, `Receive-Job -Wait`, `[Threading.Thread]::Sleep`, `.WaitForExit()`, `ReadKey()` |
| śledzenie | `tail -f`, `tail -F`, `tail --follow`, `less +F`, `journalctl -f`, `dmesg -w`, `docker logs -f`, `kubectl logs -f`, `kubectl … -w`, `kubectl wait`, `kubectl rollout status`, `docker wait`, `gh run watch`, `gh … --watch`, `systemctl --wait`, `systemd-run --wait`, `pm2 logs`, `Get-Content -Wait`, `read -t` |
| bez słowa kluczowego | `cat` bez pliku i bez wejścia, odczyt `/dev/zero`, `/dev/urandom`, `/dev/random`, `/dev/full` bez ograniczenia (dozwolone z `head`, `dd count=`, `grep -m`, `od -N` w tym samym potoku), `yes` bez odbiorcy w potoku, `nc -l`, `ping` bez limitu albo z limitem ponad `maxSeconds`, `Test-Connection -Count`, `flock` bez `-n` i bez `-w` do `maxSeconds`, `lockfile` bez `-r`, `dd if=/dev/zero` bez `count=` |
| kod wbudowany | `time.sleep`, `sleep(`, `setTimeout(`, `setInterval(`, `Bun.sleep`, `Atomics.wait`, `select(undef…)`, pętla bez końca w kodzie (`while True:`, `for(;;)`) |
| pętle | `while true`, `while :`, `while [ 1 ]`, `while ((1))`, `for ((;;))`, każda pętla `until`, pętla `while` z warunkiem odpytującym (`pgrep`, `pidof`, `kill -0`, `curl`, `wget`, `nc`, `ping`, test pliku), pętla `for` albo `while` z odpytywaniem i `break` w treści, `while ($true)`, `for (;;)`, `do … until ($false)` |

Reguły działają po zdjęciu cytowania i słów poprzedzających, więc `/bin/sleep 5`, `s\leep 5`, `x=sleep; $x 5`, `busybox sleep 5`, `timeout 60 cat`, `bash -c 'sleep 5'` i `echo 5 | xargs sleep` dają to samo ustalenie. `waitingOf(analysis, maxSeconds)` zwraca ustalenia dla gotowego rozbioru (jeden rozbiór dla obu strażnic).

### 10.4 Pliki nadpisywane inną drogą (`planOverwrites`, `guardOverwrites`)

Polecenia `cp`, `mv`, `git mv`, `install`, `ln -sf`, `sponge`, `sort -o`, `patch`, `git apply`, `rename`, `curl -o`, `curl -O`, `wget -O`, `tar x`, `unzip -o`, `rsync`, `gzip`, `chmod -R`, `chown -R`, `git branch -D`, `tee -a`, `>>`, `Move-Item`, `Copy-Item`, `Rename-Item`, `New-Item -Force`, `Add-Content`, `Tee-Object`, `Export-Csv`, `Invoke-WebRequest -OutFile`, `Expand-Archive -Force` nie są trafieniami `inspectCommand` (to zwykła praca budowania). Strażnica wyznacza ich cele i zakłada migawkę, aby `Undo` przywracało stan sprzed polecenia.

```ts
const verdict = guardOverwrites({ command, dialect, cwd, env: context.env, guard: context.guard, changes: safety.changes, plans: safety.plans, sessionDir: context.session.dir, tool: "Bash", plan: input.plan_id });
if (verdict.status === "denied" || verdict.status === "preview") return { text: verdict.text, isError: true };
// … wykonanie polecenia …
const record = verdict.observation?.finish();   // OperationRecord (op-N) albo null; Undo op-N przywraca pliki
```

| `status` | Znaczenie | `text` |
|---|---|---|
| `clear` | brak celów do migawki | ostrzeżenia albo `""` |
| `observed` | migawka założona; po poleceniu `observation.finish()` | ostrzeżenia albo `""` |
| `preview` | liczba istniejących plików do nadpisania albo usunięcia przekracza próg; polecenie nie jest uruchamiane | wykaz plików i `plan=plan-N` do drugiego kroku |
| `denied` | cel w ścieżce chronionej, w `.git` albo w katalogu sesji | wykaz celów z przyczyną |

- `OverwritePlan`: `targets` (`path`, `action`: `overwrite`, `remove`, `append`, `attributes`; `program`; `exists`), `existing` (istniejące pliki do nadpisania albo usunięcia, katalogi rozwinięte), `directories` (katalogi o zawartości nieznanej przed uruchomieniem: `tar x`, `unzip -o`, `rsync`), `undetermined`, `notes`.
- Cele wyznaczane statycznie: argumenty po zdjęciu cytowania, zmienne ze znanego `env`, wzorce nazw rozwijane względem `cwd`, katalog docelowy (`cp a dir/` daje `dir/a`), drzewo kopiowane rekurencyjnie, pliki z wierszy `+++` łatki (`patch -pN -i plik`, `patch < plik`, dokument wbudowany, `git apply plik`).
- Cel nieustalony statycznie (zmienna o nieznanej wartości, łatka z potoku, zawartość archiwum, nazwy z `rename 's/…/…/'`) nie blokuje polecenia: trafia do `undetermined` i do ostrzeżenia w `text` (`OSTRZEŻENIE: cel nieustalony: …`).
- Strażnica terminala traktuje łatkę ze strumienia oraz rozpakowanie archiwum do katalogu z zawartością (`tar x`, `unzip -o`, `cpio -i`, `7z x`, `python -m tarfile -e`, `python -m zipfile -e`) jako polecenie o celu nieustalonym: alarm `overwrite-undetermined` przed uruchomieniem, a po potwierdzeniu migawka plików zmienionych i nieśledzonych repozytorium.
- Plik wyjściowy w opcji albo argumencie (`iconv -o`, `openssl -out`, `gpg -o`, `pandoc -o`, `bun build --outfile` i `gcc -o` dla pliku o rozszerzeniu pliku wejściowego, `ssh-keygen -f`, `uniq WE WY`, `objcopy WE WY`, `ffmpeg -y`, `convert`, `script`, `fallocate -p`), zapis z treści programu (`awk` z `print >`, `sed` z poleceniem `w`, `sqlite3` z `.output` i `.once`), przekierowanie `1<> plik` oraz `Export-Clixml` i `Start-Transcript` są celami nadpisania.
- Istniejące pliki wymienione w poleceniu terminala (do 40 plików, do 1 MiB każdy) trafiają do migawki bez alarmu; operacja powstaje tylko wtedy, gdy polecenie zmieniło plik.
- Porzucenie zmian, którego migawka nie obejmie w całości (liczba albo rozmiar plików ponad limit obserwacji, nieodczytany stan repozytorium), wymaga osobnego potwierdzenia `snapshot-incomplete`.
- Próg: 20 plików, parametr `threshold` albo `DANACO_TOOLS_SAFETY_OVERWRITE_MAX_FILES`. Drugi krok wymaga tego samego polecenia i niezmienionych plików (`ERR plan_mismatch`, `plan_stale`, `plan_used`, `plan_expired`).
- `git branch -D` nie ma celów w plikach roboczych; `notes` podaje rewizję usuwanej gałęzi i polecenie przywrócenia. Zmiana praw (`chmod -R`, `chown -R`) przechodzi kontrolę ścieżek, ale nie jest cofana przez `Undo`.

### 10.5 Dołączenie w programie przyjmującym wiersz poleceń

```ts
const options = { env: { ...context.env, ...input.env }, stdin: input.stdin };          // treść wejścia albo true
denyWaiting(command, dialect, options);                                                // ERR waiting_command, ERR unresolved_program
const inspection = inspectCommand(command, dialect, options);                           // alarm albo odmowa według polityki programu
const verdict = guardOverwrites({ command, dialect, cwd, env: options.env, guard: context.guard, changes, plans, sessionDir: context.session.dir, tool: context.call.tool, plan: input.plan_id });
```

Program `terminal` ma listę kontroli `WAITING_CHECKS` (`native/terminal/guard.ts`); analizator dołącza się wpisem `(command, dialect, options) => denyWaiting(command, dialect, options)`. Pola wywołania przydatne regułom własnym programu: `program`, `args`, `via`, `fed` (wejście z potoku, przekierowania albo od narzędzia), `stream` (wejście zapisane w poleceniu), `supplied` (argumenty od `xargs`, `find -exec`), `code`, `input` (dokument wbudowany polecenia nadrzędnego), `fragment`.

### 10.6 Granice strażnicy

Rozbiór jest statyczny: nie wykonuje polecenia i nie czyta skryptów wskazanych plikiem (`bash skrypt.sh`, `python3 x.py`), więc oczekiwanie albo usuwanie zapisane w pliku skryptu nie jest wykrywane. Pełna ochrona przed zadaniem czekającym wymaga limitu czasu procesu egzekwowanego poza poleceniem (parametr `timeout_s`, limit Operatora) albo sandboxu.

Zakres oceny statycznej po rundzie 1 weryfikacji:

- Kod wbudowany interpretera (`core/embedded.ts`) jest oceniany po połączeniu sąsiednich napisów i zdjęciu cudzysłowów, więc nazwa złożona z części (`"sl"+"eep"`), zapis kodami znaków i nazwa zastępcza z importu są widoczne. Odrzucane są: każde wystąpienie funkcji wstrzymującej, `select` i `poll`, czekanie na zdarzenie, nasłuch gniazda, pętla z odczytem zegara, pętla o warunku stałym albo o bardzo dużej liczbie obrotów (`waiting_command`) oraz kod wykonywany z wartości wyliczanej, funkcja wybierana nazwą wyliczaną i polecenie uruchamiane z wartości wyliczanej (`unresolved_program`).
- Polecenie przekazane innemu programowi jest rozbierane: `sed` (`e`), `gdb -ex 'shell …'`, `sqlite3 '.shell …'`, `script -c`, `perf`, `tar --checkpoint-action=exec=…`, `make` z regułami ze strumienia, `docker|podman|kubectl run|exec`, `git -c alias.…`, `vim -c '!…'`, `rsync -e`, zmienne `GIT_EDITOR`, `PAGER` i pokrewne, `hash -p`, `Set-Alias`. Skrypt zapisany i uruchomiony w tym samym poleceniu jest nieustalony. Polecenie wstrzymujące w argumentach dowolnego programu (`… sleep 4`) jest odrzucane.
- Pętle powłoki: warunek zależny od zegara (`SECONDS`, `date`), warunek stały, treść bez polecenia wykonującego pracę. Polecenia o znanym limicie (`ping -c/-W`, `curl -m`, `nc -w`, `ssh -o ConnectTimeout`, `wget -T`) są sumowane w całym poleceniu z krotnością pętli `for`.
- Odczyt potoku nazwanego utworzonego w tym samym poleceniu, `socat …LISTEN`, `openssl s_server`, `yes` z odbiorcą bez ograniczenia.

Granica, której analiza statyczna nie usuwa: praca procesora nie różni się statycznie od oczekiwania (`head -c N /dev/zero | sha256sum`), adres nieodpowiadający bez opcji limitu czeka do limitu programu, a nazwy można wyliczyć sposobem spoza wzorców. Domknięcie wymaga środka wykonawczego poza poleceniem (limit czasu Operatora, sandbox).

Ochrona obszarów stanu Operatora w terminalu jest oceną statyczną ścieżek i ma tę samą granicę; pełne odcięcie wymaga uruchamiania poleceń terminala w sandboksie albo na innym koncie systemowym.

## 11. Pomoce tekstowe

`sha256`, `detectEol`, `toEol`, `lineStarts`, `lineAt`, `splitLines`, `keepLines`, `isBinary`, `decodeText`, `indentOf`, `indentUnit`, `lineChanges`, `diffStat`, `unifiedDiff(przed, po, etykieta, kontekst = 3)`.

## 12. Wymagania wobec narzędzia wywołującego

1. Ścieżkę sprawdza strażnicą (`context.guard.check`) przed przekazaniem do biblioteki.
2. Deklaruje parametr `intended` i przy `status: "blocked"` zwraca `outcome.text` jako początek wyniku z `isError: true`.
3. Operację masową i każde usunięcie wykonuje dwukrokowo: podgląd (`preview: true` albo własny plan) z `plans.create`, wykonanie po `plans.redeem`.
4. Po usunięciu albo zmianie nazwy dołącza `formatReferences` do podglądu i do wyniku.
5. Zgodę Code CLI (`context.permission`) pobiera przed wywołaniem `applyChanges` albo `commit`.
