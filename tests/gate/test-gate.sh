#!/usr/bin/env bash
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           tests/gate/test-gate.sh
# Responsibility:   Runs the test gate of the repository: unit tests of every program, the core and the deployment.
# Dependencies:     tools/gate.sh
# Author:           Danaco Official
# Version:          0.1.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl

# Test bramki repozytorium: testy rdzenia, programów i wdrożenia w osobnych procesach, kontrola nazw narzędzi i start serwera.
set -euo pipefail

cd "$(dirname "$0")/../.."
bash tools/gate.sh

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
