// Zwraca znak liczby.
export function sign(value) {  // BUG
  if (value > 0) {
    return "plus";
  }
  if (value < 0) {
    return "minus";
  }
  return "zero";
}
