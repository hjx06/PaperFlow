import { ref, watch, shallowRef, type ShallowRef } from "vue";
import type { PDFDocumentProxy } from "pdfjs-dist";
export interface Hit {
  page: number;
  start: number;
  end: number;
}
// 按 UTF-16 偏移映射回 TextLayer 的文本节点，保留跨行、同句多次出现的位置。
function normalize(raw: string, sensitive: boolean) {
  let text = "";
  const offsets: number[] = [];
  for (let i = 0; i < raw.length; i++) {
    if (/\s/u.test(raw[i])) continue;
    const value = sensitive ? raw[i] : raw[i].toLowerCase();
    text += value;
    for (let j = 0; j < value.length; j++) offsets.push(i);
  }
  return { text, offsets };
}
export function useFind(doc: ShallowRef<PDFDocumentProxy | undefined>, jump: (n: number) => void) {
  const query = ref(""),
    sensitive = ref(false),
    hits = shallowRef<Hit[]>([]),
    active = ref(0),
    status = ref("");
  const cache = new Map<number, string>();
  function step(by: number) {
    if (!hits.value.length) return;
    active.value = (active.value + by + hits.value.length) % hits.value.length;
    jump(hits.value[active.value].page);
  }
  watch([query, sensitive, doc], ([raw, match, pdf], _, cleanup) => {
    let stopped = false;
    hits.value = [];
    active.value = 0;
    status.value = "";
    const needle = normalize(raw, match).text;
    if (!needle || !pdf) return;
    const timer = setTimeout(async () => {
      const found: Hit[] = [];
      try {
        for (let page = 1; page <= pdf.numPages; page++) {
          if (stopped) return;
          status.value = "检索 " + page + " / " + pdf.numPages;
          let content = cache.get(page);
          if (content === undefined) {
            const source = await (await pdf.getPage(page)).getTextContent();
            if (stopped) return;
            content = source.items.map((x) => ("str" in x ? x.str : "")).join("");
            cache.set(page, content);
          }
          const { text, offsets } = normalize(content, match);
          let pos = text.indexOf(needle);
          while (pos >= 0) {
            found.push({ page, start: offsets[pos], end: offsets[pos + needle.length - 1] + 1 });
            pos = text.indexOf(needle, pos + needle.length);
          }
          if (page % 6 === 0) await new Promise((resolve) => setTimeout(resolve, 0));
        }
        if (stopped) return;
        hits.value = found;
        status.value = found.length ? "" : "无结果";
        step(0);
      } catch {
        if (!stopped) status.value = "检索失败，请重新输入";
      }
    }, 200);
    cleanup(() => {
      stopped = true;
      clearTimeout(timer);
    });
  });
  return { query, sensitive, hits, active, status, step };
}
