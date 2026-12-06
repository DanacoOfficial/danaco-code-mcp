# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/agents/src/danaco_agents/storage.py
# Responsibility:   Locates and reads the state of background agents (session and agent directories, agent.json, configuration files) and loads the work-mode hook modules.
# Dependencies:     packages/core/src/danaco_core/config.py, packages/core/src/danaco_core/mcp_environment.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Stan agentów w tle na dysku: katalogi, plik `agent.json`, pliki konfiguracji i moduły hooka trybów pracy.

Stan leży w `/<serwer>/danaco-cache/accounts/<konto>/agenci-w-tle/<sesja>/<nr>/` (0700, jedynym pisarzem `agent.json` jest proces w tle):
  agent.json      stan, konto modelu, identyfikator sesji Code CLI, ostatni krok, wynik
  przebieg.jsonl  surowy strumień stream-json procesu (źródło podglądu `/team-agents-preview`)
  skrzynka/       wiadomości do agenta (`NNNN.json`; odebrane dostają przyrostek `.odebrane`)
  zatrzymaj       znacznik zatrzymania; `powiadomiono` oznacza, że agent główny dostał wiadomość o zakończeniu tury
  prosby/         prośby agenta do agenta głównego (`NNNN.json`; dostarczone dostają przyrostek `.dostarczone`)
