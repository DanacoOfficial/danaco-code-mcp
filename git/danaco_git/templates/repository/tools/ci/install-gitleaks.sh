#!/usr/bin/env bash
# Copyright (c) @@YEAR@@ Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           tools/ci/install-gitleaks.sh
# Responsibility:   Installs a pinned gitleaks with a SHA-256 check.
# Dependencies:     curl, sha256sum
# Author:           Danaco Official
# Version:          @@VERSION@@, @@DATE@@
# License:          see the LICENSE file or https://www.danaco-group.pl

# Instalacja gitleaks w przypiętej wersji z kontrolą sumy SHA-256 z pliku sum wydania.
set -euo pipefail

version=8.30.1
archive="gitleaks_${version}_linux_x64.tar.gz"
base="https://github.com/gitleaks/gitleaks/releases/download/v${version}"
work=$(mktemp -d)

curl --fail --silent --show-error --location --output "$work/$archive" "$base/$archive"
curl --fail --silent --show-error --location --output "$work/checksums.txt" "$base/gitleaks_${version}_checksums.txt"
(cd "$work" && grep " $archive\$" checksums.txt | sha256sum --check --strict -)
tar --extract --gzip --file "$work/$archive" --directory "$work" gitleaks
install -m 0755 "$work/gitleaks" /usr/local/bin/gitleaks
gitleaks version
