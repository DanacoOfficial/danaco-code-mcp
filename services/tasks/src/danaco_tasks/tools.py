# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/tasks/src/danaco_tasks/tools.py
# Responsibility:   Narzędzia programu Tasks serwera Danaco.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Narzędzia programu Tasks serwera Danaco: TaskCreate, TaskGet, TaskList, TaskUpdate.

Stan zadań: store.py, widoki: views.py; protokół, pola wspólne i dziennik aktywności: rdzeń (`danaco_core`). Zmiany zadań zasilają
podgląd operatora (`preview.emit("task", …)`), a tablica `tasks.md` trafia do katalogu wyników sesji i do katalogu `$DANACO_SESSION`.
"""
from __future__ import annotations

import json
import os
import time

from danaco_core import activity, cache, mcp_environment, mcp_resources, preview, results_output, session_summary
from danaco_core import mcp_core as core
from danaco_tasks import store as ts
from danaco_tasks import views as tv
from danaco_core import config

VERSION = "1.0"
AREA = "TASKS"
CURSOR_PAGE = 50
DEFAULTS = ts.SETTING_DEFAULTS
LIST_PREFERENCES = ("text", "compact", "markdown")
BOARD_FILE = "tasks.md"
#: Stan zdarzenia podglądu według statusu zadania: ukończone = ok (panel je przekreśla), anulowane i usunięte = stopped, reszta = running.
PREVIEW_STATES = {"completed": "ok", "cancelled": "stopped", "deleted": "stopped"}
INSTRUCTIONS = (
    "Narzędzia prowadzą listę zadań bieżącej sesji (TaskCreate, TaskGet, TaskList, TaskUpdate) z zależnościami, priorytetami, "
    "tagami i historią zmian. Zadania są widoczne dla Danaco Official w oknie aplikacji jako tablica sesji."
)


def tasks_dir() -> str:
    explicit = core.setting(AREA, "DIR")
    if explicit:
        return explicit
    session = config.raw("DANACO_SESSION", "").strip()
    if session and (mcp_environment.writable_session_dir() or not os.path.exists(session)):  # Nieistniejący katalog powstanie przy zapisie.
        return os.path.join(session, "tasks")
    return os.path.join(mcp_environment.temp_dir(), "danaco-tools", "tasks")


def native_dir(session: str) -> str | None:
    """Katalog mirror w układzie Code CLI; None, gdy mirror wyłączony albo brak katalogu konfiguracji lub identyfikatora sesji."""
    if not core.setting(AREA, "NATIVE_SYNC", default=DEFAULTS["NATIVE_SYNC"], kind="bool") or not config.raw("CLAUDE_CODE_SESSION_ID"):
        return None
    base = core.setting(AREA, "NATIVE_DIR") or (os.path.join(config.raw("CLAUDE_CONFIG_DIR"), "tasks")
                                                if config.raw("CLAUDE_CONFIG_DIR") else "")
    return os.path.join(base, session) if base else None


def progress_bar_enabled() -> bool:
    """`DANACO_CODE_MCP_TASKS_PROGRESS_BAR` (domyślnie 1): widoki zadań i tablica tasks.md pokazują pasek postępu przy zadaniach z polem progress."""
    return bool(core.setting(AREA, "PROGRESS_BAR", default=True, kind="bool"))


def session_copy_path(primary: str) -> str | None:
    """Ścieżka kopii pliku sesji w katalogu `$DANACO_SESSION` albo None, gdy zmienna nie wskazuje istniejącego katalogu lub kopia
    pokrywałaby się z plikiem w katalogu wyników sesji."""
    base = mcp_environment.writable_session_dir()
    if not base or not mcp_environment.owns_session_dir(mcp_environment.session_id()):
        return None
    path = os.path.join(base, os.path.basename(primary))
    return None if os.path.realpath(path) == os.path.realpath(primary) else path


def write_board(session: str, data: dict) -> list[str]:
    """Zapisuje tasks.md w katalogu wyników sesji i w `$DANACO_SESSION` (gdy istnieje); zwraca ostrzeżenia."""
    if not core.setting(AREA, "BOARD_SYNC", default=DEFAULTS["BOARD_SYNC"], kind="bool"):
        return []
    warnings: list[str] = []
    try:
        text = tv.render_board_file(data["tasks"], session, data["rev"], time.time(), progress_bar_enabled())
        primary = os.path.join(results_output.session_dir(session, create=True), BOARD_FILE)
    except OSError as error:
        return [f"tablica tasks.md nie została zapisana: {error.strerror or error.__class__.__name__} ({error.filename or '-'})"]
    for path in (primary, session_copy_path(primary)):
        if path is None:
            continue
        try:
            ts.atomic_write(path, text)
        except OSError as error:
            warnings.append(f"tablica tasks.md nie została zapisana ({path}): {error.strerror or error.__class__.__name__}")
    return warnings


def store_path(session: str) -> str:
    return os.path.join(tasks_dir(), results_output.safe_session(session) + ".json")


def make_store(session: str) -> ts.TaskStore:
    return ts.TaskStore(store_path(session), max_tasks=int(core.setting(AREA, "MAX", default=DEFAULTS["MAX"], kind="int")),
                        history_keep=int(core.setting(AREA, "HISTORY_KEEP", default=DEFAULTS["HISTORY_KEEP"], kind="int")),
                        native=native_dir(session), on_change=lambda data: write_board(session, data),
                        notify=lambda reason: session_summary.refresh(reason, session=session),
                        on_saved=notify_tasks_changed)


def warn_lines(warnings: list[str]) -> list[str]:
    return [f"warn: {text[:190]}" for text in warnings]


def emit_task(tool: str, task: dict, status: str = "") -> None:
    """Zgłasza zdarzenie podglądu `task` dla zmienionego zadania: cel `#<numer>`, opis `temat · status`, postęp i numer zadania."""
    status = status or task["status"]
    preview.emit("task", tool, state=PREVIEW_STATES.get(status, "running"), target=f"#{task['id']}",
                 summary=f"{task['subject']} · {status}", task_ref=task["id"], progress=tv.task_progress(task))


def task_ids(arg: dict) -> list[str]:
    if arg.get("taskId") in (None, ""):
        raise core.ToolError("invalid_argument", "Pole taskId jest wymagane.", 'Przykład: taskId="3".')
    extra = arg.get("ids") or []
    return ts.clean_id_list([arg["taskId"]] + (extra if isinstance(extra, list) else [extra]), "taskId")


def flag(arg: dict, name: str, default: bool = False) -> bool:
    return core.boolean_argument(arg, name, default)


def whole(arg: dict, name: str, default: int, high: int = 100000) -> int:
    return core.integer_argument(arg, name, default, 0, high)


def flatten_fields(data: dict, ctx: core.Context) -> dict:
    """Przy fields listy w danych stają się napisami rozdzielonymi przecinkami, bo tekst obejmuje tylko pola skalarne."""
    if not ctx.fields:
        return data
    return {k: ",".join(map(str, v)) if k in ctx.fields and isinstance(v, list) and all(isinstance(i, (str, int)) for i in v) else v
            for k, v in data.items()}


def build_create_specs(arg: dict) -> list[dict]:
    single = {k: arg[k] for k in ts.CREATE_KEYS if arg.get(k) is not None}
    batch = arg.get("tasks")
    if batch is not None:
        if single:
            raise core.ToolError("invalid_argument", f"Pole tasks wyklucza pola pojedynczego zadania ({', '.join(single)}).")
        if not isinstance(batch, list) or not batch:
            raise core.ToolError("invalid_argument", "Pole tasks musi być niepustą listą zadań.")
        return batch
    if not single.get("subject"):
        raise core.ToolError("invalid_argument", "Podaj subject albo tasks.", 'Przykład: subject="Napisz testy", description="…".')
    return [single]


def create_progress_specs(specs: list) -> list:
    """Pole progress zadań (tryb pojedynczy i elementy wsadu) jako liczba 0–100; napis z cyframi akceptowany, reszta to błąd argumentów."""
    return [{**spec, "progress": core.integer_argument(spec, "progress", 0, 0, 100)} if isinstance(spec, dict) and spec.get("progress") is not None
            else spec for spec in specs]


def create_links(result: core.ToolResult, created: list[str]) -> None:
    """Dodaje odnośniki wyniku: kartę każdego utworzonego zadania i tablicę sesji (przy BOARD_SYNC=1)."""
    for tid in created:
        result.add_link(TASK_PREFIX + tid, f"Zadanie {tid}.", "text/markdown", f"zadanie {tid}")
    if created and core.setting(AREA, "BOARD_SYNC", default=DEFAULTS["BOARD_SYNC"], kind="bool"):
        result.add_link(BOARD_URI, "Tablica zadań sesji.", "text/markdown", "tasks.md")


def task_create(arg: dict, ctx: core.Context) -> core.ToolResult:
    specs = create_progress_specs(build_create_specs(arg))
    explicit = core.boolean_argument(arg, "dedupe", None, allow_none=True)
    store = make_store(ctx.session)
    outcome = store.create(specs, dedupe=core.setting(AREA, "DEDUPE", explicit, DEFAULTS["DEDUPE"], kind="bool"))
    ids = outcome["created"] + [d["id"] for d in outcome["duplicates"]]
    views = store.get(ids) if ids else []
    names = [{"id": v["id"], "subject": v["subject"]} for v in views]
    for view in views:
        if view["id"] in outcome["created"]:
            emit_task("TaskCreate", view)
    data = {"created": outcome["created"], "rev": outcome["rev"]}
    if len(specs) == 1 and len(names) == 1:
        data["task"] = names[0]
    else:
        data["tasks"] = names
    if outcome["refs"]:
        data["refs"] = outcome["refs"]
    if outcome["duplicates"]:
        data["duplicates"] = [d["id"] for d in outcome["duplicates"]]
    shown = ",".join(ids) if len(ids) <= 10 else str(len(ids))
    confirm = f"OK {shown}" + (f" dup={len(outcome['duplicates'])}" if outcome["duplicates"] else "")
    count = len(outcome["created"])
    digest = ("Utworzono zadanie" if count == 1 else f"Utworzono {count} {activity.plural(count, 'zadanie', 'zadania', 'zadań')}"
              ) if count else "Zadanie już istnieje"
    target = f"{names[0]['id']} {names[0]['subject']}" if len(names) == 1 else f"{len(names)} zadań"
    result = core.ToolResult(data=data, confirm={"quiet": confirm, "compact": confirm}, digest=digest, target=target,
                             ref=ids[0] if ids else "", control=warn_lines(outcome["warnings"]), allow_save=False)
    create_links(result, outcome["created"])
    return result


def history_slice(task: dict, mode: str, since_rev: int) -> list[dict]:
    entries = task.get("history", [])
    if since_rev:
        return [e for e in entries if e["rev"] > since_rev]
    return {"none": [], "last": entries[-1:], "full": entries}[mode]


def builtin_view(task: dict) -> dict:
    return {k: task.get(k, "" if k == "description" else []) for k in ("id", "subject", "description", "status", "blocks", "blockedBy")}


def task_get(arg: dict, ctx: core.Context) -> core.ToolResult:
    ids = task_ids(arg)
    mode = core.choice_argument(arg, "history", ("none", "last", "full"), "last")
    since_rev = whole(arg, "since_rev", 0, 10**9)
    tasks = make_store(ctx.session).snapshot()["tasks"]
    missing = [i for i in ids if i not in tasks]
    if missing:
        raise core.ToolError("not_found", f"Nie ma zadań: {', '.join(missing)}.", "Wylistuj zadania narzędziem TaskList.")
    blocks = ts.blocks_map(tasks)
    views = [ts.public(tasks[i], tasks, blocks, history=None) for i in ids]
    limit = whole(arg, "description_max_chars", 0)
    with_blockers = flag(arg, "with_blockers")
    cards, entries = [], []
    for view in views:
        blockers = [{"id": b, "status": tasks[b]["status"], "subject": tasks[b]["subject"], **get_progress_item(tasks[b])}
                    for b in view["blockedBy"] if with_blockers and b in tasks]
        history = history_slice(view, mode, since_rev)
        cards.append((tv.render_card(view, tasks, blockers, False, history, limit), tv.render_card(view, tasks, blockers, True, history, limit)))
        entries.append({**view, "history": history, **({"blockers": blockers} if blockers else {})})
    text, markdown = "\n".join(c[0] for c in cards), "\n\n".join(c[1] for c in cards)
    if len(entries) == 1:
        data = flatten_fields({**entries[0], "task": builtin_view(views[0])}, ctx)
    else:
        data = {"tasks": entries}
    result = core.ToolResult(data=data, text=text, markdown=markdown, etag=cache.etag(text), digest="Odczytano zadanie"
                             if len(views) == 1 else f"Odczytano {len(views)} zadań", target=f"{views[0]['id']} {views[0]['subject']}",
                             ref=views[0]["id"])
    get_add_links(result, views)
    return result


def get_progress_item(task: dict) -> dict:
    """Pole `progress` zadania blokującego w danych wyniku, tylko gdy zadanie ma poprawny postęp."""
    percent = tv.get_progress_value(task)
    return {} if percent is None else {"progress": percent}


def get_add_links(result: core.ToolResult, views: list[dict]) -> None:
    """Odnośniki `resource_link` `danaco://task/<id>` do kart zadań wyniku (taskId i ids); liczbę ogranicza rdzeń (RESULT_LINKS_MAX)."""
    for view in views:
        result.add_link(f"{TASK_PREFIX}{view['id']}", f"{view['id']} {view['subject']}", "text/markdown", f"task-{view['id']}")


def list_filters(arg: dict, include_done: bool) -> dict:
    status = core.choice_argument(arg, "status", ("pending", "in_progress", "completed", "blocked", "cancelled", "open", "all"), "all")
    assignee = arg.get(ts.ASSIGNEE)
    changed = arg.get("changed_since")
    return {"status": status, "assignee": str(assignee) if assignee not in (None, "") else "", "tag": core.text_argument(arg, "tag"),
            "ready": flag(arg, "ready"), "search": core.text_argument(arg, "search"), "overdue": flag(arg, "overdue"),
            "include_done": include_done, "parent_id": str(arg.get("parent_id") or ""),
            "done_days": int(core.setting(AREA, "LIST_DONE_DAYS", default=DEFAULTS["LIST_DONE_DAYS"], kind="int")),
            "changed_since": core.integer_argument(arg, "changed_since", 0, 0, 10**9) if changed is not None else None}


def list_page(arg: dict, ctx: core.Context, ordered_ids: list[str]) -> tuple[list[str], str]:
    """Zwraca stronę identyfikatorów (limit/offset albo cursor) i kursor następnej strony."""
    limit, offset = whole(arg, "limit", 0, 10000), whole(arg, "offset", 0, 10**6)
    if ctx.cursor:
        page, nxt, _ = ctx.snapshots.page(ctx.cursor, limit or CURSOR_PAGE, ctx.session)
        return page, nxt or ""
    remaining = ordered_ids[offset:]
    if not limit or len(remaining) <= limit:
        return remaining, ""
    page, following, _ = ctx.snapshots.page(ctx.snapshots.put(remaining, session=ctx.session), limit, ctx.session)
    return page, following or ""


def list_timeline_footer(ctx: core.Context, next_cursor: str) -> str:
    """Zwraca wiersz `…[+<liczba pozostałych wierszy zadań>L, cursor=<kursor>]` pod stroną widoku timeline."""
    _items, _following, total = ctx.snapshots.page(next_cursor, 1, ctx.session)
    return f"…[+{max(0, total - int(next_cursor.rsplit('.', 1)[1]))}L, cursor={next_cursor}]"


def task_list(arg: dict, ctx: core.Context) -> core.ToolResult:
    view = core.choice_argument(arg, "view", tv.VIEWS, "list")
    sort = core.choice_argument(arg, "sort", tv.SORTS, "id")
    order = core.choice_argument(arg, "order", ("asc", "desc"), "asc")
    group_by = core.choice_argument(arg, "group_by", tv.GROUPS, "")
    if view == "timeline" and group_by:
        raise core.ArgumentError("group_by nie łączy się z view=timeline")
    data_in = make_store(ctx.session).snapshot()
    tasks = data_in["tasks"]
    blocks = ts.blocks_map(tasks)
    views = [ts.public(t, tasks, blocks, keep_revision=True) for t in tasks.values()]
    index = {v["id"]: v for v in views}
    filters = list_filters(arg, flag(arg, "include_done"))
    selected, hidden = tv.filter_tasks(views, tasks, now=time.time(), **filters)
    selected = tv.sort_tasks(selected, sort, order)
    moment = time.time()
    if view == "timeline":
        selected = tv.timeline_sorted(selected, moment)
    ids, next_cursor = list_page(arg, ctx, [v["id"] for v in selected]) if view in ("list", "timeline") else ([v["id"] for v in selected], "")
    page = [index[i] for i in ids if i in index]
    preference = arg.get("format") or core.setting(AREA, "LIST_FORMAT", default=DEFAULTS["LIST_FORMAT"], choices=LIST_PREFERENCES)
    bar = progress_bar_enabled()
    text = tv.render_view(view, page, tasks, preference == "markdown", group_by, bar, moment)
    markdown = tv.render_view(view, page, tasks, True, group_by, bar, moment)
    if view == "timeline" and next_cursor:
        footer = list_timeline_footer(ctx, next_cursor)
        text, markdown = f"{text}\n{footer}", f"{markdown}\n{footer}"
    data: dict = {"total": len(selected), "returned": len(page), "rev": data_in["rev"]}
    if view == "summary":
        data.update(tv.summary_data(selected, tasks))
    elif view == "timeline":
        data["groups"] = [{**g, "tasks": [tv.lean(t) for t in g["tasks"]]} for g in tv.timeline_groups(page, moment)]
    else:
        data["tasks"] = [tv.lean(t) for t in page]
    if hidden:
        data["hidden_done"] = hidden
    noun = activity.plural(hidden, "ukończone zadanie starsze", "ukończone zadania starsze", "ukończonych zadań starszych")
    control = [f"hint: {hidden} {noun} niż {filters['done_days']} dni ukryto (include_done=true pokazuje je)"] if hidden else []
    result = core.ToolResult(data=flatten_fields(data, ctx), text=markdown if preference == "markdown" else text, markdown=markdown,
                             etag=cache.etag(text + json.dumps(data.get("tasks", []), sort_keys=True)
                                             + (json.dumps(data["groups"], sort_keys=True) if "groups" in data else "")),
                             next_cursor=next_cursor, digest=f"{len(selected)} {activity.plural(len(selected), 'zadanie', 'zadania', 'zadań')}",
                             target=view, control=control, truncated=bool(next_cursor))
    list_add_links(result, ctx.session, page)
    return result


def list_add_links(result: core.ToolResult, session: str, page: list[dict]) -> None:
    """Odnośniki wyniku listy: `danaco://tasks`, `danaco://session/tasks.md` (gdy plik istnieje) i `danaco://task/<id>` zadań strony wyniku;
    adres `danaco://` tylko wtedy, gdy ten proces obsługuje go w `resources/read`."""
    if core._resource_registered(TASKS_URI):  # noqa: SLF001 — rdzeń rozstrzyga, czy adres danaco:// jest obsługiwany w tym procesie
        result.add_link(TASKS_URI, "wykaz zadań", "text/plain")
    board = os.path.join(results_output.session_dir(session), BOARD_FILE)
    if core._resource_registered(BOARD_URI):  # noqa: SLF001
        if os.path.isfile(board):
            item = core.link_item(BOARD_URI, "tablica zadań sesji", "text/markdown")
            item["path"] = board
            result.links.append(item)
    elif os.path.isfile(board):
        result.add_link(board, "tablica zadań sesji", "text/markdown")
    for task in page:
        uri = TASK_PREFIX + task["id"]
        if core._resource_registered(uri):  # noqa: SLF001
            result.add_link(uri, f"zadanie {task['id']}: {task['subject']}"[:200], "text/markdown", f"{task['id']} {task['subject']}")


def update_digest(outcome: dict, changes: dict) -> str:
    if outcome["deleted"] and not outcome["updated"]:
        return "Usunięto zadanie" if len(outcome["deleted"]) == 1 else f"Usunięto {len(outcome['deleted'])} zadań"
    first = outcome["updated"][0]
    if (first.get("statusChange") or {}).get("to") == "completed":
        text = "Zakończone" + (f": {changes['done_summary']}" if changes.get("done_summary") else "")
    elif first.get("statusChange"):
        text = f"Status: {first['statusChange']['from']} → {first['statusChange']['to']}"
    elif first["fields"]:
        text = "Zmieniono: " + ", ".join(first["fields"])
    else:
        text = "Bez zmian"
    if outcome["unblocked"]:
        text += f" (odblokowano {len(outcome['unblocked'])})"
    return text


def emit_update(store: ts.TaskStore, outcome: dict, removed: dict[str, dict]) -> None:
    """Zgłasza zdarzenia podglądu po TaskUpdate: zmienione zadania (stan z magazynu po zmianie) i usunięte (temat sprzed zmiany)."""
    changed = [item["id"] for item in outcome["updated"] if item["fields"] or item.get("statusChange")]
    for view in store.get(changed) if changed else []:
        emit_task("TaskUpdate", view)
    for tid in outcome["deleted"]:
        emit_task("TaskUpdate", {"id": tid, "subject": removed.get(tid, {}).get("subject", ""), "status": "deleted"}, "deleted")


def task_update(arg: dict, ctx: core.Context) -> core.ToolResult:
    ids = task_ids(arg)
    changes = {k: arg[k] for k in ts.UPDATE_KEYS if arg.get(k) is not None}
    expect = core.integer_argument(arg, "expect_rev", 0, 0, 10**9) if arg.get("expect_rev") is not None else None
    store = make_store(ctx.session)
    removed = store.snapshot()["tasks"] if changes.get("status") == "deleted" else {}
    outcome = store.update(ids, changes, expect_rev=expect)
    emit_update(store, outcome, removed)
    data = {"success": True, "taskId": ids[0], "updatedFields": [], "updated": outcome["updated"], "deleted": outcome["deleted"],
            "rev": outcome["rev"]}
    if outcome["updated"]:
        data["updatedFields"] = outcome["updated"][0]["fields"]
        if outcome["updated"][0].get("statusChange"):
            data["statusChange"] = outcome["updated"][0]["statusChange"]
    control = warn_lines(outcome["warnings"])
    if outcome["unblocked"] and core.setting(AREA, "AUTO_UNBLOCK", default=DEFAULTS["AUTO_UNBLOCK"], kind="bool"):
        data["unblocked"] = outcome["unblocked"]
        control.insert(0, "unblocked: " + ",".join(outcome["unblocked"]))
    if len(ids) > 1:
        confirm = f"OK {len(ids)}"
    elif outcome["deleted"]:
        confirm = f"OK {ids[0]} deleted"
    else:
        confirm = f"OK {ids[0]} r{outcome['updated'][0]['rev']}"
    subject = outcome["updated"][0].get("subject", "") if outcome["updated"] else ""
    result = core.ToolResult(data=data, confirm={"quiet": confirm, "compact": confirm}, digest=update_digest(outcome, changes),
                             target=f"{ids[0]} {subject}".strip() if len(ids) == 1 else f"{len(ids)} zadań", ref=ids[0], control=control,
                             allow_save=False)
    update_add_links(result, [item["id"] for item in outcome["updated"]])
    return result


def update_add_links(result: core.ToolResult, changed: list[str]) -> None:
    """Dodaje odnośniki `resource_link` zmienionych zadań (`danaco://task/<id>`) i tablicy `danaco://session/tasks.md`; po usunięciu tylko tablica."""
    for tid in changed:
        result.add_link(TASK_PREFIX + tid, f"zadanie {tid}", "text/markdown")
    result.add_link(BOARD_URI, "tablica zadań sesji", "text/markdown")


CREATE_DESCRIPTION = (
    "Tworzy zadanie albo wsad zadań na liście sesji z zależnościami, priorytetem, tagami i przypisaniem; zwraca numer zadania albo listę numerów.\n\n"
    "# Instrukcje\n"
    "- Jedno zadanie: subject (z opcjonalnym description). Wsad: tasks; blockedBy, blocks i parent_id elementu wskazują ref z wsadu "
    "albo numer istniejącego zadania.\n"
    "- Wsad jest atomowy: błąd w jednym zadaniu nie tworzy żadnego; zależność tworząca cykl jest odrzucana.\n\n"
    "NIE należy używać do zmiany istniejącego zadania; służy do tego TaskUpdate. "
    "NIE należy tworzyć zadań dla czynności wykonywanych jednym wywołaniem ani umieszczać w metadata treści poufnych.\n\n"
    "Przykład: subject „Dodać test kontraktu”, priority „high”, tags [„testy”].")
GET_DESCRIPTION = (
    "Zwraca kartę zadania: pola, opis, zadania blokujące i wpisy historii zmian.\n\n"
    "# Instrukcje\n"
    "- ids dodaje kolejne zadania w tym samym wywołaniu; history i since_rev wybierają wpisy historii.\n"
    "- unchanged_since o wartości etag poprzedniego wyniku zwraca samo potwierdzenie braku zmian.\n\n"
    "NIE należy odczytywać wszystkich zadań pojedynczo; do przeglądu służy TaskList.\n\n"
    "Przykład: taskId „3”, history „full”.")
LIST_DESCRIPTION = (
    "Wypisuje zadania sesji z filtrami oraz widokami list, summary, board i tree; zwraca wiersze zadań albo liczniki.\n\n"
    "# Instrukcje\n"
    "- Zadania zamknięte (completed, cancelled) starsze niż DANACO_CODE_MCP_TASKS_LIST_DONE_DAYS dni (domyślnie 7) są ukryte; "
    "include_done=true albo jawny status pokazuje je.\n"
    "- Wiersz: numer, status, priorytet, temat, potem pary klucz=wartość: przypisanie, wait (zadania blokujące), due i tags. Pusty wynik to 0.\n"
    "- Kolejną stronę widoku list wskazuje offset albo cursor (pole next_cursor danych strukturalnych).\n"
    "- Widok timeline grupuje zadania według terminu due (po terminie, dziś, ten tydzień, później, bez terminu) z sumą estimate_min "
    "na grupę; nie łączy się z group_by.\n\n"
    "NIE należy wywoływać po każdej zmianie; wynik TaskCreate i TaskUpdate zawiera potwierdzenie. "
    "NIE należy używać do odczytu karty zadania; służy do tego TaskGet.\n\n"
    "Przykład: status „open”, ready true, sort „priority”.")
UPDATE_DESCRIPTION = (
    "Zmienia status, pola i zależności jednego lub wielu zadań albo usuwa zadanie; zwraca potwierdzenie ze zmienionymi polami.\n\n"
    "# Instrukcje\n"
    "- ids dodaje kolejne zadania zmieniane tak samo (bez subject, description i expect_rev); status=deleted usuwa zadanie "
    "i zdejmuje je z zależności.\n"
    "- Zależności: addBlockedBy, removeBlockedBy, addBlocks, removeBlocks; cykl jest odrzucany. Zadania odblokowane przez zmianę "
    "zwraca wiersz unblocked.\n"
    "- done_summary przy completed trafia do tablicy i raportu.\n\n"
    "NIE należy używać do tworzenia zadań; służy do tego TaskCreate. "
    "NIE należy zamykać zadania bez wykonania jego kryterium ani zmieniać zadań innych agentów.\n\n"
    "Przykład: taskId „3”, status „completed”, done_summary „Test dodany”.")


def text_property(description: str, **extra) -> dict:
    return {"type": "string", "description": description, **extra}


def id_list_property(description: str) -> dict:
    return {"type": "array", "items": {"type": "string"}, "description": description}


TASK_ITEM = {"type": "object", "additionalProperties": False, "properties": {
    "ref": {"type": "string"}, "subject": {"type": "string"}, "description": {"type": "string"}, "activeForm": {"type": "string"},
    "status": {"type": "string", "enum": list(ts.STATUSES)}, "priority": {"type": "string", "enum": list(ts.PRIORITIES)},
    "tags": {"type": "array", "items": {"type": "string"}}, "blockedBy": {"type": "array", "items": {"type": "string"}},
    "blocks": {"type": "array", "items": {"type": "string"}}, ts.ASSIGNEE: {"type": "string"}, "metadata": {"type": "object"},
    "done_when": {"type": "string"}, "due": {"type": "string"}, "estimate_min": {"type": "integer"}, "parent_id": {"type": "string"},
    "progress": {"type": "integer", "minimum": 0, "maximum": 100}}}

SHARED_FIELDS = {
    "description": text_property("Opis zadania: zakres i kryterium wykonania. Domyślnie brak.", maxLength=ts.DESCRIPTION_MAX),
    "activeForm": text_property("Forma czynna tematu do paska postępu (Piszę testy). Domyślnie brak.", maxLength=ts.SHORT_MAX),
    "priority": {"type": "string", "enum": list(ts.PRIORITIES), "description": "Priorytet: low, normal, high albo urgent. Domyślnie normal."},
    "tags": id_list_property(f"Tagi zadania (najwyżej {ts.TAGS_MAX}; litery, cyfry, . : / # + @ -). Domyślnie brak."),
    ts.ASSIGNEE: text_property("Przypisanie zadania: numer agenta albo nazwa adresata; pusty napis usuwa przypisanie. Domyślnie brak.",
                               maxLength=ts.ASSIGNEE_MAX),
    "metadata": {"type": "object",
                 "description": f"Dane dodatkowe (obiekt JSON) do {ts.METADATA_MAX_CHARS} znaków; w zmianie null usuwa klucz. Domyślnie brak."},
    "done_when": text_property("Kryterium ukończenia widoczne w karcie zadania. Domyślnie brak.", maxLength=ts.SHORT_MAX),
    "due": text_property("Termin RRRR-MM-DD albo RRRR-MM-DDTGG:MM. Domyślnie brak."),
    "estimate_min": {"type": "integer", "minimum": 0, "description": "Szacunek pracy w minutach. Domyślnie brak."},
    "parent_id": text_property("Numer zadania nadrzędnego (widok tree). Domyślnie brak."),
}


def create_spec() -> core.ToolSpec:
    """Zwraca definicję narzędzia TaskCreate."""
    return (
        core.ToolSpec(
            "TaskCreate", task_create, "Utworzenie zadania", CREATE_DESCRIPTION,
            {"subject": text_property("Temat zadania w trybie pojedynczym. Domyślnie brak (wymagany, gdy tasks jest pominięty).",
                                      maxLength=ts.SUBJECT_MAX),
             "description": SHARED_FIELDS["description"], "activeForm": SHARED_FIELDS["activeForm"],
             "status": {"type": "string", "enum": list(ts.STATUSES),
                        "description": "Status początkowy zadania. Domyślnie pending."},
             "priority": SHARED_FIELDS["priority"], "tags": SHARED_FIELDS["tags"],
             "blockedBy": id_list_property("Numery zadań blokujących (to zadanie czeka na ich zamknięcie). Domyślnie brak."),
             "blocks": id_list_property("Numery zadań czekających na zamknięcie tego zadania. Domyślnie brak."),
             ts.ASSIGNEE: SHARED_FIELDS[ts.ASSIGNEE], "metadata": SHARED_FIELDS["metadata"],
             "ref": text_property("Lokalna nazwa zadania we wsadzie (litera, potem litery, cyfry, _ . -). Domyślnie brak.",
                                  maxLength=31),
             "tasks": {"type": "array", "items": TASK_ITEM, "maxItems": 200,
                       "description": "Wsad do 200 zadań z polami jak w trybie pojedynczym. Domyślnie brak."},
             "dedupe": {"type": "boolean", "description": "Zwraca istniejące otwarte zadanie o tym samym temacie zamiast kopii. Domyślnie false."},
             "done_when": SHARED_FIELDS["done_when"], "due": SHARED_FIELDS["due"], "estimate_min": SHARED_FIELDS["estimate_min"],
             "parent_id": SHARED_FIELDS["parent_id"],
             "progress": {"type": "integer", "minimum": 0, "maximum": 100,
                          "description": "Postęp zadania w procentach (0–100); 100 nie zmienia statusu. Widoczny w tablicy tasks.md "
                                         "i w widokach list, board, tree jako pasek. Domyślnie brak."}},
            [], {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": False},
            {"task": {"type": "object"}, "tasks": {"type": "array"}, "created": {"type": "array"}, "refs": {"type": "object"},
             "duplicates": {"type": "array"}, "rev": {"type": "integer"}},
            "task", levels={"tasks": "S", "ref": "S", "dedupe": "S", "done_when": "S", "due": "S", "estimate_min": "S", "parent_id": "S",
                            "progress": "S"},
            target=lambda a: str(a.get("subject") or "wsad")))


def get_spec() -> core.ToolSpec:
    """Zwraca definicję narzędzia TaskGet."""
    return (
        core.ToolSpec(
            "TaskGet", task_get, "Odczyt zadania", GET_DESCRIPTION,
            {"taskId": text_property("Numer zadania (do 9 cyfr). Domyślnie brak (wymagany)."),
             "ids": id_list_property("Dodatkowe numery zadań w tym samym wywołaniu. Domyślnie brak."),
             "history": {"type": "string", "enum": ["none", "last", "full"],
                         "description": "Zakres historii: none, last (ostatni wpis) albo full. Domyślnie last."},
             "since_rev": {"type": "integer", "minimum": 0,
                           "description": "Zwraca wpisy historii nowsze niż podana rewizja zadania; 0 wyłącza filtr. Domyślnie 0."},
             "with_blockers": {"type": "boolean", "description": "Dopisuje status i temat zadań blokujących. Domyślnie false."},
             "description_max_chars": {"type": "integer", "minimum": 0,
                                       "description": "Ucina opis do podanej liczby znaków; 0 oznacza brak ucięcia. Domyślnie 0."}},
            ["taskId"], {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
            {"id": {"type": "string"}, "subject": {"type": "string"}, "description": {"type": "string"}, "status": {"type": "string"},
             "priority": {"type": "string"}, ts.ASSIGNEE: {"type": "string"}, "tags": {"type": ["array", "string"]},
             "blockedBy": {"type": ["array", "string"]}, "blocks": {"type": ["array", "string"]}, "rev": {"type": "integer"},
             "history": {"type": ["array", "string"]}, "blockers": {"type": "array"}, "task": {"type": "object"},
             "tasks": {"type": "array"}, "activeForm": {"type": "string"}, "due": {"type": "string"}, "done_when": {"type": "string"},
             "done_summary": {"type": "string"}, "parent_id": {"type": "string"}, "estimate_min": {"type": "integer"},
             "metadata": {"type": "object"}, "created_at": {"type": "string"}, "updated_at": {"type": "string"},
             "closed_at": {"type": "string"}, "progress": {"type": "integer"}}, "task",
            levels={"ids": "S", "history": "S", "since_rev": "S", "with_blockers": "S", "description_max_chars": "F"},
            target=lambda a: str(a.get("taskId") or "-")))


def list_spec() -> core.ToolSpec:
    """Zwraca definicję narzędzia TaskList."""
    return (
        core.ToolSpec(
            "TaskList", task_list, "Lista zadań", LIST_DESCRIPTION,
            {"status": {"type": "string", "enum": ["pending", "in_progress", "completed", "blocked", "cancelled", "open", "all"],
                        "description": "Filtr statusu: wartość statusu, open (pending, in_progress, blocked) albo all. Domyślnie all."},
             ts.ASSIGNEE: text_property("Filtr po przypisaniu zadania: numer agenta albo nazwa adresata. Domyślnie brak."),
             "tag": text_property("Filtr tagu: dokładna nazwa tagu. Domyślnie brak."),
             "view": {"type": "string", "enum": list(tv.VIEWS), "description": "Widok: list, summary, board, tree albo timeline (zadania według terminu due: po terminie, dziś, ten tydzień, później, bez terminu, z sumą estimate_min na grupę). Domyślnie list."},
             "ready": {"type": "boolean", "description": "Zwraca tylko zadania pending bez otwartych zadań blokujących. Domyślnie false."},
             "include_done": {"type": "boolean", "description": "Pokazuje także zadania zamknięte ponad 7 dni temu. Domyślnie false."},
             "sort": {"type": "string", "enum": list(tv.SORTS), "description": "Sortowanie: priority, updated, created albo id. Domyślnie id."},
             "order": {"type": "string", "enum": ["asc", "desc"], "description": "Kierunek sortowania: asc albo desc. Domyślnie asc."},
             "group_by": {"type": "string", "enum": list(tv.GROUPS), "description": "Grupowanie widoku list: status, przypisanie, tag albo priority. Domyślnie brak."},
             "search": text_property("Tekst szukany w temacie, opisie i tagach (bez wielkości liter). Domyślnie brak."),
             "overdue": {"type": "boolean", "description": "Zwraca tylko otwarte zadania po terminie due. Domyślnie false."},
             "changed_since": {"type": "integer", "minimum": 0, "description": "Zwraca zadania zmienione po rewizji magazynu (pole rev wyniku). Domyślnie brak."},
             "limit": {"type": "integer", "minimum": 0, "description": "Rozmiar strony widoku list, 0–10000; 0 oznacza brak podziału. Domyślnie 0."},
             "offset": {"type": "integer", "minimum": 0, "description": "Liczba pominiętych zadań widoku list. Domyślnie 0."},
             "parent_id": text_property("Tylko podzadania podanego zadania. Domyślnie brak.")},
            [], {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
            {"tasks": {"type": ["array", "string"]}, "total": {"type": "integer"}, "returned": {"type": "integer"}, "rev": {"type": "integer"},
             "counts": {"type": "object"}, "progress": {"type": "integer"}, "ready": {"type": ["array", "string"]},
             "hidden_done": {"type": "integer"}, "groups": {"type": "array"}}, "task",
            common=["verbosity", "fields", "format", "meta", "budget_tokens", "unchanged_since", "cursor", "save_to"],
            levels={"view": "S", "ready": "S", "include_done": "S", "sort": "S", "order": "S", "group_by": "S", "search": "S",
                    "overdue": "S", "changed_since": "S", "limit": "S", "offset": "S", "parent_id": "F"},
            target=lambda a: str(a.get("view") or "list")))


def update_spec() -> core.ToolSpec:
    """Zwraca definicję narzędzia TaskUpdate."""
    unchanged = "Domyślnie bez zmiany."
    return (
        core.ToolSpec(
            "TaskUpdate", task_update, "Zmiana zadania", UPDATE_DESCRIPTION,
            {"taskId": text_property("Numer zmienianego zadania (do 9 cyfr). Domyślnie brak (wymagany)."),
             "ids": id_list_property("Dodatkowe numery zadań zmienianych tak samo. Domyślnie brak."),
             "status": {"type": "string", "enum": [*ts.STATUSES, "deleted"],
                        "description": f"Nowy status; deleted usuwa zadanie. {unchanged}"},
             "subject": text_property(f"Nowy temat (jedno zadanie). {unchanged}", maxLength=ts.SUBJECT_MAX),
             "description": {**SHARED_FIELDS["description"], "description": f"Nowy opis (jedno zadanie). {unchanged}"},
             "activeForm": {**SHARED_FIELDS["activeForm"], "description": f"Nowa forma czynna tematu. {unchanged}"},
             "priority": {**SHARED_FIELDS["priority"], "description": f"Priorytet: low, normal, high albo urgent. {unchanged}"},
             ts.ASSIGNEE: {**SHARED_FIELDS[ts.ASSIGNEE], "description": f"Nowe przypisanie zadania; pusty napis usuwa przypisanie. {unchanged}"},
             "metadata": {**SHARED_FIELDS["metadata"], "description": f"Dane dodatkowe (obiekt JSON) do {ts.METADATA_MAX_CHARS} znaków; null usuwa klucz. {unchanged}"},
             "tags": {**SHARED_FIELDS["tags"], "description": f"Nowa pełna lista tagów. {unchanged}"},
             "add_tags": id_list_property("Tagi do dopisania. Domyślnie brak."),
             "remove_tags": id_list_property("Tagi do usunięcia. Domyślnie brak."),
             "addBlockedBy": id_list_property("Numery zadań blokujących do dodania. Domyślnie brak."),
             "removeBlockedBy": id_list_property("Numery zadań blokujących do usunięcia. Domyślnie brak."),
             "addBlocks": id_list_property("Numery zadań czekających na to zadanie, do dodania. Domyślnie brak."),
             "removeBlocks": id_list_property("Numery zadań czekających na to zadanie, do usunięcia. Domyślnie brak."),
             "comment": text_property("Komentarz do historii zadania. Domyślnie brak.", maxLength=ts.SHORT_MAX),
             "done_summary": text_property(f"Podsumowanie ukończenia do {ts.DONE_SUMMARY_MAX} znaków. Domyślnie brak.",
                                           maxLength=ts.DONE_SUMMARY_MAX),
             "expect_rev": {"type": "integer", "minimum": 0, "description": "Oczekiwana rewizja zadania (jedno zadanie); inna rewizja odrzuca zmianę. Domyślnie brak."},
             "done_when": {**SHARED_FIELDS["done_when"], "description": f"Nowe kryterium ukończenia. {unchanged}"},
             "due": {**SHARED_FIELDS["due"], "description": f"Termin RRRR-MM-DD albo RRRR-MM-DDTGG:MM. {unchanged}"},
             "estimate_min": {**SHARED_FIELDS["estimate_min"], "description": f"Szacunek pracy w minutach, od 0. {unchanged}"},
             "parent_id": {**SHARED_FIELDS["parent_id"], "description": f"Numer zadania nadrzędnego (widok tree). {unchanged}"},
             "progress": {"type": "integer", "minimum": 0, "maximum": 100,
                          "description": "Nowy postęp zadania w procentach, 0–100; 100 nie zmienia statusu, a status completed nie zmienia postępu. "
                                         + unchanged}},
            ["taskId"], {"readOnlyHint": False, "destructiveHint": True, "idempotentHint": False, "openWorldHint": False},
            {"success": {"type": "boolean"}, "taskId": {"type": "string"}, "updatedFields": {"type": "array"}, "statusChange": {"type": "object"},
             "updated": {"type": "array"}, "deleted": {"type": "array"}, "unblocked": {"type": "array"}, "rev": {"type": "integer"}},
            "task", levels={"ids": "S", "tags": "B", "add_tags": "S", "remove_tags": "S", "removeBlockedBy": "S", "removeBlocks": "S",
                            "comment": "S", "done_summary": "S", "expect_rev": "S", "done_when": "F", "due": "F", "estimate_min": "F",
                            "parent_id": "S", "priority": "S", "progress": "S"},
            target=lambda a: str(a.get("taskId") or "-")))


TASKS_URI = "danaco://tasks"
TASK_PREFIX = "danaco://task/"
BOARD_URI = mcp_resources.SESSION_PREFIX + BOARD_FILE


def notify_tasks_changed(ids: list[str]) -> None:
    """Hak magazynu po zapisie (ten proces zna zmianę wcześniej niż obserwator mtime): `updated` dla `danaco://tasks`, zmienionych
    `danaco://task/<id>` i — gdy tablica jest zapisywana — `danaco://session/tasks.md`."""
    mcp_resources.notify_updated(TASKS_URI)
    for tid in ids:
        mcp_resources.notify_updated(TASK_PREFIX + tid)
    if core.setting(AREA, "BOARD_SYNC", default=DEFAULTS["BOARD_SYNC"], kind="bool"):
        mcp_resources.session_changed(BOARD_FILE)


def resource_text(spec: core.ToolSpec, arg: dict) -> str:
    """Tekst wyniku narzędzia dla zasobu (kontekst jak `tools/call` bez pól wspólnych); błędy narzędzia i magazynu wracają jako błędy
    zasobu (`not_found` na brak zasobu)."""
    ctx = core.Context(SERVER, spec, core.session_id(), "resource", "normal", "text", "min", None, 0, "", "", "", "")
    try:
        result = spec.handler(arg, ctx)
    except core.ToolError as error:
        if error.code == "not_found":
            raise FileNotFoundError(error.message) from None
        raise mcp_resources.ResourceError(mcp_resources.CODE_INTERNAL, f"ERR {error.code}: {error.message}") from None
    except ts.StoreError as error:
        raise mcp_resources.ResourceError(mcp_resources.CODE_INTERNAL, f"ERR {error.code}: {error.message}") from None
    return result.text or ""


def list_task_resources() -> list[dict]:
    """Zwraca zadania otwarte i zamknięte w ciągu LIST_DONE_DAYS (jak domyślna lista `TaskList`), rosnąco według numeru."""
    try:
        tasks = make_store(core.session_id()).snapshot()["tasks"]
    except ts.StoreError:
        return []
    blocks = ts.blocks_map(tasks)
    views = [ts.public(t, tasks, blocks, keep_revision=True) for t in tasks.values()]
    done_days = int(core.setting(AREA, "LIST_DONE_DAYS", default=DEFAULTS["LIST_DONE_DAYS"], kind="int"))
    shown, _hidden = tv.filter_tasks(views, tasks, now=time.time(), status="all", include_done=False, done_days=done_days)
    return [{"uri": TASK_PREFIX + t["id"], "name": f"{t['id']} {t['subject']}", "description": f"Zadanie {t['id']} ({t['status']})."}
            for t in sorted(shown, key=lambda item: int(item["id"]))]


def read_task_resource(uri: str, params: dict[str, str]) -> str:
    task_id = params.get("id", "")
    if not ts.ID_RE.match(task_id):
        raise ValueError("numer zadania w adresie danaco://task/{id} to od 1 do 9 cyfr.")
    return resource_text(get_spec(), {"taskId": task_id, "history": "last"})


def read_tasks_resource(uri: str, params: dict[str, str]) -> str:
    return resource_text(list_spec(), {})


def register_resources() -> None:
    """Rejestruje zasoby obszaru zadań (`danaco://task/{id}`, `danaco://tasks`); zasoby katalogu wyników sesji rejestruje rdzeń."""
    mcp_resources.register(mcp_resources.Provider(TASK_PREFIX + "{id}", "task", "Karta zadania sesji (jak TaskGet, historia: last).",
                                                  "text/markdown", list_task_resources, read_task_resource, True))
    mcp_resources.register(mcp_resources.Provider(TASKS_URI, "tasks", "Lista zadań sesji (jak TaskList, format compact).", "text/plain",
                                                  lambda: [{"uri": TASKS_URI, "name": "tasks"}], read_tasks_resource, True))


def tool_definitions() -> dict:
    """Zwraca narzędzia programu Tasks pod nazwami po zbudowaniu."""
    return {"TaskCreate": create_spec(), "TaskGet": get_spec(), "TaskList": list_spec(), "TaskUpdate": update_spec()}


SERVER = core.Server("Danaco", VERSION, tool_definitions, INSTRUCTIONS, area=AREA)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
