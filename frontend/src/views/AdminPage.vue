<script setup lang="ts">
import { ref, onMounted } from "vue";
import { ArrowRight } from "lucide-vue-next";
import { request } from "@/api/http";
import type { Statistics } from "@/types/account";
const stats = ref<Statistics>(),
  error = ref("");
const metrics = [
  ["total", "用户总数"],
  ["active", "正常用户"],
  ["disabled", "禁用用户"],
  ["recent", "近七天新增"],
] as const;
async function load() {
  error.value = "";
  try {
    stats.value = await request<Statistics>({ url: "/admin/statistics" });
  } catch (e) {
    error.value = (e as Error).message;
  }
}
onMounted(load);
import AiReport from "@/components/AiReport.vue";
</script>
<template>
  <h1>用户概览</h1>
  <div v-if="stats" class="panel shortcuts metrics">
    <section v-for="[field, label] in metrics" :key="field">
      <p>{{ label }}</p>
      <strong>{{ stats[field] }}</strong>
    </section>
  </div>
  <p v-else-if="error" role="alert">
    {{ error }}
    <button class="link" @click="load">重试</button>
  </p>
  <p v-else>正在读取统计…</p>
  <RouterLink class="primary w-fit" to="/admin/users">
    用户管理
    <ArrowRight />
  </RouterLink>
  <AiReport admin />
</template>
