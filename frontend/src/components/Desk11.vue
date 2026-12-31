<script setup lang="ts">
import { computed, nextTick, onMounted, ref, onBeforeUnmount } from "vue";
import { request } from "@/api/http";
import { stages, type Counts } from "./desk11";
const data = ref<{
    index: Counts;
    totals: Record<string, number>;
    recent: {
      title: string;
      time: string;
      kind: string;
      question?: string;
      revision?: number;
      id?: number;
      url: string;
      map?: string;
    }[];
  }>(),
  error = ref("");
const pending = computed(() => {
  const i = data.value?.index;
  return (i?.none || 0) + (i?.failed || 0) + (i?.retry || 0);
});
function remember(url: string) {
  history.replaceState({ ...history.state, deskAnchor: url }, "");
}
const ctrl = new AbortController();
async function load() {
  error.value = "";
  try {
    data.value = await request({ url: "/dashboard", signal: ctrl.signal });
    await nextTick();
    const anchor = history.state?.deskAnchor;
    if (anchor)
      document.querySelectorAll<HTMLAnchorElement>(".activity11 a").forEach((el) => {
        if (el.getAttribute("href") === anchor) el.focus();
      });
  } catch (e) {
    error.value = (e as Error).message;
  }
}
onMounted(load);
onBeforeUnmount(() => ctrl.abort());
</script>
<template>
  <section v-if="!data || data.recent.length || Object.keys(data.index).length" class="desk11">
    <div v-if="data">
      <h2>最近研究</h2>
      <details v-if="Object.keys(data.index).length">
        <summary>检索准备 · {{ pending ? pending + " 篇待处理" : "查看全部状态" }}</summary>
        <div class="tasks11">
          <RouterLink v-for="(label, k) in stages" :key="k" :to="'/library?stage=' + k">
            {{ label }}　
            <b>{{ data.index[k] ?? 0 }}</b>
          </RouterLink>
        </div>
      </details>
      <details>
        <summary>无法检索或生成？</summary>
        扫描件请先识别文字再导入。模型文件缺失时可用关键词。未配置 API
        请联系管理员，网络超时后先检查调用记录再确认重试。无权限请切回资料所属账号。
      </details>

      <small v-for="(n, name) in data.totals" :key="name">{{ name }} {{ n }}　</small>
      <p v-if="!data.recent.length">阅读时保存一条摘录，或完成建库后向文献提问。</p>
      <div v-for="a in data.recent" :key="a.url" class="activity11">
        <span>{{ a.kind }}</span>
        <RouterLink :to="a.url" @click.capture="remember(a.url)">
          {{ a.title }}
          <small v-if="a.id" style="display: block; font-weight: 400">
            {{ a.question || "未填问题" }} · v{{ a.revision }} #{{ a.id }}
          </small>
        </RouterLink>
        <RouterLink v-if="a.map" :to="a.map">导图</RouterLink>
        <small>{{ a.time.slice(5, 16).replace("T", " ") }}</small>
      </div>
      <small>
        最近 8 条，按修改时间排列 ·
        UTC。文献和笔记排除回收站，对比排除缺失成员的组。每篇草稿只计一次，历史与候选不另计。失效材料请从文献库恢复或重新建库。
      </small>
    </div>
    <button v-else-if="error" @click="load">{{ error }} · 重试</button>
    <p v-else>正在整理资料…</p>
  </section>
</template>
<style scoped>
@media (max-width: 600px) {
  .activity11 > small {
    width: 48px;
  }
}
.desk11 {
  min-width: 0;
  font-size: 14px;
  line-height: 1.8;
}
h2 {
  font: 600 20px var(--serif);
  margin: 0 0 10px;
}
.tasks11 {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 18px;
  border-block: 1px solid var(--line);
  padding: 10px 0;
}
b,
a:hover,
summary {
  color: var(--accent);
}
small,
span,
details {
  color: var(--muted);
}
details {
  margin: 10px 0 22px;
}
summary {
  cursor: pointer;
}
.activity11 {
  display: flex;
  gap: 10px;
  padding: 10px 0;
  border-bottom: 1px solid var(--line);
  align-items: baseline;
}
.activity11 a:first-of-type {
  flex: 1;
  min-width: 0;
  overflow-wrap: anywhere;
  font: 600 15px/1.65 var(--serif);
}
</style>
