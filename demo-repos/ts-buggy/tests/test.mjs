import test from "node:test";
import assert from "node:assert/strict";
import { sum, slugify, firstUpper, greet } from "../src/index.ts";

test("sum adds numbers", () => {
  assert.equal(sum([1, 2, 3]), 6);
  assert.equal(sum([]), 0);
});

test("slugify lowercases and hyphenates", () => {
  assert.equal(slugify("Hello World!"), "hello-world");
});

test("firstUpper uppercases the first item", () => {
  assert.equal(firstUpper(["hello", "world"]), "HELLO");
});

test("greet", () => {
  assert.equal(greet("ada"), "hello, ada");
});
