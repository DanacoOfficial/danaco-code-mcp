// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { mkdirSync, renameSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { Guard, ToolError, readSettings } from "../../core/index.ts";
import { guardOverwrites, inspectCommand, openSafety, planOverwrites } from "../index.ts";
import type { CommandDialect, OverwriteRequest, Safety } from "../index.ts";
import { createWorkspace } from "./helpers.ts";
import type { Workspace } from "./helpers.ts";

let space: Workspace;
let safety: Safety;

beforeEach(() => {
  space = createWorkspace();
  safety = openSafety(space.host);
});

afterEach(() => {
  space.cleanup();
});

function plan(command: string, dialect: CommandDialect = "bash", env: Record<string, string> = {}) {
  return planOverwrites(command, dialect, { cwd: space.root, env });
}

/** Cele planu jako `czynność ścieżka-względna`. */
function targets(command: string, dialect: CommandDialect = "bash"): string[] {
  return plan(command, dialect).targets.map((target) => target.action + " " + target.path.slice(space.root.length + 1));
}

function request(command: string, extra: Partial<OverwriteRequest> = {}): OverwriteRequest {
  const guard = new Guard({ cwd: space.root, env: space.host.env, settings: readSettings(space.host.env) });
  return { command, cwd: space.root, env: space.host.env, guard, changes: safety.changes, plans: safety.plans, sessionDir: space.sessionDir, tool: "Bash", ...extra };
}

/** Polecenia zmieniające pliki inną drogą: żadne nie jest trafieniem strażnicy poleceń niszczących. */
const ORDINARY: ReadonlyArray<readonly [string, CommandDialect]> = [
  ["cp a.txt b.txt", "bash"],
  ["cp -r src out", "bash"],
  ["mv a.txt b.txt", "bash"],
  ["git mv a.txt b.txt", "bash"],
  ["install -m 755 a.txt bin/a", "bash"],
  ["ln -sf a.txt link", "bash"],
  ["sort a.txt | sponge a.txt", "bash"],
  ["patch -p1 -i fix.diff", "bash"],
  ["git apply fix.diff", "bash"],
  ["rename 's/a/b/' a.txt", "bash"],
  ["curl -o a.txt https://example.org/a.txt", "bash"],
  ["wget -O a.txt https://example.org/a.txt", "bash"],
  ["tar xzf pack.tgz", "bash"],
  ["unzip -o pack.zip", "bash"],
  ["chmod -R go-w src", "bash"],
  ["chown -R app:app src", "bash"],
  ["git branch -D stara", "bash"],
  ["echo x >> a.txt", "bash"],
  ["gzip a.txt", "bash"],
  ["Move-Item a.txt b.txt", "powershell"],
  ["Rename-Item a.txt b.txt", "powershell"],
  ["New-Item -Force a.txt", "powershell"],
  ["Add-Content a.txt 'x'", "powershell"],
  ["Copy-Item a.txt b.txt", "powershell"],
];

