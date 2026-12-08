// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
//
// Module:           services/git-test/src/danaco_git_test/plugins/vitest_events.mjs
// Responsibility:   The vitest reporter that writes the number of collected tests and the result of every test to the tests.jsonl file of the run.
// Dependencies:     vitest 3 or later (reporter API onTestModuleCollected and onTestCaseResult), node (standard library only)
// Author:           Danaco Official
// Version:          1.0.0
// License:          see the LICENSE file or https://www.danaco-group.pl
import { appendFileSync } from "node:fs";

const VARIABLE = "DANACO_CODE_MCP_GIT_TEST_TEST_EVENTS_FILE";
const SOURCE = `vitest:${process.pid}`;
const OUTCOMES = { passed: "passed", failed: "failed", skipped: "skipped" };

// Funkcja write dopisuje rekord do pliku zdarzeń testów; bez zmiennej środowiska nic nie robi.
function write(record) {
  const path = process.env[VARIABLE];
  if (path) {
    appendFileSync(path, JSON.stringify({ source: SOURCE, ...record }) + "\n");
  }
}

// Klasa reportera zapisuje liczbę testów modułu po zebraniu i wynik każdego testu po jego zakończeniu.
export default class VitestEvents {
  // Metoda onTestModuleCollected zapisuje liczbę testów modułu po jego zebraniu i niczego nie zwraca.
  onTestModuleCollected(testModule) {
    let count = 0;
    for (const _test of testModule.children.allTests()) {
      count += 1;
    }
    write({ kind: "planned", source: `${SOURCE}:${testModule.moduleId}`, count });
  }

  // Metoda onTestCaseResult zapisuje wynik zakończonego testu (zaliczony, niezaliczony albo pominięty) i niczego nie zwraca.
  onTestCaseResult(testCase) {
    const outcome = OUTCOMES[testCase.result().state];
    if (outcome) {
      write({ kind: "result", test: testCase.fullName, outcome });
    }
  }
}

// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// Support: support@danaco-group.pl
