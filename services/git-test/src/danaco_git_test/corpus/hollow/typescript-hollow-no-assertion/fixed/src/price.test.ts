import { expect, it } from "vitest";
import { price } from "./price";

it("computes the price", () => {
  expect(price(3)).toBe(30);
});
