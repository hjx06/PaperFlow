import { request } from "./http";
import type { Location, Rect } from "./reader";
export interface Evidence {
  paper_id: number;
  chunk_id: string;
  version: number;
  title: string;
  section?: string;
  page: number;
  text: string;
  boxes: Rect[];
  channels: string[];
  citation: number;
}
export const locationOf = (e: Evidence): Location => ({
  page: e.page,
  rects: e.boxes,
  quote: e.text,
});
export const source = (id: number, key: string, signal: AbortSignal) =>
  request<Evidence>({ url: "/papers/" + id + "/evidence/" + encodeURIComponent(key), signal });
export const modes = { hybrid: "混合检索", vector: "语义检索", bm25: "关键词" };
export type Mode = keyof typeof modes;
export interface Results {
  items: Evidence[];
  elapsed_ms: number;
  mode: Mode;
  indexed: number;
  total: number;
  notice: string;
}
export interface Catalog {
  model: boolean;
  loaded: boolean;
  vectors: boolean;
  modes: Mode[];
  papers: { id: number; title: string; status: string | null; folder: number | null }[];
}
export const labels = {
  none: "未建索引",
  queued: "等待中",
  parsing: "解析页面",
  splitting: "文本分块",
  loading: "加载模型",
  encoding: "向量化",
  verifying: "校验中",
  ready: "混合就绪",
  keyword: "仅关键词",
  empty: "无文字",
  failed: "失败",
  cancelled: "已取消",
  stale: "需重建",
};
export interface Job {
  paper_id: number;
  id: number | null;
  status: keyof typeof labels;
  done: number;
  total: number;
  chunks: number;
  skipped: number;
  error?: string;
  active?: string;
}
export const running = (j: Job) =>
  ["queued", "parsing", "splitting", "loading", "encoding", "verifying"].includes(j.status);
