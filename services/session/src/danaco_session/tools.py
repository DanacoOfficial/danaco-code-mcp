# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/session/src/danaco_session/tools.py
# Responsibility:   Narzędzia programu Session.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Narzędzia programu Session: Report (raport sesji) i Status (pulpit sesji, moduł status.py).

Render i eksport raportu zasilają podgląd operatora (`preview.emit("report", …)`), a plik `report.md` trafia do katalogu
raportów sesji i do `$DANACO_SESSION` (gdy zmienna wskazuje istniejący katalog)."""
from __future__ import annotations

import os
import time

from danaco_core import activity, cache, mcp_environment, mcp_resources, preview, results_output, session_summary
from danaco_core import mcp_core as core
from danaco_session import report as rt
from danaco_session import status
from danaco_session import taskfiles as tf
from danaco_core import config

VERSION = "1.0"
REPORT_FILE = "report.md"
INSTRUCTIONS = (
    "Narzędzia składają raport sesji (Report) i zwracają pulpit sesji z zadaniami, zadaniami w tle, agentami i ostatnimi zdarzeniami (Status). "
    "Raport i pulpit są widoczne dla Danaco Official w oknie aplikacji."
)
REPORT_URI = mcp_resources.SESSION_PREFIX + REPORT_FILE


def session_copy_path(primary: str) -> str | None:
    """Ścieżka kopii pliku w katalogu `$DANACO_SESSION` albo None, gdy zmienna nie wskazuje istniejącego katalogu lub kopia
    pokrywałaby się z plikiem głównym."""
    base = mcp_environment.writable_session_dir()
    if not base or not mcp_environment.owns_session_dir(mcp_environment.session_id()):
        return None
    path = os.path.join(base, os.path.basename(primary))
    return None if os.path.realpath(path) == os.path.realpath(primary) else path


def write_session_copy(path: str, content: str) -> list[str]:
    """Zapisuje kopię pliku raportu w `$DANACO_SESSION` (gdy katalog istnieje); zwraca ostrzeżenie przy nieudanym zapisie."""
    copy = session_copy_path(path)
    if copy is None:
        return []
    try:
        tf.atomic_write(copy, content)
    except OSError as error:
        return [f"warn: kopia raportu nie została zapisana ({copy}): {error.strerror or error.__class__.__name__}"]
    return []


def emit_report(tool: str, target: str, summary: str, state: str = "ok") -> None:
    """Zgłasza zdarzenie podglądu `report` dla renderu albo eksportu raportu."""
    preview.emit("report", tool, state=state, target=target, summary=summary)


def store_path(session: str) -> str:
    return session_summary.tasks_state_path(results_output.safe_session(session))


def report_tasks(sessions: list[str], start: str) -> tuple[list[dict], list[str]]:
    """Zwraca zadania sesji z podanej listy (jeden plik magazynu na sesję) zmienione od `start` i wiersz o pominiętych sesjach.

    Plik nieczytelny albo z niepoprawnym JSON jest pomijany; powód trafia do zwracanej listy."""
    found, skipped = [], []
    for name in sessions:
        if not os.path.exists(store_path(name)):
            continue
        try:
            tasks = tf.read_tasks(store_path(name))
        except tf.StoreError as error:
            skipped.append(f"{name} ({error.message.rstrip('.')})")
            continue
        found += tf.views(tasks)
    notes = [f"Pominięto zadania sesji: {', '.join(skipped)}"] if skipped else []
    return [t for t in found if t.get("updated_at", "") >= start], notes


def report_add(arg: dict, ctx: core.Context) -> core.ToolResult:
    items = rt.clean_items(arg.get("items"))
    title = core.text_argument(arg, "title", low=1, high=rt.TITLE_MAX)
    summary = core.text_argument(arg, "summary", low=1, high=rt.SUMMARY_MAX)
    log = rt.ReportLog(rt.reports_dir(ctx.session))
    added = log.add(items, time.time())
    log.set_meta(title, summary)
    if core.setting("CORE", "REPORT_AUTOSAVE", default=rt.CORE_SETTING_DEFAULTS["REPORT_AUTOSAVE"], kind="bool"):
        rt.saved()  # Raport sesji zmienił treść (wpisy ręczne): `updated` dla danaco://session/report.md.
    confirm = f"OK {added}"
    return core.ToolResult(data={"added": added, "total": len(log.items())}, confirm={"quiet": confirm, "compact": confirm},
                           digest=f"Dodano {added} {activity.plural(added, 'wpis', 'wpisy', 'wpisów')} raportu", target="add",
                           allow_save=False)


def report_show(ctx: core.Context, sessions: list[str], start: str) -> core.ToolResult:
    items = rt.collect_items(sessions, start)
    meta = rt.ReportLog(rt.reports_dir(ctx.session)).meta()
    text = rt.render_items_text(items, meta)
    return core.ToolResult(data={**meta, "items": items, "total": len(items)}, text=text, etag=cache.etag(text),
                           digest=f"{len(items)} {activity.plural(len(items), 'wpis', 'wpisy', 'wpisów')} raportu", target="show")


def report_max_lines() -> int:
    return int(core.setting("CORE", "REPORT_MAX_LINES", default=rt.DEFAULT_MAX_LINES, kind="int"))


def report_link(result: core.ToolResult, session: str, name: str = REPORT_FILE) -> core.ToolResult:
    """Dokłada odnośnik do pliku raportu sesji (`danaco://session/report.md`), gdy plik istnieje; bez zarejestrowanego zasobu odnośnik jest `file://`."""
    path = os.path.join(rt.reports_dir(session), name)
    if os.path.isfile(path):
        result.add_link(REPORT_URI if mcp_resources.is_registered(REPORT_URI) else path, "raport sesji")
    return result


def report_link_status(result: core.ToolResult) -> core.ToolResult:
    """Dodaje odnośnik do stanu sesji (`danaco://session/status`) dla wyniku `stats`."""
    uri = mcp_resources.SESSION_PREFIX + "status"
    if mcp_resources.is_registered(uri):
        result.add_link(uri, "stan sesji")
    return result


def report_activity_arguments(arg: dict) -> tuple[list[str], list[str], int]:
    """Zwraca pola action=activity: stany, narzędzia i liczbę zdarzeń (domyślnie 50, 1–500)."""
    statuses, tools = rt.report_clean_statuses(arg.get("statuses")), rt.report_clean_tools(arg.get("tools"))
    try:
        limit = core.integer_argument({"limit": arg["limit"]} if arg.get("limit") is not None else {}, "limit", rt.ACTIVITY_LIMIT_DEFAULT,
                                      1, rt.ACTIVITY_LIMIT_MAX)
    except core.ArgumentError as error:
        raise rt.report_argument_error(str(error)) from None
    return statuses, tools, limit


def report_activity(arg: dict, ctx: core.Context, sessions: list[str], start: str) -> core.ToolResult:
    statuses, tools, limit = report_activity_arguments(arg)
    events = rt.collect_events(sessions, start)
    shown, older = rt.report_select_events(events, statuses, tools, limit)
    shown = [rt.report_mask_event(e) for e in shown]
    next_cursor = ctx.snapshots.put(older, {"view": rt.ACTIVITY_VIEW, "total": len(events)}, session=ctx.session) if older else ""
    text = rt.report_activity_text(shown, len(events))
    return core.ToolResult(data={"events": shown, "total": len(events), "returned": len(shown)}, text=text, etag=cache.etag(text),
                           next_cursor=next_cursor, target="activity",
                           digest=f"{len(shown)} {activity.plural(len(shown), 'zdarzenie', 'zdarzenia', 'zdarzeń')} dziennika")


def report_activity_page(arg: dict, ctx: core.Context) -> core.ToolResult:
    """Zwraca starsze zdarzenia dziennika z migawki `cursor` (strona = `limit`, domyślnie 50), w kolejności czasu."""
    _statuses, _tools, limit = report_activity_arguments({"limit": arg.get("limit")})
    meta = ctx.snapshots.get(ctx.cursor, ctx.session).get("meta", {})
    if meta.get("view") != rt.ACTIVITY_VIEW:
        raise core.ToolError("invalid_argument", "Kursor pochodzi z innej akcji raportu niż activity.", 'Przykład: action="render", cursor="<next_cursor>".')
    page, following, _count = ctx.snapshots.page(ctx.cursor, limit, ctx.session)
    shown = [rt.report_mask_event(e) for e in reversed(page)]
    text = rt.report_activity_text(shown, int(meta.get("total", len(shown))))
    return core.ToolResult(data={"events": shown, "total": int(meta.get("total", len(shown))), "returned": len(shown)}, text=text,
                           etag=cache.etag(text), next_cursor=following or "", target="activity",
                           digest=f"Starsze zdarzenia dziennika: {len(shown)}")


def report_export_format(arg: dict) -> str:
    value = arg.get("export_format")
    if value is not None and value not in rt.EXPORT_FORMATS:
        raise rt.report_argument_error(f"export_format przyjmuje wyłącznie wartości: {', '.join(rt.EXPORT_FORMATS)}; podano {value!r}.")
    return str(core.setting("CORE", "REPORT_EXPORT_FORMAT", value, default=rt.EXPORT_DEFAULT_FORMAT, choices=rt.EXPORT_FORMATS))


def report_export(arg: dict, ctx: core.Context, sessions: list[str], start: str) -> core.ToolResult:
    """Zapisuje raport do `reports/report.<md|html|json>` (atomowo, 0660; nadpisuje poprzedni eksport tej postaci) i zwraca odnośnik."""
    export_format = report_export_format(arg)
    tasks, notes = report_tasks(sessions, start)
    events, items = rt.collect_events(sessions, start), rt.collect_items(sessions, start)
    meta = rt.ReportLog(rt.reports_dir(ctx.session)).meta()
    report = rt.build_report(events, tasks, items, meta, report_max_lines(), notes)
    generated = tf.iso(time.time())
    if export_format == "html":
        content = rt.report_render_html(report, tasks, events, generated, ctx.session)
    elif export_format == "json":
        content = rt.report_render_json(report, generated, ctx.session)
    else:
        content = rt.mark_markdown(rt.render_report_markdown(report, generated))
    path = rt.report_export_path(ctx.session, export_format)
    try:
        tf.atomic_write(path, content)
    except OSError as error:
        raise core.ToolError("internal", f"Eksport raportu nie został zapisany: {error.strerror or error.__class__.__name__}.") from None
    size = os.path.getsize(path)
    control = []
    if export_format == "md":
        control = write_session_copy(path, content)
        rt.saved()
    emit_report("Report", "export", f"Wyeksportowano raport ({export_format}, {size} B): {path}")
    confirm = f"OK export {path} ({size} B)"
    result = core.ToolResult(data={"export_file": path, "export_format": export_format, "export_bytes": size},
                             confirm={"quiet": confirm, "compact": confirm}, target="export", allow_save=False, control=control,
                             digest=f"Wyeksportowano raport ({export_format}, {size} B)")
    if export_format == "md":
        return report_link(result, ctx.session)
    result.add_link(path, f"raport sesji ({export_format})")
    return result


def report_page(ctx: core.Context) -> core.ToolResult:
    """Zwraca kolejną stronę pozycji raportu ponad `REPORT_MAX_LINES` z migawki wskazanej przez `cursor` (wielkość strony = REPORT_MAX_LINES)."""
    if ctx.snapshots.get(ctx.cursor, ctx.session).get("meta", {}).get("view") == rt.ACTIVITY_VIEW:
        raise core.ToolError("invalid_argument", "Kursor pochodzi z action=activity.", 'Przykład: action="activity", cursor="<next_cursor>".')
    page, following, total = ctx.snapshots.page(ctx.cursor, report_max_lines() or rt.DEFAULT_MAX_LINES, ctx.session)
    sections = rt.page_sections(page)
    text = rt.render_report_text({"sections": sections})
    return core.ToolResult(data={"sections": sections, "total": total}, text=text, etag=cache.etag(text), next_cursor=following or "",
                           target="render", digest=f"Dalszy ciąg raportu: {len(page)} {activity.plural(len(page), 'pozycja', 'pozycje', 'pozycji')}")


def report_render(ctx: core.Context, sessions: list[str], start: str, scope: str) -> core.ToolResult:
    tasks, notes = report_tasks(sessions, start)
    events, items, meta = rt.collect_events(sessions, start), rt.collect_items(sessions, start), rt.ReportLog(rt.reports_dir(ctx.session)).meta()
    max_lines = report_max_lines()
    report = rt.build_report(events, tasks, items, meta, max_lines, notes)
    overflow = rt.overflow_lines(rt.build_report(events, tasks, items, meta, 0, notes)["sections"], max_lines)
    next_cursor = ctx.snapshots.put(overflow, session=ctx.session) if overflow else ""
    text = rt.render_report_text(report)
    markdown = rt.render_report_markdown(report, tf.iso(time.time()))
    data = dict(report)
    control = []
    if scope == "session" and core.setting("CORE", "REPORT_AUTOSAVE", default=rt.CORE_SETTING_DEFAULTS["REPORT_AUTOSAVE"], kind="bool"):
        path = os.path.join(rt.reports_dir(ctx.session), REPORT_FILE)
        content = rt.mark_markdown(markdown)
        try:
            tf.atomic_write(path, content)
            data["report_file"] = path
            control = write_session_copy(path, content)
            rt.saved()
        except OSError as error:
            control = [f"warn: raport nie został zapisany: {error.strerror or error.__class__.__name__}"]
    count = sum(len(v) for v in report["sections"].values())
    digest = f"Raport: {count} {activity.plural(count, 'pozycja', 'pozycje', 'pozycji')}"
    emit_report("Report", "render", digest)
    return core.ToolResult(data=data, text=text, markdown=markdown, etag=cache.etag(text), target="render", control=control,
                           next_cursor=next_cursor, digest=digest)


def report_stats(sessions: list[str], start: str) -> core.ToolResult:
    tasks, notes = report_tasks(sessions, start)
    stats = rt.build_stats(rt.collect_events(sessions, start), tasks, rt.collect_items(sessions, start))
    text = rt.render_stats_text(stats)
    if notes:
        stats["notes"] = notes
        text = "\n".join(([] if text == "0" else [text]) + notes)
    return core.ToolResult(data={"stats": stats}, text=text, etag=cache.etag(text), target="stats",
                           digest=f"{stats['events']} {activity.plural(stats['events'], 'zdarzenie', 'zdarzenia', 'zdarzeń')}")


def report_config() -> core.ToolResult:
    rows = rt.config_rows(dict(config.environment()))
    return core.ToolResult(data={"config": rows}, text=rt.render_config_text(rows), target="config",
                           digest=f"{len(rows)} {activity.plural(len(rows), 'zmienna', 'zmienne', 'zmiennych')}")


def report_enabled() -> bool:
    return core.area_enabled("CORE") and core.setting("CORE", "REPORT_ENABLED", default=rt.CORE_SETTING_DEFAULTS["REPORT_ENABLED"],
                                                       kind="bool")


def report(arg: dict, ctx: core.Context) -> core.ToolResult:
    if not report_enabled():
        raise core.ToolError("disabled", "Raport jest wyłączony (DANACO_CODE_MCP_CORE_REPORT_ENABLED=0 albo DANACO_CODE_MCP_CORE_ENABLED=0).")
    if arg.get("action") in (None, ""):
        core.choice_argument(arg, "action", rt.ACTIONS_BASE, "", blank_default=False)  # Przy braku action kod zwraca komunikat z pięcioma pierwotnymi wartościami.
    action = core.choice_argument(arg, "action", rt.ACTIONS, "", blank_default=False)
    scope = core.choice_argument(arg, "scope", rt.SCOPES, "session")
    rt.report_check_scope_of_fields(arg, action)
    if ctx.cursor:
        if action not in ("render", "activity"):
            raise core.ToolError("invalid_argument", "Pole cursor dotyczy wyłącznie action=render.", 'Przykład: action="render", cursor="<next_cursor>".')
        return report_page(ctx) if action == "render" else report_activity_page(arg, ctx)
    if action == "add":
        return report_link(report_add(arg, ctx), ctx.session)
    if action == "config":
        return report_config()
    start = rt.scope_start(scope, arg.get("since") or "", time.time())
    sessions = rt.scope_sessions(scope, ctx.session)
    if action == "show":
        return report_link(report_show(ctx, sessions, start), ctx.session)
    if action == "activity":
        return report_activity(arg, ctx, sessions, start)
    if action == "export":
        return report_export(arg, ctx, sessions, start)
    if action == "render":
        return report_link(report_render(ctx, sessions, start, scope), ctx.session)
    return report_link_status(report_stats(sessions, start))


def text_property(description: str, **extra) -> dict:
    return {"type": "string", "description": description, **extra}


REPORT_DESCRIPTION = (
    "Składa raport sesji (wykonane, problemy, decyzje, następne) z dziennika aktywności, zadań i wpisów ręcznych bez udziału modelu.\n\n"
    "# Instrukcje\n"
    "- add dopisuje items, title i summary; show zwraca wpisy ręczne; config zwraca zmienne DANACO_CODE_MCP_*; "
    "render zwraca raport i przy scope=session zapisuje plik report.md w katalogu wyników sesji (oraz w katalogu sesji $DANACO_SESSION).\n"
    "- stats zwraca liczniki zdarzeń: errors (błędy narzędzi i limity), denied (odmowy), exited (polecenia z kodem wyjścia różnym od 0), "
    "stopped (zatrzymane), unchanged (wyniki bez zmian).\n"
    "- activity wypisuje zdarzenia dziennika aktywności (filtry statuses, tools, limit; starsze zdarzenia przez cursor); "
    "export zapisuje raport do reports/report.<md|html|json> (export_format) i zwraca odnośnik.\n"
    "- Zadania pochodzą z katalogu DANACO_CODE_MCP_TASKS_DIR; przy domyślnym katalogu raport obejmuje zadania bieżącej sesji, "
    "a zdarzenia wszystkich sesji z zakresu.\n\n"
    "NIE należy przepisywać raportu ręcznie do wyniku ani wpisywać do niego treści poufnych. "
    "NIE należy używać do zarządzania zadaniami; służy do tego TaskUpdate.\n\n"
    "Przykład: action „add”, items [{„kind”: „done”, „text”: „Testy przechodzą”}].")


def report_spec() -> core.ToolSpec:
    """Zwraca definicję narzędzia Report."""
    return (
        core.ToolSpec(
            "Report", report, "Raport sesji", REPORT_DESCRIPTION,
            {"action": {"type": "string", "enum": list(rt.ACTIONS),
                        "description": "Operacja raportu: add, show, render, stats, config, activity (zdarzenia dziennika) albo export "
                                       "(zapis raportu do pliku w reports/ i odnośnik). Domyślnie brak (wymagany)."},
             "title": text_property("Tytuł raportu zapisywany przy add. Domyślnie bez zmiany.", maxLength=rt.TITLE_MAX),
             "summary": text_property("Streszczenie raportu zapisywane przy add. Domyślnie bez zmiany.", maxLength=rt.SUMMARY_MAX),
             "items": {"type": "array", "maxItems": rt.ITEMS_PER_CALL, "items": {"type": "object", "additionalProperties": False, "properties": {
                 "kind": {"type": "string", "enum": list(rt.KINDS)}, "text": {"type": "string", "maxLength": rt.ITEM_TEXT_MAX},
                 "ref": {"type": "string"}}, "required": ["kind", "text"]},
                 "description": "Wpisy dla add {kind: done, problem, decision albo next; text; ref opcjonalny}. Domyślnie brak."},
             "scope": {"type": "string", "enum": list(rt.SCOPES), "description": "Zakres danych: session, today albo all. Domyślnie session."},
             "since": text_property("Dolna granica czasu UTC w formacie RRRR-MM-DD albo RRRR-MM-DDTGG:MM:SSZ. Domyślnie bez granicy."),
             "statuses": {"type": "array", "maxItems": rt.ACTIVITY_STATUSES_MAX, "items": {"type": "string"},
                          "description": "Dla activity: stany dziennika do pokazania (ok, unchanged, error, denied, limit, running, exited, "
                                         "stopped); najwyżej 8. Domyślnie wszystkie."},
             "tools": {"type": "array", "maxItems": rt.ACTIVITY_TOOLS_MAX, "items": {"type": "string"},
                       "description": "Dla activity: nazwy narzędzi (np. Read, Bash); najwyżej 30. Domyślnie wszystkie."},
             "limit": {"type": "integer", "minimum": 1, "maximum": rt.ACTIVITY_LIMIT_MAX,
                       "description": "Dla activity: liczba ostatnich zdarzeń, 1–500. Domyślnie 50."},
             "export_format": {"type": "string", "enum": list(rt.EXPORT_FORMATS),
                               "description": "Dla export: postać pliku raportu (md, html albo json). Domyślnie wartość "
                                              "DANACO_CODE_MCP_CORE_REPORT_EXPORT_FORMAT (md)."}},
            ["action"], {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": False},
            {"added": {"type": "integer"}, "total": {"type": "integer"}, "title": {"type": "string"}, "summary": {"type": "string"},
             "items": {"type": "array"}, "sections": {"type": "object"}, "sources": {"type": "object"}, "report_file": {"type": "string"},
             "stats": {"type": "object"}, "config": {"type": "array"}, "events": {"type": "array"}, "returned": {"type": "integer"},
             "export_file": {"type": "string"}, "export_format": {"type": "string"}, "export_bytes": {"type": "integer"}},
            "report", common=["verbosity", "fields", "format", "meta", "budget_tokens", "unchanged_since", "cursor", "save_to"],
            levels={"scope": "S", "since": "S", "title": "S", "summary": "S", "statuses": "S", "tools": "S", "limit": "S",
                    "export_format": "S"},
            target=lambda a: str(a.get("action") or "-"), mask_output=True))


def notify_report_changed() -> None:
    """Zgłasza po zapisie raportu (autosave, wpisy ręczne) powiadomienie `updated` dla `danaco://session/report.md` (plik raportu uznany za znany obserwatorowi)."""
    mcp_resources.session_changed(os.path.basename(mcp_resources.watched_path(REPORT_URI)))


def register_resources() -> None:
    """Podpina powiadomienie o zasobie `danaco://session/report.md` do zapisów raportu; zasoby katalogu wyników sesji rejestruje rdzeń."""
    rt.on_saved(notify_report_changed)


def tool_definitions() -> dict:
    """Zwraca narzędzia programu Session pod nazwami po zbudowaniu; Report i Status tylko przy włączonych funkcjach."""
    tools = {}
    if report_enabled():
        tools["Report"] = report_spec()
    if status.enabled():
        tools[status.TOOL_NAME] = status.spec()
    return tools


SERVER = core.Server("Danaco", VERSION, tool_definitions, INSTRUCTIONS)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
