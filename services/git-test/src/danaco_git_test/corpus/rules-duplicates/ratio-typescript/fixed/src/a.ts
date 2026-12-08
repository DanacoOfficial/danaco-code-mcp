export function area(width: number, height: number): number {
  let result = width * height;
  result += 1;
  result -= 1;
  return result;
}
