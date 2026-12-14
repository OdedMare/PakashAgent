import assert from "node:assert/strict";
import { test } from "node:test";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import ts from "typescript";

const testDir = path.dirname(fileURLToPath(import.meta.url));
const source = fs.readFileSync(path.join(testDir, "../src/lib/posts.ts"), "utf8");
const { outputText } = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } });
const { passesShift, postFilter, postsOf, readPostShifts, sharedPosts, shortName } =
  await import(`data:text/javascript,${encodeURIComponent(outputText)}`);

const SHIFTS = readPostShifts([
  { name: "מאייש צהריים", purpose: "מאייש", start_time: "16:00" },
  { name: "דלתא בוקר", purpose: "דלתא", start_time: "08:00" },
  { name: "מאייש כונן לילה", purpose: "מאייש", start_time: "23:59" },
  { name: "מאייש בוקר", purpose: "מאייש", start_time: "08:00" },
  { name: "שמירה", start_time: "10:00" },
  null, { purpose: "בלי שם" },
]);

test("a post gathers its shifts in the order of the day", () => {
  assert.deepEqual(postsOf(SHIFTS).map((post) => [post.name, post.shifts.map((row) => row.name)]), [
    ["מאייש", ["מאייש בוקר", "מאייש צהריים", "מאייש כונן לילה"]],
    ["דלתא", ["דלתא בוקר"]],
    ["שמירה", ["שמירה"]],
  ]);
});

test("only a post of two shifts or more is offered whole", () => {
  assert.deepEqual(sharedPosts(SHIFTS), ["מאייש"]);
  assert.deepEqual(sharedPosts([{ name: "בוקר" }, { name: "ערב" }]), []);
});

test("a filter holds one shift, a whole post, or nothing", () => {
  const passing = (filter) => SHIFTS.filter((row) => passesShift(SHIFTS, row.name, filter)).map((row) => row.name);
  assert.equal(passing("").length, 5);
  assert.deepEqual(passing("מאייש בוקר"), ["מאייש בוקר"]);
  assert.deepEqual(passing(postFilter("מאייש")), ["מאייש צהריים", "מאייש כונן לילה", "מאייש בוקר"]);
});

test("a shift is written without its post's name under the post", () => {
  assert.equal(shortName("מאייש", "מאייש כונן לילה"), "כונן לילה");
  assert.equal(shortName("שמירה", "שמירה"), "שמירה");
});
