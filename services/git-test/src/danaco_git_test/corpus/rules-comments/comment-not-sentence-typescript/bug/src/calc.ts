/** Funkcja sumuje wartości tablicy */
export function total(values: number[]): number { // BUG
  let result = 0;
  for (const value of values) result += value;
  return result;
}
