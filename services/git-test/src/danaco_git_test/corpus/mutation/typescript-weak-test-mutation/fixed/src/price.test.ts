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
