# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git/src/danaco_git/writes.py
# Responsibility:   Operacje zapisu pod polityką zapisów w repozytorium.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Operacje zapisu pod polityką zapisów w repozytorium: wykaz, tworzenie i przełączanie gałęzi oraz rewizja z jawną listą plików albo `all`.

Moduł nie wykonuje push, force, usuwania gałęzi ani obejścia haków (`--no-verify`)."""
from __future__ import annotations

import os
from typing import Any

from danaco_git import policy, repo, status

BRANCH_FORMAT = "\x1f".join(("%(HEAD)", "%(refname:short)", "%(objectname:short)", "%(upstream:short)", "%(upstream:track,nobracket)",
                             "%(contents:subject)"))


def list_branches(root: str) -> list[dict[str, Any]]:
    output = repo.run(root, ["for-each-ref", f"--format={BRANCH_FORMAT}", "refs/heads"])
    branches = []
    for line in output.splitlines():
        head, name, short, upstream, track, subject = (line.split("\x1f") + [""] * 6)[:6]
        branches.append({"name": name, "current": head == "*", "hash": short, "upstream": upstream, "track": track, "subject": subject})
    return branches


def create_branch(root: str, name: str, start_point: str = "", switch: bool = False) -> dict[str, Any]:
    branch = repo.branch_name(root, name)
    base = [repo.revision(start_point, "start_point")] if start_point else []
    if switch:
        repo.run(root, ["switch", "-c", branch, *base], readonly=False)
    else:
        repo.run(root, ["branch", branch, *base], readonly=False)
    return {"action": "create", "name": branch, "current": repo.current_branch(root)}


def switch_branch(root: str, name: str) -> dict[str, Any]:
    branch = repo.branch_name(root, name)
    repo.run(root, ["switch", "--no-guess", branch], readonly=False)
    return {"action": "switch", "name": branch, "current": repo.current_branch(root)}


def _changed_paths(root: str) -> list[str]:
    _, entries = status.parse_entries(repo.run(root, ["status", "--porcelain=v1", "-b", "-z", "--untracked-files=all"]))
    return [name for entry in entries for name in (entry["path"], entry["from"]) if name]


def _check_state(root: str) -> str:
    """Odrzuca rewizję w trakcie rebase/cherry-pick/revert, przy odłączonym HEAD, na gałęzi chronionej i przy niescalonych konfliktach."""
    operation = repo.operation_in_progress(root)
    if operation:
        raise repo.GitError("permission", f"Trwa operacja {operation}: rewizja jest niedostępna (gałąź docelowa nie jest weryfikowana).",
                            "Zakończ albo przerwij operację poza narzędziem.")
    branch = repo.head_branch(root)
    if not branch:
        raise repo.GitError("permission", "HEAD jest odłączony: rewizja jest niedostępna, bo gałąź docelowa jest nieznana.",
                            "Utwórz gałąź roboczą narzędziem GitBranch i wykonaj rewizję na niej.")
    policy.check_branch(branch)
    if repo.run(root, ["ls-files", "--unmerged", "-z"]).strip("\0"):
        raise repo.GitError("permission", "Repozytorium zawiera niescalone konflikty: rewizja zatwierdziłaby znaczniki konfliktu.",
                            "Rozwiąż konflikty i zaindeksuj pliki poza narzędziem, a potem ponów rewizję.")
    return branch


def _rollback(root: str, snapshot: str, head_before: str, lock_existed: bool, error: repo.GitError) -> None:
    """Po nieudanej rewizji przywraca indeks z zapisanego drzewa; po limicie czasu usuwa `index.lock` utworzony przez to wywołanie."""
    try:
        if repo.run(root, ["rev-parse", "--verify", "--quiet", "HEAD"], allow_failure=True).strip() == head_before:
            if error.code == "timeout":
                lock = os.path.join(repo.git_directory(root), "index.lock")
                if not lock_existed and os.path.exists(lock):
                    os.unlink(lock)
            repo.run(root, ["read-tree", snapshot], readonly=False)
    except (repo.GitError, OSError):
        pass


def commit(root: str, message: str, files: list[str] | None = None, everything: bool = False) -> dict[str, Any]:
    """Tworzy rewizję. Wymaga dokładnie jednego z: `files` (jawna lista) albo `everything` (cały stan roboczy).

    Każdy plik objęty rewizją (także z rozwiniętego katalogu) przechodzi kontrolę poświadczeń i ścieżek chronionych; błąd przywraca indeks."""
    if bool(files) == everything:
        raise repo.GitError("invalid_argument", "Podaj dokładnie jedno z pól: files (jawna lista plików) albo all=true.")
    branch = _check_state(root)
    text = policy.ensure_footer(policy.check_message(message))
    selected = repo.relative_paths(root, files, op="write", tool="GitCommit") if files else []
    policy.check_files(selected, root)
    head_before = repo.run(root, ["rev-parse", "--verify", "--quiet", "HEAD"], allow_failure=True).strip()
    snapshot = repo.run(root, ["write-tree"], readonly=False).strip()
    lock_existed = os.path.exists(os.path.join(repo.git_directory(root), "index.lock"))
    try:
        if selected:
            repo.run(root, ["add", "--", *selected], readonly=False)
            scope = ["--only", "--", *selected]
        else:
            policy.check_files(_changed_paths(root), root)
            repo.run(root, ["add", "--all"], readonly=False)
            scope = []
        listing = ["diff", "--cached", "--name-only", "-z", "--no-renames", *(["--", *selected] if selected else [])]
        pending = repo.run(root, listing, readonly=False)
        names = [name for name in pending.split("\0") if name]
        policy.check_files(names, root)
        if not names:
            raise repo.GitError("no_match", "Brak zmian do rewizji w wybranym zakresie.")
        repo.run(root, ["commit", "--file=-", *scope], stdin=text, readonly=False)
    except repo.GitError as error:
        _rollback(root, snapshot, head_before, lock_existed, error)
        raise
    commit_hash = repo.run(root, ["rev-parse", "HEAD"]).strip()
    shown = ["show", "--no-color", "--no-ext-diff", "--no-textconv", "--no-renames", "--format="]
    excluded, _ = repo.protected_pathspecs(root, [*shown, commit_hash])
    patch = repo.run(root, [*shown, "--unified=3", commit_hash, "--", *excluded])
    stat = repo.run(root, [*shown, "--shortstat", commit_hash, "--", *excluded]).strip()
    return {"hash": commit_hash, "short": commit_hash[:9], "branch": branch, "subject": text.splitlines()[0], "file_count": len(names),
            "stat": stat, "patch": patch}

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
