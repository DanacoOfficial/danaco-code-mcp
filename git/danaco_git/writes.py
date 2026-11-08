# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Operacje zapisu pod polityką R15: wykaz, tworzenie i przełączanie gałęzi oraz rewizja z jawną listą plików albo `all`.

Moduł nie wykonuje push, force, usuwania gałęzi ani obejścia haków (`--no-verify`)."""
from __future__ import annotations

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
    return [entry["path"] for entry in entries]


def commit(root: str, message: str, files: list[str] | None = None, everything: bool = False) -> dict[str, Any]:
    """Tworzy rewizję. Wymaga dokładnie jednego z: `files` (jawna lista) albo `everything` (cały stan roboczy)."""
    if bool(files) == everything:
        raise repo.GitError("invalid_argument", "Podaj dokładnie jedno z pól: files (jawna lista plików) albo all=true.")
    branch = repo.current_branch(root)
    policy.check_branch(branch)
    text = policy.ensure_footer(policy.check_message(message))
    if files:
        selected = repo.relative_paths(root, files, op="write", tool="GitCommit")
        policy.check_files(selected)
        repo.run(root, ["add", "--", *selected], readonly=False)
        scope = ["--only", "--", *selected]
    else:
        policy.check_files(_changed_paths(root))
        repo.run(root, ["add", "--all"], readonly=False)
        selected, scope = [], []
    pending = repo.run(root, ["diff", "--cached", "--name-only", "-z", *(["--", *selected] if selected else [])], readonly=False)
    if not pending.strip("\0"):
        raise repo.GitError("no_match", "Brak zmian do rewizji w wybranym zakresie.")
    repo.run(root, ["commit", "--file=-", *scope], stdin=text, readonly=False)
    commit_hash = repo.run(root, ["rev-parse", "HEAD"]).strip()
    patch = repo.run(root, ["show", "--no-color", "--no-ext-diff", "--format=", "--unified=3", commit_hash])
    stat = repo.run(root, ["show", "--no-color", "--format=", "--shortstat", commit_hash]).strip()
    count = len([name for name in pending.split("\0") if name])
    return {"hash": commit_hash, "short": commit_hash[:9], "branch": branch, "subject": text.splitlines()[0], "file_count": count,
            "stat": stat, "patch": patch}
