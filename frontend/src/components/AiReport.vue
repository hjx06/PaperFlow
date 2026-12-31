<script setup lang="ts">
import { ref, reactive, watch, onBeforeUnmount } from "vue";
import { actions as selectionActions, aiStatus, type Availability } from "@/api/ai";
import { range, states, apiParams } from "./desk11";
import { useRoute, useRouter } from "vue-router";
import { download as save } from "./review/map";
import { request, download } from "@/api/http";
const props = defineProps<{ admin?: boolean }>();
const route = useRoute(),
  router = useRouter();
type Metric = number | null;
interface Call {
  user_id: number;
  request_id: string;
  action: Action;
  status: keyof typeof states;
  requested_model: string;
  model: string | null;
  first_ms: Metric;
  elapsed_ms: Metric;
  input_tokens: Metric;
  output_tokens: Metric;
  total_tokens: Metric;
  started_at: string;
  ended_at: string | null;
  error: string | null;
}
interface Report {
  states: Partial<Record<keyof typeof states, number>>;
  modules: Partial<Record<Action, number>>;
  errors: Record<string, number>;
  finished: number;
  percent: Metric;
  refreshed: string;
  usage: { input: Metric; output: Metric; missing_in: number; missing_out: number };
  latency: { first: Metric; nf: number; ne: number; first_bins: number[]; elapsed_bins: number[] };
  trend: { day: string; count: number; tokens: Metric; unknown: number }[];
  count: number;
  successes: number;
  unknown: number;
  tokens: Metric;
  avg_ms: Metric;
  rows: Call[];
}
const empty = () => ({
  start: "",
  end: "",
  status: "",
  action: "",
  model: "",
  request_id: "",
  error: "",
});
const form = reactive(empty());
const filters: Record<string, string> = {
  start: "从",
  end: "至",
  action: "动作",
  model: "模型",
  status: "状态",
  request_id: "编号",
  error: "异常",
};
function drill(k: string, val = "") {
  Object.assign(form, empty(), applied.value, { [k]: val });
  void load();
}
const applied = ref<Record<string, string>>({});
const base = (props.admin ? "/admin" : "") + "/ai/calls";
const report = ref<Report>(),
  page = ref(1),
  busy = ref(false),
  error = ref(""),
  info = ref<Availability>(),
  feedback = ref("");
