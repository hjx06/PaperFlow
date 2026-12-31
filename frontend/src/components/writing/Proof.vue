<script setup lang="ts">
import { extract } from "./evidence";
import { ref, onMounted } from "vue";
import { useRouter } from "vue-router";
import { api, type Source } from "@/api/writing";
const props = defineProps<{ sourceKey: string; siblings?: string[] }>();
const dialog = ref<HTMLDialogElement>(),
  s = ref<Source>(),
  error = ref(""),
  router = useRouter();
const emit = defineEmits<{ close: [] }>();
const key = ref(props.sourceKey);
async function load() {
  try {
    error.value = "";
    const active = key.value;
    const result = await api<Source>("/research-sources/" + active);
    if (active !== key.value) return false;
    s.value = result;
    return true;
  } catch (e) {
    error.value = (e as Error).message;
    s.value = undefined;
    return false;
  }
}
onMounted(() => {
  dialog.value?.showModal();
  void load();
});
async function jump() {
  if ((await load()) && s.value) {
    dialog.value?.close();
    router.push({ path: "/reader/" + s.value.paper_id, query: { proof: s.value.key } });
  }
}
</script>
<template>
  <dialog ref="dialog" class="proof10" @close="emit('close')">
    <button @click="dialog?.close()">关闭来源</button>
    <div v-if="siblings && siblings.length > 1">
      <button
        v-for="(k, i) in siblings"
        :key="k"
        :aria-pressed="k === key"
        :class="{ ink10: k === key }"
        @click="
          key = k;
          s = undefined;
          load();
        "
      >
        第 {{ i + 1 }} 段
      </button>
    </div>
    <p v-if="error">{{ error }}</p>
    <template v-if="s">
      <h2>{{ s.title }}</h2>
      <small>第 {{ s.page }} 页　{{ s.section }}</small>
      <blockquote>{{ s.text }}</blockquote>
      <details>
        <summary>核对主语、数字与条件</summary>
        <p>所引论文可能在转述前人工作。请结合原文主语核对归属。</p>
        <p>数字线索　{{ extract(s).values || "待补证据" }}</p>
        <p>条件　{{ extract(s).conditions || "待补证据" }}</p>
        <p>分母　{{ extract(s).denominator || "待补证据" }}</p>
      </details>
      <details v-if="s.context">
        <summary>上下文</summary>
        {{ s.context }}
      </details>
      <button class="ink10" @click="jump">查看原文</button>
    </template>
  </dialog>
</template>
