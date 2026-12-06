# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/agents/src/danaco_agents/display.py
# Responsibility:   Builds the text items of background agent messages: goal, task, message, model account with its remaining limit and agent counters.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Układ komunikatów agentów w tle: pozycje widoku (cel, zadanie, wiadomość, konto z limitem, liczniki agentów).

Moduł nie zna stanu agentów ani procesu w tle: dostaje dane i ścieżki jako argumenty, więc odpowiedzi narzędzi `AgentStart`, `AgentResult`,
`AgentSend`, `AgentStop`, powiadomienia i widoki poleceń hooka (`/team-agents-list`, `/team-agents-preview`) składają każdy komunikat tak samo.
Pliki tokenów kont modelu nie są tu czytane ani wypisywane: konto jest pokazywane jako etykieta (`@domena` z `labels` w konfiguracji kont bramy API
albo nazwa konta) razem z pozostałym limitem z pliku stanu pomiaru limitów."""
from __future__ import annotations

import json
import os
import re
import time

#: Słowa, które mogą towarzyszyć ścieżce w odsyłaczu („Przeczytaj i wykonaj zadanie z pliku /x/y.md”); inne słowa oznaczają zwykłą treść.
REFERENCE_WORDS = frozenset((
    "zadanie", "zadania", "zadaniu", "zadaniem", "treść", "treści", "plik", "pliku", "pliki", "plikiem", "w", "we", "z", "ze",
    "zob", "zobacz", "patrz", "opis", "opisu", "instrukcja", "instrukcji", "instrukcję", "czytaj", "przeczytaj", "wykonaj", "i",
    "oraz", "jest", "jak", "na", "pod", "ścieżką", "ścieżce", "ścieżka", "dokładnie", "całe", "cały", "od", "do", "według", "wg",
    "zgodnie", "tutaj", "tu", "task", "see", "file", "read", "the", "in", "at", "to"))
LIST_TASK_LIMIT = 100
LIST_GOAL_LIMIT = 80
PREVIEW_TEXT_LIMIT = 200
DEFAULT_STATE_AGE_S = 900

_PATH_TOKEN = re.compile(r"(?:(?<=\s)|^)([~/][^\s\"'`<>|;]*[^\s\"'`<>|;.,:)])")


def shorten(text: object, limit: int) -> str:
    """Zwraca tekst w jednym wierszu, najwyżej `limit` znaków (z wielokropkiem)."""
    flat = " ".join(str(text or "").split())
    return flat if len(flat) <= limit else flat[: max(limit - 1, 1)] + "…"


def file_reference(text: object) -> str | None:
    """Zwraca ścieżkę pliku, gdy `text` to ścieżka albo krótki odsyłacz do pliku („Zadanie w pliku /x/y.md”), inaczej None.

    Odsyłaczem jest jednowierszowy tekst z jedną ścieżką bezwzględną (albo `~/…`) i najwyżej dziesięcioma innymi słowami z REFERENCE_WORDS."""
    flat = str(text or "").strip()
    if not flat or "\n" in flat or len(flat) > 400:
        return None
    paths = _PATH_TOKEN.findall(flat)
    if len(paths) != 1 or "/" not in paths[0][1:]:
        return None
    others = [word.strip(".,:;()—–-=>\"'").lower() for word in flat.replace(paths[0], " ").split()]
    return paths[0] if all(not word or word in REFERENCE_WORDS for word in others) and len(others) <= 10 else None


def labeled(label: str, text: str) -> str:
    """Zwraca pozycję `etykieta: treść`; kolejne wiersze treści są wcięte, więc pozycja zostaje jednym blokiem."""
    lines = str(text).splitlines() or [""]
    return f"{label}: {lines[0]}" + "".join(f"\n  {line}" if line.strip() else "\n" for line in lines[1:])


def task_item(task: object, limit: int | None = None) -> str:
    """Zwraca wiersz `zadanie: …`: ścieżkę pliku dla odsyłacza, inaczej pełną treść albo skrót najwyżej `limit` znaków."""
    path = file_reference(task)
    if path:
        return f"zadanie: {path}"
    if limit is not None:
        return f"zadanie: {shorten(task, limit)}"
    return labeled("zadanie", str(task or "").strip() or "-")


def clock_label(iso: object) -> str:
    """Zwraca godzinę `GG:MM UTC` z czasu ISO albo pusty tekst."""
    match = re.search(r"T(\d\d:\d\d)", str(iso or ""))
    return f"{match.group(1)} UTC" if match else ""


def message_item(message: dict, limit: int | None = None) -> str:
    """Zwraca wiersz `wiadomość (od X, GG:MM UTC): …` z wpisu skrzynki (pola `od`, `czas`, `tekst`)."""
    meta = [part for part in ((f"od {message['od']}" if message.get("od") else ""), clock_label(message.get("czas"))) if part]
    label = "wiadomość" + (f" ({', '.join(meta)})" if meta else "")
    text = message.get("tekst")
    path = file_reference(text)
    if path:
        return f"{label}: {path}"
    if limit is not None:
        return f"{label}: {shorten(text, limit)}"
    return labeled(label, str(text or "").strip() or "-")


def read_json(path: str) -> object:
    """Zwraca dane JSON pliku albo None, gdy pliku nie da się odczytać."""
    try:
        with open(path, encoding="utf-8") as stream:
            return json.load(stream)
    except (OSError, ValueError):
        return None


def load_accounts_config(paths: list[str]) -> dict:
    """Zwraca scaloną konfigurację kont (`labels`, `max_state_age_s`): pierwszą wartość z kolejnych plików; plik nieczytelny jest pomijany.

    Etykiety leżą też obok konfiguracji w pliku `labels.json` (nazwa konta i jego etykieta `@domena`); niepusta etykieta z tego pliku wygrywa z `labels` konfiguracji."""
    merged: dict = {}
    for path in paths:
        config = read_json(path)
        if isinstance(config, dict):
            for key in ("labels", "max_state_age_s"):
                if key in config and key not in merged:
                    merged[key] = config[key]
    overlay: dict = {}
    for path in paths:
        extra = read_json(os.path.join(os.path.dirname(path), "labels.json"))
        if isinstance(extra, dict):
            for account, label in extra.items():
                if str(label or "").strip() and account not in overlay:
                    overlay[account] = label
    if overlay:
        merged["labels"] = {**(merged.get("labels") or {}), **overlay}
    return merged


def account_label(account: object, config: dict | None = None) -> str:
    """Zwraca `@domena` dla konta z etykietą w `labels`, inaczej nazwę konta (albo `-` bez konta)."""
    if not account:
        return "-"
    label = str(((config or {}).get("labels") or {}).get(account) or "").strip()
    if not label:
        return str(account)
    return label if label.startswith("@") else "@" + label


def remaining_percent(util: object) -> int | None:
    """Zwraca pozostały procent limitu `round((1 - util) * 100)` w przedziale 0–100 albo None dla wartości, która nie jest liczbą."""
    try:
        return max(0, min(100, round((1 - float(util)) * 100)))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def limits_text(account: object, state: dict | None, config: dict | None = None, now: float | None = None) -> str:
    """Zwraca `5 h: pozostało X %, tydzień: pozostało Y %` (z dopiskiem o wieku pomiaru) albo `limit: brak pomiaru`."""
    entry = ((state or {}).get("accounts") or {}).get(account) if account else None
    entry = entry if isinstance(entry, dict) else {}
    five, week = remaining_percent(entry.get("util_5h")), remaining_percent(entry.get("util_7d"))
    if five is None and week is None:
        return "limit: brak pomiaru"
    parts = []
    if five is not None:
        parts.append(f"5 h: pozostało {five} %")
    if week is not None:
        parts.append(f"tydzień: pozostało {week} %")
    return ", ".join(parts) + measurement_age(entry.get("checked_at") or (state or {}).get("updated_at"), config, now)


def measurement_age(measured: object, config: dict | None, now: float | None) -> str:
    """Zwraca dopisek o wieku pomiaru limitów starszego niż `max_state_age_s` (pusty tekst dla pomiaru świeżego albo nieczytelnego)."""
    max_age = float((config or {}).get("max_state_age_s") or DEFAULT_STATE_AGE_S)
    try:
        age = (now if now is not None else time.time()) - float(measured)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return ""
    return f", pomiar sprzed {max(1, int(age // 60))} min" if age > max_age else ""


def account_item(account: object, state: dict | None, config: dict | None, now: float | None = None) -> str:
    """Zwraca `@domena (5 h: …, tydzień: …)` albo `konto (limit: brak pomiaru)`; bez konta informację o trwającym wyborze konta."""
    if not account:
        return "wybór konta w toku (limit: brak pomiaru)"
    return f"{account_label(account, config)} ({limits_text(account, state, config, now)})"


def counters_item(number: object, session_working: int, server_working: int, partial: bool) -> str:
    """Zwraca pozycję `#N (w tej sesji pracuje: K, na serwerze łącznie: M)`; liczba z całego serwera pochodzi z rejestru agentów."""
    suffix = " (+ sesje niedostępne)" if partial else ""
    return f"#{number} (w tej sesji pracuje: {session_working}, na serwerze łącznie: {server_working}){suffix}"

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
