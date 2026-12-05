export function name(users: Record<string, { name: string }>, key: string): string {
  return users[key].name;  // BUG
}
