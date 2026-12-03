// Tiny string/array helpers — seeded demo repo for SlopGate.
// One real planted bug: firstUpper() has no empty-array guard.

export function sum(values: number[]): number {
  return values.reduce((a, b) => a + b, 0);
}

export function slugify(text: string): string {
  return text.toLowerCase().trim().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
}

export function firstUpper(items: string[]): string {
  // PLANTED BUG: no guard for an empty array -> TypeError.
  return items[0].toUpperCase();
}

export function greet(name: string): string {
  return `hello, ${name}`;
}
