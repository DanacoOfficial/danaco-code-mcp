# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git/src/danaco_git/repository_banner.py
# Responsibility:   Banery README (wariant jasny i ciemny) i podgląd społecznościowy generowane z zasobów marki dołączonych do programu.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Banery README (wariant jasny i ciemny) i podgląd społecznościowy generowane z zasobów marki dołączonych do programu."""
from __future__ import annotations

import base64
import os
import shutil
import subprocess
import tempfile
import textwrap
from dataclasses import dataclass
from xml.sax.saxutils import escape

from danaco_core import mcp_environment

from danaco_git.repository_scaffold import TEMPLATES_DIRECTORY

ASSETS_DIRECTORY = os.path.join(TEMPLATES_DIRECTORY, "assets")
FONTS_DIRECTORY = os.path.join(TEMPLATES_DIRECTORY, "fonts")
BANNER_SIZE = (1280, 320)
SOCIAL_SIZE = (1280, 640)
YELLOW = "#FDD000"
RENDER_TIMEOUT_SECONDS = 60


class BannerError(Exception):
    """BannerError oznacza błąd generowania grafiki: brak rsvg-convert albo niepowodzenie renderowania."""


@dataclass(frozen=True)
class Theme:
    """Theme zawiera barwy wariantu: gradient poziomy tła zgodny z zasobami marki, tytuł i opis."""

    gradient_start: str
    gradient_end: str
    title: str
    text: str
    mark_file: str


LIGHT = Theme("rgb(254,254,254)", "rgb(230,238,245)", "#22325C", "#4A5A82", "mark-banner-light.png")
DARK = Theme("rgb(14,22,38)", "rgb(25,38,67)", "#FFFFFF", "#C9D3E8", "mark-banner-dark.png")


def renderer_available() -> bool:
    return shutil.which("rsvg-convert") is not None


def _embed(file_name: str) -> str:
    with open(os.path.join(ASSETS_DIRECTORY, file_name), "rb") as stream:
        return base64.b64encode(stream.read()).decode("ascii")


def _wrap(text: str, width: int, lines: int) -> list[str]:
    wrapped = textwrap.wrap(text, width=width) or [""]
    if len(wrapped) > lines:
        wrapped = wrapped[:lines]
        wrapped[-1] = wrapped[-1][: max(width - 1, 1)].rstrip() + "…"
    return wrapped


def _title_size(title: str, limit: int, maximum: int) -> int:
    return max(24, min(maximum, int(limit / (0.64 * max(len(title), 1)))))


def _text_lines(lines: list[str], x: int, y: int, step: int, size: int, color: str) -> str:
    return "\n".join(f'<text x="{x}" y="{y + index * step}" font-family="IBM Plex Sans" font-size="{size}" fill="{color}">{escape(line)}</text>'
                     for index, line in enumerate(lines))


def banner_svg(title: str, tagline: str, theme: Theme) -> str:
    """Buduje SVG baneru o wymiarach 1280 na 320 ze znakiem marki po lewej, tytułem, żółtą kreską i opisem w dwóch wierszach."""
    width, height = BANNER_SIZE
    size = _title_size(title, 930, 56)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{theme.gradient_start}"/><stop offset="1" stop-color="{theme.gradient_end}"/></linearGradient></defs>
<rect width="{width}" height="{height}" fill="url(#g)"/>
<image x="0" y="0" width="300" height="320" xlink:href="data:image/png;base64,{_embed(theme.mark_file)}"/>
<text x="310" y="122" font-family="Sora" font-weight="800" font-size="{size}" fill="{theme.title}">{escape(title)}</text>
<rect x="310" y="166" width="71" height="6" fill="{YELLOW}"/>
{_text_lines(_wrap(tagline, 58, 2), 310, 211, 40, 30, theme.text)}
</svg>
"""


def social_svg(title: str, tagline: str, address: str) -> str:
    """Buduje SVG podglądu społecznościowego o wymiarach 1280 na 640 w wariancie jasnym."""
    width, height = SOCIAL_SIZE
    size = _title_size(title, 760, 64)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{LIGHT.gradient_start}"/><stop offset="1" stop-color="{LIGHT.gradient_end}"/></linearGradient></defs>
<rect width="{width}" height="{height}" fill="url(#g)"/>
<image x="0" y="0" width="440" height="640" xlink:href="data:image/png;base64,{_embed("mark-social-light.png")}"/>
<text x="470" y="270" font-family="Sora" font-weight="800" font-size="{size}" fill="{LIGHT.title}">{escape(title)}</text>
<rect x="470" y="318" width="91" height="8" fill="{YELLOW}"/>
{_text_lines(_wrap(tagline, 40, 3), 470, 375, 40, 32, LIGHT.text)}
<text x="470" y="585" font-family="IBM Plex Sans" font-size="26" fill="{LIGHT.text}">{escape(address)}</text>
</svg>
"""


def _font_environment(work: str) -> dict[str, str]:
    """Środowisko renderera z konfiguracją fontconfig, która dodaje czcionki dołączone do programu do czcionek systemu."""
    configuration = os.path.join(work, "fonts.conf")
    with open(configuration, "w", encoding="utf-8") as stream:
        stream.write('<?xml version="1.0"?>\n<fontconfig>\n  <include ignore_missing="yes">/etc/fonts/fonts.conf</include>\n'
                     f"  <dir>{FONTS_DIRECTORY}</dir>\n  <cachedir>{os.path.join(work, 'fontcache')}</cachedir>\n</fontconfig>\n")
    return mcp_environment.command_environment(FONTCONFIG_FILE=configuration)


def _render(svg: str, target: str, work: str, environment: dict[str, str]) -> None:
    source = os.path.join(work, os.path.basename(target) + ".svg")
    with open(source, "w", encoding="utf-8") as stream:
        stream.write(svg)
    try:
        done = subprocess.run(["rsvg-convert", "--format", "png", "--output", target, source], capture_output=True, text=True,
                              timeout=RENDER_TIMEOUT_SECONDS, check=False, env=environment)
    except subprocess.TimeoutExpired as error:
        raise BannerError(f"rsvg-convert: przekroczono czas {RENDER_TIMEOUT_SECONDS} s") from error
    if done.returncode != 0:
        raise BannerError(f"rsvg-convert zakończył się kodem {done.returncode}: {done.stderr.strip()}")


def generate(assets_directory: str, title: str, tagline: str, address: str) -> list[str]:
    """Zapisuje banner.png, banner-dark.png i social-preview.png w katalogu i zwraca ich ścieżki."""
    if not renderer_available():
        raise BannerError("brak programu rsvg-convert (generowanie banerów)")
    os.makedirs(assets_directory, exist_ok=True)
    targets = [
        (os.path.join(assets_directory, "banner.png"), banner_svg(title, tagline, LIGHT)),
        (os.path.join(assets_directory, "banner-dark.png"), banner_svg(title, tagline, DARK)),
        (os.path.join(assets_directory, "social-preview.png"), social_svg(title, tagline, address)),
    ]
    with tempfile.TemporaryDirectory(prefix="git-repository-banner-") as work:
        environment = _font_environment(work)
        for target, svg in targets:
            _render(svg, target, work, environment)
    return [target for target, _ in targets]

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
