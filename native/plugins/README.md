<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Pluginy narzędzi natywnych Danaco Code CLI (`native/plugins`)

Dokument jest standardem katalogu `/danaco-nexus/danaco-projects/danaco-code-mcp/native/plugins`. Opisuje układ plików pluginu, pola `tool.json`, wymagania skilla, generator i kontrolę. Wystarcza do napisania opisu krótkiego i skilla dowolnego narzędzia bez czytania kodu rdzenia. Wszystkie polecenia uruchamia się w katalogu `native/` repozytorium (w worktree: `<worktree>/native`).

## 1. Model: wykaz na starcie, definicja na żądanie

| Etap | Co trafia do kontekstu agenta | Źródło |
|---|---|---|
| Start sesji | Pełny wykaz narzędzi: nazwa i opis krótki do 350 znaków (limit twardy 500), pogrupowane według pluginu. Bez parametrów. | pole `short` pliku `tool.json` |
| Pierwsze wywołanie narzędzia w sesji | Jedno zdarzenie `definition`: pełny schemat wejścia i część zasadnicza skilla. Wywołanie z poprawnymi argumentami wykonuje się od razu, bez dodatkowej rundy. | `schema.json`, `SKILL.md` |
| Wywołanie z błędnymi argumentami | Odrzucenie `ERR invalid_argument` oraz zdarzenie `definition` ze schematem i wykazem błędów. | `schema.json` |
| Prośba `{"definition": true}` | Zdarzenie `definition` bez wykonania narzędzia. | `schema.json`, `SKILL.md` |
| Kolejne wywołania | Nic poza wynikiem. Wynik nadal ma limit 1000 znaków. | — |

Zdarzenie `definition` ma własny limit: schemat trafia do kontekstu w całości, część zasadnicza skilla do 3000 znaków, a pełna definicja (schemat i cały skill) leży w `$DANACO_SESSION/native/catalog/<Narzędzie>.md`. Opis mechanizmu w rdzeniu: `/danaco-nexus/danaco-projects/danaco-code-mcp/native/core/README.md`, sekcja 12.

Skutek dla autora: opis krótki decyduje, czy agent w ogóle sięgnie po narzędzie, a część zasadnicza skilla jest jedyną treścią poza schematem, którą agent zobaczy przed pierwszym wynikiem.

## 2. Przydział narzędzi do pluginów

Narzędzie o nazwie z rodziny pojęciowej (`Search`, `Task`, `Agent`, `Vm`, `Programs`, `Cron`, `Git`, `Test`, `Evidence`, `Code`, `Session`, `Media`) należy do pluginu rodziny (nazwa rodziny małymi literami). Narzędzie bez rodziny należy do pluginu swojego programu. Przydział liczy funkcja `pluginOf(nazwa, program)` rdzenia; nie ustawia się go ręcznie.

| Plugin | Zakres | Narzędzia |
|---|---|---|
| `agent` | rodzina `Agent` | 11 |
| `code` | rodzina `Code` | 3 |
| `cron` | rodzina `Cron` | 3 |
| `evidence` | rodzina `Evidence` | 2 |
| `files` | program `files` | 6: `Read`, `Write`, `Edit`, `NotebookEdit`, `Stat`, `Delete` |
| `git` | rodzina `Git` | 9 |
| `lsp` | program `lsp` | 1: `Lsp` |
| `media` | rodzina `Media` | 2 |
| `programs` | rodzina `Programs` | 19 |
| `prompt-query` | program `prompt-query` | 1: `PromptQuery` |
| `safety` | program `safety` | 1: `Undo` |
| `search` | rodzina `Search` | 5: `SearchFile`, `SearchContent`, `SearchCode`, `SearchPrograms`, `SearchWeb` |
| `session` | rodzina `Session` i program `session` | 9: siedem narzędzi `Session…`, `Report`, `Status` |
| `sub-assist` | program `sub-assist` | 3: `SubpromAssist`, `SubcorAssist`, `SubverAssist` |
| `task` | rodzina `Task` | 5 |
| `terminal` | program `terminal` | 4: `Bash`, `PowerShell`, `Work`, `Monitor` |
| `test` | rodzina `Test` | 2 |
| `vm` | rodzina `Vm` | 43 |
| `web` | program `web` | 1: `Fetch` |

Razem 19 pluginów i 130 narzędzi. Aktualny wykaz z liczbami wypisuje generator (sekcja 7).

