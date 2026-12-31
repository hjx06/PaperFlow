import type { Mode, Evidence } from "./retrieval";
export interface Scope {
  ids?: number[];
  folder?: number;
}
export interface Session {
  id: number;
  title: string;
  scope: Scope;
  mode: Mode;
}
export interface Source extends Evidence {
  invalid?: boolean;
}
export interface Turn {
  id: number;
  role: "user" | "assistant";
  status: string;
  content: string;
  warning?: string;
  ticket?: string;
  sources: Source[];
  context: {
    history: string;
    scope: Scope;
    mode: Mode;
    indexed: number;
    total: number;
    found: number[];
    order: number[];
    notice: string;
    ms: number;
    question?: string;
  };
}
export interface History {
  session: Session;
  items: Turn[];
  configured: boolean;
}
export function fragments(m: Turn) {
  return m.content
    .split(/(\[[1-9]\d*\])/g)
    .map((text) => ({
      text,
      source: /^\[[1-9]\d*\]$/.test(text)
        ? m.sources.find((e) => "[" + e.citation + "]" === text)
        : undefined,
    }));
}
