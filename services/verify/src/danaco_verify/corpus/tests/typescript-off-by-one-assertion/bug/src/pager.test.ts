import { expect, it } from "vitest";
import { last } from "./pager";

it("returns the last value", () => {
  expect(last([5, 6, 7])).toBe(7);  // BUG
});