## 3. Układ katalogu pluginu

```
native/plugins/<plugin>/
├─ plugin.source.json        pola opisowe pluginu: title, description, version,
│                            selection (tabela doboru), rules (zasady wspólne)       PISANY RĘCZNIE
├─ plugin.json               manifest pluginu                                        GENEROWANY
├─ README.md                 opis pluginu: tabela doboru, zasady wspólne,
│                            tabela narzędzi i zmiennych                             GENEROWANY
├─ LICENSE                   licencja z wykazem narzędzi pluginu                     GENEROWANY
└─ tools/<Narzędzie>/
   ├─ tool.json              pola short i related PISANE RĘCZNIE, pozostałe pola     GENEROWANE
   ├─ schema.json            pełny schemat wejścia z definicji w kodzie              GENEROWANY
   └─ SKILL.md               skill narzędzia                                         PISANY RĘCZNIE
```

Zasada pracy równoległej: autor zmienia wyłącznie `tools/<Narzędzie>/tool.json` (pola `short` i `related`) oraz `tools/<Narzędzie>/SKILL.md` swoich narzędzi. Plików `plugin.json`, `README.md`, `LICENSE` i `schema.json` nie edytuje się ręcznie: powstają z kodu i z plików narzędzi. Dzięki temu dwóch autorów pracujących w jednym pluginie nie zmienia tego samego pliku.

### 3.1 `plugin.source.json` (pisany ręcznie, jeden na plugin)

```json
{
  "title": "Pliki",
  "description": "Odczyt, zapis, edycja, metadane i usuwanie plików oraz edycja notatników, z podglądem zmiany i możliwością cofnięcia.",
  "version": "1.1.0",
  "selection": [
    { "task": "odczyt treści znanego pliku", "tool": "Read" },
    { "task": "zmiana fragmentu istniejącego pliku", "tool": "Edit" }
  ],
  "rules": ["Każde wywołanie działa w tle: potwierdzenie work-N wraca od razu, a wynik przychodzi zdarzeniem."]
}
```

| Pole | Wymaganie |
|---|---|
| `title` | niepusty tytuł pluginu, kilka słów |
| `description` | niepusty opis zakresu pluginu, jedno–dwa zdania, bez słów zakazanych (sekcja 6) |
| `version` | wersja zgodna z Semantic Versioning (`1.1.0`); ta sama wartość musi stać w `metadata.version` każdego skilla pluginu |
| `selection` | tabela doboru narzędzia: wiersze `{ "task", "tool" }` z niepustymi polami; wymagana w pluginie o co najmniej dwóch narzędziach; pole `tool` wymienia narzędzia rejestru (także spoza pluginu, gdy bywają mylone) albo wzorzec z `<…>` lub `…` dla grupy narzędzi; bez słów zakazanych |
| `rules` | zasady wspólne narzędzi pluginu jako lista zdań; pole opcjonalne; bez słów zakazanych |

Generator przenosi `selection` do sekcji „Dobór narzędzia”, a `rules` do sekcji „Zasady wspólne” pliku `README.md` pluginu. Innych pól plik nie zawiera: kontrola zgłasza każde inne pole, także klucz `_danaco` dopisywany przez narzędzie Edit środowiska, jako pole spoza standardu.

Pliki `plugin.source.json` wszystkich pluginów są już wypełnione. Autor skilla ich nie zmienia.

### 3.2 `plugin.json` (generowany)

| Pole | Treść |
|---|---|
| `name`, `title`, `version`, `description` | nazwa katalogu pluginu i pola z `plugin.source.json` |
| `kind`, `family`, `programs` | `family` z nazwą rodziny albo `program` z `family: null`; programy, z których pochodzą narzędzia |
| `license` | `LICENSE` |
| `tools` | wykaz narzędzi: `name`, `short`, `program`, `path` (`tools/<Narzędzie>`), `side_effects`, `operator`, `commands` (nazwy poleceń) |
| `skills` | wykaz skilli: `name`, `tool`, `path` (`tools/<Narzędzie>/SKILL.md`), `description` z nagłówka skilla |
| `variables` | zmienne środowiska `DANACO_…` programów pluginu: `name`, `default`, `description`, `source` (plik README, z którego pochodzi wiersz) |

