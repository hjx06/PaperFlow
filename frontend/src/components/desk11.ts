export const stages = {
  none: "未建库",
  busy: "建库中",
  keyword: "仅关键词",
  ready: "混合就绪",
  failed: "需重试",
  retry: "重建未完成 · 旧版可查",
};
export type Counts = Partial<Record<keyof typeof stages, number>>;
export const states = {
  running: "进行中",
  completed: "已完成",
  failed: "失败",
  truncated: "截断",
  stopped: "已停止",
};
export function range(n: number, date = new Date()) {
  const end = date.toISOString().slice(0, 10);
  const start = new Date(date.getTime() - (n - 1) * 86400000).toISOString().slice(0, 10);
  return { start, end };
}
export const apiParams = (params: Record<string, string>) =>
  Object.fromEntries(Object.entries(params).filter(([, v]) => v.trim()));
