<script setup lang="ts">
import { ref, reactive, onMounted } from "vue";
import { actions as selectionActions, aiStatus, type Availability } from "@/api/ai";
import { request } from "@/api/http";
const props = defineProps<{ admin?: boolean }>();
const states = {
  running: "进行中",
  completed: "已完成",
  failed: "失败",
  truncated: "截断",
  stopped: "已停止",
};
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
  count: number;
  successes: number;
  unknown: number;
  tokens: Metric;
  avg_ms: Metric;
  rows: Call[];
}
const form = reactive({ start: "", end: "", status: "", action: "", model: "" });
const report = ref<Report>(),
  page = ref(1),
  busy = ref(false),
  error = ref(""),
  info = ref<Availability>();
const size = 8;
const time = (s: string) => s.slice(0, 19).replace("T", " ");
const value = (n: Metric) => n ?? "未返回";
async function load(n = 1) {
  if (busy.value) return;
  error.value = "";
  if (form.end && form.start > form.end) {
    error.value = "开始日期不能晚于结束日期";
    return;
  }
  busy.value = true;
  try {
    const params = Object.fromEntries(Object.entries(form).filter(([, v]) => v.trim()));
    const [status, data] = await Promise.all([
      aiStatus(),
      request<Report>({
        url: (props.admin ? "/admin" : "") + "/ai/calls",
        params: { ...params, page: n, size },
      }),
    ]);
    info.value = status;
    report.value = data;
    page.value = n;
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    busy.value = false;
  }
}
onMounted(() => load());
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
      <button class="secondary" :disabled="busy">{{ busy ? "查询中…" : "查询" }}</button>
    </form>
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
            成功率
            <b>{{ ((100 * report.successes) / report.count).toFixed(1) }}%</b>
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
        <div class="records">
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
                  <small v-if="r.error">· {{ r.error }}</small>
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
          {{ page }} / {{ Math.ceil(report.count / size) }}
          <button :disabled="busy || page * size >= report.count" @click="load(page + 1)">
            下一页
          </button>
        </footer>
        <p>
          按 UTC
          开始日期统计。成功率为已完成数除以全部请求数，停止、截断、失败和进行中均计入分母。展开时间查看调用编号。
        </p>
      </template>
    </template>
  </section>
</template>
<style scoped>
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
