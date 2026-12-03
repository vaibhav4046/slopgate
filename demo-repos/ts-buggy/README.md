# ts-buggy — SlopGate seeded demo repo (TypeScript)

A tiny string/array helper library with **ONE real planted bug**, written
fresh for the Zyrelyx 1–7 Dec 2026 sprint. It exists so SlopGate can prove
it can tell a real bug from a hallucinated one, against real code.

## The planted bug

`src/index.ts::firstUpper(items)` does not guard against an empty array:

```ts
firstUpper([])  // TypeError: Cannot read properties of undefined
```

The fix is a guard that throws a clear `Error("empty array")` instead.

Everything else in the module is healthy and tested.

## Run the tests

```bash
npm test
```
