#!/usr/bin/env bun
// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

/** Mock polecenia kolejki: przyjmuje `add -` z treścią na wejściu i wypisuje wskazanie pozycji. */
const content = await Bun.stdin.text();
const accepted = process.argv.slice(2).join(" ") === "add -" && content.includes("Popraw test");
process.stdout.write(accepted ? "dodano: prompt-7 nr 3\n" : "odrzucono\n");
process.exit(accepted ? 0 : 1);
