# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/vm/src/danaco_vm/catalog.py
# Responsibility:   Narzędzie VmCatalog i zasób `danaco://programs/vms`.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Narzędzie VmCatalog i zasób `danaco://programs/vms`: wykaz pul maszyn wirtualnych z vms.json katalogu programów.

Skille puli są podlinkowane jako zasoby `danaco://programs/skill/<nazwa>`, gdy proces je obsługuje, inaczej jako pliki.
"""
from __future__ import annotations

import json
import os
import pathlib
import re
import shutil
import socket
import subprocess
import threading
import time

from danaco_core import mcp_core as core, mcp_environment, mcp_resources
from danaco_vm import legacy_names, zones
from danaco_core import config

#: Host programów Danaco; pusta wartość oznacza, że katalog programów leży na tym hoście (tryb `local`).
NEXUS = config.raw("DANACO_CODE_MCP_NEXUS_HOST") or ""
LOCAL = ((config.raw("DANACO_CODE_MCP_PROGRAMS_MODE") or "").lower()
         or ("remote" if NEXUS and socket.gethostname() != NEXUS else "local")) == "local"
#: Katalog programów leży na hoście programów: w trybie `remote` ścieżka dotyczy hosta `NEXUS` i jest źródłem kopii rsync.
NEXUS_CATALOG = os.path.join(mcp_environment.programs_root() if LOCAL
                             else mcp_environment.platform_directory("danaco-programs", host=NEXUS), "catalog")
VMS_FILE = "vms.json"
SKILLS_DIR = "skills"
GROUP_LIMIT = 500  # Stała ogranicza liczbę znaków opisu maszyny w wykazie.
RESULT_LIMIT = 10000  # Stała ogranicza liczbę znaków wyniku narzędzia; reszta trafia do pliku.
SKILL_MARGIN = 700  # Stała rezerwuje znaki na nagłówek skilla i wskazanie pliku.
OVERFLOW_DIRECTORY = "danaco-programs-results"
VMS_URI = "danaco://programs/vms"
SKILL_PREFIX = "danaco://programs/skill/"
MARKDOWN = "text/markdown"
READ_HINT = "`Read`"
CATALOG_TOOL = "VmCatalog"
DESCRIBE_TOOL = "ProgramsDescribe"
POOLS = tuple(legacy_names.POOL_SKILLS)


def catalog_dir() -> pathlib.Path:
    """Zwraca katalog programów: DANACO_CODE_MCP_CATALOG, a bez niego katalog hosta programów (local) albo kopia w pamięci podręcznej konta (remote)."""
    override = config.raw("DANACO_CODE_MCP_CATALOG")
    if LOCAL:
        return pathlib.Path(override or NEXUS_CATALOG)
    default_cache = pathlib.Path.home() / ".cache"
    return pathlib.Path(override or pathlib.Path(config.raw("XDG_CACHE_HOME", default_cache)) / "danaco-programs" / "catalog")


def clip(text: str, limit: int) -> str:
    """Zwraca tekst w jednym wierszu, najwyżej `limit` znaków (ucięcie na granicy słowa, z wielokropkiem)."""
    flat = " ".join(str(text or "").split())
    if len(flat) <= limit:
        return flat
    cut = flat[: max(limit - 1, 1)]
    return cut[: cut.rfind(" ")].rstrip(" ,;:—-") + "…" if " " in cut[limit // 2:] else cut + "…"


def deliver(text: str, label: str) -> str:
    """Wynik narzędzia w granicach RESULT_LIMIT; dłuższy zapisany w całości w pliku, odpowiedź podaje jego ścieżkę."""
    return core.deliver(text, label, RESULT_LIMIT, OVERFLOW_DIRECTORY)


VMS_INTRO = (
    "Maszyny wirtualne (pule vm-pool, polecenie `{command} <pula> <operacja>`): każda sesja startuje "
    "z czystego wzorca i po `stop` znika cała — wyniki pobierasz wcześniej; gniazda i kolejka z priorytetami "
    "({queue}). Szczegóły maszyny (programy we wzorcu i braki, dostęp, limity) daje narzędzie {vm_tool} z polem pool. "
    "Przed wejściem na maszynę (start i każda operacja poza `status`) obowiązkowo przeczytaj w tej sesji jej "
    "skill: {vm_tool} z polem pool (domyślnie ze skillem){describe_part} — bez tego polecenie jest blokowane. "
    "Zasady wspólne wszystkich maszyn: skill `{common}`."
)


def vm_command(data: dict) -> str:
    """Polecenie klienta pul: `danaco-vm`, gdy jest zainstalowane, inaczej nazwa z wykazu maszyn."""
    declared = data.get("command") or "danaco-vm"
    if declared == "danaco-vm" and (shutil.which("danaco-vm") or os.path.exists("/usr/local/bin/danaco-vm")):
        return "danaco-vm"
    return declared


SYNC_INTERVAL_S = 600  # Stała określa odstęp odświeżeń własnej kopii po udanej synchronizacji.
SYNC_RETRY_S = 180  # Stała określa odstęp ponowienia po porażce.
SYNC = {"failed_at": float("-inf"), "thread": None}


def sync_own_copy() -> None:
    """Remote bez programu Programs: odświeża w tle własną kopię vms.json i skilli (rsync z nexusa), z odstępem po porażce."""
    if LOCAL or core.area_enabled("PROGRAMS"):
        return
    stamp = catalog_dir() / ".synced-vm"
    try:
        fresh = time.time() - stamp.stat().st_mtime < SYNC_INTERVAL_S
    except OSError:
        fresh = False
    thread = SYNC["thread"]
    if fresh or (thread is not None and thread.is_alive()) or time.monotonic() - SYNC["failed_at"] < SYNC_RETRY_S:
        return
    SYNC["thread"] = threading.Thread(target=sync_worker, args=(stamp,), name="vm-catalog-sync", daemon=True)
    SYNC["thread"].start()


def sync_worker(stamp: pathlib.Path) -> None:
    ssh = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", "-o", "ServerAliveInterval=30"]
    includes = [f"--include=/{VMS_FILE}", f"--include=/{SKILLS_DIR}/", f"--include=/{SKILLS_DIR}/*/", f"--include=/{SKILLS_DIR}/*/SKILL.md",
                f"--include=/{SKILLS_DIR}/*/references/***"]
    try:
        catalog_dir().mkdir(parents=True, exist_ok=True)
        done = subprocess.run(["rsync", "-a", "-e", " ".join(ssh), *includes, "--exclude=*", f"{NEXUS}:{NEXUS_CATALOG}/", f"{catalog_dir()}/"],
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300,
                              env=mcp_environment.command_environment(), check=False)
        ok = done.returncode == 0
        if ok:
            stamp.touch()
    except (OSError, subprocess.TimeoutExpired):
        ok = False
    if not ok:
        SYNC["failed_at"] = time.monotonic()


def load_vms() -> dict:
    """Wykaz maszyn z vms.json ograniczony do przydziału maszyn profilu (zones); pusty słownik, gdy katalog go nie ma."""
    sync_own_copy()
    try:
        data = json.loads((catalog_dir() / VMS_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict) or not isinstance(data.get("vms"), dict):
        return {}
    raw_groups = data.get("groups") or {}
    allowed = set(zones.allowed_pools(tuple(data["vms"]), raw_groups))
    groups = {name: [pool for pool in pools if pool in allowed] for name, pools in raw_groups.items()}
    return dict(data, vms={pool: machine for pool, machine in data["vms"].items() if pool in allowed},
                command=vm_command(data), groups={name: pools for name, pools in groups.items() if pools},
                queue=data.get("queue") or [], common_skill=data.get("common_skill", ""))


def seconds_text(seconds) -> str:
    if not isinstance(seconds, int):
        return "?"
    if seconds % 3600 == 0:
        return f"{seconds // 3600} h"
    return f"{seconds // 60} min" if seconds % 60 == 0 else f"{seconds} s"


def vm_line(pool: str, m: dict) -> str:
    wrapper = f", wrapper `{m['wrapper']}`" if m.get("wrapper") else ""
    profiles = f", profile {', '.join(m['profiles'])}" if m.get("profiles") else ""
    return (f"- {pool} — {m.get('system', '')}, {m.get('slots', '?')} gniazda{profiles}, "
            f"skill `{m.get('skill')}`{wrapper}: {clip(m.get('description', ''), GROUP_LIMIT)}")


def group_line(name: str, pools: list[str], machines: dict) -> str:
    """Zwraca jeden wiersz dla pul wspólnej nazwy (na przykład design-studio): pule z profilami, wspólny skill i opis."""
    m = machines[pools[0]]
    listing = "; ".join(f"{p}" + (f" (profile {', '.join(machines[p]['profiles'])})" if machines[p].get("profiles") else "")
                        for p in pools)
    return (f"- {name} — {m.get('system', '')}, pule: {listing}, po {m.get('slots', '?')} gniazda, "
            f"skill `{m.get('skill')}`: {clip(m.get('description', ''), GROUP_LIMIT)}")


def vms_listing(data: dict) -> str:
    """Zasady i wszystkie maszyny z jednym zdaniem opisu; pule wspólnej nazwy (pole `groups`) tworzą jeden wiersz."""
    machines = data.get("vms") or {}
    if not machines:
        return ""
    in_group = {p: g for g, pools in data["groups"].items() for p in pools if p in machines}
    lines, shown = [], set()
    for pool, m in machines.items():
        group = in_group.get(pool)
        if group is None:
            lines.append(vm_line(pool, m))
        elif group not in shown:
            shown.add(group)
            lines.append(group_line(group, [p for p in data["groups"][group] if p in machines], machines))
    head = [VMS_INTRO.format(command=data.get("command", "danaco-vm"), queue=" > ".join(data.get("queue") or []),
                             common=data.get("common_skill", ""), vm_tool=f"`{CATALOG_TOOL}`",
                             describe_part=f" albo `{DESCRIBE_TOOL}` ze skillem" if core.area_enabled("PROGRAMS") else ""),
            "", f"Maszyny ({len(lines)}):"]
    return "\n".join(head + lines)


def vm_details(data: dict, pool: str) -> str:
    """Zwraca szczegółowy wykaz jednej maszyny: dostęp, zasoby, limity ról, programy we wzorcu i braki."""
    m = data["vms"][pool]
    command = data.get("command", "danaco-vm")
    limits = m.get("limits") or {}
    resources = m.get("resources") or {}
    slot_kind = ("każde to jeden sandbox jednego projektu" if m.get("profiles")
                 else "każde to osobna maszyna na warstwie nad wspólnym wzorcem")
    lines = [f"Maszyna {pool} — {m.get('system', '')}", m.get("description", ""), "",
             (f"Dostęp (konta serwera): `{command} {pool} <operacja>`"
              + (f" albo wrapper `{m['wrapper']} <operacja>`" if m.get("wrapper") else "")
              + f". Operacje i przebieg: skill `{m.get('skill')}`."),
             f"Gniazda: {m.get('slots')} ({slot_kind}; rezerwa: {limits.get('reserve', 0)}).",
             f"Zasoby maszyny: CPU {resources.get('cpu')}" + (f", RAM do {resources['ram']}" if resources.get("ram") else "") + ".",
             f"Uprawnienia w maszynie (administrator, kończą się na granicy maszyny): {m.get('permissions') or '?'}.",
             (f"Limity: polecenie do {seconds_text(limits.get('command_max_s'))}, przesłanie do "
              f"{limits.get('upload_max_mb', '?')} MB, wyniki do {limits.get('results_max_mb', '?')} MB"
              + (f", program (przeslij-program) do {limits['program_max_mb']} MB." if limits.get("program_max_mb") else ".")),
             "Role (kolejność w kolejce; gniazd naraz, sesja / bezczynność):"]
    for role, r in (m.get("role_limits") or {}).items():
        lines.append(f"- {role}: {r.get('slots_max')} gn., {seconds_text(r.get('session_max_s'))} / {seconds_text(r.get('idle_s'))}")
    template = m.get("template") or {}
    if template.get("tools"):
        lines += ["", f"Programy we wzorcu i braki — {template.get('header', '')}:", template["tools"]]
    return "\n".join(lines)


def tool_vms() -> str:
    text = vms_listing(load_vms())
    return text or "Katalog nie ma wykazu maszyn (vms.json) — pule nie są tu opisane."


def pools_named(data: dict, name: str) -> list[str]:
    """Pula o podanej nazwie albo pule wspólnej nazwy (grupa, na przykład design-studio); pusta lista, gdy nazwa nieznana."""
    machines = data.get("vms") or {}
    if name in machines:
        return [name]
    return [p for p in data["groups"].get(name, []) if p in machines]


def group_details(data: dict, name: str, pools: list[str]) -> str:
    """Zwraca wspólną nazwę pul: wiersz każdej puli (rodzaj, profile, gniazda), potem pełny wykaz pierwszej z nich."""
    machines = data["vms"]
    lines = [f"Wspólna nazwa `{name}` obejmuje pule:"]
    lines += [f"- {p}: {machines[p].get('kind') or machines[p].get('system', '')}"
              + (f", profile {', '.join(machines[p]['profiles'])}" if machines[p].get("profiles") else "")
              + f", {machines[p].get('slots', '?')} gniazda" for p in pools]
    return "\n".join(lines + ["", vm_details(data, pools[0])])


def skill_path(directory: str) -> pathlib.Path:
    """Zwraca plik SKILL.md skilla w katalogu programów."""
    return catalog_dir() / SKILLS_DIR / directory / "SKILL.md"


def vm_skill_section(path: pathlib.Path, shown: list[str]) -> str:
    """Zwraca skill maszyny w granicach wyniku (po uwzględnieniu już pokazanych części)."""
    text = path.read_text(errors="replace")
    room = max(RESULT_LIMIT - sum(len(p) for p in shown) - SKILL_MARGIN, 1000)
    if len(text) > room:
        text = text[:room] + f"\n\n[… pokazano {room} znaków skilla; całość: {path} (odczytaj plik narzędziem {READ_HINT})]"
    return f"--- SKILL: {path} ---\n{text}"


def tool_vm(arg: dict) -> str:
    data = load_vms()
    requested = str(arg.get("pool") or "").strip().lower()
    include_skill = core.boolean_argument(arg, "include_skill", True)
    pools = pools_named(data, requested) if data else []
    if not pools:
        available = [*(data.get("vms") or {}), *(data.get("groups") or {})]
        raise core.ArgumentError(f"Maszyna „{requested}” nie istnieje. Dostępne pule: {', '.join(available) or 'brak'}.")
    parts = [vm_details(data, requested) if requested in data["vms"] else group_details(data, requested, pools)]
    skill = data["vms"][pools[0]].get("skill")
    path = skill_path(str(skill)) if skill else None
    if include_skill and path is not None and path.is_file():
        parts.append(vm_skill_section(path, parts))
    elif include_skill:
        parts.append(f"(skill maszyny `{skill}` niedostępny w katalogu)")
    return deliver("\n\n".join(parts), "vm")


def skill_resource_name(directory: str) -> str:
    """Zwraca nazwę zasobu skilla w programie Programs: katalog skilla z zamianą znaków spoza [a-zA-Z0-9_-] na „-”, najwyżej 64 znaki."""
    return re.sub(r"[^a-zA-Z0-9_-]", "-", directory)[:64] or "skill"


def skill_uri(directory: str, path: pathlib.Path) -> str:
    """`danaco://programs/skill/<nazwa>`, gdy proces obsługuje zasób tego skilla (skill w przydziale), inaczej adres `file://` pliku."""
    uri = SKILL_PREFIX + skill_resource_name(directory)
    if mcp_resources.is_registered(uri) and any(item["uri"] == uri for item in mcp_resources.list_resources()):
        return uri
    return path.as_uri()


def add_links(data: dict, pools: list[str]) -> None:
    """Odnośniki wyniku z `pool`: skill każdej puli (jedna pozycja na skill), skill wspólny i definicja pul `vms.json`."""
    seen: set[str] = set()
    for pool in pools:
        skill = str(data["vms"][pool].get("skill") or "")
        path = skill_path(skill) if skill else None
        if path is not None and skill not in seen and path.is_file():
            seen.add(skill)
            core.add_call_link(skill_uri(skill, path), f"skill puli {pool}", MARKDOWN, skill)
    common = str(data.get("common_skill") or "")
    common_path = skill_path(common) if common else None
    if common_path is not None and common not in seen and common_path.is_file():
        core.add_call_link(skill_uri(common, common_path), "skill wspólny maszyn wirtualnych", MARKDOWN, common)
    definition = catalog_dir() / VMS_FILE
    if definition.is_file():
        core.add_call_link(definition.as_uri(), "definicja pul", "application/json", VMS_FILE)


def tool_catalog(arg: dict) -> str:
    """Bez `pool` zwraca wykaz maszyn, z `pool` szczegóły puli i jej skill."""
    pool = core.text_argument(arg, "pool", False, 1, 60)
    if not pool:
        if "include_skill" in arg:
            raise core.ArgumentError("Pole include_skill działa wyłącznie razem z polem pool.")
        text = tool_vms()
        if mcp_resources.is_registered(VMS_URI):
            core.add_call_link(VMS_URI, "wykaz maszyn wirtualnych", MARKDOWN, "vms")
        return text
    text = tool_vm({"pool": pool, "include_skill": arg.get("include_skill", True)})
    data = load_vms()
    add_links(data, pools_named(data, pool.strip().lower()))
    return text


def register_resources() -> None:
    """Rejestruje zasób `danaco://programs/vms` z tym samym tekstem, który zwraca VmCatalog bez pola pool."""
    mcp_resources.register(mcp_resources.Provider(
        VMS_URI, "vms", "Wykaz maszyn wirtualnych Danaco: pule, gniazda i skille maszyn.", MARKDOWN,
        lambda: [{"uri": VMS_URI, "name": "vms"}], lambda uri, params: (tool_vms(), MARKDOWN)))


CATALOG_TEXT = f"""Zwraca wykaz maszyn wirtualnych Danaco albo, z `pool`, szczegóły jednej puli wraz ze skillem maszyny.

