# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git/src/danaco_git/history.py
# Responsibility:   Historia rewizji, zawartość rewizji i diff zmian (robocze, indeksowane, między rewizjami).
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Historia rewizji, zawartość rewizji i diff zmian (robocze, indeksowane, między rewizjami)."""
from __future__ import annotations

from typing import Any

from danaco_core import mcp_guard

from danaco_git import repo

FIELD, RECORD = "\x1f", "\x1e"
LOG_FORMAT = FIELD.join(("%H", "%h", "%an", "%ae", "%aI", "%s", "%D")) + "%x1e"
SHOW_FORMAT = FIELD.join(("%H", "%h", "%an", "%ae", "%aI", "%s", "%b")) + "%x1e"
LOG_KEYS = ("hash", "short", "author", "email", "date", "subject", "refs")
SHOW_KEYS = ("hash", "short", "author", "email", "date", "subject", "body")
EMPTY_HISTORY = "does not have any commits yet"


def _records(output: str, keys: tuple[str, ...]) -> list[dict[str, str]]:
    items = []
    for chunk in output.split(RECORD):
        chunk = chunk.strip("\n")
        if not chunk:
            continue
        values = chunk.split(FIELD)
        items.append(dict(zip(keys, values + [""] * (len(keys) - len(values)))))
    return items


def log(root: str, *, revision_range: str = "", paths: list[str] | None = None, author: str = "", since: str = "", until: str = "",
        grep: str = "", max_count: int = 30, skip: int = 0) -> dict[str, Any]:
    args = ["log", f"--format={LOG_FORMAT}", f"--max-count={max_count + 1}", f"--skip={skip}", "--no-color"]
    for flag, value in (("--author", author), ("--since", since), ("--until", until), ("--grep", grep)):
        if value:
            args.append(f"{flag}={value}")
    if revision_range:
        args.append(repo.revision(revision_range, "range"))
    args += ["--", *(paths or [])]
    try:
        output = repo.run(root, args)
    except repo.GitError as error:
        if EMPTY_HISTORY not in error.message:
            raise
        output = ""
    commits = _records(output, LOG_KEYS)
    more = len(commits) > max_count
    return {"commits": commits[:max_count], "count": min(len(commits), max_count), "next_skip": skip + max_count if more else None}


def render_log(data: dict[str, Any]) -> str:
    if not data["commits"]:
        return "Brak rewizji."
    lines = [f"{item['short']} {item['date'][:16].replace('T', ' ')} {item['author']}: {item['subject']}"
             + (f" ({item['refs']})" if item["refs"] else "") for item in data["commits"]]
    if data["next_skip"] is not None:
        lines.append(f"…następne od skip={data['next_skip']}")
    return "\n".join(lines)


def _numstat(root: str, prefix: list[str], suffix: list[str]) -> list[dict[str, Any]]:
    files = []
    for line in repo.run(root, [*prefix, "--numstat", "--no-renames", *suffix]).splitlines():
        parts = line.split("\t")
        if len(parts) == 3 and not mcp_guard.is_protected(parts[2], root):
            added, removed = (0 if value == "-" else int(value) for value in parts[:2])
            files.append({"path": parts[2], "added": added, "removed": removed, "binary": parts[0] == "-"})
    return files


def diff(root: str, *, staged: bool = False, base: str = "", target: str = "", paths: list[str] | None = None, stat: bool = False,
         context: int = 3) -> dict[str, Any]:
    if target and not base:
        raise repo.GitError("invalid_argument", "Pole target wymaga pola base.")
    revisions = [repo.commit_of(root, item, name) for name, item in (("base", base), ("target", target)) if item]
    if staged and target:
        raise repo.GitError("invalid_argument", "Pole staged nie łączy się z polem target.")
    prefix = ["diff", "--no-color", "--no-ext-diff", "--no-textconv", *(["--cached"] if staged else []), *revisions]
    excluded, hidden = repo.protected_pathspecs(root, prefix, paths)
    suffix = ["--", *(paths or []), *excluded]
    files = _numstat(root, prefix, suffix)
    patch = repo.run(root, [*prefix, "--no-renames", "--stat" if stat else f"--unified={context}", *suffix])
    mode = "staged" if staged else ("range" if revisions else "worktree")
    return {"mode": mode, "patch": patch, "files": files, "file_count": len(files), "added": sum(item["added"] for item in files),
            "removed": sum(item["removed"] for item in files), "empty": not files, "hidden_by_policy": hidden}


def show(root: str, *, rev: str = "HEAD", paths: list[str] | None = None, stat: bool = False, context: int = 3) -> dict[str, Any]:
    revision = repo.commit_of(root, rev)
    flag = "--stat" if stat else f"--unified={context}"
    listing = ["show", "--no-color", "--no-ext-diff", "--no-textconv", "--format=", revision]
    excluded, hidden = repo.protected_pathspecs(root, listing, paths)
    suffix = ["--", *(paths or []), *excluded]
    output = repo.run(root, ["show", "--no-color", "--no-ext-diff", "--no-textconv", "--no-renames", f"--format={SHOW_FORMAT}", flag, revision,
                             *suffix])
    meta, _, patch = output.partition(RECORD)
    fields = dict(zip(SHOW_KEYS, meta.split(FIELD) + [""] * len(SHOW_KEYS)))
    fields["body"] = fields["body"].strip()
    files = _numstat(root, ["show", "--no-color", "--format=", revision], suffix)
    return {**fields, "patch": patch.lstrip("\n"), "files": files, "file_count": len(files),
            "added": sum(item["added"] for item in files), "removed": sum(item["removed"] for item in files), "hidden_by_policy": hidden}

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
