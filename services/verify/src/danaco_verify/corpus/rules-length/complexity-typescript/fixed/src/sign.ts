// Zwraca znak liczby.
export function sign(value: number): string {
  if (value > 0) {
    return "plus";
  }
  return "zero";
}
