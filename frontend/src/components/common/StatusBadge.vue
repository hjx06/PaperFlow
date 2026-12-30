<script setup lang="ts">
import LoadingState from "./LoadingState.vue";
import type { Connection } from "@/types/api";
defineProps<{ state: Connection }>();
</script>
<template>
  <LoadingState v-if="state === 'pending'" />
  <span v-else class="badge" :class="state">{{ state === "ok" ? "连接成功" : "连接失败" }}</span>
</template>
