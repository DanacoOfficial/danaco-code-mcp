# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           deploy/release_model.py
# Responsibility:   Model of server releases: release recipe, project directories, operation lock, deployment log, git access and release sealing.
# Dependencies:     deploy/release.conf, git, packages/core/src/danaco_core/mcp_environment.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Model wydań serwerowych projektu używany przez `deploy/releases.py`.

Moduł opisuje przepis wydania (`release.conf`), katalogi projektu, wyłączną blokadę operacji, dziennik `logs/deployments.tsv`, dostęp do git
oraz pieczętowanie, usuwanie i rozpakowanie katalogu wydania. Każdy błąd operacji wydania jest wyjątkiem `ReleaseError`."""
from __future__ import annotations

import configparser
import contextlib
import datetime
import errno
import fcntl
import hashlib
import io
import os
import pwd
import shutil
import subprocess
import sys
import tarfile
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parents[1]
if str(REPOSITORY / "packages" / "core" / "src") not in sys.path:
    sys.path.insert(0, str(REPOSITORY / "packages" / "core" / "src"))

from danaco_core import mcp_environment  # noqa: E402

RECIPE_PATH = "deploy/release.conf"
LOG_HEADER = "czas_utc\takcja\telement\tetap\twydanie\tcommit\twynik\tkonto\tpoprzednie\n"
ACL_ATTRIBUTES = ("system.posix_acl_access", "system.posix_acl_default")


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


def expand_install_link(text: str) -> str:
    """Funkcja zamienia symbol `{programs_root}` pola `install_link` na katalog programów Danaco tego hosta."""
    return text.replace("{programs_root}", mcp_environment.programs_root())


def read_recipe(text: str) -> Recipe:
    """Funkcja czyta przepis wydania z tekstu pliku `release.conf`; brak pola albo zła wartość to ReleaseError."""
    parser = configparser.ConfigParser(interpolation=None)
    try:
        parser.read_string(text)
        release = parser["release"]
        elements = tuple(Element(name=section.split(":", 1)[1], parts=tuple(parser[section]["parts"].split()),
                                 exclude=tuple(parser[section].get("exclude", "").split()), entrypoint=parser[section]["entrypoint"],
                                 python=parser[section].get("python", sys.executable), min_tools=parser[section].getint("min_tools", 1),
                                 install_link=expand_install_link(parser[section].get("install_link", "")))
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
        """Konstruktor wyznacza katalogi projektu `root`; katalogi nie są tworzone."""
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

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
