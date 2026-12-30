import { request, download, upload } from "./http";
import type { Action, Edit, Group, GroupKind, Listing, Overview, Paper } from "@/types/library";
export const overview = (signal?: AbortSignal) =>
  request<Overview>({ url: "/papers/overview", signal });
export const listing = (params: Record<string, unknown>, signal: AbortSignal) =>
  request<Listing>({ url: "/papers", params, signal });
export const detail = (id: number, signal: AbortSignal) =>
  request<Paper>({ url: "/papers/" + id, signal });
export const groups = (kind: GroupKind, signal: AbortSignal) =>
  request<Group[]>({ url: "/" + kind, signal });
export const setGroup = (kind: GroupKind, name: string, id?: number, remove = false) =>
  request<Group | null>({
    url: "/" + kind + (id ? "/" + id : ""),
    method: remove ? "DELETE" : id ? "PATCH" : "POST",
    data: remove ? undefined : { name },
  });
export const modify = (id: number, data: Edit) =>
  request<Paper>({ url: "/papers/" + id, method: "PATCH", data });
export const star = (p: Paper) =>
  request<Paper>({
    url: "/papers/" + p.id + "/favorite",
    method: "PUT",
    data: { favorite: !p.favorite },
  });
export const batch = (action: Action, ids: number[], target?: number) =>
  request<number>({
    url: "/papers/batch",
    method: "POST",
    data: {
      ids,
      action,
      folder_id: action === "move" ? target || null : undefined,
      tag_id: action === "tag" ? target : undefined,
    },
  });
export function send(file: File, signal: AbortSignal, progress: (n: number) => void) {
  const data = new FormData();
  data.append("file", file);
  return upload<Paper>("/papers/upload", data, signal, progress);
}
export async function saveFile(paper: Paper, signal: AbortSignal) {
  const blob = await download("/papers/" + paper.id + "/download", signal);
  if (signal.aborted) return;
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = paper.filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
}
