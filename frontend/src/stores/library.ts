import { defineStore } from "pinia";
import { ref, computed } from "vue";

import { ApiError } from "@/api/http";
import * as api from "@/api/library";
import type { Conflict } from "@/types/library";
type State =
  "等待上传" | "上传中" | "正在检查文件" | "已导入" | "导入失败" | "已取消" | "已存在" | "已恢复";
interface Item {
  file: File;
  state: State;
  progress: number;
  reason?: string;
  conflict?: Conflict;
  id?: number;
}
export const useLibrary = defineStore("library", () => {
  const revision = ref(0),
    visible = ref(false),
    limit = ref(0),
    queue = ref<Item[]>([]),
    error = ref("");
  let controller = new AbortController();
  const running = computed(() =>
    queue.value.some((row) => ["等待上传", "上传中", "正在检查文件"].includes(row.state)),
  );
  function reset() {
    controller.abort();
    controller = new AbortController();
    visible.value = false;
    queue.value = [];
    limit.value = 0;
    error.value = "";
    revision.value++;
  }
  async function open() {
    visible.value = true;
    error.value = "";
    const signal = controller.signal;
    try {
      const data = await api.overview(signal);
      if (!signal.aborted) limit.value = data.max_file_mb;
    } catch (e) {
      if (!signal.aborted) error.value = (e as Error).message;
    }
  }
  // 同一队列最多两个工作任务。关闭弹窗不会中断在途请求，重新打开可核对结果。
  async function worker(signal: AbortSignal) {
    while (!signal.aborted) {
      const row = queue.value.find((r) => r.state === "等待上传");
      if (!row) return;
      row.state = "上传中";
      try {
        const paper = await api.send(row.file, signal, (n) => {
          if (row.state !== "上传中") return;
          row.progress = n;
          if (n === 100) row.state = "正在检查文件";
        });
        if (signal.aborted) return;
        row.id = paper.id;
        row.progress = 100;
        row.state = "已导入";
        revision.value++;
      } catch (e) {
        if (signal.aborted) return;
        row.reason = (e as Error).message;
        if (e instanceof ApiError && [31001, 31002].includes(e.code) && e.payload) {
          row.conflict = e.payload as Conflict;
          row.state = "已存在";
        } else {
          row.state = "导入失败";
          revision.value++;
        }
      }
    }
  }
  function add(files: File[]) {
    if (!files.length || running.value || !limit.value) return;
    if (files.length > 10) {
      error.value = "每批最多导入 10 个文件";
      return;
    }
    error.value = "";
    queue.value = files.map((file) => ({ file, progress: 0, state: "等待上传" }));
    void worker(controller.signal);
    void worker(controller.signal);
  }
  function retry(row: Item) {
    if (running.value) return;
    row.state = "等待上传";
    row.reason = "";
    row.progress = 0;
    void worker(controller.signal);
  }
  return { revision, visible, limit, queue, error, running, reset, open, add, retry };
});
