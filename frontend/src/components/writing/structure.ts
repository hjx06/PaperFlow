import type { Doc, Para, Section, Sources } from "../../api/writing";
export const uid = () => crypto.randomUUID().replaceAll("-", "");
export const paragraph = (text = "", refs: string[] = []): Para => ({
  id: uid(),
  text,
  refs,
  status: refs.length ? "待复核" : "个人观点",
});
export const section = (title: string): Section => ({
  id: uid(),
  title,
  paragraphs: [],
  notes: [],
});
export function order(doc: Doc, src: Sources) {
  const ids = [
    ...new Set(
      doc.sections
        .flatMap((s) => s.paragraphs.flatMap((p) => p.refs))
        .map((k) => src[k]?.paper_id)
        .filter(Boolean),
    ),
  ];
  return ids.map((id) => Object.values(src).find((s) => s.paper_id === id)!);
}
export function changed(p: Para) {
  if (p.kind === "待考证" && p.refs.length) p.kind = "";
  p.status = p.refs.length ? "已修改，需复核" : "个人观点";
}
export function moveBy<T>(arr: T[], i: number, n: number) {
  if (i + n >= 0 && i + n < arr.length) arr.splice(i + n, 0, ...arr.splice(i, 1));
}
export function tags(t: string) {
  return [
    ...new Set(
      t
        .split(/[,，、]/)
        .map((x) => x.trim())
        .filter(Boolean),
    ),
  ];
}
export function risk(t: string) {
  return /含(?:有)?答案(?:的)?段落(?:数|占|比例)|段落中包含答案的比例|(?:检索)?段落所占百分比|以段落数为分母|段落总数|评价对象是段落|段落而非问题/.test(
    t,
  )
    ? "请对照正式定义，确认分母是问题数还是段落数。"
    : /ICT/i.test(t) && /成本|局限|不足|开销/.test(t)
      ? "请确认训练成本属于本研究还是引用的前人工作。"
      : /[％%±]|百分点|显著|排名/.test(t)
        ? "数值、条件及评价对象需核对，不能据此排名。"
        : "";
}
