export function price(quantity: number): number {
  if (quantity > 10) {  // BUG
    return quantity * 9;
  }
  return quantity * 10;
}