const size = 8;
const value = (n: Metric) => n ?? "未知";
const time = (s: string) => s.slice(0, 19).replace("T", " ");
let ctrl: AbortController | undefined;
async function csv() {
  try {
    save(
      "PaperFlow-calls.csv",
      await download(base + ".csv?" + new URLSearchParams(applied.value)),
    );
  } catch (e) {
    feedback.value = (e as Error).message;
  }
}
async function copy(id: string) {
  try {
    await navigator.clipboard.writeText(id);
    feedback.value = "已复制编号";
  } catch {
    feedback.value = "请选中编号手动复制";
  }
}
function period(n: number) {
  Object.assign(form, range(n));
  void load();
}
async function load(n = 1, restore = false) {
  const params = apiParams(form);
  if (!restore && n !== 1 && JSON.stringify(params) !== JSON.stringify(applied.value)) n = 1;
  if (!restore) {
    const query = { ...route.query, ...empty(), ...params, page: String(n) };
    const dest = { path: route.path, query };
    if (router.resolve(dest).fullPath !== route.fullPath) {
      await router.push(dest);
      return;
    }
  }
  ctrl?.abort();
  ctrl = new AbortController();
  const { signal } = ctrl;
  busy.value = true;
  error.value = "";
  report.value = undefined;
  try {
    if (form.end && form.start > form.end) throw Error("开始日期不能晚于结束日期");
    if (!info.value)
      void aiStatus()
        .then((r) => (info.value = r))
        .catch(() => {});
    const data = await request<Report>({ url: base, params: { ...params, page: n, size }, signal });
    if (!signal.aborted) {
      const last = Math.max(1, Math.ceil(data.count / size));
      if (n > last) {
        await router.replace({ query: { ...route.query, page: String(last) } });
        return;
      }
      applied.value = params;
      report.value = data;
      page.value = n;
    }
  } catch (e) {
    if (!signal.aborted) error.value = (e as Error).message;
  } finally {
    if (!signal.aborted) busy.value = false;
  }
}
watch(
  () => route.fullPath,
  () => {
    for (const k of Object.keys(form) as (keyof typeof form)[])
      form[k] = String(route.query[k] ?? "");
    if (props.admin && route.query.start === undefined && route.query.end === undefined)
      Object.assign(form, range(7));
    void load(Number(route.query.page) || 1, true);
  },
  { immediate: true },
);
onBeforeUnmount(() => ctrl?.abort());
const errors: Record<string, string> = {
  protocol: "响应格式异常",
  credentials: "凭据无效",
  structure: "内容校验未通过",
  network: "连接中断",
  timeout: "等待超时",
  restart: "服务重启",
  rate_limit: "请求过频",
};
const actions = {
  ...selectionActions,
  rag_qa: "文献问答",
  paper_review: "论文精读",
  paper_compare: "文献对比",
  synthesis: "综述写作",
};
type Action = keyof typeof actions;
</script>
<template>
  <section class="aiReport">
    <h2>{{ admin ? "全站 AI 调用" : "我的 AI 调用" }}</h2>
    <p v-if="info">
      DeepSeek ·
      {{
        info.configured
          ? "已配置 " + info.model + "，未探测连接"
          : "未配置，请联系管理员核对密钥和模型"
      }}
      · 单次 {{ info.selection_limit }} 字，每分钟 {{ info.per_minute }} 次
    </p>
    <div class="period">
      <button @click="period(7)">近 7 天</button>
      <button @click="period(30)">近 30 天</button>
      <button
        @click="
          Object.assign(form, empty());
          load();
        "
      >
        全部时间 · 清除筛选
      </button>
    </div>
    <form @submit.prevent="load()">
      <input v-model="form.start" type="date" aria-label="开始日期" />
      <input v-model="form.end" type="date" aria-label="结束日期" />
      <select v-model="form.action" aria-label="动作">
        <option value="">全部动作</option>
        <option v-for="(label, key) in actions" :key="key" :value="key">{{ label }}</option>
      </select>
      <select v-model="form.status" aria-label="状态">
        <option value="">全部状态</option>
        <option v-for="(label, key) in states" :key="key" :value="key">{{ label }}</option>
      </select>
      <input
        v-model.trim="form.model"
        placeholder="模型全名"
        aria-label="模型全名"
        maxlength="96"
      />
      <input
        v-model.trim="form.request_id"
        placeholder="请求编号"
        maxlength="32"
        aria-label="请求编号"
      />
      <button class="secondary" :disabled="busy">{{ busy ? "查询中…" : "查询" }}</button>
    </form>
    <div v-if="report" class="period">
      已应用 · UTC
      <button v-for="(v, k) in applied" :key="k" @click="drill(String(k))">
        {{ filters[k] }}
        {{
          k === "status"
            ? states[v as keyof typeof states]
            : k === "action"
              ? actions[v as Action]
              : k === "error"
                ? errors[v] || v
                : v
        }}
        ×
      </button>
      <span v-if="!Object.keys(applied).length">全部时间</span>
    </div>
    <p v-if="report && JSON.stringify(apiParams(form)) !== JSON.stringify(applied)" role="status">
      条件尚未查询，导出仍按上方已应用范围。
    </p>
    <p v-if="error" role="alert">{{ error }}</p>
    <template v-else-if="report">
      <p v-if="!report.count">暂无符合条件的调用记录。</p>
      <template v-else>
        <div class="totals">
          <span>
            请求
            <b>{{ report.count }}</b>
          </span>
          <span>
            {{ applied.status ? "仅该状态，非整体完成率" : "当前范围完成率" }} · 完成
            {{ report.successes }} / 已结束 {{ report.finished }}
            <b>{{ report.percent === null ? "暂无数据" : report.percent + "%" }}</b>
          </span>
          <span>
            已知 Token
            <b>{{ value(report.tokens) }}</b>
          </span>
          <span>
            用量未知
            <b>{{ report.unknown }}</b>
          </span>
          <span>
            平均耗时
            <b>{{ report.avg_ms === null ? "—" : Math.round(report.avg_ms) + " ms" }}</b>
          </span>
        </div>
        <p>
          UTC · {{ applied.start || "最早" }} 至 {{ applied.end || "最近" }}（含当日） ·
          {{ time(report.refreshed) }} 更新 · 已结束 {{ report.finished }} 次
        </p>
        <div class="period">
          <button v-for="(label, k) in states" :key="k" @click="drill('status', String(k))">
            {{ label }} {{ report.states[k] ?? 0 }}
          </button>
        </div>
        <p>
          已知输入 {{ value(report.usage.input) }}（缺 {{ report.usage.missing_in }}） · 输出
          {{ value(report.usage.output) }}（缺 {{ report.usage.missing_out }}） ·
          含中止和失败的已知用量
        </p>
        <div class="period">
          <button v-for="(n, k) in report.modules" :key="k" @click="drill('action', String(k))">
            {{ actions[k] }} {{ n }}
          </button>
        </div>
        <p>
          异常分类　
          <button
            v-for="(n, k) in report.errors"
            :key="k"
            class="link"
            @click="drill('error', String(k))"
          >
            {{ errors[k] || k }} {{ n }} ↗　
          </button>
          {{ Object.keys(report.errors).length ? "" : "无" }}
        </p>
        <details>
          <summary>首字与总耗时分布</summary>
          <div class="records" tabindex="0">
            <table>
              <caption>响应耗时 · 毫秒（窄屏横滑）</caption>
              <thead>
                <tr>
                  <th>阶段</th>
                  <th>样本</th>
                  <th>均值</th>
                  <th>不足 1 秒</th>
                  <th>1 至不足 10 秒</th>
                  <th>10 秒及以上</th>
                </tr>
              </thead>
              <tbody>
                <tr
                  v-for="r in [
                    ['首字', report.latency.nf, report.latency.first, ...report.latency.first_bins],
                    ['全程', report.latency.ne, report.avg_ms, ...report.latency.elapsed_bins],
                  ]"
                  :key="String(r[0])"
                >
                  <td v-for="(v, i) in r" :key="i">
                    {{ typeof v === "number" ? Math.round(v) : (v ?? "—") }}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </details>
        <details>
          <summary>每日请求 · 最近 366 个有记录的日期，空白日期未列出</summary>
          <div class="records" style="max-height: 215px" tabindex="0">
            <table>
              <thead>
                <tr>
                  <th>日期</th>
                  <th>请求次数</th>
                  <th>已知 Token</th>
                  <th>缺失</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="r in report.trend" :key="r.day">
                  <td>{{ r.day }}</td>
                  <td>
                    {{ r.count }}
                    <meter :value="r.count" :max="Math.max(...report.trend.map((t) => t.count))" />
                  </td>
                  <td>{{ value(r.tokens) }}</td>
                  <td>{{ r.unknown }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </details>
        <button class="secondary" @click="csv">按查询条件导出 CSV · 最近 5000 条</button>
        <span role="status">{{ feedback }}</span>
        <div class="records" tabindex="0">
          <table>
            <thead>
              <tr>
                <th>开始时间 · UTC</th>
                <th v-if="admin">用户 ID</th>
                <th>动作</th>
                <th>请求 / 实际模型</th>
                <th>状态</th>
                <th>首字 / 总耗时 ms</th>
                <th>输入 / 输出 / 总 Token</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="r in report.rows" :key="r.request_id">
                <td>
                  <details>
                    <summary>{{ time(r.started_at) }}</summary>
                    {{ r.request_id }}
                    <button @click="copy(r.request_id)">复制编号</button>
                    <br />
                    结束 {{ r.ended_at ? time(r.ended_at) : "—" }}
                  </details>
                </td>
                <td v-if="admin">{{ r.user_id }}</td>
                <td>{{ actions[r.action] }}</td>
                <td>
                  {{ r.requested_model }}
                  <br />
                  {{ r.model || "未返回" }}
                </td>
                <td>
                  {{ states[r.status] }}
                  <small v-if="r.error">· {{ errors[r.error] || r.error }}</small>
                </td>
                <td>{{ value(r.first_ms) }} / {{ value(r.elapsed_ms) }}</td>
                <td>
                  {{ value(r.input_tokens) }} / {{ value(r.output_tokens) }} /
                  {{ value(r.total_tokens) }}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <footer>
          <button :disabled="busy || page === 1" @click="load(page - 1)">上一页</button>
          {{ page }} / {{ Math.max(1, Math.ceil(report.count / size)) }}
          <button :disabled="busy || page * size >= report.count" @click="load(page + 1)">
            下一页
          </button>
        </footer>
        <p>
          按 UTC
          开始日期统计。完成占比为已完成数除以已结束数，含停止、截断与失败，排除进行中。展开时间查看调用编号。
        </p>
      </template>
    </template>
  </section>
</template>
<style scoped>
.period {
  display: flex;
  gap: 12px;
  flex-wrap: wrap;
  margin: 12px 0;
}
.period button,
summary {
  color: var(--accent);
  cursor: pointer;
}
meter {
  accent-color: var(--accent);
}
caption {
  text-align: left;
}
.records {
  margin: 16px 0;
}
.records td {
  max-width: none;
}
.aiReport {
  margin-top: 30px;
  min-width: 0;
  max-width: 100%;
  font-size: 13px;
  font-variant-numeric: tabular-nums;
}
h2 {
  font: 600 24px var(--serif);
}
p {
  color: var(--muted);
  margin: 10px 0;
}
form,
.totals,
footer {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  margin: 16px 0;
}
form input,
form select {
  width: auto;
  min-width: 0;
  max-width: 150px;
  height: 36px;
}
.totals {
  padding: 16px 0;
  border-block: 1px solid var(--line);
  justify-content: space-between;
  color: var(--muted);
}
b {
  font: 600 19px var(--serif);
  color: var(--text);
  margin-left: 5px;
}
.records {
  overflow: auto;
}
table {
  width: 100%;
  white-space: nowrap;
  text-align: left;
}
td,
th {
  border-bottom: 1px solid var(--line);
  padding: 9px 12px 9px 0;
}
th,
small {
  color: var(--muted);
}
summary,
footer button {
  cursor: pointer;
  color: var(--accent);
}
footer {
  justify-content: flex-end;
}
button:disabled {
  opacity: 0.5;
}
</style>
