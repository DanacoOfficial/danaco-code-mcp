# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           deploy/releases.py
# Responsibility:   Builds immutable releases from commits in origin/main and moves them through staging to production.
# Dependencies:     deploy/release.conf, git, python3 (standard library only)
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Wydania serwerowe projektu: zatwierdzony kod jest budowany do poczekalni, potem wypychany na produkcję, a konfiguracje serwera MCP używają produkcji.

Przebieg (każda operacja pod blokadą `.deployments.lock`, każda zapisuje wiersz w `logs/deployments.tsv`):

- `build [--commit REF]`: commit musi być w `origin/main`; `git archive` ścieżek z `deploy/release.conf` tego commita trafia do
  `releases/<RRRRMMDD-GGMMSS>-<commit>`, potem kompilacja `compileall` (kod wyjścia jest sprawdzany), `manifest.json` z sumami SHA-256 plików
  i prawa „tylko do odczytu”; wydanie po zbudowaniu się nie zmienia.
- `stage WYDANIE`: kontrola stanu wydania (serwer MCP po stdio: `initialize` i `tools/list`, kod wyjścia i liczba narzędzi), potem atomowa podmiana
  dowiązania `environments/staging/<element>`.
- `promote`: kontrola stanu wydania ze stagingu i kontrola gotowości `danaco-release-check`, potem atomowa podmiana `environments/production/<element>`
  i dowiązania instalacji (`install_link`), którego używają konfiguracje serwera MCP.
- `rollback`: produkcja wraca do wydania sprzed ostatniej zmiany (kolumna `poprzednie` dziennika), po kontroli stanu.
- `status`, `prune`: stan środowisk i usuwanie starych wydań (zostają wydania środowisk, używane przez procesy i młodsze niż `min_age_days`).

Kody wyjścia: 0 sukces, 1 operacja odrzucona albo nieudana (powód na stderr), 2 błędne wywołanie.
"""
from __future__ import annotations

import argparse
import configparser
import contextlib
import datetime
import errno
import fcntl
import hashlib
import io
import json
import os
import pwd
import shutil
import subprocess
import sys
import tarfile
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

PROJECT = Path("/danaco-nexus/danaco-projects/danaco-code-cli/danaco-code-mcp")
RECIPE_PATH = "deploy/release.conf"
ENVIRONMENTS = ("staging", "production")
LOG_HEADER = "czas_utc\takcja\telement\tetap\twydanie\tcommit\twynik\tkonto\tpoprzednie\n"
ACL_ATTRIBUTES = ("system.posix_acl_access", "system.posix_acl_default")
HEALTH_TIMEOUT_S = 90
RELEASE_CHECK = "danaco-release-check"


class ReleaseError(Exception):
    """Wyjątek ReleaseError oznacza operację wydania odrzuconą albo nieudaną; komunikat podaje powód."""


@dataclass(frozen=True)
class Element:
    """Klasa opisuje element wydawany na serwerze według sekcji `[element:<nazwa>]` pliku `release.conf`."""

    name: str
    parts: tuple[str, ...]
    exclude: tuple[str, ...]
    entrypoint: str
    python: str
    min_tools: int
    install_link: str


@dataclass(frozen=True)
class Recipe:
    """Klasa opisuje przepis wydania: elementy i zasady przechowywania wydań."""

    keep: int
    min_age_days: float
    elements: tuple[Element, ...]


def read_recipe(text: str) -> Recipe:
    """Funkcja czyta przepis wydania z tekstu pliku `release.conf`; brak pola albo zła wartość to ReleaseError."""
    parser = configparser.ConfigParser(interpolation=None)
    try:
        parser.read_string(text)
        release = parser["release"]
        elements = tuple(Element(name=section.split(":", 1)[1], parts=tuple(parser[section]["parts"].split()),
                                 exclude=tuple(parser[section].get("exclude", "").split()), entrypoint=parser[section]["entrypoint"],
                                 python=parser[section].get("python", sys.executable), min_tools=parser[section].getint("min_tools", 1),
                                 install_link=parser[section].get("install_link", ""))
                         for section in parser.sections() if section.startswith("element:"))
        recipe = Recipe(keep=release.getint("keep", 5), min_age_days=release.getfloat("min_age_days", 7), elements=elements)
    except (configparser.Error, KeyError, ValueError) as error:
        raise ReleaseError(f"Niepoprawny plik {RECIPE_PATH}: {error}") from error
    if not recipe.elements or recipe.keep < 1:
        raise ReleaseError(f"Plik {RECIPE_PATH} musi opisać co najmniej jeden element, a pole keep musi być dodatnie.")
    return recipe


class Project:
    """Klasa wskazuje katalogi projektu według standardu: repozytorium, wydania, środowiska, dziennik i blokadę."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.repository = root / "repository"
        self.releases = root / "releases"
        self.environments = root / "environments"
        self.log_path = root / "logs" / "deployments.tsv"
        self.lock_path = root / ".deployments.lock"

    def link(self, environment: str, element: str) -> Path:
        """Metoda zwraca dowiązanie elementu w środowisku (`environments/<środowisko>/<element>`)."""
        return self.environments / environment / element

    def current(self, environment: str, element: str) -> str:
        """Metoda zwraca nazwę wydania wskazywanego przez środowisko albo pusty napis."""
        link = self.link(environment, element)
        return Path(os.readlink(link)).name if link.is_symlink() else ""

    def release(self, name: str) -> Path:
        """Metoda zwraca katalog wydania; brak wydania albo jego manifestu to ReleaseError."""
        path = self.releases / name
        if "/" in name or not name or not (path / "manifest.json").is_file():
            raise ReleaseError(f"Nie ma wydania {name!r} w {self.releases}.")
        return path


