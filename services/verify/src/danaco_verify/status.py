# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/verify/src/danaco_verify/status.py
# Responsibility:   Commit status danaco/verification reported to GitHub with the gh program after a full local verification.
# Dependencies:     git, gh, danaco_verify/settings.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Status commita `danaco/verification` w GitHub: wynik pełnej weryfikacji lokalnej (poziom full albo release) zgłaszany programem `gh api` bez GitHub Actions.

Status dotyczy commita HEAD i wymaga czystego drzewa roboczego; repozytorium GitHub wynika z adresu zdalnego `origin`. Opis statusu ma najwyżej 140 znaków."""
from __future__ import annotations

import json
import shutil
import subprocess

from danaco_verify.settings import child_environment

STATUS_CONTEXT = "danaco/verification"
DESCRIPTION_LIMIT = 140


class StatusError(RuntimeError):
    """Wyjątek StatusError oznacza, że status commita nie mógł zostać zgłoszony (brak programu gh, drzewo z niezatwierdzonymi zmianami, nieznane repozytorium, błąd API)."""


def _git(root: str, *arguments: str) -> str:
    """Uruchamia git w repozytorium `root` i zwraca standardowe wyjście (pusty tekst przy błędzie)."""
    done = subprocess.run(["git", "-C", root, *arguments], capture_output=True, text=True, check=False, env=child_environment(), errors="replace")
    return done.stdout


def repository_slug(remote_url: str) -> str:
    """Zwraca nazwę repozytorium GitHub w postaci konto/nazwa z adresu zdalnego w postaci HTTPS albo SSH; adres spoza GitHub daje pusty napis."""
    if "github.com" not in remote_url:
        return ""
    slug = remote_url.strip().removesuffix(".git").split("github.com", 1)[-1].lstrip(":/")
    return slug if slug.count("/") == 1 and all(slug.split("/")) else ""


def post_status(root: str, state: str, description: str, target_url: str = "") -> str:
    """Zgłasza status `danaco/verification` dla commita HEAD i zwraca opis wykonanej operacji; każda przeszkoda to StatusError z przyczyną."""
    if state not in ("success", "failure"):
        raise StatusError(f"stan statusu {state!r} nie jest dozwolony; dozwolone: success, failure")
    if _git(root, "status", "--porcelain").strip():
        raise StatusError("drzewo robocze ma niezatwierdzone zmiany; status opisuje wyłącznie commit HEAD bez zmian lokalnych")
    slug = repository_slug(_git(root, "config", "--get", "remote.origin.url"))
    if not slug:
        raise StatusError("nie udało się ustalić repozytorium GitHub z adresu zdalnego origin")
    program = shutil.which("gh")
    if program is None:
        raise StatusError("brak programu gh na PATH; status commita zgłasza gh api")
    sha = _git(root, "rev-parse", "HEAD").strip()
    body = {"state": state, "context": STATUS_CONTEXT, "description": description[:DESCRIPTION_LIMIT]}
    if target_url:
        body["target_url"] = target_url
    done = subprocess.run([program, "api", "-X", "POST", f"repos/{slug}/statuses/{sha}", "--input", "-"], input=json.dumps(body), capture_output=True, text=True,
                          check=False, env=child_environment(), errors="replace")
    if done.returncode:
        lines = done.stderr.strip().splitlines()
        raise StatusError(lines[-1] if lines else f"gh api zakończył się kodem {done.returncode}")
    return f"status {STATUS_CONTEXT}={state} dla {sha[:12]} w {slug}"

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
