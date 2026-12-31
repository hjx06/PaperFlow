import type { Branch, Version, Report, Section } from "../../api/review";
export const copy = (tree: Branch[]): Branch[] => JSON.parse(JSON.stringify(tree));
export function descendants(tree: Branch[], id: string): string[] {
  return [id, ...tree.filter((n) => n.parent === id).flatMap((n) => descendants(tree, n.id))];
}
export function change(tree: Branch[], id: string, action: string, value = "") {
  const out = copy(tree),
    n = out.find((x) => x.id === id)!;
  const family = descendants(out, id);
  if (action === "add") {
    if (out.length >= 240) throw Error("最多 240 个节点");
    n.folded = false;
    out.push({
      id: value,
      parent: id,
      title: "我的补充",
      note: "",
      origin: "manual",
      refs: [],
      folded: false,
      edited: false,
    });
  } else if (action === "fold") n.folded = !n.folded;
  else if (id !== "root") {
    if (action === "delete") return out.filter((x) => !family.includes(x.id));
    if (action === "move") {
      const parent = out.find((x) => x.id === value);
      if (!parent || family.includes(value)) throw Error("无法移入自身或后代");
      n.parent = value;
      parent.folded = false;
      out.splice(out.indexOf(n), 1);
      out.push(n);
    }
    if (action === "up" || action === "down") {
      const peers = out.filter((x) => x.parent === n.parent);
      const other = peers[peers.indexOf(n) + (action === "up" ? -1 : 1)];
      if (other) {
        const a = out.indexOf(n),
          b = out.indexOf(other);
        out[a] = other;
        out[b] = n;
      }
    }
  }
  for (const x of out) {
    let at = x,
      level = 0;
    while (at.parent) {
      at = out.find((y) => y.id === at.parent)!;
      if (++level > 8) throw Error("最多 8 层子节点");
    }
  }
  return out;
}
export function checkpoint(stack: Branch[][], tree: Branch[]) {
  stack.push(copy(tree));
  if (stack.length > 60) stack.shift();
}
export function rewind(stack: Branch[][], other: Branch[][], tree: Branch[]) {
  if (!stack.length) return tree;
  checkpoint(other, tree);
  return stack.pop()!;
}
export function citation(v: Version, refs: number[]) {
  return refs
    .map((i) => "[" + i + "] " + (v.stale ? "来源失效" : "第 " + v.refs[i - 1].page + " 页"))
    .join("  ");
}
export function mark(n: Branch) {
  return n.origin === "manual"
    ? "我的补充"
    : n.edited
      ? "已编辑，需复核"
      : n.origin === "outline"
        ? "本地章节提纲"
        : "";
}
function wrap(s: string) {
  const lines: string[] = [];
  let line = "",
    width = 0;
  for (const c of s) {
    const w = c.charCodeAt(0) > 127 ? 16 : 10;
    if (width + w > 220 || c === "\n") {
      lines.push(line);
      line = "";
      width = 0;
    }
    if (c !== "\n") {
      line += c;
      width += w;
    }
  }
  if (line) lines.push(line);
  return lines;
}
export function layout(tree: Branch[], v: Version, full = false) {
  const nodes: {
    n: Branch;
    x: number;
    y: number;
    h: number;
    depth: number;
    lines: string[];
    has: boolean;
  }[] = [];
  let width = 0,
    cursor = 30;
  function place(n: Branch, depth: number) {
    const children = tree.filter((c) => c.parent === n.id),
      start = cursor;
    const lines = wrap(
      full ? [n.title, mark(n), n.note, citation(v, n.refs)].filter(Boolean).join("\n") : n.title,
    );
    if (!full && lines.length > 3) lines.splice(2, Infinity, lines[2].slice(0, -1) + "…");
    const h = lines.length * 22 + 26;
    const entry = { n, x: 24 + depth * 302, y: start, h, depth, lines, has: !!children.length };
    nodes.push(entry);
    if (full || !n.folded) for (const child of children) place(child, depth + 1);
    const span = Math.max(cursor - start, h + 20);
    const shift = (span - (cursor - start)) / 2;
    if (shift > 0)
      for (const e of nodes) if (e !== entry && e.y >= start && e.depth > depth) e.y += shift;
    entry.y = start + (span - h - 20) / 2;
    cursor = start + span;
    width = Math.max(width, entry.x + 285);
  }
  place(
    tree.find((n) => n.id === "root")!,
    0,
  );
  const paths = nodes
    .filter((e) => e.n.parent)
    .map((e) => {
      const p = nodes.find((x) => x.n.id === e.n.parent)!;
      const a = p.y + p.h / 2,
        b = e.y + e.h / 2;
      return (
        "M" +
        (p.x + 252) +
        " " +
        a +
        " C" +
        (p.x + 280) +
        " " +
        a +
        " " +
        (e.x - 30) +
        " " +
        b +
        " " +
        e.x +
        " " +
        b
      );
    });
  return { nodes, paths, width, height: cursor + 20 };
}
function xml(s: string) {
  return s.replace(/[&<>"']/g, (c) => "&#" + c.charCodeAt(0) + ";").replace(/\p{Cc}/gu, " ");
}
export function svg(tree: Branch[], v: Version) {
  const l = layout(tree, v, true);
  return (
    '<svg xmlns="http://www.w3.org/2000/svg" width="' +
    l.width +
    '" height="' +
    l.height +
    '" viewBox="0 0 ' +
    l.width +
    " " +
    l.height +
    '"><rect width="100%" height="100%" fill="#faf9f6"/><g font-family="Microsoft YaHei, sans-serif" font-size="14"><text x="20" y="20">' +
    (v.report ? "论文精读" : "本地章节提纲") +
    " · 完整导图</text>" +
    l.paths.map((d) => '<path d="' + d + '" stroke="#947247" fill="none"/>').join("") +
    l.nodes
      .map(
        (e) =>
          '<g transform="translate(' +
          e.x +
          " " +
          e.y +
          ')"><rect width="252" height="' +
          e.h +
          '" fill="white" stroke="#b19b76" rx="5"/>' +
          e.lines
            .map((s, i) => '<text x="12" y="' + (27 + i * 22) + '">' + xml(s) + "</text>")
            .join("") +
          "</g>",
      )
      .join("") +
    "</g></svg>"
  );
}
function plain(s: string) {
  return s.replace(/\s+/g, " ").replace(/[\\<>[\]()*_#!|&~`:]/g, "\\$&");
}
export function outline(tree: Branch[], v: Version) {
  return (
    "# " +
    (v.report ? "论文精读" : "本地章节提纲") +
    "\n\n" +
    layout(tree, v, true)
      .nodes.map(
        ({ n, depth }) =>
          "  ".repeat(depth) +
          "- " +
          plain([n.title, mark(n), n.note].filter(Boolean).join(" · ")) +
          " " +
          citation(v, n.refs),
      )
      .join("\n")
  );
}
export function sections(report: Report, labels: Record<Section, string>) {
  return (Object.keys(labels) as Section[]).map((key) => ({
    key,
    name: labels[key],
    rows: report[key].map((r, i) => ({
      id: key + "-" + i,
      text:
        typeof r === "string"
          ? r
          : "text" in r
            ? r.text
            : [
                r.dataset,
                r.setting,
                r.method,
                r.metric,
                r.value,
                r.unit,
                r.pending ? "待核实" : "原文含对应字段",
              ].join(" · "),
      kind:
        typeof r === "object" && "kind" in r ? (r.kind === "author" ? "作者陈述" : "模型归纳") : "",
      refs: typeof r === "string" ? [] : r.refs,
    })),
  }));
}
export function markdown(v: Version, title: string, labels: Record<Section, string>) {
  return (
    "# " +
    plain(title) +
    "\n\n" +
    sections(v.report!, labels)
      .map(
        (s) =>
          "## " +
          s.name +
          "\n\n" +
          (s.rows
            .map((r) => "- " + plain(r.kind + " " + r.text) + " " + citation(v, r.refs))
            .join("\n") || "所选证据未覆盖"),
      )
      .join("\n\n")
  );
}
export function download(name: string, blob: Blob) {
  const url = URL.createObjectURL(blob),
    a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}
export async function exportTree(tree: Branch[], v: Version, format: string) {
  const name = "PaperFlow-" + v.id;
  if (format === "md")
    return download(
      name + ".md",
      new Blob([outline(tree, v)], { type: "text/markdown;charset=utf-8" }),
    );
  const blob = new Blob([svg(tree, v)], { type: "image/svg+xml;charset=utf-8" });
  if (format === "svg") return download(name + ".svg", blob);
  const img = new Image(),
    url = URL.createObjectURL(blob);
  try {
    img.src = url;
    await img.decode();
    const canvas = document.createElement("canvas"),
      ratio = Math.min(
        2,
        16000 / img.height,
        16000 / img.width,
        Math.sqrt(32000000 / (img.width * img.height)),
      );
    canvas.width = Math.ceil(img.width * ratio);
    canvas.height = Math.ceil(img.height * ratio);
    canvas.getContext("2d")!.drawImage(img, 0, 0, canvas.width, canvas.height);
    const png = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve));
    if (!png) throw Error("图片过大，请使用 SVG");
    download(name + ".png", png);
  } finally {
    URL.revokeObjectURL(url);
  }
}