@contextlib.contextmanager
def locked(project: Project) -> Iterator[None]:
    """Menedżer kontekstu trzyma wyłączną blokadę `.deployments.lock`; trwająca inna operacja wydania to ReleaseError."""
    with open(project.lock_path, "a+b") as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            if error.errno in (errno.EAGAIN, errno.EACCES):
                raise ReleaseError("Trwa inna operacja wydania (blokada .deployments.lock).") from None
            raise
        try:
            yield
        finally:
            fcntl.flock(stream, fcntl.LOCK_UN)


def account() -> str:
    """Funkcja zwraca nazwę konta, które wykonuje operację (przy sudo: konto wywołujące)."""
    with contextlib.suppress(KeyError):
        return pwd.getpwuid(int(os.environ.get("SUDO_UID", os.getuid()))).pw_name
    return str(os.getuid())


def log(project: Project, action: str, element: str, stage: str, release: str, commit: str, result: str, previous: str = "") -> None:
    """Funkcja dopisuje wiersz do dziennika `logs/deployments.tsv` (nagłówek powstaje, gdy plik jest pusty)."""
    project.log_path.parent.mkdir(parents=True, exist_ok=True)
    clean = [str(value).replace("\t", " ").replace("\n", " ") for value in (action, element, stage, release, commit, result, account(), previous)]
    stamp = datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    with open(project.log_path, "a", encoding="utf-8") as stream:
        if stream.tell() == 0:
            stream.write(LOG_HEADER)
        stream.write("\t".join([stamp, *clean]) + "\n")


def git(repository: Path, *arguments: str) -> str:
    """Funkcja uruchamia git w repozytorium i zwraca standardowe wyjście; błąd git to ReleaseError."""
    done = subprocess.run(["git", "-C", str(repository), *arguments], capture_output=True, text=True, check=False)
    if done.returncode != 0:
        raise ReleaseError(f"git {' '.join(arguments)}: {done.stderr.strip()[-400:]}")
    return done.stdout


def resolve_commit(repository: Path, reference: str, fetch: bool = True) -> str:
    """Funkcja zwraca pełny identyfikator commita; commit spoza `origin/main` (na przykład niewypchnięty) jest odrzucany."""
    if fetch:
        git(repository, "fetch", "--quiet", "origin", "main")
    commit = git(repository, "rev-parse", "--verify", f"{reference}^{{commit}}").strip()
    done = subprocess.run(["git", "-C", str(repository), "merge-base", "--is-ancestor", commit, "origin/main"], capture_output=True, check=False)
    if done.returncode != 0:
        raise ReleaseError(f"Commit {commit[:12]} nie jest w origin/main: wydanie powstaje wyłącznie z zatwierdzonego kodu wypchniętego na GitHub.")
    return commit


