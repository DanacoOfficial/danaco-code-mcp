# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           deploy/deploy_backup.py
# Responsibility:   Kopia plików konfiguracji przed wdrożeniem serwera MCP `Danaco`, wycofanie z kopii i zapis atomowy z zachowaniem praw pliku.
# Dependencies:     deploy/releases.py, deploy/deploy_tables.py
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-08
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Kopia i wycofanie wdrożenia konfiguracji serwera MCP `Danaco`.

Kopia to katalog w `BACKUP_DIRECTORY` z archiwum tar plików (konto, grupa i prawa), wykazem ACL z `getfacl`, manifestem ścieżek i celem
dowiązania instalacji sprzed `--apply`. Wycofanie przywraca pliki, ACL i dowiązanie oraz usuwa pliki utworzone przez wdrożenie."""
from __future__ import annotations

import contextlib
import datetime
import os
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import releases  # Moduł wydań leży w tym samym katalogu co skrypt.
from deploy_tables import BACKUP_DIRECTORY, INSTALL_DIRECTORY, PREVIOUS_LINK_FILE


def release_name() -> str:
    """Zwraca znacznik czasu kopii konfiguracji w postaci `RRRRMMDD-GGMMSS`."""
    return datetime.datetime.now().strftime("%Y%m%d-%H%M%S")


def backup(paths: list[Path]) -> Path:
    """Zapisuje kopię plików przed zapisem (tar z kontem, grupą i prawami, ACL, manifest ścieżek) i zwraca katalog kopii."""
    BACKUP_DIRECTORY.mkdir(mode=0o700, exist_ok=True)
    target = BACKUP_DIRECTORY / release_name()
    target.mkdir(mode=0o700)
    existing = [path for path in paths if path.exists()]
    with tarfile.open(target / "files.tar", "w") as archive:
        for path in existing:
            archive.add(str(path), recursive=False)
    acl = subprocess.run(["getfacl", "-p", "--absolute-names", *map(str, existing)], capture_output=True, text=True, check=False,
                         stdin=subprocess.DEVNULL).stdout if existing else ""
    (target / "acl.txt").write_text(acl, encoding="utf-8")
    (target / "manifest.txt").write_text("\n".join(f"{'existing' if p.exists() else 'new'}\t{p}" for p in paths) + "\n", encoding="utf-8")
    if INSTALL_DIRECTORY.is_symlink():
        (target / PREVIOUS_LINK_FILE).write_text(os.readlink(INSTALL_DIRECTORY) + "\n", encoding="utf-8")
    return target


def rollback(name: str) -> int:
    """Przywraca pliki z kopii `name` (konto, grupa i prawa z tar, ACL z getfacl), usuwa pliki nowe z manifestu i zwraca kod wyjścia."""
    source = BACKUP_DIRECTORY / name
    if not (source / "files.tar").is_file():
        print(f"Brak kopii {source}.", file=sys.stderr)
        return 2
    with tarfile.open(source / "files.tar") as archive:
        archive.extractall("/", filter="fully_trusted")  # Kopię własną wdrożenia zapisał root.
    subprocess.run(["setfacl", "--restore", str(source / "acl.txt")], check=False)
    for row in (source / "manifest.txt").read_text(encoding="utf-8").splitlines():
        state, _, path = row.partition("\t")
        if state == "new" and path:
            with contextlib.suppress(FileNotFoundError):
                os.unlink(path)
    previous = source / PREVIOUS_LINK_FILE
    if previous.is_file():
        restore_install_link(Path(previous.read_text(encoding="utf-8").strip()))
    print(f"Przywrócono pliki z {source}. Następny krok: danaco-code-cli-admin render.")
    return 0


def restore_install_link(target: Path) -> None:
    """Atomowo przywraca dowiązanie instalacji do celu sprzed `--apply`; brak celu pozostawia dowiązanie bez zmian."""
    if not target.is_dir():
        print(f"Wydanie {target} nie istnieje; dowiązanie instalacji bez zmian.", file=sys.stderr)
        return
    releases.point(INSTALL_DIRECTORY, str(target))


def write_preserving(path: Path, text: str) -> None:
    """Zapisuje plik atomowo z zachowaniem konta, grupy, trybu i ACL (xattr); nowy plik dostaje prawa 0644."""
    temporary = path.with_name(path.name + ".danaco-new")
    temporary.write_text(text, encoding="utf-8")
    if path.exists():
        state = path.stat()
        shutil.copystat(path, temporary)
        os.chown(temporary, state.st_uid, state.st_gid)
        os.utime(temporary, None)
    else:
        os.chmod(temporary, 0o644)
    os.replace(temporary, path)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