# Instrukcje
- Bez `pool`: zasady wspólne (czysty wzorzec, zniknięcie po stop, kolejka priorytetów) i jeden wiersz na pulę: system, gniazda, skill.
- Z `pool`: dostęp, zasoby, uprawnienia, limity ról, programy we wzorcu i braki oraz skill maszyny.
- Odczyt skilla maszyny jest obowiązkowy przed startem i każdą operacją poza status (hook konta egzekwuje to dla polecenia danaco-vm w `Bash`, nie dla narzędzi Vm).
- Należy użyć przed pracą na Windows, Androidzie, Linuksie z rootem albo w sandboksie design-studio.

NIE należy używać do operacji na maszynie; służą do tego narzędzia `Vm<Pula><Operacja>` (np. `VmLinuxExec`) albo polecenie danaco-vm <pula> <operacja> w `Bash`.

Przykłady: bez argumentów; pool „windows”; pool „design-studio”, include_skill false."""


def catalog_definition() -> tuple:
    """Zwraca definicję narzędzia VmCatalog: (obsługa, tytuł, opis, schemat wejścia, adnotacje, schemat wyniku albo None)."""
    data = load_vms()
    pools = [*(data.get("vms") or {}), *(data.get("groups") or {})]
    pool_field = {"type": "string", "description": "Pula maszyn albo wspólna nazwa pul do opisu szczegółowego. Domyślnie brak "
                                                   "(wykaz wszystkich maszyn).", "examples": ["windows"]}
    if pools:
        pool_field["enum"] = pools
    schema = core.schema({
        "pool": pool_field,
        "include_skill": {"type": "boolean", "default": True,
                          "description": "Dołącza skill maszyny; działa tylko z pool. Domyślnie true."}}, None, required_first=False)
    annotations = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}
    return tool_catalog, "Maszyny wirtualne Danaco", CATALOG_TEXT, schema, annotations, None

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
