import test from "node:test";
import assert from "node:assert/strict";
import { labels } from "../src/api/review.ts";
import {
  change,
  checkpoint,
  rewind,
  sections,
  layout,
  outline,
  svg,
  markdown,
  citation,
} from "../src/components/review/map.ts";
const report = Object.fromEntries(Object.keys(labels).map((key) => [key, []]));
report.summary.push({ text: "数据", kind: "author", refs: [1] });
report.results.push({
  dataset: "Metro",
  setting: "test",
  method: "A",
  metric: "F1",
  value: "87",
  unit: "%",
  pending: true,
  refs: [2],
});
report.questions.push("复核？");
const v = { refs: [{ page: 1 }, { page: 4 }], report, stale: false };
const base = [{ id: "root", parent: null, title: "论文", refs: [], note: "", folded: false }];
const tree = change(change(change(base, "root", "add", "a"), "root", "add", "b"), "a", "add", "c");
test("report ids and references", () => {
  const rows = sections(report, labels).flatMap((s) => s.rows);
  assert.deepEqual(
    rows.map((r) => r.id),
    ["summary-0", "results-0", "questions-0"],
  );
  assert.match(rows[1].text, /待核实/);
  assert.deepEqual(rows[2].refs, []);
  assert.equal(citation(v, [2]), "[2] 第 4 页");
  assert.match(markdown({ ...v, stale: true }, "题名", labels), /来源失效/);
});
test("move order cycle and subtree", () => {
  assert.equal(change(tree, "b", "up")[1].id, "b");
  assert.equal(change(tree, "a", "down")[2].id, "a");
  assert.equal(change(tree, "c", "move", "b").at(-1).parent, "b");
  assert.throws(() => change(tree, "a", "move", "c"));
  assert.deepEqual(
    change(tree, "a", "delete").map((n) => n.id),
    ["root", "b"],
  );
  assert.deepEqual(change(tree, "root", "delete"), tree);
});
test("undo and redo use independent snapshots", () => {
  const past = [],
    future = [];
  checkpoint(past, base);
  const prev = rewind(past, future, tree);
  assert.deepEqual(prev, base);
  assert.deepEqual(rewind(future, past, prev), tree);
});
test("export includes folded nodes and notes", () => {
  const folded = change(tree, "a", "fold");
  Object.assign(folded.at(-1), {
    title: "中文<script>alert(1)</script>",
    note: "[点击](javascript:alert())",
    refs: [2],
  });
  assert.equal(layout(folded, v).nodes.length, 3);
  assert.equal(layout(folded, v, true).nodes.length, 4);
  const image = svg(folded, v);
  assert.match(image, /中文/);
  assert.doesNotMatch(image, /<script|href=/);
  assert.match(outline(folded, v), /我的补充.*第 4 页/);
  assert.doesNotMatch(outline(folded, v), /\]\(javascript:/);
});
test("depth bound", () => {
  let t = base,
    id = "root";
  for (let i = 0; i < 8; i++) {
    t = change(t, id, "add", String(i));
    id = String(i);
  }
  assert.throws(() => change(t, id, "add", "tooDeep"));
});
