import { it } from "vitest";
import { price } from "./price";

it("computes the price", () => {  // BUG
  price(3);
});