describe("wyznaczanie plików nadpisywanych poleceniem", () => {
  test("polecenia budowania nie są trafieniami strażnicy poleceń niszczących", () => {
    const flagged = ORDINARY.filter(([command, dialect]) => inspectCommand(command, dialect).hits.length > 0).map(([command]) => command);
    expect(flagged).toEqual([]);
  });

  test("cp i mv: istniejący cel jest nadpisywany, źródło przeniesienia znika", () => {
    space.file("a.txt", "a");
    space.file("b.txt", "b");
    space.file("dir/a.txt", "stare");
    expect(targets("cp a.txt b.txt")).toEqual(["overwrite b.txt"]);
    expect(plan("cp a.txt b.txt").existing).toEqual([space.path("b.txt")]);
    expect(plan("cp a.txt nowy.txt").existing).toEqual([]);
    expect(targets("cp a.txt dir")).toEqual(["overwrite dir/a.txt"]);
    expect(targets("cp -t dir a.txt b.txt")).toEqual(["overwrite dir/a.txt", "overwrite dir/b.txt"]);
    expect(targets("cp -n a.txt b.txt")).toEqual([]);
    expect(targets("mv a.txt b.txt")).toEqual(["remove a.txt", "overwrite b.txt"]);
    expect(targets("sudo mv -f a.txt dir/")).toEqual(["remove a.txt", "overwrite dir/a.txt"]);
    expect(targets("git mv a.txt b.txt")).toEqual(["remove a.txt", "overwrite b.txt"]);
    expect(targets("bash -c 'cp a.txt b.txt'")).toEqual(["overwrite b.txt"]);
  });

  test("kopiowanie drzewa odwzorowuje pliki źródła w katalogu docelowym", () => {
    space.file("src/x.ts", "1");
    space.file("src/deep/y.ts", "2");
    space.file("out/src/x.ts", "stare");
    const found = plan("cp -r src out");
    expect(found.targets.map((target) => target.path)).toEqual([space.path("out/src/deep/y.ts"), space.path("out/src/x.ts")]);
    expect(found.existing).toEqual([space.path("out/src/x.ts")]);
  });

  test("wzorce nazw są rozwijane, zmienne o nieznanej wartości dają cel nieustalony", () => {
    space.file("a.log", "a");
    space.file("b.log", "b");
    mkdirSync(space.path("arch"));
    expect(targets("mv *.log arch")).toEqual(["remove a.log", "remove b.log", "overwrite arch/a.log", "overwrite arch/b.log"]);
    const unknown = plan("cp a.log $DEST");
    expect(unknown.targets).toEqual([]);
    expect(unknown.undetermined).toEqual(["cp: cel $DEST nieustalony statycznie"]);
    expect(planOverwrites("cp a.log $DEST", "bash", { cwd: space.root, env: { DEST: "b.log" } }).existing).toEqual([space.path("b.log")]);
    expect(plan("$TOOL a b").undetermined[0]).toContain("nazwa programu nieustalona statycznie");
  });

  test("install, ln -sf, sponge, sort -o, tee -a i dopisanie", () => {
    space.file("a.txt", "a");
    space.file("bin/a.txt", "stare");
    space.file("link", "x");
    expect(targets("install -m 755 a.txt bin")).toEqual(["overwrite bin/a.txt"]);
    expect(targets("install -d bin/nowy")).toEqual([]);
    expect(targets("ln -sf a.txt link")).toEqual(["overwrite link"]);
    expect(targets("ln -s a.txt link")).toEqual([]);
    expect(targets("sort a.txt | sponge a.txt")).toEqual(["overwrite a.txt"]);
    expect(targets("sort -o a.txt a.txt")).toEqual(["overwrite a.txt"]);
    expect(targets("echo x | tee -a a.txt")).toEqual(["append a.txt"]);
    expect(targets("echo x >> a.txt")).toEqual(["append a.txt"]);
    expect(targets("echo x >> /dev/null")).toEqual([]);
  });

  test("curl, wget i narzędzia kompresji", () => {
    space.file("a.txt", "a");
    expect(targets("curl -sS -o a.txt https://example.org/x")).toEqual(["overwrite a.txt"]);
    expect(targets("curl -O https://example.org/pobrane/a.txt")).toEqual(["overwrite a.txt"]);
    expect(targets("curl https://example.org/x")).toEqual([]);
    expect(targets("wget -O a.txt https://example.org/x")).toEqual(["overwrite a.txt"]);
    expect(targets("wget -O - https://example.org/x")).toEqual([]);
    expect(targets("gzip a.txt")).toEqual(["remove a.txt"]);
    expect(targets("gzip -k a.txt")).toEqual([]);
    expect(targets("gzip -c a.txt")).toEqual([]);
  });

  test("patch i git apply: pliki z treści łatki", () => {
    space.file("src/a.ts", "1\n");
    space.file("fix.diff", "--- a/src/a.ts\n+++ b/src/a.ts\n@@ -1 +1 @@\n-1\n+2\n--- /dev/null\n+++ b/src/nowy.ts\n@@ -0,0 +1 @@\n+3\n");
    expect(targets("patch -p1 -i fix.diff")).toEqual(["overwrite src/a.ts", "overwrite src/nowy.ts"]);
    expect(targets("patch -p1 < fix.diff")).toEqual(["overwrite src/a.ts", "overwrite src/nowy.ts"]);
    expect(targets("patch src/a.ts fix.diff")).toEqual(["overwrite src/a.ts"]);
    expect(targets("patch --dry-run -p1 -i fix.diff")).toEqual([]);
    expect(targets("git apply fix.diff")).toEqual(["overwrite src/a.ts", "overwrite src/nowy.ts"]);
    expect(targets("git apply --check fix.diff")).toEqual([]);
    expect(plan("git diff | git apply").undetermined).toEqual(["git: treść łatki nieznana przed uruchomieniem (potok albo brak pliku)"]);
    expect(targets("patch -p1 <<EOF\n--- a/src/a.ts\n+++ b/src/a.ts\nEOF")).toEqual(["overwrite src/a.ts"]);
  });

  test("rename, archiwa, synchronizacja i prawa plików", () => {
    space.file("a.txt", "a");
    space.file("src/x.ts", "1");
    expect(targets("rename .txt .md a.txt")).toEqual(["remove a.txt", "overwrite a.md"]);
    expect(targets("rename 's/a/b/' a.txt")).toEqual(["remove a.txt"]);
    expect(plan("rename 's/a/b/' a.txt").undetermined.length).toBe(1);
    expect(plan("tar xzf pack.tgz -C src")).toMatchObject({ directories: [space.path("src")], targets: [] });
    expect(plan("tar czf pack.tgz src").directories).toEqual([]);
    expect(plan("tar tzf pack.tgz").directories).toEqual([]);
    expect(plan("unzip -o pack.zip -d src").directories).toEqual([space.path("src")]);
    expect(plan("unzip -n pack.zip").directories).toEqual([]);
    expect(plan("rsync -a zrodlo/ src/").directories).toEqual([space.path("src")]);
    expect(plan("rsync -a src/ host:/dane/").directories).toEqual([]);
    expect(targets("chmod -R go-w src")).toEqual(["attributes src"]);
    expect(targets("chown -R app:app src a.txt")).toEqual(["attributes src", "attributes a.txt"]);
    expect(targets("chmod 644 a.txt")).toEqual([]);
    expect(plan("chmod -R go-w src").existing).toEqual([]);
  });

  test("git branch -D podaje rewizję gałęzi do przywrócenia", () => {
    const tip = "0123456789abcdef0123456789abcdef01234567";
    const refs = space.path("repo/.g/refs/heads");
    mkdirSync(refs, { recursive: true });
    writeFileSync(join(refs, "stara"), tip + "\n");
    writeFileSync(space.path("repo/.g/packed-refs"), "# pack-refs\n" + tip + " refs/heads/spakowana\n");
    renameSync(space.path("repo/.g"), space.path("repo/.git"));
    const notes = (command: string): string[] => planOverwrites(command, "bash", { cwd: space.path("repo") }).notes;
    expect(notes("git branch -D stara")).toEqual(["git branch -D usuwa gałąź stara; wskazywała " + tip + " (przywrócenie: git branch stara " + tip + ")"]);
    expect(notes("git branch --delete --force spakowana")[0]).toContain(tip);
    expect(notes("git branch -D nieznana")[0]).toContain("migawka plików nie obejmuje repozytorium");
    expect(notes("git branch -d stara")).toEqual([]);
  });

  test("PowerShell: Move-Item, Rename-Item, New-Item -Force, Add-Content, Copy-Item", () => {
    space.file("a.txt", "a");
    space.file("b.txt", "b");
    expect(targets("Move-Item a.txt b.txt", "powershell")).toEqual(["remove a.txt", "overwrite b.txt"]);
    expect(targets("Move-Item -Path a.txt -Destination b.txt", "powershell")).toEqual(["remove a.txt", "overwrite b.txt"]);
    expect(targets("mv a.txt b.txt", "powershell")).toEqual(["remove a.txt", "overwrite b.txt"]);
    expect(targets("Copy-Item a.txt b.txt", "powershell")).toEqual(["overwrite b.txt"]);
    expect(targets("Rename-Item a.txt c.txt", "powershell")).toEqual(["remove a.txt", "overwrite c.txt"]);
    expect(targets("Rename-Item -Path a.txt -NewName b.txt", "powershell")).toEqual(["remove a.txt", "overwrite b.txt"]);
    expect(targets("New-Item -Force a.txt", "powershell")).toEqual(["overwrite a.txt"]);
    expect(targets("New-Item a.txt", "powershell")).toEqual([]);
    expect(targets("New-Item -ItemType Directory -Force d", "powershell")).toEqual([]);
    expect(targets("Add-Content a.txt 'x'", "powershell")).toEqual(["append a.txt"]);
    expect(targets("Add-Content -Path a.txt -Value 'x'", "powershell")).toEqual(["append a.txt"]);
    expect(targets("Invoke-WebRequest https://example.org/x -OutFile a.txt", "powershell")).toEqual(["overwrite a.txt"]);
    expect(targets("Get-Date | Tee-Object -FilePath a.txt", "powershell")).toEqual(["overwrite a.txt"]);
    expect(plan("Expand-Archive p.zip -DestinationPath out -Force", "powershell").directories).toEqual([space.path("out")]);
  });
});

