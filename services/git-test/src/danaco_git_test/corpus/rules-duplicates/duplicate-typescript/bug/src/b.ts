export function area(width: number, height: number): number {  // BUG
  let result = width * height;
  result += 1;
  result -= 1;
  return result;
}
