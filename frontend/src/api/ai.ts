import { postStream, request } from "./http";
export const actions = { translate: "翻译", explain: "解释", summarize: "概括", ask: "提问" };
export type Action = keyof typeof actions;
export interface Availability {
  configured: boolean;
  model: string | null;
  actions: Action[];
  selection_limit: number;
  question_limit: number;
  per_minute: number;
}
export const aiStatus = () => request<Availability>({ url: "/ai/status" });
interface Input {
  page: number;
  quote: string;
  question?: string;
  target: string;
  action: Action;
  confirmed: true;
}
export async function generate(
  id: number,
  input: Input,
  signal: AbortSignal,
  append: (s: string) => void,
) {
  const response = await postStream("/papers/" + id + "/ai/stream", input, signal);
  return readStream(response, append);
}
export async function readStream(
  response: Response,
  append: (s: string) => void,
  phase?: (stage: string) => void,
) {
  if (!response.body || !response.headers.get("content-type")?.includes("text/event-stream"))
    throw new Error("未收到事件流");
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "",
    tokens: number | null = null;
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) throw new Error("连接中断，回答未完成");
      buffer += value;
      const frames = buffer.split(/\r?\n\r?\n/);
      buffer = frames.pop()!;
      for (const frame of frames) {
        const lines = frame.split(/\r?\n/);
        const name = lines
          .find((l) => l.startsWith("event:"))
          ?.slice(6)
          .trim();
        const raw = lines
          .filter((l) => l.startsWith("data:"))
          .map((l) => l.slice(5))
          .join("\n");
        if (!raw.trim()) continue;
        const event = JSON.parse(raw);
        if (name === "meta") phase?.("生成中");
        if (name === "phase") phase?.(event.stage);
        if (name === "delta") append(event.text);
        if (name === "usage") tokens = event.total_tokens;
        if (name === "error") throw new Error(event.message);
        if (name === "done" && ["completed", "truncated"].includes(event.status))
          return { tokens, truncated: event.status === "truncated" };
      }
    }
  } finally {
    await reader.cancel().catch(() => {});
  }
}