describe("strażnica nadpisań: migawka, odmowa i dwa kroki", () => {
  test("migawka nadpisywanych plików pozwala cofnąć skutki polecenia", () => {
    const a = space.file("a.txt", "nowe\n");
    const b = space.file("b.txt", "stare\n");
    const verdict = guardOverwrites(request("mv a.txt b.txt"));
    expect(verdict).toMatchObject({ status: "observed", text: "", planId: null });
    renameSync(a, b);
    const record = verdict.observation?.finish();
    expect(record?.files.map((file) => file.action + " " + file.path)).toEqual(["delete " + a, "modify " + b]);
    const outcome = safety.changes.undo({ kind: "operation", id: record?.id ?? "" });
    expect(outcome.plan.conflicts).toEqual([]);
    expect(space.read("a.txt")).toBe("nowe\n");
    expect(space.read("b.txt")).toBe("stare\n");
  });

  test("polecenie bez celów nie zakłada migawki", () => {
    expect(guardOverwrites(request("ls -la && bun test"))).toMatchObject({ status: "clear", text: "", observation: null });
  });

  test("cel w .git, w katalogu sesji i w ścieżce chronionej jest odrzucany", () => {
    space.file("a.txt", "a");
    mkdirSync(space.path("r/.git"), { recursive: true });
    const inside = guardOverwrites(request("cp a.txt r/.git/config"));
    expect(inside.status).toBe("denied");
    expect(inside.text).toContain(space.path("r/.git/config") + " — wnętrze repozytorium (.git)");
    const session = guardOverwrites(request("mv a.txt " + space.sessionDir + "/native/safety/journal.jsonl"));
    expect(session).toMatchObject({ status: "denied", observation: null });
    expect(session.text).toContain("katalog sesji");
    const secret = guardOverwrites(request("cp a.txt /etc/danaco/secrets/klucz"));
    expect(secret.status).toBe("denied");
    expect(secret.text).toContain("/etc/danaco/secrets/klucz — ścieżka chroniona");
    expect(guardOverwrites(request("tar xf p.tar -C " + space.sessionDir)).status).toBe("denied");
  });

  test("ponad progiem liczby plików wymagany jest podgląd i drugi krok", () => {
    for (let index = 0; index < 4; index += 1) {
      space.file("src/f" + index + ".txt", "nowe");
      space.file("out/f" + index + ".txt", "stare");
    }
    const first = guardOverwrites(request("cp src/*.txt out", { threshold: 3 }));
    expect(first.status).toBe("preview");
    expect(first.planId).toBe("plan-1");
    expect(first.text).toContain("Polecenie nadpisze albo usunie 4 istniejących plików (próg 3). Polecenie nie zostało uruchomione.");
    expect(first.text).toContain("  " + space.path("out/f0.txt"));
    expect(first.text).toContain("plan=plan-1");
    expect(() => guardOverwrites(request("cp src/*.txt out/", { threshold: 3, plan: "plan-1" }))).toThrow(ToolError);
    const again = guardOverwrites(request("cp src/*.txt out", { threshold: 3 }));
    const second = guardOverwrites(request("cp src/*.txt out", { threshold: 3, plan: again.planId ?? "" }));
    expect(second.status).toBe("observed");
    expect(second.observation?.tracked).toBe(4);
    second.observation?.discard();
    expect(() => guardOverwrites(request("cp src/*.txt out", { threshold: 3, plan: again.planId ?? "" }))).toThrow(/został już wykonany/);
  });

  test("plan traci ważność po zmianie pliku, próg ustawia zmienna środowiska", () => {
    space.file("src/a.txt", "1");
    space.file("src/b.txt", "2");
    space.file("out/a.txt", "x");
    space.file("out/b.txt", "y");
    space.host.env["DANACO_TOOLS_SAFETY_OVERWRITE_MAX_FILES"] = "1";
    const first = guardOverwrites(request("cp src/a.txt src/b.txt out"));
    expect(first.status).toBe("preview");
    space.file("out/a.txt", "zmienione");
    expect(() => guardOverwrites(request("cp src/a.txt src/b.txt out", { plan: first.planId ?? "" }))).toThrow(/nieaktualny/);
  });

  test("cel nieustalony statycznie daje ostrzeżenie zamiast odmowy", () => {
    space.file("a.txt", "a");
    const verdict = guardOverwrites(request("cp a.txt $CEL && tar xf p.tar"));
    expect(verdict.status).toBe("clear");
    expect(verdict.text).toBe("OSTRZEŻENIE: cel nieustalony: cp: cel $CEL nieustalony statycznie; cel nieustalony: tar: zawartość archiwum nieznana przed uruchomieniem; migawka nie obejmuje rozpakowanych plików.");
    const rights = guardOverwrites(request("chmod -R go-w a.txt"));
    expect(rights).toMatchObject({ status: "clear", warnings: ["zmiana praw albo konta i grupy plików nie jest cofana przez Undo"] });
    const branch = guardOverwrites(request("git branch -D stara"));
    expect(branch.text).toContain("git branch -D usuwa gałąź stara");
  });
});
