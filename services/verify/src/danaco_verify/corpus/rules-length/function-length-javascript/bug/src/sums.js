// Sumuje wartości.
export function total(values) {  // BUG
  let result = 0;
  for (const value of values) {
    result += value;
  }
  return result;
}
