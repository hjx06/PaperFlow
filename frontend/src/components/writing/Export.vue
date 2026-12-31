<script setup lang="ts">
import { ref } from "vue";
import { file } from "@/api/writing";
const props = defineProps<{ url: string; disabled?: boolean }>();
const appendix = ref(false),
  error = ref(""),
  busy = ref(false);
async function get(fmt: string) {
  busy.value = true;
  error.value = "";
  try {
    await file(
      props.url + (props.url.includes("?") ? "&" : "?") + "appendix=" + appendix.value,
      fmt,
    );
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    busy.value = false;
  }
}
</script>
<template>
  <details class="export10">
    <summary>导出成果</summary>
    <small>草稿保留待复核标记，失效摘录将隐藏。</small>
    <label>
      <input v-model="appendix" type="checkbox" />
      Word 附来源核对表
    </label>
    <button
      v-for="(label, fmt) in { docx: 'Word', xlsx: 'Excel', md: 'Markdown' }"
      :key="fmt"
      :disabled="disabled || busy"
      @click="get(fmt)"
    >
      {{ label }}
    </button>
    <p v-if="error">{{ error }}</p>
  </details>
</template>
