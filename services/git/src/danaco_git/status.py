# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git/src/danaco_git/status.py
# Responsibility:   Stan repozytorium.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Stan repozytorium: gałąź, śledzenie zdalne oraz zmiany indeksowane, nieindeksowane, nieśledzone i konfliktowe."""
from __future__ import annotations

import re
from typing import Any

from danaco_git import repo

KIND_NAMES = {"M": "modified", "A": "added", "D": "deleted", "R": "renamed", "C": "copied", "T": "typechange", "U": "unmerged"}
UNMERGED = {"DD", "AU", "UD", "UA", "DU", "AA", "UU"}
_BRANCH = re.compile(r"^(?P<name>.+?)(?:\.\.\.(?P<upstream>\S+))?(?: \[(?P<track>[^\]]*)\])?$")


def parse_branch(line: str) -> dict[str, Any]:
    """Rozbiera wiersz `## …` z `status --porcelain -b`: nazwa, upstream, ahead, behind, odłączony HEAD, brak rewizji."""
    text = line[3:] if line.startswith("## ") else line
    info: dict[str, Any] = {"branch": "", "upstream": "", "ahead": 0, "behind": 0, "detached": False, "initial": False}
    if text.startswith("No commits yet on "):
        info.update(branch=text.removeprefix("No commits yet on "), initial=True)
        return info
    if text.startswith("HEAD (no branch)"):
        info.update(branch="HEAD", detached=True)
        return info
    match = _BRANCH.match(text)
    if match is None:
        info["branch"] = text
        return info
    info["branch"], info["upstream"] = match["name"], match["upstream"] or ""
    for key, number in re.findall(r"(ahead|behind) (\d+)", match["track"] or ""):
        info[key] = int(number)
    return info


def parse_entries(output: str) -> tuple[dict[str, Any], list[dict[str, str]]]:
    """Rozdziela wynik `status --porcelain=v1 -b -z` na opis gałęzi i listę wpisów (`code`, `path`, `from`)."""
    parts = output.split("\0")
    info = parse_branch(parts[0]) if parts and parts[0].startswith("## ") else parse_branch("")
    entries: list[dict[str, str]] = []
    index = 1
    while index < len(parts):
        item = parts[index]
        index += 1
        if len(item) < 4:
            continue
        entry = {"code": item[:2], "path": item[3:], "from": ""}
        if "R" in entry["code"] or "C" in entry["code"]:
            entry["from"] = parts[index] if index < len(parts) else ""
            index += 1
        entries.append(entry)
    return info, entries


def _kind(letter: str) -> str:
    return KIND_NAMES.get(letter, letter)


def read(root: str, untracked: str = "normal") -> dict[str, Any]:
    output = repo.run(root, ["status", "--porcelain=v1", "-b", "-z", f"--untracked-files={untracked}"])
    info, entries = parse_entries(output)
    staged: list[dict[str, str]] = []
    unstaged: list[dict[str, str]] = []
    untracked_paths: list[str] = []
    conflicts: list[str] = []
    for entry in entries:
        code, path = entry["code"], entry["path"]
        if code == "??":
            untracked_paths.append(path)
        elif code in UNMERGED:
            conflicts.append(path)
        else:
            if code[0] != " ":
                staged.append({"path": path, "status": _kind(code[0]), **({"from": entry["from"]} if entry["from"] else {})})
            if code[1] != " ":
                unstaged.append({"path": path, "status": _kind(code[1])})
    changes = len(staged) + len(unstaged) + len(untracked_paths) + len(conflicts)
    return {**info, "repo": root, "staged": staged, "unstaged": unstaged, "untracked": untracked_paths, "conflicts": conflicts,
            "changes": changes, "clean": changes == 0}


def render(state: dict[str, Any], limit: int) -> str:
    head = f"gałąź {state['branch']}"
    if state["detached"]:
        head = "HEAD odłączony"
    if state["initial"]:
        head += " (brak rewizji)"
    if state["upstream"]:
        head += f" → {state['upstream']} (przód {state['ahead']}, tył {state['behind']})"
    lines = [head]

    def group(title: str, items: list[Any], label: Any) -> None:
        if items:
            shown = ", ".join(label(item) for item in items[:limit])
            more = f" … (+{len(items) - limit})" if len(items) > limit else ""
            lines.append(f"{title} ({len(items)}): {shown}{more}")

    group("indeksowane", state["staged"], lambda item: f"{item['status']} {item['path']}")
    group("nieindeksowane", state["unstaged"], lambda item: f"{item['status']} {item['path']}")
    group("nieśledzone", state["untracked"], str)
    group("konflikty", state["conflicts"], str)
    if state["clean"]:
        lines.append("brak zmian")
    return "\n".join(lines)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
