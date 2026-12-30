<script setup lang="ts">
import { ref, watch } from "vue";
import { FileUp } from "lucide-vue-next";
import { useAuth } from "@/stores/auth";
import { useLibrary } from "@/stores/library";
import { overview } from "@/api/library";
import type { Overview } from "@/types/library";
import PaperList from "@/components/library/PaperList.vue";
const auth = useAuth(),
  lib = useLibrary(),
  data = ref<Overview>(),
  error = ref("");
watch(
  () => lib.revision,
  async (_, __, cleanup) => {
    const ctrl = new AbortController();
    cleanup(() => ctrl.abort());
    error.value = "";
    try {
      const res = await overview(ctrl.signal);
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
      <div class="stats">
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
      <div class="row justify-between mb-4">
        <h2>最近导入</h2>
        <RouterLink class="link" to="/library">全部文献 →</RouterLink>
      </div>
      <PaperList
        v-if="data.total"
        :items="data.recent"
        @open="$router.push({ path: '/library', query: { paper: $event.id } })"
      />
      <div v-else class="blank">
        <h2>还没有导入文献</h2>
        <p>导入 PDF 后，最近的五篇文献会出现在这里。</p>
      </div>
    </template>
    <p v-else>正在加载文献…</p>
  </section>
</template>
