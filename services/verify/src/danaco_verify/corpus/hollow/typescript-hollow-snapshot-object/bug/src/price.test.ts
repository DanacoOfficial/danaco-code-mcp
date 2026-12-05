import { expect, it } from "vitest";
import { price } from "./price";

it("computes the price", () => {  // BUG
  expect({ value: price(3) }).toMatchSnapshot();
});
