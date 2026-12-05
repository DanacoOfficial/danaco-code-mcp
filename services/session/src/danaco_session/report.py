# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/session/src/danaco_session/report.py
# Responsibility:   Raport sesji składany z dziennika aktywności, zadań i wpisów ręcznych, bez udziału modelu.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Raport sesji składany z dziennika aktywności, zadań i wpisów ręcznych, bez udziału modelu.

Funkcje build_report, build_stats i config_rows są czyste; ReportLog i collect_events czytają i zapisują pliki.
Zadania pochodzą z plików magazynu programu Tasks (`taskfiles`), bez importu tego programu."""
from __future__ import annotations

import html
import json
import os
import sys
from collections.abc import Callable
from typing import Any

from danaco_core import activity, mcp_guard, results_output
from danaco_session import taskfiles as tf

sys.dont_write_bytecode = True

KINDS = ("done", "problem", "decision", "next")
SECTION_TITLES = {"done": "Wykonane", "problem": "Problemy", "decision": "Decyzje", "next": "Następne"}
SCOPES = ("session", "today", "all")
TITLE_MAX = 120
SUMMARY_MAX = 600
ITEM_TEXT_MAX = 500
ITEMS_PER_CALL = 50
DEFAULT_MAX_LINES = 40
TARGETS_SHOWN = 3
PROBLEM_STATUSES = ("error", "denied", "limit", "exited")
#: Liczniki `stats`: pole wyniku na statusy zdarzeń, które zlicza (zatrzymanie na żądanie nie jest problemem raportu).
STATS_GROUPS = {"errors": ("error", "limit"), "denied": ("denied",), "exited": ("exited",), "stopped": ("stopped",)}
WORK_KINDS = ("write", "exec", "net")
CONFIG_PREFIXES = ("DANACO_CODE_MCP_", "DANACO_CODE_MCP_")
#: Słownik zawiera wartości domyślne ustawień rdzenia używanych przez raport (obszar zadań opisuje taskfiles.TASKS_SETTING_DEFAULTS).
CORE_SETTING_DEFAULTS = {"REPORT_ENABLED": True, "REPORT_MAX_LINES": DEFAULT_MAX_LINES, "REPORT_AUTOSAVE": True, "ACTIVITY_LEVEL": "all"}
PATH_SETTINGS = (("DANACO_CODE_MCP_CORE_RESULTS_DIR", "$TMPDIR/danaco-tools/activity"), ("DANACO_CODE_MCP_TASKS_DIR", "$DANACO_SESSION/tasks (bez prawa zapisu: $TMPDIR/danaco-tools/tasks)"),
                 ("DANACO_CODE_MCP_TASKS_NATIVE_DIR", "$CLAUDE_CONFIG_DIR/tasks"))
HEAD_SETTINGS = ("DANACO_CODE_MCP_TASKS_ENABLED", "DANACO_CODE_MCP_CORE_ENABLED")


_SAVED_HOOKS: list[Callable[[], None]] = []


def on_saved(hook: Callable[[], None]) -> None:
    """Rejestruje hak wywoływany po zapisie raportu (autosave, dopisanie wpisów); serwer podpina powiadomienie o zasobie `danaco://session/report.md`."""
    if hook not in _SAVED_HOOKS:
        _SAVED_HOOKS.append(hook)


def saved() -> None:
    """Wywołuje zarejestrowane haki po zapisie raportu; błąd haka (dodatku) nie zmienia wyniku zapisu."""
    for hook in tuple(_SAVED_HOOKS):
        try:
            hook()
        except Exception:  # noqa: BLE001 — powiadomienie o zasobie nie może przerwać zapisu raportu
            continue


def config_defaults() -> list[tuple[str, str]]:
    """Zwraca znane zmienne z wartością domyślną; liczby i wartości logiczne występują w zapisie zmiennych środowiska (1/0)."""
    def text(value) -> str:
        return str(int(value)) if isinstance(value, bool) else str(value)
    known = [(name, "1") for name in HEAD_SETTINGS]
    known += [(f"DANACO_CODE_MCP_CORE_{key}", text(value)) for key, value in CORE_SETTING_DEFAULTS.items()]
    known += [(f"DANACO_CODE_MCP_TASKS_{key}", text(value)) for key, value in tf.TASKS_SETTING_DEFAULTS.items()]
    return known + list(PATH_SETTINGS)


def reports_dir(session: str) -> str:
    return os.path.join(results_output.session_dir(session), "reports")


def clean_items(items) -> list[dict]:
    if not isinstance(items, list) or not items:
        raise tf.StoreError("invalid_argument", "Pole items musi być niepustą listą wpisów {kind, text, ref}.")
    if len(items) > ITEMS_PER_CALL:
        raise tf.StoreError("invalid_argument", f"Jedno wywołanie przyjmuje najwyżej {ITEMS_PER_CALL} wpisów.")
    cleaned = []
    for item in items:
        if not isinstance(item, dict) or set(item) - {"kind", "text", "ref"}:
            raise tf.StoreError("invalid_argument", "Wpis raportu musi być obiektem z polami kind, text i ref.")
        text = item.get("text")
        if item.get("kind") not in KINDS or not isinstance(text, str) or not text.strip() or len(text.strip()) > ITEM_TEXT_MAX:
            raise tf.StoreError("invalid_argument", f"Wpis wymaga kind ({', '.join(KINDS)}) i text do {ITEM_TEXT_MAX} znaków.",
                              'Przykład: items=[{"kind":"done","text":"Dodano test"}].')
        ref = item.get("ref", "")
        if not isinstance(ref, str) or len(ref) > 200:
            raise tf.StoreError("invalid_argument", "Pole ref wpisu musi być napisem do 200 znaków.")
        cleaned.append({"kind": item["kind"], "text": mcp_guard.mask(" ".join(text.split())),
                        **({"ref": mcp_guard.mask(ref.strip())} if ref.strip() else {})})
    return cleaned


class ReportLog:
    """Klasa zarządza wpisami ręcznymi (items.jsonl, dopisywanie) i nagłówkiem (meta.json) raportu jednej sesji w jej katalogu reports."""

    def __init__(self, directory: str):
        self.items_path = os.path.join(directory, "items.jsonl")
        self.meta_path = os.path.join(directory, "meta.json")
        self.directory = directory

    def add(self, items: list[dict], now: float) -> int:
        os.makedirs(self.directory, mode=0o770, exist_ok=True)
        data = "".join(json.dumps({"ts": tf.iso(now), **item}, ensure_ascii=False, separators=(",", ":")) + "\n" for item in items)
        fd = os.open(self.items_path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o660)
        try:
            os.write(fd, data.encode("utf-8"))
        finally:
            os.close(fd)
        return len(items)

    def items(self) -> list[dict]:
        result = []
        try:
            with open(self.items_path, encoding="utf-8") as stream:
                for line in stream:
                    try:
                        result.append(json.loads(line))
                    except ValueError:
                        continue
        except OSError:
            pass
        return result

    def set_meta(self, title: str, summary: str) -> None:
        meta = self.meta()
        if title:
            meta["title"] = title
        if summary:
            meta["summary"] = summary
        if meta:
            tf.atomic_write(self.meta_path, json.dumps(meta, ensure_ascii=False))

    def meta(self) -> dict:
        try:
            with open(self.meta_path, encoding="utf-8") as stream:
                data = json.load(stream)
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}


def scope_start(scope: str, since: str, now: float) -> str:
    """Zwraca dolną granicę czasu zdarzeń (ISO UTC) albo pusty napis. Niepoprawne since jest błędem wejścia."""
    parsed = tf.parse_time(since) if since else None
    if since and parsed is None:
        raise tf.StoreError("invalid_argument", "Pole since musi mieć postać RRRR-MM-DD albo RRRR-MM-DDTGG:MM[:SS]Z.")
    floor = parsed
    if scope == "today":
        midnight = now - now % 86400
        floor = max(floor or 0, midnight)
    return tf.iso(floor) if floor is not None else ""


def scope_sessions(scope: str, session: str) -> list[str]:
    if scope == "session":
        return [session]
    try:
        names = sorted(e.name for e in os.scandir(results_output.results_dir()) if e.is_dir())
    except OSError:
        return [session]
    return names or [session]


def collect_events(sessions: list[str], start: str) -> list[dict]:
    events = [event for name in sessions for event in activity.iter_events(name) if event.get("ts", "") >= start]
    return sorted(events, key=lambda e: (e.get("ts", ""), e.get("seq", 0)))


def collect_items(sessions: list[str], start: str) -> list[dict]:
    items = [item for name in sessions for item in ReportLog(reports_dir(name)).items() if item.get("ts", "") >= start]
    return sorted(items, key=lambda i: i.get("ts", ""))


def _cap(lines: list[str], limit: int) -> list[str]:
    if limit <= 0 or len(lines) <= limit:
        return lines
    return lines[:limit] + [f"… +{len(lines) - limit}"]


def _item_lines(items: list[dict], kind: str) -> list[str]:
    return [i["text"] + (f" [{i['ref']}]" if i.get("ref") else "") for i in items if i.get("kind") == kind]


def _work_lines(events: list[dict]) -> list[str]:
    groups: dict[str, list[str]] = {}
    for event in events:
        if event.get("kind") in WORK_KINDS and event.get("status") == "ok":
            groups.setdefault(event["tool"], []).append(event.get("target", "-"))
    lines = []
    for tool, targets in groups.items():
        unique = list(dict.fromkeys(targets))
        shown = ", ".join(unique[:TARGETS_SHOWN]) + (f" (+{len(unique) - TARGETS_SHOWN})" if len(unique) > TARGETS_SHOWN else "")
        lines.append(f"{tool} ×{len(targets)}: {shown}")
    return lines


def _failure_lines(events: list[dict]) -> list[str]:
    counts: dict[tuple, int] = {}
    for event in events:
        if event.get("status") in PROBLEM_STATUSES:
            key = (event["tool"], event.get("target", "-"), event.get("digest", ""))
            counts[key] = counts.get(key, 0) + 1
    return [f"{tool} {target}: {digest}" + (f" (×{n})" if n > 1 else "") for (tool, target, digest), n in counts.items()]


def _done_line(task: dict) -> str:
    summary = f" — {task['done_summary']}" if task.get("done_summary") else ""
    return f"Zadanie {task['id']}: {task['subject']}{summary}"


def _blocked_line(task: dict, by_id: dict) -> str:
    waiting = tf.unresolved(task, by_id)
    return f"Zadanie {task['id']} zablokowane: {task['subject']}" + (f" (czeka na {', '.join(waiting)})" if waiting else "")


def _task_lines(tasks: list[dict]) -> tuple[list[str], list[str], list[str]]:
    by_id = {t["id"]: t for t in tasks}
    done = [_done_line(t) for t in tf.sort_tasks([t for t in tasks if t["status"] == "completed"], "id")]
    problems = [_blocked_line(t, by_id) for t in tf.sort_tasks([t for t in tasks if t["status"] == "blocked"], "id")]
    pending = [f"W toku {t['id']}: {t['subject']}" for t in tf.sort_tasks([t for t in tasks if t["status"] == "in_progress"], "priority")]
    pending += [f"Do podjęcia {t['id']}: {t['subject']}" for t in tf.sort_tasks([t for t in tasks if tf.is_ready(t, by_id)], "priority")]
    return done, problems, pending


def build_report(events: list[dict], tasks: list[dict], items: list[dict], meta: dict, max_lines: int = DEFAULT_MAX_LINES,
                 notes: list[str] | None = None) -> dict:
    """Buduje sekcje done/problem/decision/next. Puste sekcje są pomijane; każda sekcja ma najwyżej max_lines pozycji.

    Argument notes zawiera dodatkowe wiersze sekcji problem (na przykład pominięte źródła danych)."""
    task_done, task_problems, task_next = _task_lines(tasks)
    sections = {
        "done": _item_lines(items, "done") + task_done + _work_lines(events),
        "problem": _item_lines(items, "problem") + _failure_lines(events) + task_problems + list(notes or []),
        "decision": _item_lines(items, "decision"),
        "next": _item_lines(items, "next") + task_next,
    }
    report: dict[str, Any] = {"sections": {k: [mcp_guard.mask(line) for line in _cap(v, max_lines)] for k, v in sections.items() if v}}
    for key in ("title", "summary"):
        if meta.get(key):
            report[key] = mcp_guard.mask(str(meta[key]))
    report["sources"] = {"events": len(events), "tasks": len(tasks), "items": len(items)}
    return report


def overflow_lines(sections: dict[str, list[str]], max_lines: int) -> list[list[str]]:
    """Pozycje sekcji ponad `max_lines` jako pary [rodzaj, wiersz] w kolejności sekcji; to treść stronicowana przez `cursor`."""
    if max_lines <= 0:
        return []
    return [[kind, line] for kind in KINDS for line in sections.get(kind, [])[max_lines:]]


def page_sections(entries: list[list[str]]) -> dict[str, list[str]]:
    """Zwraca stronę pozycji [rodzaj, wiersz] zgrupowaną w sekcje raportu (tylko niepuste, w kolejności `KINDS`)."""
    return {kind: [line for entry_kind, line in entries if entry_kind == kind] for kind in KINDS
            if any(entry_kind == kind for entry_kind, _ in entries)}


def render_report_text(report: dict) -> str:
    """Zwraca tekst zwarty: tytuł, streszczenie i sekcje (nagłówek bez wcięcia, pozycje z wcięciem dwóch spacji)."""
    lines = [report[k] for k in ("title", "summary") if report.get(k)]
    for kind in KINDS:
        if kind in report["sections"]:
            lines.append(SECTION_TITLES[kind])
            lines += ["  " + line for line in report["sections"][kind]]
    return "\n".join(lines) if lines else "0"


def mark_markdown(markdown: str) -> str:
    """Dodaje do raportu zapisywanego do pliku pierwszy wiersz (komentarz) i stopkę z oznaczeniem PEŁNYM; operacja jest idempotentna."""
    from danaco_core import mcp_core  # Import w funkcji: rdzeń i moduły narzędzi wzajemnie się wołają (cykl).
    if mcp_core.MARK_FULL in markdown:
        return markdown
    return f"<!-- {mcp_core.MARK_FULL} -->\n{markdown.rstrip(chr(10))}\n\nZapisał {mcp_core.MARK_FULL}.\n"


def render_report_markdown(report: dict, generated: str) -> str:
    lines = [f"# {report.get('title', 'Raport sesji')}"]
    if report.get("summary"):
        lines += ["", report["summary"]]
    for kind in KINDS:
        if kind in report["sections"]:
            lines += ["", f"## {SECTION_TITLES[kind]}"] + [f"- {line}" for line in report["sections"][kind]]
    src = report["sources"]
    lines += ["", f"Wygenerowano {generated}; zdarzeń {src['events']}, zadań {src['tasks']}, wpisów {src['items']}."]
    return "\n".join(lines) + "\n"


def render_items_text(items: list[dict], meta: dict) -> str:
    """Zwraca widok akcji show: tytuł, streszczenie i wpisy ręczne według rodzaju."""
    report = {"sections": {k: v for k, v in ((kind, _item_lines(items, kind)) for kind in KINDS) if v}, **meta}
    return render_report_text(report)


def build_stats(events: list[dict], tasks: list[dict], items: list[dict]) -> dict:
    by_status: dict[str, int] = {}
    by_tool: dict[str, int] = {}
    for event in events:
        by_status[event.get("status", "ok")] = by_status.get(event.get("status", "ok"), 0) + 1
        by_tool[event["tool"]] = by_tool.get(event["tool"], 0) + 1
    stats = {"events": len(events), "by_status": by_status,
             "by_tool": dict(sorted(by_tool.items(), key=lambda kv: -kv[1])[:10]),
             **{name: sum(by_status.get(s, 0) for s in statuses) for name, statuses in STATS_GROUPS.items()},
             "unchanged": by_status.get("unchanged", 0),
             "elapsed_ms": sum(e.get("elapsed_ms", 0) for e in events), "tasks": tf.counts(tasks),
             "items": {k: sum(1 for i in items if i.get("kind") == k) for k in KINDS if any(i.get("kind") == k for i in items)}}
    if events:
        stats["first"], stats["last"] = events[0].get("ts", ""), events[-1].get("ts", "")
    return stats


def render_stats_text(stats: dict) -> str:
    if not stats["events"] and not any(stats["tasks"].values()):
        return "0"
    values = {"events": stats["events"], **{name: stats[name] for name in STATS_GROUPS}, "unchanged": stats["unchanged"],
              "elapsed_s": round(stats["elapsed_ms"] / 1000, 1)}
    lines = [" ".join(f"{name}={value}" for name, value in values.items() if value)]
    if stats["by_tool"]:
        lines.append("tools " + " ".join(f"{k}={v}" for k, v in stats["by_tool"].items()))
    tasks = {k: v for k, v in stats["tasks"].items() if v}
    if tasks:
        lines.append("tasks " + " ".join(f"{k}={v}" for k, v in tasks.items()))
    return "\n".join(line for line in lines if line.strip())


def config_rows(environ: dict) -> list[dict]:
    """Zwraca efektywne zmienne DANACO_CODE_MCP_*: znane z domyślną wartością oraz dodatkowe ustawione w środowisku (wartości maskowane)."""
    rows = []
    defaults = config_defaults()
    known = {name for name, _ in defaults}
    for name, default in defaults:
        raw = environ.get(name)
        rows.append({"name": name, "value": masked_value(name, raw) if raw not in (None, "") else default,
                     "source": "env" if raw not in (None, "") else "default"})
    for name in sorted(environ):
        if name.startswith(CONFIG_PREFIXES) and name not in known:
            rows.append({"name": name, "value": masked_value(name, environ[name]), "source": "env"})
    return rows


def masked_value(name: str, value: str) -> str:
    """Wartość zmiennej po maskowaniu poświadczeń (maskowanie uwzględnia nazwę zmiennej)."""
    return mcp_guard.mask(f"{name}={value}").split("=", 1)[1]


def render_config_text(rows: list[dict]) -> str:
    return "\n".join(f"{r['name']}\t{r['value']}\t{r['source']}" for r in rows)


ACTIONS_BASE = ("add", "show", "render", "stats", "config")
ACTIONS = ACTIONS_BASE + ("activity", "export")
ACTIVITY_STATUSES = ("ok", "unchanged", "error", "denied", "limit", "running", "exited", "stopped")
ACTIVITY_STATUSES_MAX = 8
ACTIVITY_TOOLS_MAX = 30
ACTIVITY_LIMIT_DEFAULT = 50
ACTIVITY_LIMIT_MAX = 500
ACTIVITY_ONLY_FIELDS = ("statuses", "tools", "limit")
ACTIVITY_VIEW = "activity"
EXPORT_FORMATS = ("md", "html", "json")
EXPORT_DEFAULT_FORMAT = "md"
EXPORT_EVENTS_MAX = 50
EXPORT_STYLE = ("body{font:14px/1.5 sans-serif;max-width:60em;margin:2em auto;padding:0 1em}"
                "table{border-collapse:collapse}td,th{border:1px solid #999;padding:.2em .6em;text-align:left}"
                "pre{background:#f4f4f4;padding:.6em;overflow:auto}footer{color:#555;margin-top:2em}")
TASK_PROGRESS = {"completed": "100%", "in_progress": "w toku", "cancelled": "—"}


def report_argument_error(message: str, hint: str = "") -> tf.StoreError:
    return tf.StoreError("invalid_argument", f"Błąd argumentów: {message}", hint)


def report_check_scope_of_fields(arg: dict, action: str) -> None:
    """Pola `statuses`, `tools` i `limit` dotyczą wyłącznie action=activity, a `export_format` wyłącznie action=export."""
    if action != "activity":
        for name in ACTIVITY_ONLY_FIELDS:
            if arg.get(name) is not None:
                raise report_argument_error(f"{name} dotyczy action=activity.")
    if action != "export" and arg.get("export_format") is not None:
        raise report_argument_error("export_format dotyczy action=export.")


def report_clean_statuses(value) -> list[str]:
    """Zwraca stany dziennika z pola `statuses` (najwyżej 8, wyłącznie ze stanów dziennika); brak wartości oznacza wszystkie (lista pusta)."""
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise report_argument_error("statuses musi być listą napisów.", 'Przykład: statuses=["error","denied"].')
    if len(value) > ACTIVITY_STATUSES_MAX:
        raise report_argument_error(f"statuses przyjmuje najwyżej {ACTIVITY_STATUSES_MAX} stanów.")
    cleaned = [item.strip().lower() for item in value]
    unknown = [item for item in cleaned if item not in ACTIVITY_STATUSES]
    if unknown:
        raise report_argument_error(f"nieznany stan w statuses: {', '.join(repr(item) for item in unknown)}. "
                                    f"Dozwolone: {', '.join(ACTIVITY_STATUSES)}.")
    return list(dict.fromkeys(cleaned))


def report_clean_tools(value) -> list[str]:
    """Zwraca klucze nazw narzędzi z pola `tools` (najwyżej 30); brak wartości oznacza wszystkie (lista pusta). Klucz to nazwa małymi literami
    bez znaków `_` i bez przedrostka `danaco_`, więc `TaskCreate`, `taskcreate` i `danaco_task_create` wskazują to samo narzędzie."""
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(item, str) and item.strip() for item in value):
        raise report_argument_error("tools musi być listą niepustych napisów.", 'Przykład: tools=["Read","Bash"].')
    if len(value) > ACTIVITY_TOOLS_MAX:
        raise report_argument_error(f"tools przyjmuje najwyżej {ACTIVITY_TOOLS_MAX} nazw.")
    return list(dict.fromkeys(tool_key(item) for item in value))


def tool_key(name: str) -> str:
    """Zwraca klucz porównania nazw narzędzi: małe litery, bez przedrostka `danaco_` i bez znaków `_`."""
    return name.strip().lower().removeprefix("danaco_").replace("_", "")


def report_select_events(events: list[dict], statuses: list[str], tools: list[str], limit: int) -> tuple[list[dict], list[dict]]:
    """Zwraca zdarzenia po filtrach: (ostatnie `limit` w kolejności czasu, starsze od najnowszego do najstarszego)."""
    chosen = [e for e in events if (not statuses or e.get("status", "ok") in statuses) and (not tools or tool_key(e.get("tool", "")) in tools)]
    cut = max(0, len(chosen) - limit)
    return chosen[cut:], list(reversed(chosen[:cut]))


def report_mask_event(event: dict) -> dict:
    """Zwraca kopię zdarzenia z zamaskowanymi poświadczeniami w polach tekstowych (także w `detail`)."""
    return {key: (mcp_guard.mask(value) if isinstance(value, str) else [mcp_guard.mask(str(line)) for line in value]
                  if isinstance(value, list) else value) for key, value in event.items()}


def report_activity_text(shown: list[dict], total: int) -> str:
    """Wiersze jak w activity.md (najnowsze na końcu), zamaskowane; nagłówek `activity: <n> z <m> zdarzeń`, gdy filtr ucinał."""
    if not shown and not total:
        return "0"
    rows = [mcp_guard.mask(activity.format_row(event)) for event in shown]
    header = [f"activity: {len(shown)} z {total} zdarzeń"] if len(shown) < total else []
    return "\n".join(header + rows)


def report_task_rows(tasks: list[dict]) -> list[list[str]]:
    """Zwraca wiersze tabeli zadań [numer, status, temat, postęp, termin] według numeru zadania."""
    ordered = sorted(tasks, key=lambda t: (len(str(t.get("id", ""))), str(t.get("id", ""))))
    return [[str(t.get("id", "")), str(t.get("status", "")), str(t.get("subject", "")),
             TASK_PROGRESS.get(t.get("status", ""), "0%"), str(t.get("due", "") or "—")] for t in ordered]


def report_escape(text: str) -> str:
    return html.escape(mcp_guard.mask(str(text)), quote=True)


def report_render_html(report: dict, tasks: list[dict], events: list[dict], generated: str, session: str) -> str:
    """Jeden plik HTML bez skryptów i zasobów zewnętrznych; każda treść przechodzi przez `mask` i `html.escape`."""
    title = report.get("title") or "Raport sesji"
    parts = ["<!DOCTYPE html>", '<html lang="pl"><head><meta charset="utf-8">', f"<title>{report_escape(title)}</title>",
             f"<style>{EXPORT_STYLE}</style></head><body>", f"<h1>{report_escape(title)}</h1>"]
    if report.get("summary"):
        parts.append(f"<p>{report_escape(report['summary'])}</p>")
    for kind in KINDS:
        lines = report["sections"].get(kind, [])
        parts.append(f"<h2>{SECTION_TITLES[kind]}</h2>")
        parts.append("<ul>" + "".join(f"<li>{report_escape(line)}</li>" for line in lines) + "</ul>" if lines else "<p>Brak.</p>")
    parts.append("<h2>Zadania</h2>")
    rows = report_task_rows(tasks)
    if rows:
        head = "".join(f"<th>{name}</th>" for name in ("Numer", "Status", "Temat", "Postęp", "Termin"))
        body = "".join("<tr>" + "".join(f"<td>{report_escape(cell)}</td>" for cell in row) + "</tr>" for row in rows)
        parts.append(f"<table><tr>{head}</tr>{body}</table>")
    else:
        parts.append("<p>Brak.</p>")
    parts.append("<h2>Ostatnie zdarzenia</h2>")
    recent = events[-EXPORT_EVENTS_MAX:]
    parts.append(f"<pre>{report_escape(chr(10).join(activity.format_row(e) for e in recent))}</pre>" if recent else "<p>Brak.</p>")
    parts.append(f"<footer>Wygenerowano {report_escape(generated)}; sesja {report_escape(session)}.</footer></body></html>")
    return "\n".join(parts) + "\n"


def report_render_json(report: dict, generated: str, session: str) -> str:
    """Zwraca strukturę koperty `render`: ok, sekcje, tytuł, streszczenie i źródła; dodatkowo `generated_at` i `session`."""
    return json.dumps({"ok": True, **report, "generated_at": generated, "session": session}, ensure_ascii=False, indent=1) + "\n"


def report_export_path(session: str, export_format: str) -> str:
    return os.path.join(reports_dir(session), f"report.{export_format}")

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
