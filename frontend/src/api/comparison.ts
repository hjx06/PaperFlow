import type { Job } from "./retrieval";
export const labels = {
  problem: "研究问题",
  object: "研究对象",
  methods: "核心方法",
  experiments: "实验数据",
  metrics: "评价指标",
  results: "主要结果",
  contributions: "贡献",
  limitations: "局限",
};
export type Dim = keyof typeof labels;
export const dims = Object.keys(labels) as Dim[];
export const states: Record<string, string> = {
  local: "已整理文献，尚未生成综合分析",
  running: "正在分析",
  completed: "已发布分析",
  stopped: "已停止",
  failed: "生成失败",
  truncated: "输出截断",
};
export interface Book {
  id: number;
  title: string;
  authors: string | null;
  year: number | null;
  folder: string | null;
  status: Job["status"];
  version: number | null;
  reviews: number[];
}
export interface Pick {
  paper_id: number;
  review_id: number | null;
}
export interface Plan {
  members: Pick[];
  question: string;
  dimensions: Dim[];
}
export interface Summary {
  id: number;
  title: string;
  size: number;
  state: string;
  updated: string;
}
export interface Cell {
  text: string;
  kind: string;
  refs: string[];
}
export interface Row {
  id: string;
  dataset: string;
  method: string;
  metric: string;
  setting: string;
  value: string;
  unit: string;
  number: string;
  normalized_unit: string;
  note?: string;
  pending: boolean;
  refs: string[];
  field_refs?: Record<string, string[]>;
  edition?: string;
  task?: string;
  protocol?: string;
  split?: string;
  definition?: string;
  average?: string;
  statistic?: string;
  direction?: string;
}
export interface Column {
  letter: string;
  paper_id: number | null;
  review_id: number | null;
  title: string;
  authors?: string;
  year?: number;
  version: number | null;
  mode?: string;
  stale: boolean;
  cells: Partial<Record<Dim, Cell[]>>;
  rows: Row[];
  gaps: string[];
  sources: Record<string, { text: string; page: number; group: string }>;
}
export interface Pair {
  left: string;
  right: string;
  state: string;
  reason: string;
  delta?: string;
  reverse?: string;
  unit?: string;
}
export interface Finding {
  kind: string;
  dimension?: Dim;
  question?: string;
  parts: { member: string; text: string; refs: string[] }[];
}
export interface Detail extends Summary {
  dimensions: Dim[];
  question: string;
  columns: Column[];
  pairs: Pair[];
  analysis: Finding[];
  configured: boolean;
}
export interface Offer {
  ticket: string;
  question: string;
  dimensions: Dim[];
  papers: { member: string; title: string; sources: Record<string, string> }[];
  model: string;
  budget: number;
  output: number;
}
