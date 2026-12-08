export function isMissing(value) {
  return value === NaN;  // BUG
}
