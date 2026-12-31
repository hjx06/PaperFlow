<script setup lang="ts">
import { ref, onMounted } from "vue";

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
import { states, stages, range, type Counts } from "@/components/desk11";
import { useRoute } from "vue-router";
import Events11 from "@/components/Events11.vue";
const route = useRoute(),
  system = ref<{
    last: keyof typeof states | null;
    database: boolean;
    configured: boolean;
    files: boolean;
    loaded: boolean;
    index: Counts;
  }>(),
  failure = ref("");
async function refresh() {
  failure.value = "";
  try {
    system.value = await request({ url: "/admin/system" });
  } catch (e) {
    failure.value = (e as Error).message;
  }
}
onMounted(refresh);
</script>
<template>
  <h1>站点管理</h1>
  <nav class="nav11">
    <RouterLink active-class="" :class="{ 'router-link-active': !route.query.tab }" to="/admin">
      概览
    </RouterLink>
    <RouterLink to="/admin/users">用户管理</RouterLink>
    <RouterLink
      active-class=""
      :class="{ 'router-link-active': route.query.tab === 'calls' }"
      :to="{ query: { tab: 'calls', ...range(7) } }"
    >
      模型调用
    </RouterLink>
    <RouterLink
      active-class=""
      :class="{ 'router-link-active': route.query.tab === 'events' }"
      to="/admin?tab=events"
    >
      运行与操作日志
    </RouterLink>
  </nav>
  <template v-if="!route.query.tab">
    <div v-if="stats" class="panel shortcuts metrics">
      <section v-for="[field, label] in metrics" :key="field">
        <p>{{ label }}</p>
        <RouterLink
          v-if="field !== 'recent'"
          :to="{
            path: '/admin/users',
            query: { active: field === 'total' ? undefined : String(field === 'active') },
          }"
        >
          <strong>{{ stats[field] }}</strong>
        </RouterLink>
        <strong v-else>{{ stats[field] }}</strong>
      </section>
    </div>
    <p v-else-if="error" role="alert">
      {{ error }}
      <button class="link" @click="load">重试</button>
    </p>
    <p v-else>正在读取统计…</p>
  </template>
  <section v-if="route.query.tab !== 'calls'" class="panel ops11">
    <h2>
      运行状态
      <button class="link" @click="refresh">刷新</button>
    </h2>
    <p v-if="failure" role="alert">{{ failure }}</p>
    <template v-else-if="system">
      <p>
        数据库{{ system.database ? "已连接" : "不可用" }} · 向量模型{{
          system.loaded ? "已加载" : system.files ? "文件就绪，尚未加载" : "缺少文件，仅关键词检索"
        }}
        · DeepSeek {{ system.configured ? "已配置，未探测" : "未配置" }} · 最近结束的请求{{
          system.last ? states[system.last] : "暂无记录"
        }}
      </p>
      <p>有效文献 {{ Object.values(system.index).reduce((a, b) => a + b, 0) }} 篇</p>
      <div class="nav11">
        <span v-for="(name, k) in stages" :key="k">
          {{ name }}
          <b>{{ system.index[k] ?? 0 }}</b>
        </span>
      </div>
    </template>
  </section>
  <Events11 v-if="route.query.tab === 'events'" />
  <AiReport v-else admin />
</template>
