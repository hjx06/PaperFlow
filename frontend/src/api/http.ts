import axios, { type AxiosRequestConfig } from "axios";
import type { Result } from "@/types/api";
const client = axios.create({
  baseURL: import.meta.env.VITE_API_BASE || "/api/v1",
  timeout: 15000,
  withCredentials: true,
});
let tokenProvider: () => string | undefined = () => undefined;
// 注销或切换账号后，旧会话的请求不允许借用新会话令牌重放。
let session = 0;
export function invalidateRequests() {
  session++;
}
let renew: () => Promise<boolean> = async () => false;
export function setTokenProvider(provider: typeof tokenProvider, refresh: typeof renew) {
  tokenProvider = provider;
  renew = refresh;
}
client.interceptors.request.use((config) => {
  Object.assign(config, { session });
  const token = tokenProvider();
  if (token) config.headers.Authorization = "Bearer " + token;
  return config;
});
export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
    public code = 0,
    public payload?: unknown,
  ) {
    super(message);
  }
}
client.interceptors.response.use(
  (response) => response,
  async (error: unknown) => {
    if (axios.isCancel(error)) throw error;
    if (axios.isAxiosError<Result<null>>(error)) {
      const config = error.config as typeof error.config & { retried?: boolean; session?: number };
      const status = error.response?.status || 0;
      // 登录、恢复、退出不递归刷新。迟到的 401 优先使用已轮换的令牌，只重放一次。
      if (
        status === 401 &&
        config &&
        config.session === session &&
        !config.retried &&
        tokenProvider() &&
        !/^\/auth\/(login|register|refresh|logout)$/.test(config.url || "")
      ) {
        config.retried = true;
        if (
          (config.headers.Authorization !== "Bearer " + tokenProvider() || (await renew())) &&
          config.session === session
        )
          return client.request(config);
      }
      const body = error.response?.data;
      const problem: Result<unknown> | undefined =
        body instanceof Blob
          ? await body
              .text()
              .then((text) => JSON.parse(text))
              .catch(() => undefined)
          : body;
      throw new ApiError(
        problem?.message || "服务暂时不可用，请检查网络后重试",
        status,
        problem?.code,
        problem?.data,
      );
    }
    throw error;
  },
);
export async function request<T>(config: AxiosRequestConfig): Promise<T> {
  const { data } = await client.request<Result<T>>(config);
  if (data.code !== 0) throw new Error(data.message);
  return data.data;
}
export function upload<T>(
  url: string,
  data: FormData,
  signal?: AbortSignal,
  onProgress?: (value: number) => void,
) {
  return request<T>({
    url,
    method: "POST",
    data,
    signal,
    timeout: 180000,
    onUploadProgress: (e) => onProgress?.(Math.round((e.progress ?? 0) * 100)),
  });
}
export async function download(url: string, signal?: AbortSignal) {
  return (await client.get<Blob>(url, { responseType: "blob", signal, timeout: 180000 })).data;
}
// 流式 POST 只在应用层开流前的 401 续签一次。跨会话或已停止的任务不能重放。
export async function postStream(url: string, data: unknown, signal: AbortSignal) {
  const owner = session;
  for (let attempt = 0; attempt < 2; attempt++) {
    signal.throwIfAborted();
    const token = tokenProvider();
    if (!token || session !== owner) throw new ApiError("登录已失效", 401);
    const response = await fetch(client.getUri({ url }), {
      method: "POST",
      credentials: "include",
      redirect: "error",
      signal,
      headers: {
        Authorization: "Bearer " + token,
        "Content-Type": "application/json",
        Accept: "text/event-stream",
      },
      body: JSON.stringify(data),
    });
    if (response.ok) return response;
    const body = await response.json().catch(() => null);
    if (
      !attempt &&
      response.status === 401 &&
      body?.code === 10401 &&
      owner === session &&
      !signal.aborted &&
      (token !== tokenProvider() || (await renew()))
    )
      continue;
    throw new ApiError(body?.message || "生成失败，请重试", response.status);
  }
  throw new ApiError("登录已失效", 401);
}