def recipe_of(repository: Path, commit: str) -> Recipe:
    """Funkcja czyta przepis wydania z commita (a nie z drzewa roboczego)."""
    return read_recipe(git(repository, "show", f"{commit}:{RECIPE_PATH}"))


def seal(path: Path) -> None:
    """Funkcja nadaje prawa „tylko do odczytu”: bez rozszerzonych ACL, katalogi i pliki wykonywalne 0555, pozostałe 0444; pod kontem root konto i grupa plików to root."""
    for item in [path, *path.rglob("*")]:
        if item.is_symlink():
            continue
        for attribute in ACL_ATTRIBUTES:
            with contextlib.suppress(OSError):
                os.removexattr(item, attribute)
        executable = item.is_dir() or item.stat().st_mode & 0o100
        if os.geteuid() == 0:
            os.chown(item, 0, 0)
        os.chmod(item, 0o555 if executable else 0o444)


def unseal(path: Path) -> None:
    """Funkcja przywraca prawo zapisu konta pliku, aby katalog wydania dało się usunąć."""
    for item in [path, *path.rglob("*")]:
        if not item.is_symlink():
            with contextlib.suppress(OSError):
                os.chmod(item, item.stat().st_mode | 0o200)


def remove_release(path: Path) -> None:
    """Funkcja usuwa katalog wydania (także zapieczętowany)."""
    unseal(path)
    shutil.rmtree(path, ignore_errors=True)


def digest(path: Path) -> str:
    """Funkcja zwraca sumę SHA-256 pliku."""
    value = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            value.update(block)
    return value.hexdigest()


def extract(repository: Path, commit: str, parts: tuple[str, ...], target: Path) -> None:
    """Funkcja rozpakowuje ścieżki commita (`git archive`) do katalogu; archiwum zawiera tylko pliki i katalogi commita."""
    data = subprocess.run(["git", "-C", str(repository), "archive", "--format=tar", commit, "--", *parts], capture_output=True, check=False)
    if data.returncode != 0:
        raise ReleaseError("git archive: " + data.stderr.decode("utf-8", "replace").strip()[-400:])
    with tarfile.open(fileobj=io.BytesIO(data.stdout)) as archive:
        archive.extractall(target, filter="data")


