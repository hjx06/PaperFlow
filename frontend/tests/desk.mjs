import test from "node:test";
import assert from "node:assert/strict";
import { range, apiParams, stages } from "../src/components/desk11.ts";
test("跨月和闰年使用 UTC", () =>
  assert.deepEqual(range(7, new Date("2024-03-01T02:00:00+08:00")), {
    start: "2024-02-23",
    end: "2024-02-29",
  }));
test("保留零与旧版索引状态", () => {
  assert.deepEqual(apiParams({ start: " ", model: "0" }), { model: "0" });
  assert.match(stages.retry, /旧版/);
});