Wykaz zmiennych powstaje z tabel README i `PROGRAM.md` programów (`native/<program>/README.md`, `native/<program>/PROGRAM.md` oraz te same pliki podkatalogu narzędzia): tabela musi mieć kolumny „Zmienna” i „Domyślnie”, a nazwa skrócona (`READ_MAX_BYTES`) dostaje przedrostek z ostatniego wcześniejszego zapisu `DANACO_TOOLS_<PROGRAM>_<NAZWA>` w tym pliku. Przy tej samej nazwie w obu plikach wygrywa wiersz README. Błędną wartość poprawia się w pliku programu, nie w `plugin.json`.

### 3.3 `tool.json`

```json
{
  "name": "Stat",
  "plugin": "files",
  "short": "Zwraca metadane wielu ścieżek jednym wywołaniem: istnienie, typ, rozmiar, czas zmiany, prawa, skrót sha256, liczbę wierszy i stan git, bez czytania treści do kontekstu. Użyj, aby sprawdzić, czy plik istnieje i jak jest duży przed odczytem albo czy zmienił się od ostatniego odczytu.",
  "program": { "key": "files", "directory": "files" },
  "side_effects": "read",
  "operator": false,
  "commands": [],
  "related": ["Read", "SearchFile", "GitStatus"]
}
```

| Pole | Kto wypełnia | Treść |
|---|---|---|
| `name`, `plugin` | generator | nazwa narzędzia i pluginu |
| `short` | autor | opis krótki do wykazu startowego (wymagania niżej) |
| `program` | generator | `key`: klucz programu; `directory`: katalog kodu narzędzia względem `native/` |
| `side_effects` | generator | `read`, `write`, `exec` albo `network` z definicji w kodzie |
| `operator` | generator | `true`, gdy całe narzędzie wymaga roli Operatora |
| `commands` | generator | polecenia narzędzia: `name`, jednowierszowy `description` z kodu, `side_effects`, `operator` |
| `related` | autor | nazwy narzędzi powiązanych; każda musi być innym narzędziem rejestru; co najmniej jedna |

Plik nie może zawierać innych pól. Narzędzie Edit środowiska dopisuje do plików `.json` klucz `_danaco`: trzeba go usunąć, kontrola zgłasza go jako pole spoza standardu.

Wymagania pola `short`:

1. Jedno–trzy zdania w jednym wierszu, zakończone kropką; od 40 do 350 znaków (cel Operatora, stała `SHORT_TARGET`); limit twardy wykazu startowego to 500 znaków.
2. Pierwsze zdanie mówi, co narzędzie robi i co zwraca; drugie albo trzecie mówi, kiedy go użyć (albo kiedy sięgnąć po inne narzędzie).
3. Bez nazw parametrów, bez wartości domyślnych, bez opisu poleceń: to zadanie schematu i skilla.
4. Bez słów zakazanych (sekcja 6).

### 3.4 `schema.json` (generowany)

```json
{
  "tool": "Work",
  "input_schema": { "type": "object", "properties": { "…": {} }, "required": [], "additionalProperties": false },
  "commands": {
    "parameter": "action",
    "default": "list",
    "entries": { "stop": { "description": "zatrzymuje zadanie", "required": ["work_id"], "parameters": ["work_id"] } }
  }
}
```

`input_schema` to schemat przekazywany modelowi: definicja z kodu ze wspólnym parametrem `max_chars`. `commands` ma wartość `null` dla narzędzia bez poleceń; dla narzędzia z poleceniami podaje parametr wyboru, polecenie domyślne oraz parametry i pola wymagane każdego polecenia. Kod jest jedynym źródłem schematu: zmianę parametru wprowadza się w kodzie narzędzia, a plik odświeża generator.

## 4. Standard skilla (`SKILL.md`)

Wzorzec w pełni napisanego skilla: `/danaco-nexus/danaco-projects/danaco-code-mcp/native/plugins/files/tools/Stat/SKILL.md`. Wzorzec jakości: skille katalogu programów, np. `/danaco-nexus/danaco-programs/catalog/skills/git/SKILL.md`.

### 4.1 Nagłówek YAML

```markdown
---
name: stat
description: "Metadane wielu ścieżek jednym wywołaniem: … Używaj, gdy pada „czy ten plik istnieje”, „ile waży”, … oraz przed odczytem dużego pliku."
license: "Plik LICENSE pluginu files"
metadata:
  tool: Stat
  plugin: files
  version: "1.1.0"
---

# Stat — metadane ścieżek bez czytania treści
```

