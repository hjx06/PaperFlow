import { request } from "./http";
import type { Health, Info } from "@/types/api";
export const health = (signal: AbortSignal) => request<Health>({ url: "/health", signal });
export const database = (signal: AbortSignal) => request<Health>({ url: "/health/db", signal });
export const systemInfo = (signal: AbortSignal) => request<Info>({ url: "/system/info", signal });
