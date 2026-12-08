# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/areas/runtime_host.py
# Responsibility:   Area runtime-host: runtime state of a systemd host (paths referenced by units); skipped outside a systemd host.
# Dependencies:     danaco_git_test/area.py, danaco_git_test/registry.py, danaco_git_test/techniques/host_checks.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Obszar `runtime-host`: stan środowiska hosta z systemd. Reguły: `runtime-host.unit-exec-missing`, `runtime-host.unit-workdir-missing`, `runtime-host.config-path-missing`
i `runtime-host.stale-layout-reference`. Obszar działa tylko na hoście z systemd; poza nim krok ma status `skipped`, a nie błąd.

Opcje sekcji `areas.runtime-host` pliku `.github/git-test.json`: `host_root` (korzeń hosta, domyślnie `/`; ścieżka względna jest liczona od korzenia repozytorium), `require_systemd` (domyślnie true),
`unit_dirs` (katalogi jednostek w kolejności pierwszeństwa), `units` (wzorce nazw jednostek, domyślnie `*`), `config_files` (dodatkowe pliki konfiguracji do przeglądu)
i `stale_layout` (wyrażenia regularne ścieżek starego układu projektu)."""
from __future__ import annotations

import os

from danaco_git_test.area import Area, AreaContext
from danaco_git_test.finding import SKIPPED, AreaResult, Finding
from danaco_git_test.registry import register
from danaco_git_test.techniques.host_checks import HostInspector
from danaco_git_test.techniques.host_units import Host


@register
class RuntimeHost(Area):
    """Klasa RuntimeHost sprawdza, czy ścieżki, które jednostki systemd i ich pliki konfiguracji wskazują, istnieją na hoście."""

    id = "runtime-host"
    title = "stan środowiska hosta"
    scopes = ("full", "release")

    def host(self, ctx: AreaContext) -> Host:
        """Zwraca host z opcji `host_root`: katalog względny jest liczony od korzenia repozytorium, brak opcji oznacza `/`."""
        configured = str(ctx.area_config(self.id).get("host_root", "/"))
        return Host(configured if os.path.isabs(configured) else os.path.join(ctx.root, configured))

    def run(self, ctx: AreaContext) -> list[AreaResult]:
        """Wykonuje obszar na hoście z systemd; poza takim hostem zwraca krok `skipped` z wyjaśnieniem."""
        if ctx.area_config(self.id).get("require_systemd", True) and not self.host(ctx).systemd_booted():
            return [AreaResult(self.id, self.title, SKIPPED, 0.0, ["pominięto: host nie działa pod systemd (brak katalogu /run/systemd/system); reguły runtime-host.* sprawdzają stan hosta"])]
        return super().run(ctx)

    def analyze(self, ctx: AreaContext) -> list[Finding]:
        """Zwraca ustalenia czterech reguł `runtime-host.*` dla jednostek hosta."""
        return HostInspector(self.host(ctx), ctx.root, ctx.area_config(self.id)).inspect()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
