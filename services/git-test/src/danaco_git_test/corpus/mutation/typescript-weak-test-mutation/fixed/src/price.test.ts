// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
//
// Module:           src/price.test.ts
// Responsibility:   Plik przypadku typescript-weak-test-mutation (wariant fixed) korpusu obszaru mutation programu GitTest.
// Dependencies:     brak
// Author:           Danaco Official
// Version:          1.0.0
// License:          see the LICENSE file or https://www.danaco-group.pl
import { expect, it } from "vitest";
import { price } from "./price";

it("prices orders around the threshold", () => {
  expect(price(0)).toBe(0);
  expect(price(1)).toBe(10);
  expect(price(2)).toBe(20);
  expect(price(10)).toBe(100);
  expect(price(11)).toBe(99);
  expect(price(20)).toBe(180);
});

// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// Support: support@danaco-group.pl
