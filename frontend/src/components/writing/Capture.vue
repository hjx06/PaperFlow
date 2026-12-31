<script setup lang="ts">
import { ref } from "vue";
import { useRoute } from "vue-router";
import { api } from "@/api/writing";
const props = defineProps<{
  kind?: string;
  parent?: number;
  codes?: (string | number)[];
  summary?: string;
  selection?: unknown;
}>();
const route = useRoute(),
  busy = ref(false),
  saved = ref(0),
  error = ref(""),
  dup = ref(false);
async function capture(separate = false) {
  if (busy.value) return;
  busy.value = true;
  error.value = "";
  try {
    const r = await api<{ id: number; duplicate: boolean }>("/notes/capture", "POST", {
      kind: props.kind || "comparison",
      parent: props.parent || Number(route.params.id),
      codes: props.codes?.map(String),
      summary: props.summary || "",
      selection: props.selection,
      separate,
    });
    saved.value = r.id;
    dup.value = r.duplicate;
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    busy.value = false;
  }
}
</script>
<template>
  <button v-if="!saved" :disabled="busy" @click.stop="capture()">
    {{ busy ? "保存中" : "存为笔记" }}
  </button>
  <template v-else>
    <RouterLink :to="'/notes?id=' + saved">
      {{ dup ? "打开已有笔记" : "已保存 · 打开笔记" }}
    </RouterLink>
    <button v-if="dup" @click="capture(true)">另存</button>
  </template>
  <small v-if="error" role="alert">{{ error }}</small>
</template>
