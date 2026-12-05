export function price(quantity: number): number {
  if (quantity > 10) {
    return quantity * 9;
  }
  return quantity * 10;
}
