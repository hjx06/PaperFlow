import { onUnmounted, onMounted, ref } from "vue";
import { health, database, systemInfo } from "@/api/system";
import type { Connection, Info } from "@/types/api";
export function useStatus() {
  const backend = ref<Connection>("pending"),
    db = ref<Connection>("pending"),
    info = ref<Info>(),
    busy = ref(false),
    error = ref("");
  let controller: AbortController | undefined;
  async function refresh() {
    controller?.abort();
    controller = new AbortController();
    const { signal } = controller;
    busy.value = true;
    error.value = "";
    info.value = undefined;
    backend.value = db.value = "pending";
    // 独立更新每个探测结果，慢查询不阻塞应用版本和后端状态显示。
    const probes = [
      health(signal).then(
        () => (backend.value = "ok"),
        () => {
          if (!signal.aborted) backend.value = "failed";
        },
      ),
      database(signal).then(
        () => (db.value = "ok"),
        () => {
          if (!signal.aborted) db.value = "failed";
        },
      ),
      systemInfo(signal).then(
        (result) => (info.value = result),
        () => {
          if (!signal.aborted) error.value = "无法读取系统信息";
        },
      ),
    ];
    await Promise.all(probes);
    if (signal.aborted) return;
    if ((backend.value as Connection) === "failed") error.value = "无法连接后端，请检查开发服务。";
    else if ((db.value as Connection) === "failed")
      error.value = "数据库连接失败，请检查 MySQL 服务与连接配置。";
    busy.value = false;
  }
  onMounted(refresh);
  onUnmounted(() => controller?.abort());
  return { backend, db, info, busy, error, refresh };
}
