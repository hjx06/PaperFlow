import axios, { type AxiosRequestConfig } from "axios";
import type { Result } from "@/types/api";
const client = axios.create({
  baseURL: import.meta.env.VITE_API_BASE || "/api/v1",
  timeout: 8000,
});
// 登录模块接入后由会话状态提供令牌，避免在此持久化凭据。
let tokenProvider: () => string | undefined = () => undefined;
export function setTokenProvider(provider: typeof tokenProvider) {
  tokenProvider = provider;
}
client.interceptors.request.use((config) => {
  const token = tokenProvider();
  if (token) config.headers.Authorization = "Bearer " + token;
  return config;
});
client.interceptors.response.use(
  (response) => response,
  (error: unknown) => {
    if (axios.isCancel(error)) return Promise.reject(error);
    const message = axios.isAxiosError<Result<null>>(error)
      ? error.response?.data?.message
      : undefined;
    return Promise.reject(new Error(message || "连接失败，请检查服务或网络"));
  },
);
export async function request<T>(config: AxiosRequestConfig): Promise<T> {
  const { data } = await client.request<Result<T>>(config);
  if (data.code !== 0) throw new Error(data.message);
  return data.data;
}
export function upload<T>(url: string, data: FormData, signal?: AbortSignal) {
  return request<T>({ url, method: "POST", data, signal });
}
export async function download(url: string, signal?: AbortSignal) {
  return (await client.get<Blob>(url, { responseType: "blob", signal })).data;
}
