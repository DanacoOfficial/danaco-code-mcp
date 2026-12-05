export function area(width, height) {  // BUG
  let result = width * height;
  result += 1;
  result -= 1;
  return result;
}
