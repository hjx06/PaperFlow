import { ref, watch, onBeforeUnmount, type Ref } from "vue";
import { ElMessage } from "element-plus";
import { request } from "@/api/http";
import { running, type Job } from "@/api/retrieval";
export function useIndexes(keys: Ref<number[]>) {
  const jobs = ref<Record<number, Job>>({}),
    busyIndex = ref(false);
  let timer = 0,
    sequence = 0,
    dead = false;
  async function reload() {
    const ids = keys.value,
      seq = ++sequence;
    clearTimeout(timer);
    if (!ids.length || dead) return;
    try {
      const data = await request<Job[]>({ url: "/indexes/status", method: "POST", data: { ids } });
      if (seq !== sequence || dead) return;
      jobs.value = Object.fromEntries(data.map((j) => [j.paper_id, j]));
      if (data.some(running)) timer = window.setTimeout(reload, 1200);
    } catch (e) {
      if (!dead && seq === sequence) ElMessage.error((e as Error).message);
    }
  }
  watch(keys, reload, { immediate: true });
  onBeforeUnmount(() => {
    dead = true;
    clearTimeout(timer);
  });
  async function indexAction(ids: number[], action = "start") {
    if (busyIndex.value || !ids.length) return;
    if (action === "remove" && !confirm("移除本篇索引？原件、题录、进度与批注将保留。")) return;
    busyIndex.value = true;
    try {
      if (action === "remove")
        await request({ url: "/papers/" + ids[0] + "/index", method: "DELETE" });
      else if (action === "stop")
        await Promise.all(
          ids
            .map((id) => jobs.value[id])
            .filter((j) => j && running(j))
            .map((j) => request({ url: "/index-jobs/" + j.id + "/cancel", method: "POST" })),
        );
      else
        await request({
          url: "/indexes/batch",
          method: "POST",
          data: { ids, rebuild: action === "rebuild" },
        });
      await reload();
    } catch (e) {
      ElMessage.error((e as Error).message);
    } finally {
      busyIndex.value = false;
    }
  }
  return { jobs, busyIndex, indexAction };
}