def build(project: Project, reference: str = "origin/main", fetch: bool = True, now: datetime.datetime | None = None) -> Path:
    """Funkcja buduje wydanie z commita `origin/main` i zwraca jego katalog; wydanie istniejące dla tego commita jest odrzucane jako zbędne."""
    commit = resolve_commit(project.repository, reference, fetch)
    recipe = recipe_of(project.repository, commit)
    stamp = (now or datetime.datetime.now(datetime.UTC)).strftime("%Y%m%d-%H%M%S")
    name = f"{stamp}-{commit[:12]}"
    project.releases.mkdir(parents=True, exist_ok=True)
    if any(item.name.endswith("-" + commit[:12]) for item in project.releases.iterdir() if (item / "manifest.json").is_file()):
        raise ReleaseError(f"Wydanie commita {commit[:12]} już istnieje; użyj go w stage.")
    final, staging = project.releases / name, project.releases / (name + ".new")
    remove_release(staging)
    try:
        parts = tuple(sorted({part for element in recipe.elements for part in element.parts}))
        extract(project.repository, commit, parts, staging)
        for element in recipe.elements:
            for pattern in element.exclude:
                for item in sorted(staging.rglob(pattern), reverse=True):
                    if item.is_dir():
                        shutil.rmtree(item)
        python = recipe.elements[0].python
        done = subprocess.run([python, "-m", "compileall", "-q", "-j", "1", "-s", str(staging), "-p", str(final), str(staging)],
                              capture_output=True, text=True, check=False)
        if done.returncode != 0:
            raise ReleaseError("compileall: " + (done.stdout + done.stderr).strip()[-1500:])
        files = {str(item.relative_to(staging)): digest(item) for item in sorted(staging.rglob("*")) if item.is_file() and "__pycache__" not in item.parts}
        manifest = {"release": name, "commit": commit, "created_utc": stamp, "built_by": account(),
                    "elements": [element.__dict__ | {"parts": list(element.parts), "exclude": list(element.exclude)} for element in recipe.elements],
                    "files": files}
        (staging / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        seal(staging)
        staging.rename(final)
    except BaseException:
        remove_release(staging)
        raise
    for element in recipe.elements:
        log(project, "build", element.name, "releases", name, commit, "ok")
    return final


def manifest(release: Path) -> dict:
    """Funkcja zwraca manifest wydania."""
    return json.loads((release / "manifest.json").read_text(encoding="utf-8"))


def element_of(release: Path, name: str) -> Element:
    """Funkcja zwraca opis elementu z manifestu wydania; brak elementu to ReleaseError."""
    for item in manifest(release)["elements"]:
        if item["name"] == name:
            return Element(**{**item, "parts": tuple(item["parts"]), "exclude": tuple(item["exclude"])})
    raise ReleaseError(f"Wydanie {release.name} nie zawiera elementu {name}.")


def verify_files(release: Path) -> None:
    """Funkcja porównuje pliki wydania z sumami manifestu; zmieniony, brakujący albo dodany plik to ReleaseError."""
    expected = manifest(release)["files"]
    present = {str(item.relative_to(release)) for item in release.rglob("*") if item.is_file() and "__pycache__" not in item.parts}
    present.discard("manifest.json")
    changed = sorted(path for path, value in expected.items() if not (release / path).is_file() or digest(release / path) != value)
    added = sorted(present - set(expected))
    if changed or added:
        raise ReleaseError(f"Wydanie {release.name} różni się od manifestu: zmienione {changed[:5]}, dodane {added[:5]}.")


def health_check(release: Path, element: Element) -> int:
    """Funkcja uruchamia serwer MCP wydania po stdio (`initialize`, `tools/list`) i zwraca liczbę narzędzi; błąd startu, kod wyjścia różny od 0 albo za mało narzędzi to ReleaseError."""
    verify_files(release)
    requests = ('{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}\n'
                '{"jsonrpc":"2.0","id":2,"method":"tools/list"}\n')
    try:
        done = subprocess.run([element.python, "-B", str(release / element.entrypoint)], input=requests, capture_output=True, text=True,
                              timeout=HEALTH_TIMEOUT_S, cwd="/", check=False)
    except subprocess.TimeoutExpired:
        raise ReleaseError(f"Serwer wydania {release.name} nie zakończył kontroli stanu w {HEALTH_TIMEOUT_S} s.") from None
    count = -1
    for line in done.stdout.splitlines():
        with contextlib.suppress(ValueError, KeyError, TypeError):
            message = json.loads(line)
            if message.get("id") == 2:
                count = len(message["result"]["tools"])
    if done.returncode != 0 or count < element.min_tools:
        raise ReleaseError(f"Kontrola stanu wydania {release.name} nieudana (kod {done.returncode}, narzędzi {count}, wymagane {element.min_tools}):\n"
                           + done.stderr.strip()[-1500:])
    return count


def point(link: Path, target: str) -> str:
    """Funkcja atomowo ustawia dowiązanie `link` na `target` i zwraca poprzedni cel (pusty napis, gdy dowiązania nie było)."""
    previous = os.readlink(link) if link.is_symlink() else ""
    if link.exists() and not link.is_symlink():
        raise ReleaseError(f"{link} istnieje i nie jest dowiązaniem; przenieś go ręcznie przed wdrożeniem.")
    link.parent.mkdir(parents=True, exist_ok=True)
    temporary = link.with_name(link.name + ".link-new")
    with contextlib.suppress(FileNotFoundError):
        temporary.unlink()
    temporary.symlink_to(target)
    os.replace(temporary, link)
    return previous


def switch(project: Project, environment: str, element: str, release: Path) -> str:
    """Funkcja wskazuje wydanie w środowisku (cel względny `../../releases/<wydanie>`) i zwraca nazwę poprzedniego wydania."""
    return Path(point(project.link(environment, element), f"../../releases/{release.name}")).name


def stage(project: Project, name: str, element: str) -> int:
    """Funkcja sprawdza wydanie i wskazuje je w stagingu; zwraca liczbę narzędzi z kontroli stanu."""
    release = project.release(name)
    commit = manifest(release)["commit"]
    try:
        count = health_check(release, element_of(release, element))
    except ReleaseError:
        log(project, "stage", element, "staging", name, commit, "kontrola-stanu-nieudana")
        raise
    previous = switch(project, "staging", element, release)
    log(project, "stage", element, "staging", name, commit, "ok", previous)
    return count


def release_check(project: Project) -> None:
    """Funkcja uruchamia `danaco-release-check` dla repozytorium projektu; niegotowość to ReleaseError z powodami."""
    if shutil.which(RELEASE_CHECK) is None:
        raise ReleaseError(f"Brak programu {RELEASE_CHECK}; promocja na produkcję wymaga kontroli gotowości.")
    done = subprocess.run([RELEASE_CHECK, str(project.repository), "--json"], capture_output=True, text=True, check=False)
    if done.returncode != 0:
        raise ReleaseError(f"{RELEASE_CHECK}: projekt niegotowy do wydania:\n" + (done.stdout + done.stderr).strip()[-1500:])


def promote(project: Project, element: str, check_readiness: bool = True) -> str:
    """Funkcja przenosi wydanie ze stagingu na produkcję i ustawia dowiązanie instalacji; zwraca nazwę wydania."""
    name = project.current("staging", element)
    if not name:
        raise ReleaseError(f"Staging nie wskazuje wydania elementu {element}; najpierw stage.")
    release = project.release(name)
    commit = manifest(release)["commit"]
    details = element_of(release, element)
    try:
        health_check(release, details)
        if check_readiness:
            release_check(project)
    except ReleaseError:
        log(project, "promote", element, "production", name, commit, "odrzucono")
        raise
    previous = switch(project, "production", element, release)
    if details.install_link:
        point(Path(details.install_link), str(project.link("production", element)))
    log(project, "promote", element, "production", name, commit, "ok", previous)
    return name


def previous_production(project: Project, element: str) -> str:
    """Funkcja zwraca wydanie produkcji sprzed bieżącego (kolumna `poprzednie` ostatniej udanej zmiany produkcji)."""
    if not project.log_path.is_file():
        return ""
    current = project.current("production", element)
    for row in reversed(project.log_path.read_text(encoding="utf-8").splitlines()[1:]):
        fields = row.split("\t")
        if len(fields) == 9 and fields[2] == element and fields[3] == "production" and fields[6] == "ok" and fields[4] == current:
            return fields[8]
    return ""


def rollback(project: Project, element: str) -> str:
    """Funkcja przywraca na produkcji wydanie sprzed ostatniej zmiany (po kontroli stanu) i zwraca jego nazwę."""
    name = previous_production(project, element)
    if not name:
        raise ReleaseError(f"Brak poprzedniego wydania produkcji elementu {element} w dzienniku.")
    release = project.release(name)
    health_check(release, element_of(release, element))
    previous = switch(project, "production", element, release)
    log(project, "rollback", element, "production", name, manifest(release)["commit"], "ok", previous)
    return name


def releases_in_use(releases: Path) -> set[str]:
    """Funkcja zwraca nazwy wydań używanych przez działające procesy (katalog roboczy, plik programu, otwarte pliki, środowisko, wiersz polecenia)."""
    found: set[str] = set()
    prefix = str(releases) + "/"
    for proc in Path("/proc").iterdir():
        if not proc.name.isdigit():
            continue
        paths: list[str] = []
        for link in (proc / "cwd", proc / "exe"):
            with contextlib.suppress(OSError):
                paths.append(os.readlink(link))
        with contextlib.suppress(OSError):
            paths += [os.readlink(item) for item in (proc / "fd").iterdir()]
        for name in ("environ", "cmdline"):
            with contextlib.suppress(OSError):
                paths += (proc / name).read_bytes().decode("utf-8", "replace").split("\0")
        found.update(path[path.find(prefix) + len(prefix):].split("/")[0] for path in paths if prefix in path)
    return found


def prune(project: Project, recipe: Recipe) -> list[str]:
    """Funkcja usuwa stare wydania ponad `keep`; wydania środowisk, używane przez procesy i młodsze niż `min_age_days` zostają. Zwraca usunięte nazwy."""
    releases = sorted((item for item in project.releases.iterdir() if (item / "manifest.json").is_file()), key=lambda item: item.name, reverse=True)
    protected = {project.current(environment, element.name) for environment in ENVIRONMENTS for element in recipe.elements}
    protected |= releases_in_use(project.releases)
    removed = []
    for old in releases[recipe.keep:]:
        if old.name in protected or time.time() - old.stat().st_mtime < recipe.min_age_days * 86400:
            continue
        remove_release(old)
        removed.append(old.name)
        log(project, "prune", "-", "releases", old.name, manifest_commit(old), "ok")
    return removed


def manifest_commit(release: Path) -> str:
    """Funkcja zwraca commit wydania albo pusty napis, gdy manifestu już nie ma."""
    with contextlib.suppress(OSError, ValueError, KeyError):
        return manifest(release)["commit"]
    return ""


def status(project: Project, recipe: Recipe) -> str:
    """Funkcja zwraca opis stanu: wydania środowisk każdego elementu i liczba wydań."""
    rows = [f"{element.name}: staging={project.current('staging', element.name) or '-'} production={project.current('production', element.name) or '-'}"
            for element in recipe.elements]
    count = sum(1 for item in project.releases.iterdir() if (item / "manifest.json").is_file()) if project.releases.is_dir() else 0
    return "\n".join([*rows, f"wydań w {project.releases}: {count}"])


def default_element(project: Project, recipe_text: str | None = None) -> tuple[Recipe, str]:
    """Funkcja czyta przepis z `origin/main` repozytorium projektu i zwraca go z nazwą pierwszego elementu."""
    recipe = read_recipe(recipe_text if recipe_text is not None else git(project.repository, "show", f"origin/main:{RECIPE_PATH}"))
    return recipe, recipe.elements[0].name


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--project", type=Path, default=PROJECT, help="katalog projektu (domyślnie katalog danaco-code-mcp)")
    commands = parser.add_subparsers(dest="command", required=True)
    built = commands.add_parser("build", help="buduje wydanie z commita origin/main")
    built.add_argument("--commit", default="origin/main", help="commit albo odniesienie obecne w origin/main (domyślnie origin/main)")
    built.add_argument("--no-fetch", action="store_true", help="bez git fetch przed budową")
    staged = commands.add_parser("stage", help="kontrola stanu i wskazanie wydania w stagingu")
    staged.add_argument("release", help="nazwa katalogu wydania w releases/")
    promoted = commands.add_parser("promote", help="przeniesienie wydania ze stagingu na produkcję")
    promoted.add_argument("--skip-release-check", action="store_true", help="bez danaco-release-check (wyłącznie testy)")
    commands.add_parser("rollback", help="powrót produkcji do poprzedniego wydania")
    commands.add_parser("status", help="stan środowisk")
    commands.add_parser("prune", help="usuwa stare wydania")
    options = parser.parse_args(argv)
    project = Project(options.project)
    try:
        if options.command == "status":
            print(status(project, default_element(project)[0]))
            return 0
        with locked(project):
            if options.command == "build":
                print(f"Zbudowano wydanie {build(project, options.commit, fetch=not options.no_fetch).name}.")
                return 0
            recipe, element = default_element(project)
            if options.command == "stage":
                print(f"Staging: {options.release} (kontrola stanu: {stage(project, options.release, element)} narzędzi).")
            elif options.command == "promote":
                print(f"Produkcja: {promote(project, element, check_readiness=not options.skip_release_check)}. Następny krok: nowe sesje używają wydania.")
            elif options.command == "rollback":
                print(f"Produkcja przywrócona do wydania {rollback(project, element)}.")
            else:
                print("Usunięte wydania: " + (", ".join(prune(project, recipe)) or "brak"))
    except ReleaseError as error:
        print(str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
