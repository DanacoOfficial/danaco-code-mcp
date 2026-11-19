#!/usr/bin/env bun
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

/** Mock polecenia kolejki: przyjmuje `add -` z treścią na wejściu i wypisuje wskazanie pozycji. */
const content = await Bun.stdin.text();
const accepted = process.argv.slice(2).join(" ") === "add -" && content.includes("Popraw test");
process.stdout.write(accepted ? "dodano: prompt-7 nr 3\n" : "odrzucono\n");
process.exit(accepted ? 0 : 1);
