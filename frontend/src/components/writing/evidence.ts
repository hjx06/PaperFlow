import type { Doc, Source, Sources, Para } from "../../api/writing";
export function lengthOf(t: string, language: string) {
  return language === "English"
    ? (t.match(/[A-Za-z0-9]+(?:['’-][A-Za-z0-9]+)*/g) || []).length
    : Array.from(t.replace(/\s/g, "")).length;
}
export function extract(s: Source) {
  const text = s.text
    .normalize("NFKC")
    .replace(/([a-z])-\s*\n(?=[a-z])/g, "$1")
    .replace(/\s+/g, " ")
    .trim();
  const sentences = text.split(/(?<=[.?!。；;])\s+(?=[A-Z])|(?<=。)/u);
  const hit = (r: RegExp) => sentences.find((t) => r.test(t)) || "";
  const method = hit(/encod|train|propos|framework|model|approach|method|模型|方法|采用|训练/i);
  const conditions = hit(
    /dataset|compared|baseline|test set|training set|development set|versus|against|实验|基线|测试集/i,
  );
  const finding = hit(/improv|obtain|outperform|increase|decreas|achiev|result|%|提升|结果|降低/i);
  const limit = hit(
    /limitation|drawback|however|although|unclear|expensive|weakness|局限|不足|然而/i,
  );
  const denominator = hit(/fraction of|proportion of|percentage of|divided by|占.*比|分母/i);
  const metric = hit(/accuracy|exact match|precision|recall|f1|命中率|准确率|匹配率/i);
  const split = text.match(
    /(?:test|train(?:ing)?|dev(?:elopment)?) (?:set|split|data)|测试集|开发集|训练集/gi,
  );
  const values = [
    ...new Set(
      text.match(/(?:[−+-]?\d+(?:\.\d+)?)(?:\s?(?:%|％|ms|seconds?|百分点|倍|GB|MB))?/g) || [],
    ),
  ];
  const theme =
    denominator || metric
      ? "评价口径"
      : conditions || finding
        ? "实验条件与结果"
        : method
          ? "方法与机制"
          : limit
            ? "局限与边界"
            : "研究背景";
  return {
    theme,
    method,
    conditions,
    finding,
    limit,
    denominator,
    metric,
    split: split?.join("、"),
    values: values.join(" · "),
  };
}
export function matrix(doc: Doc, src: Sources) {
  const seen = new Map<string, { s: Source; keys: string[]; fields: ReturnType<typeof extract> }>();
  for (const k of doc.refs) {
    const s = src[k];
    if (!s) continue;
    const id = JSON.stringify([s.paper_id, s.page, s.chunk_id || [s.text, s.boxes]]);
    const row = seen.get(id);
    if (row) row.keys.push(k);
    else seen.set(id, { s, keys: [k], fields: extract(s) });
  }
  return [...seen.values()].sort(
    (a, b) => a.fields.theme.localeCompare(b.fields.theme, "zh") || a.s.paper_id - b.s.paper_id,
  );
}
export function inspect(doc: Doc, src: Sources) {
  const issues: { label: string; reason: string; tip: string; id: string; refs: string[] }[] = [];
  const seen = new Map<string, string>();
  const cited = new Set<number>();
  let joint = false;
  doc.sections.forEach((s, i) => {
    const warn = (reason: string, tip: string, p?: Para, j = 0) =>
      issues.push({
        label: p ? i + 1 + "." + (j + 1) : "第 " + (i + 1) + " 节",
        reason,
        tip,
        id: p ? "para-" + p.id : "chapter-" + s.id,
        refs: p?.refs || [],
      });
    if (i && s.title.trim() === doc.sections[i - 1].title.trim())
      warn("相邻章节同名", "合并重复内容或改写本节问题");
    if (!s.paragraphs.some((p) => p.text.trim() && p.kind !== "待考证"))
      warn("本节还没有正文", "分配能回答本节问题的材料");
    s.paragraphs.forEach((p, j) => {
      const t = p.text.trim(),
        norm = t.replace(/\s/g, "");
      const add = (a: string, b: string) => warn(a, b, p, j);
      const evidence = p.refs
        .map((k) => src[k]?.text || "")
        .join(" ")
        .replace(/-\s*\n/g, "");
      if (
        /fraction of questions/i.test(evidence) &&
        /percentage of[^.]*passages/is.test(evidence) &&
        !/按问题|仍是问题|问题总数/.test(t)
      )
        add("统计对象需要核对", "同时查看正式定义和表注，核对每题的命中条件及分母。");
      if (
        /表\s*\d|Table\s*\d/i.test(evidence) &&
        /\d/.test(t) &&
        t
          .split(/[。！？；;\n]|(?<!\d)\.\s/)
          .some(
            (sentence) =>
              /训练数据|联合训练|组合训练|共同条件/.test(sentence) &&
              !/不能|无法|未说明|未给出|不可|不应|并非|并未|尚无依据/.test(sentence),
          )
      )
        add(
          "训练条件可能跨表误用",
          "核对论文、表号、方法、数据集、划分和基线。训练方式必须出自对应实验行。",
        );
      if (/未来|建议|有望/.test(t) && !p.refs.length)
        add("展望缺乏依据", "指出支持该建议的证据和能推翻解释的观察。");
      if (p.kind === "待考证") add("摘录未覆盖", t);
      if (norm && seen.has(norm)) add("与 " + seen.get(norm) + " 段重复", "合并证据并删除重复判断");
      const nums = t.match(/\d+(?:\.\d+)?[%％]/g);
      if (nums && nums.length >= 2) {
        const sig = "数值" + nums.sort().join("/");
        if (seen.has(sig))
          add(
            "实验值重复出现",
            "与 " + seen.get(sig) + " 对照，合并重复定义，保留限制、反例和关键数字",
          );
        seen.set(sig, i + 1 + "." + (j + 1));
      }
      if (norm) seen.set(norm, i + 1 + "." + (j + 1));
      const papers = new Set(
        p.refs.filter((k) => doc.refs.includes(k) && src[k]).map((k) => src[k].paper_id),
      );
      papers.forEach((id) => cited.add(id));
      if (papers.size > 1) joint = true;
      if (p.refs.some((k) => !doc.refs.includes(k) || !src[k]) || /\[\d+\]/.test(t))
        add("引用失效或未绑定", "删除手写编号，用有效原文重新关联");
      if (!p.refs.length && p.kind !== "待考证" && t)
        add("缺少原文", "个人观点可保留，事实需补充原文");
      if (
        (p.kind === "综合推断" || /两篇|两项研究|两项工作|跨文献|both papers/i.test(t)) &&
        papers.size < 2
      )
        add("跨文献证据不足", "至少关联两篇不同研究，或缩小结论范围");
      if (/\d|%|％|百分点|显著|优于/.test(t))
        add("数值和可比性待核实", "核对单位、组别、基线与数据划分，逐题交集不能从汇总比例推出");
      if (
        /含答案.*段落.*(?:比|占)|以段落数为分母|候选.*正确.*比例|转化率|条件答对率|命中率|命中比例|评价对象是段落|段落而非问题/.test(
          t,
        )
      )
        add("分母与统计对象", "优先查正文定义，分清问题数、候选数与最终答案");
      if (
        /(?:预训练|前人|既有|已有|先前|ICT).*(?:局限|成本|缺陷|开销|代价)|(?:局限|成本).*ICT/i.test(
          t,
        )
      )
        add("核实归属", "核对原文主语，区分当前方法与被引用的工作");
      if (/证明.{0,16}(仅|只)|唯一原因|完全归因/.test(t))
        add("可能过度归因", "列出同时变化的因素和排除其他解释所需的对照");
    });
  });
  const length = doc.sections.reduce(
    (n, s) =>
      n +
      s.paragraphs.reduce(
        (v, p) => v + (p.kind === "待考证" ? 0 : lengthOf(p.text, doc.language)),
        0,
      ),
    0,
  );
  if (length && Math.abs(length - doc.target) > doc.target * 0.15)
    issues.push({
      label: "篇幅",
      reason: "正文偏离目标超过 15%",
      tip: "检查章节分配和重复论述，不要为凑字数添加无依据内容。",
      id: "chapter-" + doc.sections[0].id,
      refs: [],
    });
  if (
    doc.multi &&
    (!joint ||
      new Set(doc.refs.filter((k) => src[k]).map((k) => src[k].paper_id)).size > cited.size)
  )
    issues.push({
      label: "全篇",
      reason: "跨篇对读不足",
      tip: "检查未引论文，围绕同一问题组织联合证据",
      id: "chapter-" + doc.sections[0].id,
      refs: doc.refs,
    });
  return issues;
}

export function groupPages(keys: string[], src: Sources) {
  const groups = new Map<string, { k: string; keys: string[] }>();
  for (const k of keys) {
    const a = src[k],
      id = a ? a.paper_id + "/" + a.page : k;
    const row = groups.get(id);
    if (row) row.keys.push(k);
    else groups.set(id, { k, keys: [k] });
  }
  return [...groups.values()];
}
export function budgets(doc: Doc, notes: { id: number; refs: string[] }[]) {
  const weights = doc.sections.map((s) =>
    s.target
      ? 0
      : 2 +
        Number(!!s.task) +
        Math.min(
          4,
          new Set(
            [
              ...notes.filter((n) => s.notes.includes(n.id)).flatMap((n) => n.refs),
              ...s.paragraphs.flatMap((p) => p.refs),
            ].filter((k) => doc.refs.includes(k)),
          ).size,
        ),
  );
  let free = doc.target - doc.sections.reduce((a, s) => a + (s.target || 0), 0),
    total = weights.reduce((a, b) => a + b, 0);
  return doc.sections.map((s, i) => {
    const target = s.target || Math.max(1, Math.round((free * weights[i]) / total));
    if (!s.target) {
      free -= target;
      total -= weights[i];
    }
    return {
      target,
      actual: s.paragraphs
        .filter((p) => p.kind !== "待考证")
        .reduce((n, p) => n + lengthOf(p.text, doc.language), 0),
    };
  });
}