| Pole | Wymaganie |
|---|---|
| `name` | nazwa narzędzia w zapisie z łącznikami: `Stat` → `stat`, `SearchContent` → `search-content`, `VmDesignStudioExec` → `vm-design-studio-exec` |
| `description` | co narzędzie robi oraz frazy wyzwalające: co najmniej dwie w cudzysłowach „…”; do 1024 znaków; w jednym wierszu w cudzysłowach `"…"` |
| `license` | dokładnie `Plik LICENSE pluginu <plugin>` |
| `metadata.tool`, `metadata.plugin` | nazwa narzędzia i pluginu |
| `metadata.version` | wersja pluginu z `plugin.source.json` |

Po nagłówku stoi tytuł pierwszego poziomu zaczynający się nazwą narzędzia.

### 4.2 Sekcje obowiązkowe

Siedem sekcji drugiego poziomu o dokładnie tych nagłówkach, w tej kolejności. Dodatkowe sekcje są dozwolone po sekcjach obowiązkowych albo między nimi, o ile kolejność obowiązkowych zostaje zachowana.

| Nr | Nagłówek | Treść | Co sprawdza kontrola |
|---|---|---|---|
| 1 | `## Do czego służy` | Dwa–cztery zdania: co narzędzie robi, na czym działa, co zwraca (postać wyniku). | sekcja niepusta |
| 2 | `## Kiedy używać, a kiedy innego narzędzia` | Tabela „Zadanie \| Narzędzie”: wiersze dla tego narzędzia i dla narzędzi, z którymi bywa mylone. | tabela o co najmniej trzech wierszach |
| 3 | `## Polecenia i parametry` | Każde polecenie i każdy parametr: typ, czy wymagany, znaczenie, wartość domyślna, granice, zależności między parametrami. Szkielet zawiera tabele z kodu; trzeba je sprawdzić i uzupełnić o znaczenie wartości. | nazwa każdego polecenia i każdego parametru wymaganego w odwrotnych apostrofach |
| 4 | `## Przykłady` | Co najmniej dwa przykłady: blok ` ```json ` z wejściem wywołania i blok ` ```text ` z rzeczywistym wynikiem. | co najmniej dwa bloki `json` i dwa bloki wyniku; każdy blok `json` musi być poprawnym wywołaniem według schematu narzędzia |
| 5 | `## Zasady działania` | Praca w tle i potwierdzenie `work-N`; doręczenie wyniku zdarzeniem; limit 1000 znaków i plik pełnego wyniku `$DANACO_SESSION/native/results/work-N.txt`; dla narzędzia zmieniającego treść: podgląd (dwa kroki), alarm przed zapisem, samoczynne wycofanie, cofanie przez `Undo`, kosz sesji; wymagana rola Operatora, gdy dotyczy. | obecność zapisów „w tle” i „1000” |
| 6 | `## Pułapki i typowe błędy` | Typowe błędy z kodem (`ERR kod: komunikat`) i sposobem naprawy; zachowania sprzeczne z intuicją. | co najmniej jeden kod błędu w odwrotnych apostrofach, np. `invalid_argument` |
| 7 | `## Narzędzia powiązane` | Każde narzędzie z pola `related` i jedno zdanie o podziale ról. | nazwa każdego narzędzia z `related` w odwrotnych apostrofach |

Część zasadnicza skilla to sekcje 1, 5 i 6. Trafia do kontekstu agenta przy pierwszym wywołaniu, dlatego łącznie nie może przekroczyć 3000 znaków i musi być zrozumiała bez pozostałych sekcji. Sekcje 2, 3, 4 i 7 agent czyta z pliku pełnej definicji.

### 4.3 Język i zgodność z kodem

1. Język formalny, zdania oznajmujące. Konkret zamiast ogólnika: wartości, nazwy pól, kody błędów, ścieżki, limity z jednostkami.
2. Skill jest samowystarczalny: nie odsyła do README programu ani do kodu.
3. Każde twierdzenie musi być zgodne z kodem. Parametry i wartości domyślne bierze się z `schema.json`; zachowanie, kody błędów i postać wyniku z README programu (`native/<program>/README.md`), z kodu i z rzeczywistego uruchomienia.
4. Wyniki w przykładach pochodzą z rzeczywistego uruchomienia narzędzia:

