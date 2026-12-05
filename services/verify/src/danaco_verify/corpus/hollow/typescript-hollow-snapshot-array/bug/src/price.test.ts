import { expect, it } from "vitest";
import { price } from "./price";

it("computes the price", () => {  // BUG
  expect([price(1), price(2)]).toMatchSnapshot();
});
