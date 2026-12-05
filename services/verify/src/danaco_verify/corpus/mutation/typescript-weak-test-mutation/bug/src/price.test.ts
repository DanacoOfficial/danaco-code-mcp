import { expect, it } from "vitest";
import { price } from "./price";

it("prices a small order", () => {
  expect(price(2)).toBe(20);
});