```bash
cd native && bun -e '
import { createHarness } from "./core/testing.ts";
import { tools } from "./files/index.ts";
const harness = createHarness(tools, { program: "files" });
const receipt = harness.executor.submit("Stat", { paths: ["/etc/hostname"] });
console.log(receipt.accepted ? (await harness.channel.result(receipt.id)).text : receipt.text);
await harness.executor.shutdown(); harness.cleanup();'
```

   Narzędzie wymagające usług innych programów albo roli Operatora uruchamia się przez `createNative` z `native/index.ts` (wzór: `/danaco-nexus/danaco-projects/danaco-code-mcp/native/tests/catalog.test.ts`); rolę nadaje trzeci argument `submit(nazwa, wejście, { role: "operator" })`.
5. Znacznik `SZKIELET` oznacza treść do uzupełnienia; gotowy plik nie zawiera go w żadnym miejscu.
6. Narzędzie Write środowiska dopisuje do plików `.md` wiersz komentarza HTML; trzeba go usunąć przed rewizją, kontrola go zgłasza.

## 5. Procedura dla autora narzędzia

1. `source /etc/profile.d/51-danaco-cache.sh; cd native && bun install --frozen-lockfile`.
2. Przeczytaj `plugins/<plugin>/tools/<Narzędzie>/schema.json`, szkielet `SKILL.md`, README programu wskazanego w `tool.json` (`program.directory`) i kod narzędzia.
3. Uruchom narzędzie co najmniej dwa razy (sekcja 4.3 punkt 4) i zachowaj wejścia oraz wyniki do przykładów.
4. Wpisz `short` i `related` w `tool.json`; napisz `SKILL.md`.
5. `bun core/scripts/plugins.ts` (odświeża pliki generowane), potem `bun core/scripts/check.ts plugins 2>&1 | grep "<plugin>/tools/<Narzędzie>/"`: wynik musi być pusty.
6. `bun core/scripts/check.ts all` musi zakończyć się kodem 0.
7. Do rewizji autora trafiają wyłącznie pliki `tools/<Narzędzie>/tool.json` i `tools/<Narzędzie>/SKILL.md` jego narzędzi. Odświeżone pliki wspólne pluginu (`plugin.json`, `README.md`) zostają poza rewizją (`git restore plugins/<plugin>/plugin.json plugins/<plugin>/README.md`): po scaleniu prac wszystkich autorów integrator uruchamia generator raz i zatwierdza je jedną rewizją. Zapobiega to konfliktom scalania w plikach wspólnych.

## 6. Słowa zakazane

W polu `short`, w `plugin.source.json` i w całym `SKILL.md` nie występują słowa „Danaco”, „Shell” ani „Job” (wielkość liter bez znaczenia) oraz słowo „silnik”. Dozwolone są: nazwa `PowerShell` i jej zapis z łącznikiem `power-shell` (pole `name` skilla), nazwy zmiennych `DANACO_…` i ścieżki zawierające człon `danaco`. Zamiast słowa „silnik” stosuje się „Code CLI” albo nazwę modułu.

## 7. Generator

```bash
cd /danaco-nexus/danaco-projects/danaco-code-mcp/native
bun core/scripts/plugins.ts                    # generate: tworzy brakujące szkielety, odświeża pliki generowane
bun core/scripts/plugins.ts --check            # kontrola bez zapisu; kod 1 przy rozjeździe z kodem i opisie krótkim ponad 350 znaków
bun core/scripts/plugins.ts --check --strict   # kod 1 także przy brakach treści (tak działa `check.ts`)
bun core/scripts/plugins.ts measure            # rozmiar wykazu startowego wobec pełnych definicji
bun core/scripts/plugins.ts catalog            # tekst wykazu startowego
bun core/scripts/plugins.ts generate --root /inny/katalog/native --json
```

Działanie `generate`:

| Plik | Reguła |
|---|---|
| `plugin.source.json`, `SKILL.md` | tworzone wyłącznie, gdy pliku nie ma; istniejąca treść nie jest zmieniana |
| `tool.json` | pola techniczne nadpisywane z kodu; `short` i `related` zachowane |
| `schema.json`, `plugin.json`, `README.md`, `LICENSE` | nadpisywane, gdy treść różni się od oczekiwanej |

Nowe narzędzie w rejestrze dostaje szkielet przy następnym uruchomieniu generatora. Katalog narzędzia usuniętego z rejestru usuwa się ręcznie (`rm`); kontrola zgłasza go jako narzędzie spoza rejestru. Kody wyjścia: 0 bez naruszeń, 1 z naruszeniami (stderr), 2 przy błędnym użyciu.

