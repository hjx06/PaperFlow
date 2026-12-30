export interface Result<T> {
  code: number;
  message: string;
  request_id: string;
  data: T;
}
export interface Health {
  status: string;
}
export interface Info extends Health {
  name: string;
  version: string;
  environment: string;
}
export type Connection = "pending" | "ok" | "failed";