Nazwy plików i pola `agent.json` są wspólne z hookiem trybów pracy (`/team-agents-*`, raporty, zespół), więc zostają bez zmian."""
from __future__ import annotations

import importlib
import json
import os
import pwd
import re
import socket
import sys
import time
from datetime import datetime, timezone
from types import ModuleType

from danaco_core import mcp_environment

CONFIG_ROOT = mcp_environment.config_root()
WORK_MODE_DIR = os.path.join(CONFIG_ROOT, "danaco-server-config", "hooks", "work-mode")
HOOK_SCRIPTS = os.path.join(WORK_MODE_DIR, "scripts")
CONFIG_FILE = os.path.join(WORK_MODE_DIR, "agents.json")
ROLES_FILE = os.path.join(WORK_MODE_DIR, "roles.json")
AGENTS_DIR_NAME = "agenci-w-tle"
FINAL_STATES = ("gotowy", "zakonczony", "blad", "zatrzymany")
WORKING_STATES = ("uruchamianie", "pracuje")
STATE_LABELS = {"uruchamianie": "uruchamianie", "pracuje": "pracuje", "gotowy": "gotowy (czeka na wiadomość)", "zakonczony": "zakończony",
                "blad": "błąd", "zatrzymany": "zatrzymany"}
#: Wzorzec rozpoznaje podpis nadzorcy w treści z katalogu wymiany (ten sam wzorzec stosuje nadzorca hooka trybów pracy).
SIGNATURE_PATTERN = re.compile(r"\[?\s*Danaco\s+(?:Official\s+Agent|Admin\s+Official)\s*[—–-]\s*w\s+imieniu[^\].\n]*\]?", re.IGNORECASE)


class AgentError(Exception):
    """Wyjątek niesie błąd zrozumiały dla modelu i Danaco Official; wraca jako treść odpowiedzi narzędzia."""


def hook_module(module_name: str) -> ModuleType:
    """Importuje moduł hooka trybów pracy z katalogu HOOK_SCRIPTS; katalog trafia na koniec ścieżki modułów, więc niczego nie przesłania."""
    if HOOK_SCRIPTS not in sys.path:
        sys.path.append(HOOK_SCRIPTS)
    return importlib.import_module(module_name)


def hook_log(session: str, event: str, reason: str) -> None:
    """Dopisuje wpis do dziennika sesji hooka trybów pracy (`/sesja-log`); brak stanu hooka nie przerywa pracy agentów."""
    try:
        hook_module("state").Store().append_entry({"zdarzenie": event, "sesja": safe_session(session), "powod": reason})
    except Exception:  # noqa: BLE001 - dziennik sesji jest dodatkiem, jego błąd nie zmienia wyniku operacji
        return


def now_iso() -> str:
    """Zwraca bieżący czas UTC w formacie ISO 8601 z dokładnością do sekundy."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def seconds(iso: str | None) -> float | None:
    """Zwraca sekundy uniksowe czasu ISO albo None dla tekstu w innym formacie."""
    try:
        return datetime.strptime(iso or "", "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()
    except ValueError:
        return None


def system_account() -> str:
    """Zwraca nazwę konta systemowego procesu."""
    return pwd.getpwuid(os.getuid()).pw_name


def server_dir() -> str:
    """Zwraca katalog serwera `/<serwer>` z nazwy hosta."""
    return "/" + socket.gethostname().split(".")[0]


def base_dir(account: str | None = None) -> str:
    """Zwraca katalog stanu agentów w tle konta `account` (domyślnie konta procesu)."""
    return os.path.join(server_dir(), "danaco-cache", "accounts", account or system_account(), AGENTS_DIR_NAME)


def safe_session(session: str) -> str:
    """Zwraca nazwę katalogu sesji: ta sama normalizacja co w hooku trybów pracy, więc katalog stanu agenta zgadza się z sesją hooka."""
    return re.sub(r"[^A-Za-z0-9_.-]", "_", str(session or ""))[:120].strip(".") or "bez-sesji"


def session_dir(session: str) -> str:
    """Zwraca katalog stanu agentów sesji."""
    return os.path.join(base_dir(), safe_session(session))


def agent_dir(session: str, number: int) -> str:
    """Zwraca katalog agenta `number` sesji."""
    return os.path.join(session_dir(session), f"{int(number):03d}")


def registry_key(data: dict) -> str:
    """Zwraca klucz wpisu agenta w rejestrze wszystkich sesji serwera."""
    return f"{data.get('konto_systemowe') or system_account()}.{safe_session(data['sesja'])}.{int(data['nr']):03d}"


def read_json(path: str, default: object = None) -> object:
    """Zwraca dane JSON pliku albo `default`, gdy pliku nie da się odczytać."""
    try:
        with open(path, encoding="utf-8") as stream:
            return json.load(stream)
    except (OSError, ValueError):
        return default


def read_dict(path: str) -> dict | None:
    """Zwraca obiekt JSON pliku jako słownik albo None, gdy pliku nie da się odczytać albo nie zawiera obiektu."""
    data = read_json(path)
    return data if isinstance(data, dict) else None


def write_json(path: str, data: object) -> None:
    """Zapisuje JSON przez plik tymczasowy i podmianę (prawa 0600)."""
    temporary = f"{path}.{os.getpid()}.nowy"
    with open(temporary, "w", encoding="utf-8") as stream:
        json.dump(data, stream, ensure_ascii=False, indent=1)
    os.chmod(temporary, 0o600)
    os.replace(temporary, path)


def make_dir(path: str) -> None:
    """Zakłada katalog z prawami 0700 (istniejący katalog zostaje bez zmian)."""
    os.makedirs(path, mode=0o700, exist_ok=True)


def truncate(text: object, limit: int) -> str:
    """Zwraca tekst w jednym wierszu, najwyżej `limit` znaków (z wielokropkiem)."""
    flat = " ".join(str(text or "").split())
    return flat if len(flat) <= limit else flat[: max(limit - 1, 1)] + "…"


def without_signature(text: object) -> str:
    """Zwraca treść agenta bez podpisu nadzorcy: podpis nadaje wyłącznie hook wynikowi procesu nadzorcy, nie plik wymiany."""
    return SIGNATURE_PATTERN.sub("[podpis usunięty: treść z katalogu agentów w tle]", str(text or ""))


def process_alive(pid: object) -> bool:
    """Zwraca prawdę dla żywego procesu `pid` (proces zombie nie jest żywy)."""
    try:
        os.kill(int(pid), 0)  # type: ignore[call-overload]
    except (OSError, TypeError, ValueError):
        return False
    try:
        with open(f"/proc/{int(pid)}/stat", encoding="utf-8") as stream:  # type: ignore[call-overload]
            return stream.read().rsplit(")", 1)[1].split()[0] != "Z"
    except (OSError, IndexError):
        return False


def refresh(data: dict, directory: str) -> dict:
    """Zwraca stan z pliku z poprawką: proces w tle, który zginął bez zapisu końca, oznacza błąd, a nie pracę bez końca."""
    if data.get("stan") in WORKING_STATES and not process_alive(data.get("pid_runnera")):
        data = dict(data, stan="blad", blad=data.get("blad") or "proces w tle zakończył się bez zapisu stanu", koniec=data.get("koniec") or now_iso())
    return data


def load(session: str, number: int) -> dict:
    """Zwraca stan agenta `number` sesji; brak agenta zgłasza AgentError."""
    data = read_json(os.path.join(agent_dir(session, number), "agent.json"))
    if not isinstance(data, dict) or not data:
        raise AgentError(f"Agent #{number} nie istnieje w tej sesji (wykaz: AgentList albo /team-agents-list).")
    return refresh(data, agent_dir(session, number))


def numbers(session: str) -> list[int]:
    """Zwraca numery agentów sesji w kolejności rosnącej."""
    try:
        return sorted(int(name) for name in os.listdir(session_dir(session)) if name.isdigit())
    except OSError:
        return []


def session_agents(session: str) -> list[dict]:
    """Zwraca stan wszystkich agentów sesji z czytelnym plikiem `agent.json`."""
    return [load(session, number) for number in numbers(session) if read_json(os.path.join(agent_dir(session, number), "agent.json"))]


def duration(data: dict) -> str:
    """Zwraca czas pracy agenta w formacie `M:SS` albo `H:MM:SS`; `-` bez czasu początku."""
    start = seconds(data.get("start"))
    end = seconds(data.get("koniec")) if data.get("stan") in FINAL_STATES else time.time()
    if start is None:
        return "-"
    total = int(max((end or time.time()) - start, 0))
    return f"{total // 3600}:{total % 3600 // 60:02d}:{total % 60:02d}" if total >= 3600 else f"{total // 60}:{total % 60:02d}"


def agent_cost(data: dict) -> float:
    """Zwraca koszt łączny agenta (wszystkie uruchomienia i wznowienia) w USD."""
    try:
        return float(data.get("koszt_laczny_usd") or data.get("koszt_usd") or 0)
    except (TypeError, ValueError):
        return 0.0


def agent_start_time(data: dict) -> float | None:
    """Zwraca czas startu agenta w sekundach uniksowych: pole `start_ts`, a dla starszych agentów pole `start` (ISO, do sekundy)."""
    try:
        return float(data["start_ts"])
    except (KeyError, TypeError, ValueError):
        return seconds(data.get("start"))


def short_model(model: object) -> str:
    """Zwraca nazwę modelu do komunikatów bez przedrostka producenta (na przykład `opus-5-5`)."""
    return re.sub(r"^[a-z]+-(?=(?:opus|sonnet|haiku|fable)-)", "", str(model or ""))

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
