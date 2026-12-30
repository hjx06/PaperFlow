<script setup lang="ts">
import { ref, watch } from "vue";
import type { Person } from "@/types/account";
import { download } from "@/api/http";
const props = defineProps<{ user: Person }>();
const src = ref("");
watch(
  () => props.user.avatar,
  async (name, _, cleanup) => {
    src.value = "";
    if (!name) return;
    const controller = new AbortController();
    let url = "";
    cleanup(() => {
      controller.abort();
      if (url) URL.revokeObjectURL(url);
    });
    try {
      const blob = await download(
        "/users/me/avatar/" + encodeURIComponent(name),
        controller.signal,
      );
      if (!controller.signal.aborted) {
        url = URL.createObjectURL(blob);
        src.value = url;
      }
    } catch {
      /* 头像不可用时显示姓名首字 */
    }
  },
  { immediate: true },
);
</script>
<template>
  <span class="avatar">
    <img v-if="src" :src="src" alt="用户头像" />
    <template v-else>{{ Array.from(user.nickname || user.username)[0]?.toUpperCase() }}</template>
  </span>
</template>
