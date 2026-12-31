<script setup lang="ts">
import { computed, ref, watch, nextTick, onBeforeUnmount } from "vue";
import { useRouter, useRoute, onBeforeRouteLeave } from "vue-router";
import { request, postStream } from "@/api/http";
import { readStream } from "@/api/ai";
import type { Evidence } from "@/api/retrieval";
import {
  labels,
  dims,
  states,
  type Detail,
  type Summary,
  type Book,
  type Plan,
  type Offer,
} from "@/api/comparison";
import { download } from "@/components/review/map";
import { move, output, source } from "@/components/comparison/format";
import { file, api } from "@/api/writing";
import { useAuth } from "@/stores/auth";
import { useReviewQuestion } from "@/stores/review";
import Selector from "@/components/comparison/Selector.vue";
import Matrix from "@/components/comparison/Matrix.vue";
import Metrics from "@/components/comparison/Metrics.vue";
import Insights from "@/components/comparison/Insights.vue";
import Drawer from "@/components/comparison/Drawer.vue";
import Confirm from "@/components/comparison/Confirm.vue";
import "@/styles/comparison.css";
const route = useRoute(),
  router = useRouter(),
  draft = useReviewQuestion();
const root = "/comparisons",
  path = computed(() => root + "/" + route.params.id);
const data = ref<Detail>(),
  books = ref<Book[]>([]),
  recent = ref<Summary[]>([]),
  more = ref(false),
  page = ref(1),
  initial = ref<Plan>(),
  preview = ref<Offer>(),
  item = ref<Evidence>(),
  code = ref(""),
  links = ref<string[]>([]),
  scroller = ref<HTMLElement>(),
  busy = ref(""),
  error = ref(""),
  stream = ref<AbortController>(),
  life = ref(new AbortController());
