# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/verify/src/danaco_verify/__init__.py
# Responsibility:   Public API of the verification engine: version, results, areas, providers and the run function.
# Dependencies:     danaco_verify submodules
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Silnik weryfikacji projektu Danaco: jedna biblioteka dla narzędzia MCP ProjectVerify, polecenia danaco-project-verify i szablonu repozytorium."""
from __future__ import annotations

VERSION = "1.0.0"

from danaco_verify.area import Area, AreaContext  # noqa: E402
from danaco_verify.engine import run  # noqa: E402
from danaco_verify.finding import AreaResult, Finding  # noqa: E402
from danaco_verify.providers import ProgramMissing, ProviderChain  # noqa: E402
from danaco_verify.registry import register  # noqa: E402
from danaco_verify.settings import Settings  # noqa: E402

__all__ = ["VERSION", "Area", "AreaContext", "AreaResult", "Finding", "ProgramMissing", "ProviderChain", "Settings", "register", "run"]

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
