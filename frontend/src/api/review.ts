import type { Evidence } from "./retrieval";
export const labels = {
  summary: "核心摘要",
  background: "研究背景和问题",
  methods: "方法流程",
  experiments: "实验设计",
  results: "主要结果",
  contributions: "贡献",
  limitations: "局限",
  questions: "值得复核的问题",
  gaps: "证据缺口",
};
export type Section = keyof typeof labels;
export interface Claim {
  text: string;
  kind: "author" | "inference";
  refs: number[];
}
export interface Row {
  dataset: string;
  setting: string;
  method: string;
  metric: string;
  value: string;
  unit: string;
  refs: number[];
  pending: boolean;
  note?: string;
}
export type Report = Record<Exclude<Section, "questions" | "gaps" | "results">, Claim[]> & {
  version: 1;
  results: Row[];
  questions: string[];
  gaps: string[];
};
export interface Paper {
  id: number;
  title: string;
  year?: number;
  authors?: string;
  venue?: string;
  doi?: string;
  pages: number;
}
export interface Entry {
  id: number;
  paper_id: number;
  state: string;
  created: string;
  error: string | null;
  model: string | null;
  revision: number;
}
export interface Index {
  paper: Paper;
  items: Entry[];
  more: boolean;
}
export interface Branch {
  id: string;
  parent: string | null;
  title: string;
  note: string;
  refs: number[];
  origin: "manual" | "report" | "outline" | "group";
  edited: boolean;
  folded: boolean;
}
export interface RefInfo {
  page: number;
  group: string;
  cost: number;
}
interface Coverage {
  mode: string;
  budget: number;
  output: number;
  groups: string[];
  chunks: number;
  pages: number;
}
export interface Version extends Entry {
  refs: RefInfo[];
  coverage: Coverage;
  report: Report | null;
  tree: Branch[];
  initial: Branch[];
  stale: boolean;
}
export interface Preview {
  id: number;
  ticket: string;
  items: Evidence[];
  refs: RefInfo[];
  coverage: Coverage;
  configured: boolean;
  model: string;
}
export const states: Record<string, string> = {
  completed: "精读报告",
  outline: "本地章节提纲",
  failed: "生成失败",
  truncated: "输出截断",
  stopped: "已停止",
  running: "生成中",
};
