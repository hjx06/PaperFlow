import test from "node:test";
import assert from "node:assert/strict";
import {
  order,
  paragraph,
  changed,
  tags,
  section,
  risk,
  moveBy,
} from "../src/components/writing/structure.ts";
import { phrase, output } from "../src/components/comparison/format.ts";
test("顺序编码、重排、失效和去重", () => {
  const src = { a: { paper_id: 7 }, b: { paper_id: 8 }, c: { paper_id: 7 } };
  const doc = { sections: [section("方法")] };
  const arr = doc.sections[0].paragraphs;
  arr.push(paragraph("甲", ["a", "c"]), paragraph("乙", ["b", "bad"]));
  assert.deepEqual(order(doc, src), [src.a, src.b]);
  moveBy(arr, 1, -1);
  assert.deepEqual(order(doc, src), [src.b, src.a]);
  arr[0].refs = [];
  assert.deepEqual(order(doc, src), [src.a]);
});
test("手动修订、解除和标签", () => {
  const p = paragraph("实验", ["a"]);
  p.status = "经人工核对";
  p.text = "修改";
  changed(p);
  assert.match(p.status, /需复核/);
  p.refs = [];
  changed(p);
  assert.equal(p.status, "个人观点");
  assert.deepEqual(tags("方法,实验， 方法、 "), ["方法", "实验"]);
});
test("定义归属和数值风险", () => {
  assert.ok(risk("含答案段落占全部段落"));
  assert.ok(risk("ICT 预训练成本属于 DPR 的局限"));
  assert.ok(risk("84%"));
  assert.equal(risk("按问题计数"), "");
});
test("条件与差值用语", () => {
  const p = {
    left: "A2",
    right: "B2",
    delta: "3",
    reverse: "-3",
    unit: "百分点",
    state: "条件一致",
  };
  assert.equal(phrase(p, "A"), "B 比 A 高 3 个百分点");
  assert.equal(phrase(p, "B"), "A 比 B 低 3 个百分点");
  assert.match(phrase({ ...p, delta: "0.00" }, "A"), /相同/);
  assert.match(phrase({ ...p, state: "待核实" }, "A"), /尚未核实/);
  assert.match(phrase({ ...p, state: "信息不足" }, "A"), /无法比较/);
  assert.match(phrase(p, "D"), /请选择本组基准/);
});
test("草稿特殊字符和失效导出", () => {
  const data = {
    title: "*中文|",
    id: 1,
    question: "<test>",
    columns: [{ letter: "A", title: "@题名", rows: [], stale: true }],
    pairs: [],
    analysis: [],
  };
  assert.match(output(data, "A", {}, false), /来源已失效/);
  assert.ok(output(data, "A", {}, true).includes("'@题名"));
});
import { matrix, inspect, lengthOf } from "../src/components/writing/evidence.ts";
test("同块归并、同名论文按编号区分", () => {
  const a = {
    paper_id: 1,
    page: 2,
    chunk_id: "x",
    title: "同题",
    text: "Test set accuracy 65.2%.",
  };
  const rows = matrix({ refs: ["a", "b", "c"] }, { a, b: a, c: { ...a, paper_id: 2 } });
  assert.equal(rows.length, 2);
  assert.equal(rows[0].keys.length, 2);
  assert.equal(rows[0].fields.values, "65.2%");
});
test("定位重复、分母、归属、空节和失效", () => {
  const t = "两篇论文认为 ICT 成本是 DPR 的局限，命中率为 65.2%";
  const a = section("局限"),
    b = section("局限");
  a.paragraphs.push(paragraph(t, ["x", "y"]), paragraph(t, ["bad"]));
  const problems = inspect(
    { sections: [a, b], refs: ["x", "y"] },
    { x: { paper_id: 7 }, y: { paper_id: 7 } },
  );
  for (const r of ["跨文献", "归属", "重复", "分母", "失效", "没有正文", "数值"])
    assert.ok(problems.some((p) => p.reason.includes(r)));
});
test("正文字符与英文词数", () => {
  assert.equal(lengthOf("A well-known test.", "English"), 3);
  assert.equal(lengthOf("范围 甲。", "中文"), 4);
});

test("分母冲突、替代解释和核对提示与篇幅分离", () => {
  const s = section("条件");
  s.paragraphs.push(paragraph("评价对象是段落而非问题。证明只靠上下文。", ["a"]));
  s.paragraphs.push({ ...paragraph("待考证".repeat(100)), kind: "待考证" });
  const issues = inspect(
    { sections: [s], target: 18, refs: ["a"], language: "中文" },
    { a: { paper_id: 3 } },
  );
  assert.ok(issues.some((r) => r.reason.includes("分母")));
  assert.ok(issues.some((r) => r.reason.includes("过度归因")));
  assert.ok(!issues.some((r) => r.label === "篇幅"));
});

import { groupPages } from "../src/components/writing/evidence.ts";
test("同页分组、跨表和定义冲突", () => {
  const a = { paper_id: 1, page: 3, text: "Table 2 percentage of retrieved passages" },
    b = { ...a, text: "fraction of questions" },
    c = { ...a, paper_id: 2 };
  const src = { a, b, c };
  assert.deepEqual(
    groupPages(["a", "b", "c", "z"], src).map((r) => r.keys),
    [["a", "b"], ["c"], ["z"]],
  );
  const s = section("实验");
  s.paragraphs = [paragraph("41.5% 使用组合训练数据", ["a", "b"])];
  const issues = () =>
    inspect({ sections: [s], refs: ["a", "b"] }, src)
      .map((r) => r.reason)
      .join();
  assert.match(issues(), /跨表/);
  assert.match(issues(), /统计对象需要核对/);
  s.paragraphs[0].text = "模型在验证集达到 78%，共同条件为联合训练。两种指标不能相互换算。";
  assert.match(issues(), /跨表/);
  s.paragraphs[0].text = "仍按问题计，不能把组合训练条件套给 41.5%";
  assert.doesNotMatch(issues(), /跨表|统计对象需要核对/);
});
