<script setup lang="ts">
import { ref, watch } from "vue";
import { FileUp } from "lucide-vue-next";
import { useAuth } from "@/stores/auth";
import { useLibrary } from "@/stores/library";
import { recently, type Recent } from "@/api/reader";
import { overview } from "@/api/library";
import type { Overview } from "@/types/library";
import Desk11 from "@/components/Desk11.vue";
import PaperList from "@/components/library/PaperList.vue";
const readError = ref(false);
const recent = ref<Recent[]>([]);
const auth = useAuth(),
  lib = useLibrary(),
  data = ref<Overview>(),
  error = ref("");
watch(
  () => lib.revision,
  async (_, __, cleanup) => {
    if (!auth.user) return;
    const ctrl = new AbortController();
    cleanup(() => ctrl.abort());
    error.value = "";
    try {
      const [res, reads] = await Promise.all([
        overview(ctrl.signal),
        recently(ctrl.signal).catch(() => null),
      ]);
      if (!ctrl.signal.aborted) readError.value = reads === null;
      if (!ctrl.signal.aborted) recent.value = reads || [];
      if (!ctrl.signal.aborted) data.value = res;
    } catch (e) {
      if (!ctrl.signal.aborted) error.value = (e as Error).message;
    }
  },
  { immediate: true },
);
</script>
<template>
  <section class="shelf">
    <div class="row justify-between">
      <h1>{{ auth.user?.nickname || auth.user?.username }} 的书桌</h1>
      <button class="primary" @click="lib.open">
        <FileUp />
        导入 PDF
      </button>
    </div>
    <p v-if="error" role="alert">
      {{ error }}
      <button @click="lib.revision++">重试</button>
    </p>
    <template v-else-if="data">
      <div v-if="data.total" class="stats">
        <RouterLink to="/library">
          全部文献
          <b>{{ data.total }}</b>
        </RouterLink>
        <RouterLink to="/favorites">
          我的收藏
          <b>{{ data.favorites }}</b>
        </RouterLink>
        <RouterLink to="/library?folder=0">
          未分类
          <b>{{ data.unfiled }}</b>
        </RouterLink>
      </div>
      <div class="workdesk11">
        <section v-if="data.total" class="mb-10">
          <h2 class="mb-4">继续阅读</h2>
          <button v-if="readError" @click="lib.revision++">最近阅读不可用 · 重试</button>
          <p v-else-if="!recent.length">打开文献后，可以从这里回到上次的位置。</p>
          <RouterLink
            v-for="r in recent.slice(0, 4)"
            :key="r.paper_id"
            class="block py-3 border-t border-[var(--line)]"
            :to="'/reader/' + r.paper_id"
          >
            <strong class="paperTitle">{{ r.title }}</strong>
            <p>上次读到第 {{ r.page }} 页 / 共 {{ r.pages }} 页</p>
          </RouterLink>
          <div class="imports11">
            <div v-if="data.total" class="row justify-between mb-4">
              <h2>最近导入</h2>
              <RouterLink class="link" to="/library">全部文献 →</RouterLink>
            </div>
            <PaperList
              v-if="data.total"
              :items="data.recent"
              @open="$router.push({ path: '/library', query: { paper: $event.id } })"
            >
              <template #after="{ paper }">
                <RouterLink class="link" :to="'/reader/' + paper.id">阅读</RouterLink>
              </template>
            </PaperList>
          </div>
        </section>
        <Desk11 v-if="auth.user" :key="lib.revision" />
      </div>
      <div v-if="!data.total" class="blank">
        <h2>还没有导入文献</h2>
        <p>导入 PDF 后，最近的五篇文献会出现在这里。</p>
      </div>
    </template>
    <p v-else>正在加载文献…</p>
  </section>
</template>
<style scoped>
.imports11 {
  margin-top: 32px;
  min-width: 0;
}
.workdesk11 > section {
  min-width: 0;
}
.workdesk11 {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 38px;
  margin-bottom: 36px;
  overflow-wrap: anywhere;
}
@media (max-width: 900px) {
  .workdesk11 {
    grid-template-columns: 100%;
    gap: 0;
  }
}
</style>
