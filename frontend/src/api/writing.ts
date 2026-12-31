import type { Rect } from "./reader";
import { request, download } from "./http";
import { download as save } from "@/components/review/map";
export interface Source {
  chunk_id?: string;
  key: string;
  kind: string;
  paper_id: number;
  title: string;
  authors?: string;
  venue?: string;
  year?: number;
  doi?: string;
  page: number;
  text: string;
  section?: string;
  context?: string;
  boxes: Rect[];
  code: string;
}
export type Sources = Record<string, Source>;
export interface Note {
  count?: number;
  id: number;
  title: string;
  body: string;
  summary: string;
  refs: string[];
  tags: string[];
  topic: number | null;
  favorite: boolean;
  revision: number;
  edited: boolean;
  deleted: boolean;
  updated: string;
  stale: boolean;
}
export interface Para {
  kind?: string;
  id: string;
  text: string;
  refs: string[];
  status: string;
}
export interface Section {
  task?: string;
  target?: number;
  id: string;
  title: string;
  notes: number[];
  paragraphs: Para[];
}
export interface Info {
  category: string;
  basis: string;
  authors: string;
  year: string;
  volume: string;
  issue: string;
  pages: string;
  venue: string;
  doi: string;
}
export interface Doc {
  strategy?: string;
  bibliography: Record<number, Info>;
  title: string;
  revision: number;
  question: string;
  multi: boolean;
  language: string;
  target: number;
  sections: Section[];
  refs: string[];
  notes: number[];
}
export interface Edition {
  doc: Doc;
  sources: Sources;
  state: string;
  current: number;
  versions: { id: number; label: string; time: string }[];
}
export interface Offer {
  previous?: { id: string; text: string }[];
  items: Source[];
  ticket: string;
  model: string;
  budget: number;
  personal: { body: string; id: number }[];
  outline: { title: string; task: string; target: number; keys: string[] }[];
  target: number;
  strategy: string;
  neighbors: Record<string, string>;
  output: number;
  configured: boolean;
  section: string | null;
}
export const api = <T>(url: string, method = "GET", data?: unknown, signal?: AbortSignal) =>
  request<T>({ url, method, data, signal });
export const query = (ids: number[]) => ids.map((i) => "ids=" + i).join("&");
export const bundle = (ids: number[]) =>
  api<{ notes: Note[]; sources: Sources }>("/notes/bundle?" + query(ids));
export async function file(url: string, fmt: string) {
  save("PaperFlow." + fmt, await download(url + (url.includes("?") ? "&" : "?") + "fmt=" + fmt));
}
export const kinds: Record<string, string> = {
  selection: "阅读选段",
  annotation: "摘录与批注",
  chat: "文献问答",
  comparison: "文献对比",
  review: "单篇精读",
  chunk: "补充原文",
};
