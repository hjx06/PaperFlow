<script setup lang="ts">
import { reactive, watch, ref } from "vue";
import { useRouter, useRoute } from "vue-router";
import { request } from "@/api/http";
import { apiParams } from "./desk11";
const route = useRoute(),
  router = useRouter(),
  form = reactive({ start: "", end: "", action: "", result: "" }),
  page = ref(1),
  error = ref("");
const data = ref<{
  more: boolean;
  rows: {
    actor: number;
    target: number;
    action: string;
    result: string;
    error: string | null;
    request_id: string;
    created_at: string;
  }[];
}>();
const applied = ref<Record<string, string>>({}),
  stamp = ref("");
const refresh = ref(0);
function go(n: number) {
  const dest = { query: { tab: "events", ...apiParams(form), page: String(n) } };
  if (router.resolve(dest).fullPath === route.fullPath) refresh.value++;
  else void router.push(dest);
}
watch(
  [() => route.fullPath, refresh],
  async (_, __, cleanup) => {
    const ctrl = new AbortController();
    cleanup(() => ctrl.abort());
    page.value = Number(route.query.page) || 1;
    for (const k of Object.keys(form) as (keyof typeof form)[])
      form[k] = String(route.query[k] || "");
    error.value = "";
    data.value = undefined;
    try {
      const r = await request<typeof data.value>({
        url: "/admin/events",
        params: { ...apiParams(form), page: page.value },
        signal: ctrl.signal,
      });
      if (!ctrl.signal.aborted) {
        data.value = r;
        applied.value = apiParams(
          Object.fromEntries(Object.keys(form).map((k) => [k, String(route.query[k] || "")])),
        );
        stamp.value = new Date().toISOString().slice(0, 19).replace("T", " ");
      }
    } catch (e) {
      if (!ctrl.signal.aborted) error.value = (e as Error).message;
    }
  },
  { immediate: true },
);
</script>
<template>
  <section class="panel ops11">
    <h2>账号操作 · UTC</h2>
    <form class="nav11" @submit.prevent="go(1)">
      <input v-model="form.start" aria-label="开始日期" type="date" />
      <input v-model="form.end" aria-label="结束日期" type="date" />
      <select v-model="form.action" aria-label="操作">
        <option value="">全部操作</option>
        <option value="disable">禁用</option>
        <option value="enable">启用</option>
      </select>
      <select v-model="form.result" aria-label="结果">
        <option value="">全部结果</option>
        <option value="success">成功</option>
        <option value="denied">拒绝</option>
      </select>
      <button class="primary">查询</button>
    </form>
    <small v-if="data">
      UTC {{ stamp }} 更新 · {{ applied.start || "最早" }} 至 {{ applied.end || "最近" }} ·
      {{
        applied.action === "enable" ? "启用" : applied.action === "disable" ? "禁用" : "全部操作"
      }}
      ·
      {{
        applied.result === "success" ? "成功" : applied.result === "denied" ? "拒绝" : "全部结果"
      }}
    </small>
    <p v-if="error" role="alert">{{ error }}</p>
    <template v-else-if="data">
      <p v-if="!data.rows.length">该范围没有操作记录</p>
      <p v-for="e in data.rows" :key="e.request_id">
        {{ e.created_at.slice(0, 19).replace("T", " ") }} · 管理员 {{ e.actor }}
        {{ e.action === "enable" ? "启用" : "禁用" }}账号 {{ e.target }} ·
        {{ e.result === "success" ? "成功" : "拒绝 " + e.error }}
        <small>{{ e.request_id }}</small>
      </p>
      <div class="nav11">
        <button :disabled="page === 1" @click="go(page - 1)">上一页</button>
        {{ page }}
        <button :disabled="!data.more" @click="go(page + 1)">下一页</button>
      </div>
    </template>
  </section>
</template>
<style>
.ops11 {
  padding: 20px;
  line-height: 2;
  overflow-wrap: anywhere;
}
.nav11 {
  display: flex;
  gap: 12px 22px;
  align-items: center;
  flex-wrap: wrap;
  margin: 12px 0;
}
.nav11 :is(select, input) {
  width: auto;
  max-width: 100%;
}
.nav11 a:hover,
.ops11 b {
  text-decoration: underline;
}
</style>