const tabs = ["方法与结论", "实验指标", "综合分析"];
const defaults = () => ({
  tab: 0,
  order: [] as string[],
  base: "A",
  different: false,
  missing: true,
  comparable: false,
  dim: "",
});
const view = ref(defaults());
const auth = useAuth();
let focusIndex = -1;
const cols = computed(() =>
  view.value.order.map((l) => data.value?.columns.find((c) => c.letter === l)).filter((c) => !!c),
);
let attempt = 0;
function write() {
  void run(async () => {
    const ids = [];
    for (const c of cols.value) {
      if (c.stale) continue;
      const codes = Object.keys(c.sources);
      if (!codes.length) continue;
      const n = await api<{ id: number }>("/notes/capture", "POST", {
        kind: "comparison",
        parent: data.value!.id,
        codes,
      });
      ids.push(n.id);
    }
    if (ids.length) await router.push({ path: "/reviews", query: { notes: ids.join(",") } });
  }, "按篇保存材料");
}
function close() {
  if (item.value && focusIndex >= 0)
    scroller.value?.querySelectorAll("button")[focusIndex]?.focus({ preventScroll: true });
  attempt++;
  item.value = undefined;
}
function leave() {
  books.value = [];
  recent.value = [];
  life.value.abort();
  stream.value?.abort();
  stream.value = undefined;
  close();
  preview.value = undefined;
}
onBeforeRouteLeave(() => {
  if (auth.user && stream.value && !confirm("离开将停止分析，继续吗？")) return false;
});
function call<T>(url: string, method = "GET", payload?: unknown) {
  return request<T>({ url, method, data: payload, signal: life.value.signal, timeout: 180000 });
}
function fail(e: unknown) {
  error.value = (e as Error).message;
}
async function run(task: () => Promise<void>, label = "读取中") {
  if (busy.value) return;
  const signal = life.value.signal;
  error.value = "";
  busy.value = label;
  try {
    await task();
  } catch (e) {
    if (!signal.aborted) fail(e);
  } finally {
    if (!signal.aborted) busy.value = "";
  }
}
async function catalog() {
  books.value = await call<Book[]>(root + "/catalog");
}
async function historyPage(n: number) {
  const list = await call<{ items: Summary[]; more: boolean }>(root + "?page=" + n);
  recent.value = list.items;
  more.value = list.more;
  page.value = n;
}
function savePosition() {
  const el = scroller.value;
  if (el && data.value)
    history.replaceState(
      {
        ...history.state,
        compare: {
          id: data.value.id,
          view: JSON.parse(JSON.stringify(view.value)),
          x: el.scrollLeft,
          y: el.scrollTop,
          focus: code.value,
          focusIndex,
          opened: Array.from(el.querySelectorAll("details")).map((d) => d.open),
        },
      },
      "",
    );
}
async function restore() {
  await nextTick();
  const pos = history.state?.compare,
    el = scroller.value;
  if (!el || pos?.id !== data.value?.id || !pos) return;
  el.querySelectorAll("details").forEach((d, i) => (d.open = !!pos.opened?.[i]));
  if (pos.focusIndex >= 0)
    el.querySelectorAll("button")[pos.focusIndex]?.focus({ preventScroll: true });
  else if (/^[A-D]\d+$/.test(pos.focus))
    el.querySelector<HTMLElement>('[data-source="' + pos.focus + '"]')?.focus({
      preventScroll: true,
    });
  el.scrollTo(pos.x, pos.y);
}
async function read() {
  const result = await call<Detail>(path.value);
  data.value = result;
  const pos = history.state?.compare;
  view.value =
    pos?.id === result.id
      ? pos.view
      : { ...defaults(), order: result.columns.map((c) => c.letter) };
  await restore();
}
async function setup() {
  leave();
  life.value = new AbortController();
  data.value = undefined;
  busy.value = "";
  initial.value = undefined;
  view.value = defaults();
  code.value = "";
  focusIndex = -1;
  await run(async () => {
    if (route.params.id) {
      await read();
      return;
    }
    await Promise.all([catalog(), historyPage(1)]);
    const members = route.query.papers
      ? String(route.query.papers)
          .split(",")
          .map((s, i) => ({
            paper_id: Number(s),
            review_id: i === 0 ? Number(route.query.review) || null : null,
          }))
      : [];
    initial.value = { members, dimensions: [...dims], question: "" };
    await nextTick();
    if (route.hash === "#history9") document.getElementById("history9")?.scrollIntoView();
  });
}
watch(
  () => route.fullPath,
  () => {
    if (route.path.startsWith("/comparison")) void setup();
  },
  { immediate: true },
);
function edit() {
  const r = data.value!;
  const plan = {
    members: r.columns.map((c) => ({ paper_id: c.paper_id || 0, review_id: c.review_id })),
    dimensions: r.dimensions,
    question: r.question,
  };
  void run(async () => {
    await Promise.all([catalog(), historyPage(1)]);
    initial.value = plan;
    data.value = undefined;
    close();
  });
}
function create(plan?: Plan) {
  void run(async () => {
    const id = await call<number>(plan ? root : path.value + "/refresh", "POST", plan);
    await router.push("/comparison/" + id);
  }, "按篇核验并保存本地矩阵");
}
function rename() {
  const title = prompt("对比标题", data.value?.title)?.trim();
  if (title)
    void run(async () => {
      await call(path.value, "PATCH", { title });
      data.value!.title = title;
    });
}
function remove(id: number) {
  if (confirm("永久删除此对比及综合分析？原论文和精读不受影响。"))
    void run(async () => {
      await call(root + "/" + id, "DELETE");
      if (route.params.id) await router.replace("/comparison");
      else await historyPage(page.value);
    });
}
async function cite(k: string, refs: string[], jump = false) {
  const at = ++attempt;
  if (!item.value)
    focusIndex = Array.from(scroller.value?.querySelectorAll("button") || []).indexOf(
      document.activeElement as HTMLButtonElement,
    );
  item.value = undefined;
  code.value = k;
  links.value = refs;
  error.value = "";
  try {
    const e = await call<Evidence>(path.value + "/citations/" + k);
    if (at !== attempt) return;
    if (jump) {
      savePosition();
      await router.push({ path: "/reader/" + e.paper_id, query: { evidence: e.chunk_id } });
    } else item.value = e;
  } catch (e) {
    if (at === attempt) {
      close();
      fail(e);
      void refresh();
    }
  }
}
function ask(topic: string, letters: string[]) {
  const ids = letters
    .map((l) => cols.value.find((c) => c.letter === l && !c.stale)?.paper_id)
    .filter(Boolean);
  if (!ids.length) return;
  draft.papers = ids.join(",");
  draft.text = topic.endsWith("？") ? topic : "请依据原文说明" + topic + "，逐篇核对差异和证据。";
  savePosition();
  void router.push({ path: "/chat", query: { papers: draft.papers } });
}
async function cancel() {
  const p = preview.value;
  preview.value = undefined;
  if (p) await call(path.value + "/prepare", "DELETE", { ticket: p.ticket }).catch(fail);
}
function generate(keys: string[]) {
  const p = preview.value;
  if (!p) return;
  void run(async () => {
    const controller = new AbortController(),
      signal = life.value.signal;
    stream.value = controller;
    try {
      const response = await postStream(
        path.value + "/stream",
        { ticket: p.ticket, confirmed: true, keys },
        controller.signal,
      );
      const res = await readStream(
        response,
        () => {},
        (s) => {
          if (!signal.aborted) busy.value = s;
        },
      );
      if (res.truncated) throw Error("输出截断，分析未发布");
      view.value.tab = 2;
    } catch (e) {
      if (!signal.aborted)
        error.value = controller.signal.aborted ? "已停止，保留本地矩阵" : (e as Error).message;
    } finally {
      if (!signal.aborted) {
        stream.value = undefined;
        preview.value = undefined;
        data.value = await call<Detail>(path.value);
        await nextTick();
        savePosition();
      }
    }
  }, "等待 DeepSeek 响应");
}
function exportFile(csv: boolean) {
  void run(async () => {
    const r = await call<Detail>(path.value);
    close();
    data.value = r;
    download(
      "PaperFlow-" + r.id + (csv ? ".csv" : ".md"),
      new Blob([output(r, view.value.base, labels, csv)], {
        type: csv ? "text/csv;charset=utf-8" : "text/markdown;charset=utf-8",
      }),
    );
  }, "重新核验访问权");
}
async function refresh() {
  const active = data.value;
  if (!active || busy.value) return;
  const n = ++attempt;
  try {
    const fresh = await call<Detail>(path.value);
    if (n === attempt && active === data.value) {
      data.value = fresh;
      if (fresh.columns.some((c) => c.stale)) preview.value = undefined;
    }
  } catch (e) {
    if (n === attempt) {
      data.value = undefined;
      preview.value = undefined;
      fail(e);
    }
  }
}
// 关闭 SSE 后日志事务有可能晚于第一次读取提交；只轮询本地状态，不重发请求。
watch(
  () => data.value?.state,
  (state, _, cleanup) => {
    if (state !== "running") return;
    const timer = window.setInterval(() => {
      if (!document.hidden && !busy.value) void refresh();
    }, 1200);
    cleanup(() => clearInterval(timer));
  },
);
function visibility() {
  if (document.hidden) close();
  else void refresh();
}
document.addEventListener("visibilitychange", visibility);
onBeforeUnmount(() => {
  leave();
  document.removeEventListener("visibilitychange", visibility);
});
function clear() {
  Object.assign(view.value, { different: false, missing: true, comparable: false, dim: "" });
}
watch(
  view,
  () => {
    if (!busy.value) savePosition();
  },
  { deep: true },
);
</script>
<template>
  <main class="compare9" @keydown.esc="item ? close() : !busy && cancel()">
    <p v-if="error" role="alert">
      {{ error }}
      <button @click="setup">重新加载</button>
      <RouterLink to="/comparison">返回选文</RouterLink>
    </p>
    <p v-if="busy" role="status">
      {{ busy }}…
      <button v-if="stream" @click="stream.abort()">停止生成</button>
    </p>
    <Selector
      v-if="initial && !data"
      :initial="initial"
      :books="books"
      :history="recent"
      :page="page"
      :more="more"
      :signal="life.signal"
      :busy="busy"
      @page="(n) => run(() => historyPage(n))"
      @create="create"
      @remove="remove"
      @reload="run(catalog)"
      @error="(s) => (error = s)"
    />
    <template v-if="data">
      <Confirm
        v-if="preview"
        :offer="preview"
        :data="data"
        :busy="busy"
        @cancel="cancel"
        @generate="generate"
      />
      <template v-else>
        <div class="bar9 top9">
          <RouterLink to="/comparison">选择文献</RouterLink>
          <RouterLink to="/comparison#history9">历史对比</RouterLink>
          <details class="title10">
            <summary>
              {{ data.question && /^\d 篇文献对比$/.test(data.title) ? data.question : data.title }}
            </summary>
            {{ data.question || data.title }}
          </details>
          <button v-if="data.state === 'completed'" class="ink9" @click="view.tab = 2">
            查看分析
          </button>
          <details class="more10">
            <summary>更多</summary>
            <div>
              <button @click="rename">重命名</button>
              <button @click="edit">调整范围</button>
              <button @click="create()">另存新版</button>
              <button @click="remove(data.id)">删除</button>
            </div>
          </details>
          <button
            v-if="data.state !== 'completed'"
            class="ink9"
            :disabled="
              !data.configured ||
              !!busy ||
              data.state === 'running' ||
              data.columns.some((c) => c.stale)
            "
            @click="
              run(async () => {
                close();
                preview = await call<Offer>(path + '/prepare', 'POST');
              })
            "
          >
            核对材料并分析
          </button>
        </div>
        <small v-if="!data.configured">DeepSeek 未配置，本地矩阵、核对与导出可用。</small>
        <small v-if="data.columns.some((c) => c.stale)">
          部分来源失效，相关内容已停用。请调整范围或重新取证。
        </small>
        <small>{{ states[data.state] }}</small>
        <div class="bar9 tabs9">
          <button
            v-for="(name, i) in tabs"
            :key="i"
            :class="{ active: view.tab === i }"
            @click="view.tab = i"
          >
            {{ name }}
          </button>
          <button title="按篇保存全部有效来源到笔记并打开综述提纲" @click="write">
            存入笔记并写综述
          </button>
          <small>导出全部</small>
          <button @click="run(() => file(path + '/export?base=' + view.base, 'xlsx'))">
            Excel
          </button>
          <button @click="exportFile(false)">Markdown</button>
          <button @click="exportFile(true)">CSV</button>
        </div>
        <div v-if="view.tab !== 2" class="bar9 filters9">
          <template v-if="!view.tab">
            <select v-model="view.dim" aria-label="选择维度">
              <option value="">全部所选维度</option>
              <option v-for="d in data.dimensions" :key="d" :value="d">{{ labels[d] }}</option>
            </select>
            <label>
              <input v-model="view.different" type="checkbox" />
              <span title="逐行比较文字内容，不判断语义是否相同">隐藏内容相同的行</span>
            </label>
          </template>
          <template v-else>
            <label>
              基准
              <select v-model="view.base" aria-label="比较基准">
                <option v-for="c in cols" :key="c.letter" :disabled="c.stale">
                  {{ c.letter }}
                </option>
              </select>
            </label>
            <label>
              <input v-model="view.comparable" type="checkbox" />
              只看可比项
            </label>
          </template>
          <label>
            <input v-model="view.missing" type="checkbox" />
            显示缺失项
          </label>
          <button @click="clear">清除筛选</button>
        </div>
        <div ref="scroller" class="scroll9" @scroll="savePosition">
          <Matrix
            v-if="!view.tab"
            :cols="cols"
            :dimensions="data.dimensions.filter((d) => !view.dim || d === view.dim)"
            :different="view.different"
            :missing="view.missing"
            @move="(i) => (view.order = move(view.order, i, i - 1))"
            @cite="cite"
            @ask="ask"
          />
          <Metrics
            v-else-if="view.tab === 1"
            :cols="cols"
            :pairs="data.pairs"
            :base="view.base"
            :comparable="view.comparable"
            :missing="view.missing"
            @cite="cite"
            @ask="ask"
          />
          <Insights v-else :data="data" @cite="cite" @ask="ask" />
        </div>
        <Drawer
          v-if="item"
          :item="item"
          :code="code"
          :refs="links"
          :group="source(cols, code)?.group || ''"
          @close="close"
          @cite="cite"
          @jump="cite(code, links, true)"
        />
      </template>
    </template>
  </main>
</template>
