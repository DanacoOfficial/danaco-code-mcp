# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/__init__.py
# Responsibility:   Public API of the verification engine: version, results, areas, providers and the run function.
# Dependencies:     danaco_git_test submodules
# Author:           Danaco Official
# Version:          1.1.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Silnik weryfikacji projektu Danaco: jedna biblioteka dla narzędzia MCP GitTest, polecenia danaco-git-test i szablonu repozytorium."""
from __future__ import annotations

VERSION = "1.2.1"

from danaco_git_test.area import Area, AreaContext  # noqa: E402
from danaco_git_test.engine import run  # noqa: E402
from danaco_git_test.finding import AreaResult, Finding  # noqa: E402
from danaco_git_test.providers import ProgramMissing, ProviderChain  # noqa: E402
from danaco_git_test.registry import register  # noqa: E402
from danaco_git_test.settings import Settings  # noqa: E402

__all__ = ["VERSION", "Area", "AreaContext", "AreaResult", "Finding", "ProgramMissing", "ProviderChain", "Settings", "register", "run"]

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
