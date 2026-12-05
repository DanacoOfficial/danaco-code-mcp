# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/tasks/src/danaco_tasks/views.py
# Responsibility:   Widoki zadań programu Tasks.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Widoki zadań programu Tasks: filtrowanie, sortowanie, widoki list|summary|board|tree, karta zadania i plik tablicy.

Moduł nie zależy od rdzenia. Tekst jest funkcją danych: wiersze rozdzielone tabulatorem, grupy z wcięciem dwóch spacji,
Markdown tylko w trybie markdown. Plik tasks.md zawiera licznik otwarte / w toku / zrobione.
"""
from __future__ import annotations

import calendar
import re
import sys
import time
from collections.abc import Callable
from typing import Any, TypedDict, Unpack

from danaco_tasks import store as ts

sys.dont_write_bytecode = True

VIEWS = ("list", "summary", "board", "tree", "timeline")
SORTS = ("priority", "updated", "created", "id")
ASSIGNEE = ts.ASSIGNEE
GROUPS = ("status", ASSIGNEE, "tag", "priority")
BOARD_ORDER = ("in_progress", "pending", "blocked", "completed", "cancelled")
LIST_FIELDS = ("id", "subject", "status", "priority", ASSIGNEE, "tags", "blockedBy", "blocks", "parent_id", "due", "activeForm",
               "done_when", "estimate_min", "updated_at", "progress")
PROGRESS_BAR_WIDTH = 10


def kv(value) -> str:
    """Zwraca wartość pary `klucz=wartość`: cudzysłów przy spacji, tabulatorze, `=` i `"`."""
    text = str(value)
    if not text or re.search(r"[\s=\"]", text):
        return '"' + text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'
    return text


def parse_time(text: str) -> float | None:
    """Zamienia czas UTC z `RRRR-MM-DD[THH:MM[:SS]][Z]` na sekundy epoki; dla pustego lub niepoprawnego zapisu zwraca None."""
    match = re.match(r"^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2})(?::(\d{2}))?)?Z?$", text or "")
    if not match:
        return None
    parts = [int(g) if g else 0 for g in match.groups()]
    try:
        return float(calendar.timegm((parts[0], parts[1], parts[2], parts[3], parts[4], parts[5], 0, 0, 0)))
    except (ValueError, OverflowError):
        return None


def unresolved(task: dict, by_id: dict) -> list[str]:
    """Blokady zadania, które nie są jeszcze zakończone ani anulowane."""
    return [b for b in task.get("blockedBy", []) if by_id.get(b, {}).get("status", "completed") not in ts.RESOLVED]


class TaskFilter(TypedDict, total=False):
    """Warunki `filter_tasks` (argumenty nazwane); brak warunku oznacza brak ograniczenia."""

    status: str
    assignee: str
    tag: str
    ready: bool
    search: str
    overdue: bool
    include_done: bool
    done_days: int
    changed_since: int | None
    parent_id: str
    now: float | None


def _matches_fields(task: dict, criteria: TaskFilter, statuses: tuple[str, ...]) -> bool:
    """Sprawdza warunki na polach zadania: status, wykonawca, tag, zadanie nadrzędne i rewizja magazynu."""
    assignee, tag, parent_id, changed_since = (criteria.get("assignee", ""), criteria.get("tag", ""), criteria.get("parent_id", ""),
                                               criteria.get("changed_since"))
    return not (
        (statuses and task["status"] not in statuses)
        or (assignee and str(task.get(ASSIGNEE, "")) != assignee)
        or (tag and tag not in task.get("tags", []))
        or (parent_id and task.get("parent_id") != parent_id)
        or (changed_since is not None and not (isinstance(task.get("grev"), int) and task["grev"] > changed_since)))


def _matches_content(task: dict, by_id: dict, criteria: TaskFilter, now: float) -> bool:
    """Sprawdza warunki wyliczane: gotowość do podjęcia, szukany tekst i przekroczony termin."""
    needle = criteria.get("search", "").casefold().strip()
    text = f"{task['subject']} {task.get('description', '')} {' '.join(task.get('tags', []))}".casefold()
    return not ((criteria.get("ready") and not ts.is_ready(task, by_id))
                or (needle and needle not in text)
                or (criteria.get("overdue") and not _is_overdue(task, now)))


def filter_tasks(items: list[dict], by_id: dict, **criteria: Unpack[TaskFilter]) -> tuple[list[dict], int]:
    """Zwraca zadania spełniające wszystkie podane warunki oraz liczbę ukrytych starych ukończonych (gdy `include_done` fałszywe)."""
    now = criteria.get("now")
    now = time.time() if now is None else now
    statuses = _statuses(criteria.get("status", ""))
    hide_old = not criteria.get("include_done", True) and not statuses
    hidden = 0
    result = []
    for task in items:
        if not _matches_fields(task, criteria, statuses) or not _matches_content(task, by_id, criteria, now):
            continue
        if hide_old and _old_done(task, now, criteria.get("done_days", 7)):
            hidden += 1
            continue
        result.append(task)
    return result, hidden


def _statuses(status: str) -> tuple:
    if status == "open":
        return ts.OPEN
    if status in ("", "all"):
        return ()
    return (status,)


def _is_overdue(task: dict, now: float) -> bool:
    due = parse_time(task.get("due", ""))
    if due is None:
        return False
    if len(task.get("due", "")) == 10:  # Sama data: termin upływa z końcem doby.
        due += 86400
    return task["status"] in ts.OPEN and due < now


def _old_done(task: dict, now: float, done_days: int) -> bool:
    if task["status"] not in ts.RESOLVED or done_days <= 0:
        return False
    closed = parse_time(task.get("closed_at", ""))
    return closed is not None and now - closed > done_days * 86400


def sort_tasks(items: list[dict], sort: str = "id", order: str = "asc") -> list[dict]:
    """Sortowanie według `priority` (pilne najpierw), `updated`, `created` albo `id`; remis rozstrzyga numer zadania."""
    keys: dict[str, Callable[[dict], Any]] = {
        "priority": lambda t: (ts.PRIORITY_RANK.get(t.get("priority", "normal"), 2), int(t["id"])),
        "updated": lambda t: (t.get("updated_at", ""), int(t["id"])),
        "created": lambda t: (t.get("created_at", ""), int(t["id"])),
        "id": lambda t: int(t["id"]),
    }
    return sorted(items, key=keys[sort], reverse=order == "desc")


def group_tasks(items: list[dict], group_by: str) -> list[tuple[str, list[dict]]]:
    """Zwraca grupy w kolejności pierwszego wystąpienia (status — w kolejności tablicy)."""
    groups: dict[str, list[dict]] = {}
    for task in items:
        if group_by == "tag":
            keys = task.get("tags") or ["-"]
        elif group_by == "status":
            keys = [task["status"]]
        else:
            keys = [str(task.get(group_by) or "-")]
        for key in keys:
            groups.setdefault(key, []).append(task)
    if group_by == "status":
        return [(s, groups[s]) for s in BOARD_ORDER if s in groups]
    return list(groups.items())


def lean(task: dict) -> dict:
    """Zwraca widok zadania w danych listy: bez opisu i historii."""
    return {k: task[k] for k in LIST_FIELDS if task.get(k) not in (None, "", [])}


def counts(items: list[dict]) -> dict:
    result = {status: 0 for status in ts.STATUSES}
    for task in items:
        result[task["status"]] += 1
    return result


def progress(count: dict) -> int:
    """Zwraca postęp w procentach jako stosunek zakończonych do wszystkich bez anulowanych."""
    total = sum(count.values()) - count.get("cancelled", 0)
    return round(100 * count.get("completed", 0) / total) if total else 0


def task_progress(task: dict) -> int | None:
    """Zwraca pole `progress` zadania (0–100) albo None, gdy brak wartości."""
    value = task.get("progress")
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def progress_bar_text(value: int) -> str:
    """Zwraca pasek postępu `[████░░░░░░] 40 %` (10 znaków, pełny blok = 10 %)."""
    full = max(0, min(PROGRESS_BAR_WIDTH, value // 10))
    return f"[{'█' * full}{'░' * (PROGRESS_BAR_WIDTH - full)}] {value} %"


def progress_stats(items: list[dict]) -> tuple[int, int]:
    """Zwraca liczbę zadań z polem `progress` i średni postęp w procentach (połówki w górę); bez takich zadań zwraca (0, 0)."""
    values = [v for v in (task_progress(t) for t in items) if v is not None]
    return (len(values), (2 * sum(values) + len(values)) // (2 * len(values))) if values else (0, 0)


def summary_data(items: list[dict], by_id: dict) -> dict:
    count = counts(items)
    data = {"total": len(items), "counts": {k: v for k, v in count.items() if v}, "progress": progress(count),
            "ready": [t["id"] for t in sort_tasks(items, "priority") if ts.is_ready(t, by_id)]}
    with_progress, average = progress_stats(items)
    if with_progress:
        data.update({"progress_tasks": with_progress, "progress_average": average})
    return data


def row(task: dict, by_id: dict, indent: str = "", with_status: bool = True, progress_bar: bool = False) -> str:
    """Zwraca wiersz zadania: `id<TAB>status<TAB>priority<TAB>temat` + pary wykonawca/wait/due/tags (tylko niepuste)."""
    cells = [task["id"]]
    if with_status:
        cells.append(task["status"])
        cells.append(task.get("priority", "normal"))
    text = "\t".join(cells + [task["subject"].replace("\n", " ")])
    extra = []
    if task.get(ASSIGNEE):
        extra.append(f"{ASSIGNEE}={kv(task[ASSIGNEE])}")
    waiting = unresolved(task, by_id)
    if waiting:
        extra.append("wait=" + ",".join(waiting))
    if task.get("due"):
        extra.append(f"due={kv(task['due'])}")
    if task.get("tags"):
        extra.append("tags=" + ",".join(task["tags"]))
    line = indent + text + ("\t" + " ".join(extra) if extra else "")
    value = task_progress(task) if progress_bar else None
    return line if value is None else f"{line} {progress_bar_text(value)}"


def render_list(items: list[dict], by_id: dict, group_by: str = "", progress_bar: bool = False) -> str:
    if not items:
        return "0"
    if not group_by:
        return "\n".join(row(t, by_id, progress_bar=progress_bar) for t in items)
    lines: list[str] = []
    for name, members in group_tasks(items, group_by):
        lines.append(name)
        lines += [row(t, by_id, "  ", with_status=group_by != "status", progress_bar=progress_bar) for t in members]
    return "\n".join(lines)


def render_summary(data: dict, progress_bar: bool = False) -> str:
    if not data["total"]:
        return "0"
    pairs = [f"total={data['total']}"] + [f"{k}={v}" for k, v in data["counts"].items()] + [f"progress={data['progress']}%"]
    lines = [" ".join(pairs)]
    if data["ready"]:
        lines.append("ready=" + ",".join(data["ready"]))
    if progress_bar and data.get("progress_tasks"):
        lines.append(f"Postęp: {data['progress_tasks']} zadań z postępem, średnio {data['progress_average']} %")
    return "\n".join(lines)


def render_board(items: list[dict], by_id: dict, progress_bar: bool = False) -> str:
    if not items:
        return "0"
    lines: list[str] = []
    for name, members in group_tasks(items, "status"):
        lines.append(f"{name} {len(members)}")
        lines += [row(t, by_id, "  ", with_status=False, progress_bar=progress_bar) for t in sort_tasks(members, "priority")]
    return "\n".join(lines)


def tree_order(items: list[dict]) -> list[tuple[int, dict]]:
    """Zadania w kolejności drzewa `parent_id` jako (głębokość, zadanie); sieroty (rodzic poza wynikiem) są korzeniami."""
    present = {t["id"] for t in items}
    children: dict[str, list[dict]] = {}
    roots: list[dict] = []
    for task in sort_tasks(items, "id"):
        parent = task.get("parent_id")
        if parent and parent in present:
            children.setdefault(parent, []).append(task)
        else:
            roots.append(task)
    ordered: list[tuple[int, dict]] = []
    stack = [(0, t) for t in reversed(roots)]
    while stack:
        depth, task = stack.pop()
        ordered.append((depth, task))
        stack += [(depth + 1, c) for c in reversed(children.get(task["id"], []))]
    return ordered


def render_tree(items: list[dict], by_id: dict, progress_bar: bool = False) -> str:
    if not items:
        return "0"
    return "\n".join(row(t, by_id, "  " * depth, progress_bar=progress_bar) for depth, t in tree_order(items))


def render_markdown_list(items: list[dict], by_id: dict) -> str:
    if not items:
        return "Brak zadań."
    lines = ["| id | status | priorytet | wykonawca | temat | czeka na |", "|---|---|---|---|---|---|"]
    for t in items:
        cells = [t["id"], t["status"], t.get("priority", "normal"), str(t.get(ASSIGNEE, "")), t["subject"].replace("|", "\\|"),
                 ", ".join(unresolved(t, by_id))]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def render_markdown_board(items: list[dict], by_id: dict) -> str:
    if not items:
        return "Brak zadań."
    lines: list[str] = []
    for name, members in group_tasks(items, "status"):
        lines.append(f"## {name} ({len(members)})")
        lines += [f"- {t['id']}. {t['subject']}" + (f" ({t[ASSIGNEE]})" if t.get(ASSIGNEE) else "") for t in sort_tasks(members, "priority")]
    return "\n".join(lines)


def render_markdown_tree(items: list[dict], by_id: dict) -> str:
    if not items:
        return "Brak zadań."
    return "\n".join("  " * depth + f"- {t['id']}. [{t['status']}] {t['subject']}" for depth, t in tree_order(items))


def render_markdown_summary(data: dict) -> str:
    if not data["total"]:
        return "Brak zadań."
    lines = [f"Zadań: {data['total']}, postęp {data['progress']}%", "", "| status | liczba |", "|---|---|"]
    lines += [f"| {k} | {v} |" for k, v in data["counts"].items()]
    if data["ready"]:
        lines += ["", "Do podjęcia: " + ", ".join(data["ready"])]
    return "\n".join(lines)


TIMELINE_GROUPS = ("po terminie", "dziś", "ten tydzień", "później", "bez terminu")


def timeline_group(task: dict, now: float) -> str:
    """Zwraca grupę osi czasu według daty `due` (UTC): po terminie, dziś, ten tydzień (do niedzieli włącznie), później albo bez terminu."""
    due = parse_time(str(task.get("due", "")))
    if due is None:
        return TIMELINE_GROUPS[4]
    today = int(now // 86400)
    day = int(due // 86400)
    sunday = today + (6 - (today + 3) % 7)  # Doba 0 epoki (1970-01-01) była czwartkiem.
    if day < today:
        return TIMELINE_GROUPS[0]
    if day == today:
        return TIMELINE_GROUPS[1]
    return TIMELINE_GROUPS[2] if day <= sunday else TIMELINE_GROUPS[3]


def timeline_sorted(items: list[dict], now: float) -> list[dict]:
    """Zwraca zadania w kolejności osi czasu: grupa, termin `due` rosnąco, potem kolejność wejściowa (sortowanie stabilne)."""
    def key(task: dict) -> tuple[int, float]:
        due = parse_time(str(task.get("due", "")))
        return TIMELINE_GROUPS.index(timeline_group(task, now)), due if due is not None else 0.0
    return sorted(items, key=key)


def timeline_groups(items: list[dict], now: float) -> list[dict]:
    """Zwraca niepuste grupy osi czasu: `{name, count, estimate_min, tasks}` w kolejności grup; zadania według `timeline_sorted`."""
    members: dict[str, list[dict]] = {}
    for task in timeline_sorted(items, now):
        members.setdefault(timeline_group(task, now), []).append(task)
    return [{"name": name, "count": len(members[name]), "estimate_min": sum(int(t.get("estimate_min") or 0) for t in members[name]),
             "tasks": members[name]} for name in TIMELINE_GROUPS if name in members]


def timeline_header(group: dict) -> str:
    return f"== {group['name']} ({group['count']})" + (f" · {group['estimate_min']} min" if group["estimate_min"] else "") + " =="


def render_timeline(items: list[dict], by_id: dict, now: float) -> str:
    if not items:
        return "0"
    lines: list[str] = []
    for group in timeline_groups(items, now):
        lines.append(timeline_header(group))
        lines += [row(t, by_id) for t in group["tasks"]]
    return "\n".join(lines)


def render_markdown_timeline(items: list[dict], by_id: dict, now: float) -> str:
    if not items:
        return "Brak zadań."
    lines: list[str] = []
    for group in timeline_groups(items, now):
        lines.append("## " + timeline_header(group).strip("= "))
        lines += [f"- {t['id']}. [{t['status']}] {t['subject']}" + (f" (due {t['due']})" if t.get("due") else "") for t in group["tasks"]]
    return "\n".join(lines)


def render_view(view: str, items: list[dict], by_id: dict, markdown: bool, group_by: str = "", progress_bar: bool = False,
                now: float | None = None) -> str:
    """Tekst widoku `list|summary|board|tree|timeline` w postaci zwartej albo Markdown; `progress_bar` dopisuje pasek postępu (postać zwarta),
    `now` ustala chwilę odniesienia osi czasu."""
    if view == "timeline":
        moment = time.time() if now is None else now
        return render_markdown_timeline(items, by_id, moment) if markdown else render_timeline(items, by_id, moment)
    if view == "summary":
        data = summary_data(items, by_id)
        return render_markdown_summary(data) if markdown else render_summary(data, progress_bar)
    if view == "board":
        return render_markdown_board(items, by_id) if markdown else render_board(items, by_id, progress_bar)
    if view == "tree":
        return render_markdown_tree(items, by_id) if markdown else render_tree(items, by_id, progress_bar)
    return render_markdown_list(items, by_id) if markdown else render_list(items, by_id, group_by, progress_bar)


def get_progress_value(task: dict) -> int | None:
    """Postęp zadania w procentach (0–100), gdy zadanie ma poprawne pole `progress`; inaczej None (karta bez wiersza postępu)."""
    value = task.get("progress")
    return value if isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 100 else None


def get_progress_suffix(task: dict) -> str:
    """Sufiks ` · <n> %` wiersza zadania blokującego; pusty, gdy zadanie nie ma postępu."""
    percent = get_progress_value(task)
    return "" if percent is None else f" · {percent} %"


def render_card(task: dict, by_id: dict, blockers: list[dict] | None = None, markdown: bool = False, history: list | None = None,
                description_max: int = 0) -> str:
    """Buduje kartę jednego zadania: temat, pary pól, opis, blokady z ich stanem i historia (ostatnie wpisy)."""
    pairs = [(ASSIGNEE, task.get(ASSIGNEE)), ("tags", ",".join(task.get("tags", []))),
             ("blockedBy", ",".join(task.get("blockedBy", []))), ("blocks", ",".join(task.get("blocks", []))),
             ("parent", task.get("parent_id")), ("due", task.get("due")), ("estimate_min", task.get("estimate_min")), ("rev", task.get("rev"))]
    line = " ".join(f"{k}={kv(v)}" for k, v in pairs if v not in (None, ""))
    description = task.get("description", "")
    if description_max and len(description) > description_max:
        description = description[:description_max].rstrip() + "…"
    title = f"## {task['id']}. {task['subject']}" if markdown else "\t".join((task["id"], task["status"], task.get("priority", "normal"),
                                                                              task["subject"]))
    lines = [title + (f" [{task['status']}, {task.get('priority', 'normal')}]" if markdown else "")] + ([line] if line else [])
    lines += _card_notes(task, description)
    for blocker in blockers or []:
        lines.append(f"blocker {blocker['id']} {blocker['status']} {blocker['subject']}{get_progress_suffix(blocker)}")
    for entry in history or []:
        lines.append(history_line(entry))
    return "\n".join(lines)


def _card_notes(task: dict, description: str) -> list[str]:
    """Zwraca wiersze karty po wierszu pól: forma czynna, kryterium ukończenia, opis i podsumowanie ukończenia (tylko niepuste)."""
    lines = []
    if task.get("activeForm"):
        lines.append(f"activeForm={kv(task['activeForm'])}")
    if task.get("done_when"):
        lines.append(f"done_when={kv(task['done_when'])}")
    percent = get_progress_value(task)
    if percent is not None:
        lines.append(f"postęp: {percent} % [{'█' * (percent // 10)}{'░' * (10 - percent // 10)}]")
    if description:
        lines.append(description)
    if task.get("done_summary"):
        lines.append(f"done_summary={kv(task['done_summary'])}")
    return lines


def history_line(entry: dict) -> str:
    changes = entry.get("changes") or {}
    if entry.get("event"):
        body = entry["event"]
    else:
        body = " ".join(f"{field}:{_change(value)}" for field, value in changes.items())
    comment = f" — {entry['comment']}" if entry.get("comment") else ""
    return f"r{entry['rev']} {entry['ts']} {body}{comment}".rstrip()


def _change(value) -> str:
    if isinstance(value, list) and len(value) == 2 and not any(isinstance(v, str) and v[:1] in "+-" for v in value):
        return f"{value[0]}→{value[1]}"
    return ",".join(str(v) for v in value) if isinstance(value, list) else str(value)


def board_counter(count: dict) -> str:
    """Zwraca licznik: otwarte (pending i blocked), w toku, zrobione."""
    return f"otwarte {count['pending'] + count['blocked']} · w toku {count['in_progress']} · zrobione {count['completed']}"


def render_board_file(tasks: dict, session: str, rev: int, now: float, progress_bar: bool = False) -> str:
    """Buduje zawartość `tasks.md` w katalogu wyników sesji: licznik na górze i sekcje według statusu (Markdown, po polsku).

    Argument `progress_bar` powoduje, że zadania z polem `progress` dostają wpis `Postęp [pasek] n %` (tablica bez żadnego postępu jest bez zmian).
    Temat zadania `completed` jest przekreślony (`~~temat~~`), a panel operatora odtwarza go jako skreślony punkt."""
    items = sort_tasks(list(tasks.values()), "priority")
    by_id = tasks
    count = counts(items)
    lines = [f"# Zadania sesji {session}", f"Aktualizacja: {ts.iso(now)} · rewizja {rev}",
             f"Licznik: **{board_counter(count)}** · zablokowane {count['blocked']} · anulowane {count['cancelled']} · postęp {progress(count)}%"]
    titles = {"in_progress": "W toku", "pending": "Otwarte", "blocked": "Zablokowane", "completed": "Zrobione", "cancelled": "Anulowane"}
    for status in BOARD_ORDER:
        members = [t for t in items if t["status"] == status]
        if not members:
            continue
        lines += ["", f"## {titles[status]} ({len(members)})"]
        for task in members:
            lines.append(_board_line(task, by_id, progress_bar))
    if not items:
        lines += ["", "Brak zadań."]
    return "\n".join(lines) + "\n"


def _board_line(task: dict, by_id: dict, progress_bar: bool = False) -> str:
    mark = "x" if task["status"] == "completed" else "-" if task["status"] == "cancelled" else " "
    subject = f"~~{task['subject']}~~" if task["status"] == "completed" else task["subject"]
    notes = []
    if task.get(ASSIGNEE):
        notes.append(f"wykonawca {task[ASSIGNEE]}")
    if task.get("priority", "normal") != "normal":
        notes.append(f"priorytet {task['priority']}")
    if task.get("due"):
        notes.append(f"termin {task['due']}")
    waiting = unresolved(task, by_id)
    if waiting:
        notes.append("czeka na " + ", ".join(waiting))
    if task.get("tags"):
        notes.append("tagi " + ", ".join(task["tags"]))
    if task.get("done_summary"):
        notes.append(task["done_summary"])
    value = task_progress(task) if progress_bar else None
    if value is not None:
        notes.append("Postęp " + progress_bar_text(value))
    return f"- [{mark}] **{task['id']}** {subject}" + (" — " + " · ".join(notes) if notes else "")

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
