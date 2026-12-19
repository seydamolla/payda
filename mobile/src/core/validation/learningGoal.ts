export function validatedGoal(input: string): string | null {
  const value = input.trim();
  // Match Python's Unicode code point count, including non-BMP characters.
  const length = Array.from(value).length;
  return length >= 5 && length <= 800 ? value : null;
}
