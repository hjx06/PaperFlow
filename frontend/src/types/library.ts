export interface Group {
  id: number;
  name: string;
}
export type GroupKind = "folders" | "tags";
export interface Citation {
  id: number;
  title: string;
  authors: string | null;
  year: number | null;
  venue: string | null;
  doi: string | null;
  source?: string;
}
export interface Paper extends Citation {
  filename: string;
  size: number;
  pages: number;
  folder_id: number | null;
  tags: Group[];
  abstract: string | null;
  favorite: boolean;
  created_at: string;
  updated_at: string;
  deleted_at: string | null;
}
export interface Listing {
  items: Paper[];
  total: number;
}
export interface Overview {
  recent: Paper[];
  total: number;
  favorites: number;
  unfiled: number;
  max_file_mb: number;
}
export type Action = "move" | "tag" | "trash" | "restore";
export type Edit = Pick<
  Paper,
  "title" | "authors" | "year" | "venue" | "abstract" | "doi" | "folder_id"
> & { tag_ids: number[] };
export interface Conflict {
  id: number;
  trash: boolean;
}
export const describe = (p: Citation) =>
  [p.authors, p.venue].filter(Boolean).join(" · ") || "待补充题录";
export const bytes = (n: number) =>
  n < 1048576 ? Math.ceil(n / 1024) + " KB" : (n / 1048576).toFixed(2) + " MB";
