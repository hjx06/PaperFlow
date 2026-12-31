import type { Column, Detail, Dim, Pair, Row } from "../../api/comparison";
export function move<T>(list: T[], i: number, j: number) {
  const copy = list.slice();
  if (j >= 0 && j < copy.length) copy.splice(j, 0, ...copy.splice(i, 1));
  return copy;
}
export function source(cols: Column[], key: string) {
  const c = cols.find((c) => c.letter === key[0]);
  return c && !c.stale ? c.sources[key] : undefined;
}
export function difference(cols: Column[], d: Dim) {
  return (
    new Set(cols.map((c) => JSON.stringify(c.cells[d]?.map((i) => [i.kind, i.text]) || []))).size >
    1
  );
}
export function delta(pair: Pair, base: string) {
  if (pair.state !== "条件一致") return "不可计算";
  const reverse = pair.right[0] === base;
  if (!reverse && pair.left[0] !== base) return "请选择组内基准";
  return (
    (reverse ? pair.left : pair.right) +
    " − " +
    (reverse ? pair.right : pair.left) +
    " = " +
    (reverse ? pair.reverse : pair.delta) +
    " " +
    pair.unit
  );
}
export function phrase(p: Pair, base: string) {
  if (p.state !== "条件一致") return p.state === "待核实" ? "尚未核实" : "无法比较";
  if (![p.left[0], p.right[0]].includes(base)) return "请选择本组基准";
  const other = base === p.left[0] ? p.right[0] : p.left[0];
  const value = String(base === p.left[0] ? p.delta : p.reverse);
  if (Number(value) === 0) return other + " 与 " + base + " 相同";
  return (
    other +
    " 比 " +
    base +
    (value.startsWith("-") ? " 低 " : " 高 ") +
    value.replace(/^-/, "") +
    (p.unit === "百分点" ? " 个百分点" : " " + p.unit)
  );
}
export function raw(r: Row) {
  return r.value + (r.unit && !r.value.endsWith(r.unit) ? r.unit : "");
}
export function conditions(r: Row) {
  return [
    r.dataset,
    r.edition,
    r.task,
    r.split,
    r.protocol,
    r.setting,
    r.definition,
    r.average,
    r.statistic,
    r.direction,
  ]
    .filter(Boolean)
    .join(" · ");
}
export function csvField(value: string) {
  const s =
    /^[\s\uFEFF]*[=+\-@＝＋－＠]/.test(value) && !/^[-+]?\d+(?:\.\d+)?%?$/.test(value)
      ? "'" + value
      : value;
  return '"' + s.replace(/"/g, '""') + '"';
}
function md(s: string) {
  return s.replace(/[\u0000-\u001f]/g, " ").replace(/[\\<>[\]()*_#!|&~`:]/g, "\\$&");
}
export function output(data: Detail, base: string, labels: Record<Dim, string>, csv: boolean) {
  const lines: string[] = [];
  const rows: string[][] = [
    [
      "成员",
      "论文",
      "精读版本",
      "索引",
      "实验行",
      "方法",
      "条件",
      "指标",
      "原值",
      "原单位",
      "中文说明",
      "来源",
      "核验",
      "对照行",
      "可比性",
      "理由",
      "基准",
      "当前值减基准值",
    ],
  ];
  const cite = (refs: string[]) =>
    refs
      .map(
        (k) =>
          "[" +
          k +
          "] " +
          (source(data.columns, k) ? "p." + source(data.columns, k)!.page : "来源失效"),
      )
      .join(" ");
  lines.push(
    "# " + md(data.title),
    "关注问题 · " + md(data.question),
    "完整版本 V" +
      data.id +
      " · 基准 " +
      base +
      " · 当前值减基准值，百分数差为百分点，差值不代表统计显著性。",
  );
  for (const c of data.columns) {
    const info = [
      c.letter,
      c.title,
      c.review_id ? "V" + c.review_id : "原文候选",
      String(c.version ?? ""),
    ];
    lines.push("## " + info.map(md).join(" · "));
    if (!c.rows.length)
      rows.push([
        ...info,
        ...Array(8).fill(""),
        c.stale ? "来源已失效" : "缺少结构化结果",
        "",
        "",
        "",
        base,
        "",
      ]);
    if (c.stale) {
      lines.push("来源已失效");
      continue;
    }
    for (const d of data.dimensions) {
      lines.push(
        "### " + labels[d],
        c.cells[d]
          ?.map((v) => "- " + v.kind + " · " + md(v.text) + " " + cite(v.refs))
          .join("\n") || "所选证据未覆盖",
      );
    }
    if (c.gaps.length) lines.push("证据缺口 · " + md(c.gaps.join("、")));
    for (const r of c.rows) {
      const items = [
        ...info,
        r.id,
        r.method,
        conditions(r),
        r.metric,
        r.value,
        r.unit,
        r.note || "",
        cite(r.refs),
        r.pending ? "待核实" : "原文字段匹配",
      ];
      lines.push(items.map(md).join(" · "));
      const matches = data.pairs.filter((p) => p.left === r.id || p.right === r.id);
      if (!matches.length) rows.push([...items, "", "信息不足", "缺少对照行", base, ""]);
      for (const p of matches)
        rows.push([
          ...items,
          p.left === r.id ? p.right : p.left,
          p.state,
          p.reason,
          base,
          phrase(p, base) + " · " + delta(p, base),
        ]);
    }
  }
  if (csv) return "\uFEFF" + rows.map((a) => a.map(csvField).join(",")).join("\r\n");
  lines.push(
    "## 实验条件",
    ...data.pairs.map((p) =>
      md([p.left, p.right, p.state, p.reason, phrase(p, base), delta(p, base)].join(" · ")),
    ),
    "## 综合分析",
  );
  if (!data.analysis.length)
    lines.push(data.columns.some((c) => c.stale) ? "综合分析来源失效" : "尚未发布");
  for (const f of data.analysis)
    lines.push(
      "### " + f.kind + " " + (f.dimension ? labels[f.dimension] : ""),
      md(f.question || ""),
      ...f.parts.map((p) => p.member + " · " + md(p.text) + " " + cite(p.refs)),
    );
  return lines.join("\n\n");
}
