# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/agents/src/danaco_agents/views.py
# Responsibility:   Builds the texts about background agents: agent description for tool results, list and run preview for Danaco Official, shortened and full results.
# Dependencies:     services/agents/src/danaco_agents/display.py, services/agents/src/danaco_agents/events.py, services/agents/src/danaco_agents/policy.py, services/agents/src/danaco_agents/storage.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Teksty o agentach w tle: opis agenta w wynikach narzędzi, wykaz i podgląd przebiegu dla Danaco Official (`/team-agents-list`,
`/team-agents-preview`) oraz wynik skrócony i pełny (plik `wynik.txt` w katalogu agenta)."""
from __future__ import annotations

import json
import os

from danaco_agents import display, events, policy, registry, storage
from danaco_core import config

#: Stała określa najwyższą liczbę znaków wyniku w odpowiedzi AgentResult z full=true (granica wyniku narzędzia MCP); całość leży w pliku.
FULL_RESULT_LIMIT = 10000
RESULT_FILE = "wynik.txt"
ACCOUNTS_STATE_FILE = "/run/danaco-api-gateway/timeout-accounts.json"


def account_config_files() -> list[str]:
    """Zwraca kolejne źródła etykiet kont modelu: jawną zmienną `DANACO_ACCOUNTS_CONFIG` i plik repozytorium konfiguracji."""
    explicit = (config.raw("DANACO_ACCOUNTS_CONFIG") or "").strip()
    default = os.path.join(storage.CONFIG_ROOT, "danaco-server-config", "api-gateway", "timeout-accounts", "config.json")
    return [path for path in (explicit, default) if path]


def view_context(session: str | None) -> dict:
    """Zwraca dane wspólne komunikatów: liczniki pracujących agentów sesji i serwera oraz stan i konfigurację kont modelu."""
    working = sum(1 for agent in storage.session_agents(session) if agent["stan"] in storage.WORKING_STATES) if session else 0
    return {"sesja": working, "serwer": registry.running_count(), "niepelne": False,
            "stan_kont": storage.read_json(ACCOUNTS_STATE_FILE, {}), "konfig_kont": display.load_accounts_config(account_config_files())}


def agent_messages(data: dict, count: int) -> list[dict]:
    """Zwraca ostatnie `count` wiadomości ze skrzynki agenta (także odebrane) bez pierwszej, która jest samym zadaniem."""
    mailbox = os.path.join(storage.agent_dir(data["sesja"], data["nr"]), "skrzynka")
    try:
        names = sorted(name for name in os.listdir(mailbox) if name.endswith((".json", ".odebrane")))
    except OSError:
        return []
    entries = [entry for entry in (storage.read_json(os.path.join(mailbox, name)) for name in names) if isinstance(entry, dict)]
    if entries and entries[0].get("tekst") == data.get("zadanie"):
        entries = entries[1:]
    return entries[-count:]


def model_label() -> str:
    """Zwraca oznaczenie modelu w wynikach agentów (zamiast nazwy modelu dostawcy) ze stałej rdzenia serwera."""
    from danaco_core import mcp_core  # noqa: PLC0415 - hook ładuje widoki bez rdzenia serwera do chwili użycia

    return mcp_core.MARK_MODEL


def header_block(data: dict, context: dict, with_task: bool, messages: list[dict] | None = None, text_limit: int | None = None,
                 with_level: bool = False) -> str:
    """Zwraca wiersze układu: cel, zadanie, wiadomości, agent (liczniki, typ, stan), konto (limity, model) i proces."""
    lines = [display.labeled("cel", data.get("opis") or storage.truncate(data.get("zadanie"), 120) or "-")]
    if with_task:
        lines.append(display.task_item(data.get("zadanie"), text_limit))
    lines += [display.message_item(message, text_limit) for message in (messages or [])]
    counters = display.counters_item(data["nr"], context["sesja"], context["serwer"], context["niepelne"])
    level = f" | poziom: {storage.short_model(data.get('model'))}" if with_level else ""
    lines += [f"agent: {counters} | typ: {data['typ']} | stan: {storage.STATE_LABELS.get(data['stan'], data['stan'])}",
              (f"konto: {display.account_item(data.get('konto_modelu'), context['stan_kont'], context['konfig_kont'])}"
               f" | model: {model_label()}{level} | konto systemowe: {data.get('konto_systemowe')}"),
              (f"proces: w tle {data.get('pid_runnera') or '-'}, Code CLI {data.get('pid_procesu') or '-'}"
               f" | czas: {storage.duration(data)} | tur: {data.get('tur')}")]
    return "\n".join(lines)


def list_block(agent: dict, context: dict) -> str:
    """Zwraca blok trzech wierszy wykazu dla jednego agenta: cel (i zadanie), agent ze stanem i kontem oraz ostatni krok."""
    goal = display.shorten(agent.get("opis") or agent.get("zadanie"), 120)
    task = agent.get("zadanie")
    items = [f"cel: {goal}"]
    if display.file_reference(task) or display.shorten(task, 120) != goal:
        items.append(display.task_item(task, display.LIST_TASK_LIMIT))
    account = display.account_item(agent.get("konto_modelu"), context["stan_kont"], context["konfig_kont"])
    return "\n".join([" | ".join(items),
                      (f"agent: #{agent['nr']} | typ: {agent.get('rola_nazwa') or agent['typ']} | "
                       f"stan: {storage.STATE_LABELS.get(agent['stan'], agent['stan'])} | konto: {account} | czas: {storage.duration(agent)}"),
                      f"ostatni krok: {storage.truncate(agent.get('ostatni_krok'), 60) or '-'}"])


def list_text(session: str) -> str:
    """Zwraca wykaz `/team-agents-list`: nagłówek z licznikami i blok trzech wierszy na agenta, bloki rozdzielone pustym wierszem."""
    agents = storage.session_agents(session)
    if not agents:
        return "Agenci w tle tej sesji: brak. Zleca ich agent główny narzędziem AgentStart."
    context = view_context(session)
    header = f"Agenci w tle tej sesji: {len(agents)} (w tej sesji pracuje: {context['sesja']}, na serwerze łącznie: {context['serwer']})"
    return (header + "\n\n" + "\n\n".join(list_block(agent, context) for agent in agents)
            + "\n\nPrzebieg: /team-agents-preview <nr>; wiadomość: /team-agents-write <nr> <treść>.")


def tool_use_line(block: dict, length: int) -> str:
    """Zwraca opis wywołania narzędzia z bloku strumienia: nazwa i główny argument."""
    arguments = block.get("input") or {}
    main = next((arguments[key] for key in ("command", "file_path", "pattern", "path") if arguments.get(key)), None)
    return f"narzędzie {block.get('name')}: " + storage.truncate(main or json.dumps(arguments, ensure_ascii=False), length)


def assistant_line(content: list, length: int) -> str | None:
    """Zwraca opis kroku modelu: tekst i wywołania narzędzi rozdzielone średnikiem (None bez treści)."""
    parts = []
    for block in content:
        if block.get("type") == "text" and block.get("text", "").strip():
            parts.append("pisze: " + storage.truncate(block["text"], length))
        elif block.get("type") == "tool_use":
            parts.append(tool_use_line(block, length))
    return "; ".join(parts) or None


def user_line(content: list, length: int) -> str | None:
    """Zwraca opis wiersza użytkownika: wynik narzędzia albo wiadomość (None bez treści)."""
    for block in content:
        if block.get("type") == "tool_result":
            value = block.get("content")
            if isinstance(value, list):
                value = " ".join(str(item.get("text", "")) for item in value if isinstance(item, dict))
            return "wynik narzędzia" + (" (błąd)" if block.get("is_error") else "") + ": " + storage.truncate(value, length)
        if block.get("type") == "text" and block.get("text", "").strip():
            return "wiadomość: " + storage.truncate(block["text"], length)
    return None


def event_description(event: dict, length: int = 300) -> str | None:
    """Zwraca jeden wiersz podglądu z wiersza strumienia stream-json (None dla zdarzeń bez treści)."""
    kind = event.get("type")
    content = (event.get("message") or {}).get("content")
    if kind == "assistant" and isinstance(content, list):
        return assistant_line(content, length)
    if kind == "user" and isinstance(content, list):
        return user_line(content, length)
    if kind == "user" and isinstance(content, str):
        return "wiadomość: " + storage.truncate(content, length)
    if kind == "result":
        return f"koniec tury ({event.get('subtype')}): " + storage.truncate(event.get("result"), length)
    return None


def line_description(raw: str, length: int) -> str | None:
    """Zwraca opis kroku z jednego wiersza `przebieg.jsonl` albo None dla wiersza, który nie jest poprawnym JSON (zapis przerwany w połowie)."""
    try:
        event = json.loads(raw)
    except ValueError:
        return None
    return event_description(event, length) if isinstance(event, dict) else None


def run_lines(session: str, number: int, length: int) -> list[str]:
    """Zwraca opisy kroków z pliku `przebieg.jsonl` agenta (pliku brak: pusta lista)."""
    lines = []
    try:
        with open(os.path.join(storage.agent_dir(session, number), "przebieg.jsonl"), encoding="utf-8") as stream:
            for raw in stream:
                text = line_description(raw, length)
                if text:
                    lines.append(text)
    except OSError:
        return lines
    return lines


def preview_text(session: str, number: int, count: int | None = None) -> str:
    """Zwraca podgląd `/team-agents-preview`: nagłówek agenta z ostatnimi wiadomościami i ostatnie kroki przebiegu."""
    data = storage.load(session, number)
    account_steps, step_chars = policy.preview_limits()
    count = count or account_steps or int(policy.load_config()["podglad_krokow"])
    lines = run_lines(session, number, step_chars)
    header = header_block(data, view_context(session), with_task=True, text_limit=display.PREVIEW_TEXT_LIMIT, messages=agent_messages(data, 3))
    if not lines:
        return header + "\nBrak kroków (agent dopiero startuje)."
    return header + f"\nOstatnie kroki ({min(count, len(lines))} z {len(lines)}):\n" + "\n".join(f"- {line}" for line in lines[-count:])


def truncate_result(text: str) -> tuple[str, bool]:
    """Zwraca wynik skrócony do limitu wierszy i znaków (plik konta może je zmienić) i informację, czy skrócono."""
    max_lines, max_chars = policy.result_limits()
    shortened = "\n".join(text.splitlines()[:max_lines])[:max_chars]
    return shortened, shortened != text.rstrip("\n")


def result_file(data: dict, content: str) -> str:
    """Zapisuje pełny wynik agenta do pliku w katalogu agenta (prawa 0600) i zwraca ścieżkę pliku."""
    path = os.path.join(storage.agent_dir(data["sesja"], data["nr"]), RESULT_FILE)
    temporary = f"{path}.{os.getpid()}.nowy"
    with open(temporary, "w", encoding="utf-8") as stream:
        stream.write(content)
    os.chmod(temporary, 0o600)
    os.replace(temporary, path)
    return path


def team_lines(data: dict) -> list[str]:
    """Zwraca wiersze parametrów zespołu agenta: rola, wysiłek, limit tur, koszt, zakres zapisu i drzewo robocze."""
    if not (data.get("rola") or data.get("write_scope") or data.get("budget_usd") or data.get("effort")):
        return []
    cost = f"{storage.agent_cost(data):.2f}" + (f" z {float(data['budget_usd']):g}" if data.get("budget_usd") else "") + " USD"
    lines = [f"rola: {data.get('rola_nazwa') or '-'}, effort: {data.get('effort') or '-'}, max tur: {data.get('max_turns') or '-'}, koszt: {cost}"]
    if data.get("write_scope"):
        lines.append("zakres zapisu: " + ", ".join(data["write_scope"]))
    if data.get("worktree"):
        tree = data["worktree"]
        lines.append(f"worktree: {tree['path']} (gałąź {tree['branch']}, od {str(tree['base'])[:10]})")
    return lines


def full_result_lines(data: dict, content: str) -> list[str]:
    """Zwraca wiersze pełnego wyniku do granicy wyniku narzędzia z odesłaniem do pliku, gdy wynik jest dłuższy."""
    shown = content[:FULL_RESULT_LIMIT]
    lines = ["", "wynik:", shown]
    if len(content) > len(shown):
        try:
            lines.append(f"[pokazano {len(shown)} z {len(content)} znaków; całość w pliku: {result_file(data, content)}]")
        except (OSError, KeyError):
            lines.append(f"[pokazano {len(shown)} z {len(content)} znaków]")
    return lines


def short_result_lines(data: dict, content: str) -> list[str]:
    """Zwraca wiersze wyniku skróconego z odesłaniem do pliku albo z informacją o wyłączonym pełnym wyniku."""
    shortened, cut = truncate_result(content)
    max_lines, max_chars = policy.result_limits()
    lines = ["", "wynik" + (f" (skrócony do {max_lines} wierszy / {max_chars} znaków)" if cut else "") + ":", shortened]
    if not policy.full_result_allowed():
        return [*lines, "Pełny wynik jest wyłączony dla agenta głównego w pliku konta (DANACO_CODE_MCP_AGENTS_RESULT_FULL_ALLOWED=0)."]
    try:
        lines.append(f"Pełny wynik w pliku: {result_file(data, content)}" + (" (albo AgentResult z full=true)." if cut else "."))
    except (OSError, KeyError):
        lines.append("Pełny wynik: AgentResult z full=true.")
    return lines


def agent_description(data: dict, with_result: bool = True, full: bool = False, *, with_task: bool | None = None,
                      message: str | None = None, message_from: str = "agent główny") -> str:
    """Zwraca komunikat o agencie dla AgentStart, AgentResult, AgentSend i AgentStop.

    Komunikat zawiera cel, zadanie, wiadomość, agenta, konto, proces, ostatni krok, parametry zespołu, prośbę, błąd i wynik.
    `with_task` domyślnie równa się `with_result`."""
    sent = [{"od": message_from, "czas": storage.now_iso(), "tekst": message}] if message else []
    lines = [header_block(data, view_context(data.get("sesja")), with_task=with_result if with_task is None else with_task, messages=sent,
                          with_level=full),
             f"ostatni krok: {data.get('ostatni_krok') or '-'}", *team_lines(data)]
    request = events.last_request(data)
    if request:
        lines.append(f"prośba do agenta głównego ({request.get('czas') or '-'}): "
                     f"{storage.truncate(storage.without_signature(request.get('tekst')), events.REQUEST_MAX)}")
    if data.get("blad"):
        lines.append(f"błąd: {storage.without_signature(data['blad'])}")
    if with_result and data.get("wynik"):
        content = storage.without_signature(data["wynik"])
        lines += full_result_lines(data, content) if full and policy.full_result_allowed() else short_result_lines(data, content)
    elif data["stan"] in storage.WORKING_STATES:
        lines.append("Praca trwa; wynik: AgentResult z wait_s albo powiadomienie przy najbliższym kroku.")
    return "\n".join(lines)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
