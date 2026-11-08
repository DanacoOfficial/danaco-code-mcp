# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Narzędzia programu cron: CronCreate, CronList, CronDelete (nazwy po zbudowaniu)."""
from __future__ import annotations

from typing import Any

from danaco_core import mcp_core as core
from danaco_core import preview

from danaco_cron import jobs, store

CREATE, LIST, DELETE = "CronCreate", "CronList", "CronDelete"
COMMON = ["verbosity", "fields", "format", "meta"]
STATES = ("all", "active", "completed", "expired")
JOB_PROPERTIES = {"id": {"type": "string"}, "name": {"type": "string"}, "schedule": {"type": "string"}, "action": {"type": "string"},
                  "state": {"type": "string"}, "next_run": {"type": "string"}, "last_run": {"type": "string"}, "runs": {"type": "integer"},
                  "max_runs": {"type": "integer"}, "expires": {"type": "string"}, "last_exit": {"type": "integer"}}
WRITE_NOTE = {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": False}

CREATE_DESCRIPTION = """Tworzy zadanie cykliczne: harmonogram (wyrażenie cron albo interwał) i akcja wykonywana w tle przez serwer.

# Instrukcje
- schedule przyjmuje wyrażenie cron z pięcioma polami (minuta godzina dzień miesiąc dzień_tygodnia, czas lokalny serwera) albo interwał: „every 10m”, „every 2h”, „30s”, „1d”; najkrótszy interwał to 30 s.
- Akcja to dokładnie jedno z pól: command (polecenie bash w odłączonym procesie, wyjście w pliku w katalogu cron/output sesji) albo message (komunikat dopisywany do pliku inbox.jsonl w katalogu sesji).
- Zadanie nie uruchamia agentów AI. Wynik polecenia odczytuje się narzędziem Read z pliku wskazanego w podglądzie, a stan procesu pokazuje podgląd operatora.
- max_runs kończy zadanie po zadanej liczbie uruchomień (stan completed); expires (czas względny, np. 2h, albo data ISO 8601) kończy je w zadanym terminie (stan expired).
- Zadania są trwałe (magazyn JSON sesji) i wykonywane tylko, gdy serwer Danaco działa; ominięte terminy nie są nadrabiane. Limit aktywnych zadań wynosi 50.

NIE należy używać do jednorazowego polecenia ani do jego obserwacji; służą do tego Bash i Jobs. Listę zadań zwraca CronList, usuwa CronDelete.

Przykład: schedule „every 10m”, command „df -h > /tmp/dysk.txt”, max_runs 6."""
LIST_DESCRIPTION = """Zwraca wykaz zadań cyklicznych sesji: identyfikator, harmonogram, akcję, następne i ostatnie uruchomienie, licznik i stan.

# Instrukcje
- state zawęża wykaz do zadań aktywnych (active), zakończonych limitem uruchomień (completed) albo wygasłych (expired); domyślnie all.
- Pole last_exit zawiera kod wyjścia ostatniego uruchomionego polecenia, o ile proces już się zakończył.

NIE należy używać do tworzenia ani usuwania zadań; służą do tego CronCreate i CronDelete.

Przykład: state „active”."""
DELETE_DESCRIPTION = """Usuwa zadanie cykliczne po identyfikatorze; kolejne terminy nie są uruchamiane, a już działający proces nie jest przerywany.

# Instrukcje
- id pochodzi z wyniku CronCreate albo z CronList (np. cron-3).
- Proces uruchomiony wcześniej kończy się samodzielnie; zatrzymuje go Jobs albo polecenie kill w Bash.

NIE należy używać do wstrzymania zadania na pewien czas; służy do tego ponowne utworzenie przez CronCreate z expires.

Przykład: id „cron-3”."""


def _view(job: dict[str, Any]) -> dict[str, Any]:
    view = {key: job.get(key) for key in JOB_PROPERTIES if key != "action" and job.get(key) not in (None, "")}
    view["action"] = jobs.action_text(job)
    return view


def _row(job: dict[str, Any]) -> str:
    view = _view(job)
    limit = f"/{view['max_runs']}" if view.get("max_runs") else ""
    parts = [view["id"], view["state"], view["schedule"], f"następne {view.get('next_run', '-')}", f"ostatnie {view.get('last_run', '-')}",
             f"uruchomień {view.get('runs', 0)}{limit}", view["action"]]
    return " | ".join(parts)


def create_handler(arg: dict[str, Any], ctx: core.Context) -> core.ToolResult:
    try:
        job = jobs.create({**arg, "max_runs": arg.get("max_runs")})
    except jobs.JobError as error:
        raise core.ToolError(error.code, str(error)) from None
    view = _view(job)
    preview.emit("task", CREATE, "ok", job["id"], f"Cron {job['id']} utworzono: {job['schedule']}", state_job=job["state"],
                 next_run=job["next_run"])
    return core.ToolResult(data={"job": view, **view}, text=_row(job), digest=f"Utworzono zadanie cykliczne {job['id']} ({job['schedule']}).",
                           confirm={"quiet": f"OK {job['id']}", "compact": f"OK {job['id']}"}, target=job["id"], allow_save=False)


def list_handler(arg: dict[str, Any], ctx: core.Context) -> core.ToolResult:
    state = core.choice_argument(arg, "state", STATES, "all")
    found = jobs.list_jobs(state)
    views = [_view(job) for job in found]
    text = "\n".join(_row(job) for job in found) if found else "Brak zadań cyklicznych."
    return core.ToolResult(data={"jobs": views, "count": len(views)}, text=text, digest=f"Zadań cyklicznych: {len(views)}.",
                           target=state)


def delete_handler(arg: dict[str, Any], ctx: core.Context) -> core.ToolResult:
    job_id = core.text_argument(arg, "id", required=True, high=64)
    try:
        job = jobs.delete(job_id)
    except jobs.JobError as error:
        raise core.ToolError(error.code, str(error)) from None
    preview.emit("task", DELETE, "stopped", job["id"], f"Cron {job['id']} usunięto", state_job="deleted")
    return core.ToolResult(data={"id": job["id"], "deleted": True}, text=f"usunięto {job['id']}",
                           digest=f"Usunięto zadanie cykliczne {job['id']}.", confirm={"quiet": f"OK {job['id']}", "compact": f"OK {job['id']}"},
                           target=job["id"], allow_save=False)


def tool_definitions() -> dict[str, core.ToolSpec]:
    create_props = {
        "schedule": {"type": "string", "description": "Wyrażenie cron z pięcioma polami albo interwał (every 10m, 30s, 2h, 1d). Domyślnie brak (wymagane)."},
        "command": {"type": "string", "description": "Polecenie bash uruchamiane w tle; wyklucza message. Domyślnie brak."},
        "message": {"type": "string", "description": "Komunikat dopisywany do inbox.jsonl sesji; wyklucza command. Domyślnie brak."},
        "cwd": {"type": "string", "description": "Katalog roboczy polecenia (sprawdzany polityką ścieżek). Domyślnie katalog serwera."},
        "max_runs": {"type": "integer", "minimum": 1, "maximum": jobs.MAX_RUNS_LIMIT,
                     "description": "Liczba uruchomień, po której zadanie się kończy. Domyślnie bez limitu."},
        "expires": {"type": "string", "description": "Wygaśnięcie: czas względny (2h, 1d) albo data ISO 8601. Domyślnie bez wygaśnięcia."},
        "name": {"type": "string", "maxLength": 80, "description": "Krótka nazwa zadania w wykazie. Domyślnie brak."},
    }
    return {
        CREATE: core.ToolSpec(CREATE, create_handler, "Utworzenie zadania cyklicznego", CREATE_DESCRIPTION, create_props, ["schedule"],
                              dict(WRITE_NOTE), {"job": {"type": "object"}, **JOB_PROPERTIES}, "task", common=COMMON,
                              target=lambda a: str(a.get("schedule") or "-")),
        LIST: core.ToolSpec(LIST, list_handler, "Wykaz zadań cyklicznych", LIST_DESCRIPTION,
                            {"state": {"type": "string", "enum": list(STATES), "description": "Filtr stanu: all, active, completed, expired. Domyślnie all."}},
                            [], {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
                            {"jobs": {"type": "array", "items": {"type": "object", "properties": JOB_PROPERTIES}}, "count": {"type": "integer"}},
                            "read", common=COMMON, target=lambda a: str(a.get("state") or "all")),
        DELETE: core.ToolSpec(DELETE, delete_handler, "Usunięcie zadania cyklicznego", DELETE_DESCRIPTION,
                              {"id": {"type": "string", "description": "Identyfikator zadania (cron-N). Domyślnie brak (wymagane)."}}, ["id"],
                              {"readOnlyHint": False, "destructiveHint": True, "idempotentHint": True, "openWorldHint": False},
                              {"id": {"type": "string"}, "deleted": {"type": "boolean"}}, "task", common=COMMON,
                              target=lambda a: str(a.get("id") or "-")),
    }


def instructions() -> str:
    return ("Harmonogram Danaco: CronCreate tworzy zadanie cykliczne (wyrażenie cron albo interwał; akcja to polecenie bash w tle albo "
            "komunikat do skrzynki sesji), CronList podaje wykaz, CronDelete usuwa zadanie. Zadania nie uruchamiają agentów AI.")


def register_state() -> None:
    """Start wykonawcy harmonogramu; katalog magazynu powstaje przy pierwszym zapisie (start serwera niczego nie zapisuje)."""
    from danaco_cron import scheduler
    scheduler.start()