## 8. Kontrola

Kontrola pluginów jest częścią `plugins` skryptu kontroli rdzenia:

```bash
bun core/scripts/check.ts all                # nazwy, nagłówki, licencje, pluginy; rozjazd z kodem, opis krótki ponad 350 znaków i braki treści kończą kontrolę kodem 1
bun core/scripts/check.ts plugins            # sama kontrola pluginów, naruszenia wiersz po wierszu
```

Rozjazd z kodem i układem (zawsze kod 1; naprawia go generator):

| Kontrola | Komunikat |
|---|---|
| każde narzędzie rejestru w dokładnie jednym pluginie | `narzędzie należy do N pluginów` |
| brak albo nieaktualność pliku generowanego (`schema.json`, `plugin.json`, `tool.json`, `README.md`, `LICENSE`) | `brak pliku generowanego`, `plik niezgodny z kodem albo z polami spoza standardu; uruchom generator` |
| brak `plugin.source.json` albo `SKILL.md` | `brak pliku` |
| wersja pluginu niezgodna z Semantic Versioning | `wersja … nie jest zgodna z Semantic Versioning` |
| katalog narzędzia albo pluginu spoza rejestru | `narzędzie spoza rejestru albo spoza tego pluginu`, `plugin bez narzędzi rejestru` |
| parametr `definition` w schemacie narzędzia (zastrzeżony dla prośby o definicję) | `parametr definition jest zastrzeżony` |

Długość opisu krótkiego (zawsze kod 1, także w `plugins.ts --check` bez `--strict`): pole `short` dłuższe niż 350 znaków po obcięciu białych znaków daje wiersz `plugins (długość): <plugin>/tools/<Narzędzie>/tool.json: opis krótki ma N znaków, cel 350, limit twardy 500`. Cel i limit to stałe `SHORT_TARGET` i `SHORT_LIMIT` w pliku `/danaco-nexus/danaco-projects/danaco-code-mcp/native/core/catalog.ts`.

Kontrola pluginów w `check.ts` działa zawsze w trybie ścisłym; flaga `--strict` jest przyjmowana i niczego nie zmienia. Tryb bez naruszeń za braki treści ma wyłącznie `bun core/scripts/plugins.ts --check` (praca nad szkieletami).

Braki treści (zawsze kod 1 w `check.ts`):

| Plik | Kontrola |
|---|---|
| `plugin.source.json` | niepusty tytuł i opis, bez słów zakazanych; tabela `selection` w pluginie o co najmniej dwóch narzędziach, wiersze z niepustymi polami, nazwy narzędzi z rejestru; niepuste pozycje `rules`; brak pól spoza standardu |
| `tool.json` | `short` niepusty, co najmniej 40 znaków (górną granicę sprawdza kontrola długości), jeden wiersz, jedno–trzy zdania zakończone kropką, bez słów zakazanych i bez znacznika szkieletu; `related` niepuste i wskazujące inne narzędzia rejestru; brak pól spoza standardu |
| `SKILL.md` | brak znacznika `SZKIELET` i dopisku hooka zapisu; pola nagłówka według sekcji 4.1; komplet sekcji w kolejności, żadna pusta; wymagania treści sekcji z tabeli 4.2; część zasadnicza do 3000 znaków; bez słów zakazanych |

Te same kontrole jako funkcje do testów: `checkPlugins(katalogNative, narzędzia)` zwraca `{ structure, limits, content, plugins }`, `generatePlugins(katalogNative, narzędzia)` zwraca `{ written, plugins }`; obie w `native/core/plugins.ts`, wykaz narzędzi daje `discoverTools(katalogNative)`.

## 9. Pomiar

`bun core/scripts/plugins.ts measure` podaje rozmiar wykazu startowego oraz sumę pełnych definicji (nazwa, opis z kodu i schemat każdego narzędzia) i skilli. Stan po uzupełnieniu treści wszystkich narzędzi: wykaz startowy 48 290 znaków wobec 351 922 znaków pełnych definicji 130 narzędzi i 1 087 502 znaków skilli (3,35% łącznie ze skillami, 13,72% samych definicji). Narzędzie bez pola `short` dostaje w wykazie pierwsze zdanie opisu z kodu; kontrola zgłasza taki brak jako naruszenie. Wynik przeglądu jakości opisów i skilli: `/danaco-nexus/danaco-projects/danaco-code-mcp/native/docs/plugins-review.md`.
