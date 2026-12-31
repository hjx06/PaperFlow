import test from "node:test";
import assert from "node:assert/strict";
import {
  move,
  source,
  difference,
  raw,
  csvField,
  delta,
  output,
} from "../src/components/comparison/format.ts";
import { labels } from "../src/api/comparison.ts";

const pair = {
  left: "A1",
  right: "B1",
  state: "条件一致",
  reason: "同一协议",
  delta: "3.10",
  reverse: "-3.10",
  unit: "百分点",
};
const columns = ["A", "B"].map((letter, i) => ({
  letter,
  title: "研究,试验|样本",
  review_id: i + 5,
  version: 2,
  gaps: [],
  cells: { methods: [{ text: "同一方法", kind: "作者陈述", refs: [letter + "1"] }] },
  sources: { [letter + "1"]: { page: i + 2 } },
  rows: [
    {
      id: letter + "1",
      refs: [letter + "1"],
      method: "M",
      metric: "Macro-F1",
      dataset: "S",
      setting: "test",
      value: i ? "87.10" : "84",
      unit: "%",
    },
  ],
}));
const data = {
  title: "两篇|对比",
  question: "A < B?",
  id: 3,
  dimensions: ["methods"],
  columns,
  pairs: [pair],
  analysis: [],
};
test("排序不改变原始编号", () => {
  const other = move(columns, 1, 0);
  assert.equal(other[0].letter, "B");
  assert.equal(source(other, "A1").page, 2);
  assert.equal(source(columns, "B1").page, 3);
  assert.equal(source([{ ...columns[0], stale: true }], "A1"), undefined);
});
test("按文本与缺失筛选", () => {
  assert.equal(difference(columns, "methods"), false);
  assert.equal(difference([columns[0], { cells: {} }], "methods"), true);
});
test("基准切换保留十进制精度与单位", () => {
  assert.equal(delta(pair, "A"), "B1 − A1 = 3.10 百分点");
  assert.match(delta(pair, "B"), /-3.10 百分点/);
  assert.equal(delta({ ...pair, state: "待核实" }, "A"), "不可计算");
  assert.equal(raw({ value: "87%", unit: "%" }), "87%");
  assert.equal(raw({ value: "0.89", unit: "" }), "0.89");
});
test("CSV 防公式和转义", () => {
  assert.equal(csvField('a,"中"\nx'), '"a,""中""\nx"');
  for (const s of ["  =cmd", "+SUM(1)", "@test", "-cmd", "\t=1"])
    assert.ok(csvField(s).startsWith("\"'"));
  assert.equal(csvField("-1.20"), '"-1.20"');
  const s = output(data, "B", labels, true);
  assert.ok(s.startsWith("\uFEFF"));
  assert.match(s, /\[A1\] p.2/);
  assert.match(s, /-3.10 百分点/);
});
test("Markdown 图例与失效来源", () => {
  const s = output(data, "A", labels, false);
  assert.ok(s.includes("两篇\\|对比"));
  assert.match(s, /V5/);
  assert.match(s, /同一协议/);
  const stale = output(
    { ...data, pairs: [], columns: [{ ...columns[0], rows: [], stale: true }] },
    "A",
    labels,
    false,
  );
  assert.match(stale, /来源已失效/);
  assert.doesNotMatch(stale, /同一方法/);
});
