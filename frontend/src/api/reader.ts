import { download, request } from "./http";
export type Rect = [number, number, number, number];
export interface Location {
  page: number;
  rects: Rect[];
  quote: string;
}
export const colors = { gold: "琥珀", mint: "松绿", blue: "湖蓝", rose: "蔷薇", violet: "紫藤" };
export type Color = keyof typeof colors;
export interface Mark extends Location {
  id: number;
  note: string;
  color: Color;
  updated_at: string;
}
export interface Position {
  page: number;
  position: number;
  mode: "width" | "page" | "custom";
  zoom: number;
  rotation: number;
}
export interface Recent extends Position {
  title: string;
  paper_id: number;
  pages: number;
}
export const recently = (signal: AbortSignal) =>
  request<Recent[]>({ url: "/reading/recent", signal });
export function reader(id: number, signal: AbortSignal) {
  const url = "/papers/" + id;
  const marks = url + "/annotations";
  return {
    content: () => download(url + "/content", signal),
    progress: () => request<Position | null>({ url: url + "/progress", signal }),
    save: (data: Position) =>
      request<Position>({ url: url + "/progress", method: "PUT", data, signal, timeout: 6000 }),
    marks: () => request<Mark[]>({ url: marks, signal }),
    create: (data: Location & { note: string; color: Color }) =>
      request<Mark>({ url: marks, signal, data, method: "POST" }),
    update: (mid: number, data: { note: string; color: Color }) =>
      request<Mark>({ url: marks + "/" + mid, signal, data, method: "PATCH" }),
    remove: (mid: number) => request({ url: marks + "/" + mid, signal, method: "DELETE" }),
  };
}
