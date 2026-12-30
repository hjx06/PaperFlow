export type Theme = "light" | "dark" | "system";
export interface Options {
  theme: Theme;
  compact: boolean;
}
export interface Person {
  id: number;
  username: string;
  email: string;
  nickname: string | null;
  bio: string | null;
  avatar: string | null;
  role: "admin" | "user";
  is_active: boolean;
  created_at: string;
  last_login_at: string | null;
}
export interface Identity {
  user: Person;
  settings: Options;
}
export interface Ticket extends Identity {
  access_token: string;
}
export interface Page {
  items: Person[];
  total: number;
}
export interface Statistics {
  total: number;
  active: number;
  disabled: number;
  recent: number;
}
export function dateTime(raw: string | null) {
  return raw ? new Date(raw + "Z").toLocaleString("zh-CN", { hour12: false }) : "尚未登录";
}
