<script setup lang="ts">
import Capture from "@/components/writing/Capture.vue";
import type { Evidence } from "@/api/retrieval";
defineProps<{ item: Evidence; code: string; refs: string[]; group: string }>();
const emit = defineEmits<{ close: []; cite: [string, string[]]; jump: [] }>();
</script>
<template>
  <section class="drawer9" role="dialog" aria-label="对比来源">
    <button @click="emit('close')">关闭来源</button>
    <h2>[{{ code }}] {{ item.title }}</h2>
    <div class="bar9">
      <button
        v-for="k in refs"
        :key="k"
        :class="{ active: k === code }"
        @click="emit('cite', k, refs)"
      >
        [{{ k }}]
      </button>
    </div>
    <small>{{ item.section || group }} · 第 {{ item.page }} 页 · 来源有效</small>
    <blockquote>{{ item.text }}</blockquote>
    <Capture :key="code" :codes="[code]" />
    <button class="ink9" @click="emit('jump')">查看原文</button>
  </section>
</template>
