# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/migrations/__init__.py
# Responsibility:   Package of the migration check: discovery of migrations, temporary PostgreSQL cluster, up-down-up run and schema comparison.
# Dependencies:     services/git-test/src/danaco_git_test/techniques/migrations/cluster.py, discover.py, checks.py, services/git-test/src/danaco_git_test/techniques/findings.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Pakiet kontroli migracji bazy danych: wykrycie migracji (pary up/down, Flyway, dbmate, Drizzle, Alembic), tymczasowy klaster PostgreSQL na localhost,
przebieg up, down i up z porównaniem schematu oraz kontrola sum kontrolnych i oznaczeń migracji nieodwracalnych."""

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
