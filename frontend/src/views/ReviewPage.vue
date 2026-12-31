<script setup lang="ts">
import Capture from "@/components/writing/Capture.vue";
import { computed, ref, watch, onBeforeUnmount, nextTick } from "vue";
import { useRouter, useRoute, onBeforeRouteLeave } from "vue-router";
import { BookOpenText, Network, X } from "lucide-vue-next";
import { request, postStream } from "@/api/http";
import { readStream } from "@/api/ai";
import { type Catalog, type Job, labels as jobs, running, type Evidence } from "@/api/retrieval";
import { states, labels, type Version, type Entry, type Preview, type Index } from "@/api/review";
import ReviewMap from "@/components/review/ReviewMap.vue";
import { markdown, sections, download } from "@/components/review/map";
import { useAuth } from "@/stores/auth";
import { useReviewQuestion } from "@/stores/review";
import "@/styles/review.css";
const auth = useAuth();
const route = useRoute(),
  router = useRouter(),
  draft = useReviewQuestion();
const pid = computed(() => Number(route.params.id)),
  map = computed(() => route.path.startsWith("/mindmap"));
const catalog = ref<Catalog>(),
  filter = ref(""),
  data = ref<Index>(),
  v = ref<Version>(),
  job = ref<Job>(),
  page = ref(1),
  preview = ref<Preview>(),
  chosen = ref<string[]>([]),
  source = ref<Evidence>(),
  selected = ref(0),
  stale = ref(false);
const drawer = ref(false),
  directory = ref(false),
  busy = ref(""),
  error = ref(""),
  target = ref<string>(),
  mapEditor = ref<InstanceType<typeof ReviewMap>>(),
  body = ref<HTMLElement>();
const path = computed(() => "/papers/" + pid.value);
const included = computed(
  () => preview.value?.items.filter((e) => chosen.value.includes(e.chunk_id)) || [],
);
const refs = computed(
  () =>
    preview.value?.refs.filter((_, i) => chosen.value.includes(preview.value!.items[i].chunk_id)) ||
    [],
);
const cost = computed(() => refs.value.reduce((a, b) => a + b.cost, 0));
const missing = computed(
  () => preview.value?.coverage.groups.filter((g) => !refs.value.some((e) => e.group === g)) || [],
);
const title = computed(() =>
  [
    data.value?.paper.title,
    data.value?.paper.authors,
    data.value?.paper.venue,
    data.value?.paper.year,
    data.value?.paper.doi,
  ]
    .filter(Boolean)
    .join(" · "),
);
const report = computed(() => (v.value?.report ? sections(v.value.report, labels) : []));
let life = new AbortController(),
  stream: AbortController | undefined,
  timer = 0,
  attempt = 0;
function close() {
  drawer.value = false;
  directory.value = false;
  source.value = undefined;
  attempt++;
}
function stop() {
  stream?.abort();
}
function leave() {
  stop();
  life.abort();
  clearTimeout(timer);
  close();
}
async function verify() {
  const active = v.value;
  if (document.hidden) {
    source.value = undefined;
    attempt++;
    return;
  }
  if (!active || busy.value) return;
  try {
    active.stale = (await get<Version>("/reviews/" + active.id)).stale;
  } catch (e) {
    if (active === v.value) {
      active.stale = true;
      fail(e);
    }
  }
}
document.addEventListener("visibilitychange", verify);
onBeforeUnmount(() => {
  leave();
  document.removeEventListener("visibilitychange", verify);
});
onBeforeRouteLeave(() => {
  if (auth.user && busy.value && stream && !confirm("离开将停止生成，继续吗？")) return false;
});
function fail(e: unknown) {
  if (!life.signal.aborted && (e as Error).name !== "CanceledError")
    error.value = (e as Error).message;
}
function get<T>(url: string) {
  return request<T>({ url, signal: life.signal });
}
async function status() {
  const signal = life.signal;
  const j = await get<Job>(path.value + "/index");
  if (signal.aborted) return;
  job.value = j;
  clearTimeout(timer);
  if (running(j)) timer = window.setTimeout(() => status().catch(fail), 1600);
}
async function list(n = 1) {
  const signal = life.signal;
  const d = await get<Index>(path.value + "/reviews?page=" + n);
  if (!signal.aborted) {
    data.value = d;
    page.value = n;
  }
}
async function refresh() {
  leave();
  life = new AbortController();
  const signal = life.signal;
  busy.value = "读取中";
  error.value = "";
  v.value = undefined;
  preview.value = undefined;
  data.value = undefined;
  job.value = undefined;
  target.value = history.state?.node;
  stale.value = false;
  try {
    if (!route.params.id) {
      catalog.value = await get<Catalog>("/retrieval/status");
      return;
    }
    if (!Number.isSafeInteger(pid.value) || pid.value < 1) throw Error("无效文献编号");
    await Promise.all([list(), status()]);
    if (signal.aborted) return;
    const preferred = Number(route.query.v) || Number(sessionStorage.getItem(storageKey()));
    let key =
      preferred ||
      (data.value as Index | undefined)?.items.find((e) =>
        ["completed", "outline"].includes(e.state),
      )?.id;
    if (!key) return;
    let version: Version;
    try {
      version = await get<Version>("/reviews/" + key);
    } catch (e) {
      if (route.query.v || signal.aborted) throw e;
      sessionStorage.removeItem(storageKey());
      key = (data.value as Index | undefined)?.items.find((e) =>
        ["completed", "outline"].includes(e.state),
      )?.id;
      if (!key) return;
      version = await get<Version>("/reviews/" + key);
    }
    if (signal.aborted) return;
    if (version.paper_id !== pid.value) throw Error("论文与版本不匹配");
    v.value = version;
    sessionStorage.setItem(storageKey(), String(version.id));
    await nextTick();
    if (target.value && !map.value)
      document.getElementById("item-" + target.value)?.scrollIntoView({ block: "center" });
    else if (body.value)
      body.value.scrollTop =
        history.state.reviewTop ?? Number(sessionStorage.getItem("pf-review-top-" + version.id));
  } catch (e) {
    if (!signal.aborted) fail(e);
  } finally {
    if (!signal.aborted) {
      busy.value = "";
      const ids = history.state?.previewIds;
      if (Array.isArray(ids) && data.value) {
        history.replaceState({ ...history.state, previewIds: null }, "");
        await prepare();
        if (!signal.aborted) chosen.value = chosen.value.filter((i) => ids.includes(i));
      }
    }
  }
}
function rememberTop() {
  if (body.value && v.value && auth.user) {
    sessionStorage.setItem("pf-review-top-" + v.value.id, String(body.value.scrollTop));
    history.replaceState({ ...history.state, reviewTop: body.value.scrollTop, node: "" }, "");
  }
}
function storageKey() {
  return "pf-review-" + pid.value;
}
watch(
  () => route.fullPath,
  () => {
    if (/^\/(review|mindmap)(\/|$)/.test(route.path)) void refresh();
  },
  { immediate: true },
);
async function open(key: number, asMap = map.value, node?: string) {
  if (busy.value) return;
  const loc = {
    path: (asMap ? "/mindmap/" : "/review/") + pid.value,
    query: { v: String(key) },
    state: { node: node || "" },
  };
  if (router.resolve(loc).fullPath === route.fullPath) {
    if (mapEditor.value?.guard() === false) return;
    await refresh();
  } else await router.push(loc);
}
async function build() {
  busy.value = "提交建库";
  try {
    await request({ url: path.value + "/index?rebuild=true", method: "POST", signal: life.signal });
    await status();
  } catch (e) {
    fail(e);
  } finally {
    busy.value = "";
  }
}
async function prepare() {
  if (busy.value || preview.value) return;
  const signal = life.signal;
  close();
  error.value = "";
  busy.value = "正在本机按章节检索";
  try {
    const p = await request<Preview>({
      url: path.value + "/reviews/prepare",
      method: "POST",
      signal,
      timeout: 180000,
    });
    if (!signal.aborted) {
      preview.value = p;
      chosen.value = p.items.map((e) => e.chunk_id);
    }
  } catch (e) {
    if (!signal.aborted) fail(e);
  } finally {
    if (!signal.aborted) busy.value = "";
  }
}
async function cancel() {
  const p = preview.value;
  if (!p) return;
  preview.value = undefined;
  try {
    await request({ url: "/reviews/" + p.id, method: "DELETE", signal: life.signal });
  } catch (e) {
    fail(e);
  }
}
async function generate(local: boolean) {
  const p = preview.value;
  if (!p || busy.value || !included.value.length || (!local && !p.configured)) return;
  const signal = life.signal;
  const payload = { ticket: p.ticket, confirmed: true, ids: included.value.map((e) => e.chunk_id) };
  busy.value = local ? "保存本地提纲" : "等待模型响应";
  error.value = "";
  try {
    if (local)
      await request({ url: path.value + "/mindmaps", method: "POST", data: payload, signal });
    else {
      stream = new AbortController();
      const resp = await postStream(path.value + "/reviews/stream", payload, stream.signal);
      const result = await readStream(
        resp,
        () => {},
        (s) => {
          if (!signal.aborted) busy.value = s;
        },
      );
      if (result.truncated) throw Error("输出被截断，未发布报告");
    }
    if (!signal.aborted) {
      busy.value = "";
      preview.value = undefined;
      await open(p.id, local);
    }
  } catch (e) {
    if (!signal.aborted) {
      error.value = stream?.signal.aborted ? "已停止，原版本保留" : (e as Error).message;
      preview.value = undefined;
      await list().catch(fail);
    }
  } finally {
    if (!signal.aborted) {
      stream = undefined;
      busy.value = "";
    }
  }
}
async function remove(e: Entry) {
  if (!confirm("永久删除这个版本及其导图？") || mapEditor.value?.guard() === false) return;
  try {
    await request({ url: "/reviews/" + e.id, method: "DELETE", signal: life.signal });
    if (v.value?.id === e.id || Number(route.query.v) === e.id) {
      sessionStorage.removeItem(storageKey());
      v.value = undefined;
      await nextTick();
      if (route.query.v) await router.replace(route.path);
      else await refresh();
    } else await list(page.value);
  } catch (err) {
    fail(err);
  }
}
async function cite(n: number, jump = false) {
  const at = ++attempt,
    key = v.value?.id;
  if (!key) return;
  selected.value = n;
  source.value = undefined;
  try {
    const e = await get<Evidence>("/reviews/" + key + "/citations/" + n);
    if (at !== attempt || life.signal.aborted) return;
    if (jump) await original(e);
    else source.value = e;
  } catch (e) {
    if (at === attempt) {
      fail(e);
      if (v.value) v.value.stale = true;
      stale.value = true;
    }
  }
}
async function original(e: Evidence) {
  history.replaceState(
    {
      ...history.state,
      reviewTop: body.value?.scrollTop || 0,
      node: "",
      previewIds: preview.value ? [...chosen.value] : null,
    },
    "",
  );
  await router.push({ path: "/reader/" + pid.value, query: { evidence: e.chunk_id } });
}
function ask(text: string) {
  draft.paper = pid.value;
  draft.text = text;
  router.push({ path: "/chat", query: { papers: String(pid.value) } });
}
async function exportReport() {
  const active = v.value;
  if (!active) return;
  try {
    active.stale = (await get<Version>("/reviews/" + active.id)).stale;
  } catch (e) {
    fail(e);
    return;
  }
  if (v.value !== active) return;
  if (v.value)
    download(
      "Review-" + v.value.id + ".md",
      new Blob([markdown(v.value, title.value, labels)], { type: "text/markdown;charset=utf-8" }),
    );
}
</script>
<template>
  <div class="review" @keydown.esc="close">
    <div v-if="!route.params.id" class="pickPaper">
      <h1>论文精读</h1>
      <input v-model="filter" placeholder="搜索个人文献" aria-label="搜索个人文献" />
      <RouterLink
        v-for="p in catalog?.papers.filter((e) =>
          e.title.toLowerCase().includes(filter.toLowerCase()),
        )"
        :key="p.id"
        :to="route.path + '/' + p.id"
      >
        {{ p.title }}
        <small>{{ p.status ? "已建索引" : "未建索引" }}</small>
      </RouterLink>
      <RouterLink to="/library">前往文献库 ↗</RouterLink>
    </div>
    <template v-if="data">
      <div class="lineTools reviewHead">
        <RouterLink to="/review">精读</RouterLink>
        <RouterLink
          :to="{
            path: '/comparison',
            query: { papers: String(pid), review: v?.report ? String(v.id) : undefined },
          }"
        >
          加入对比
        </RouterLink>
        <strong :title="data.paper.title">{{ data.paper.title }}</strong>
        <button
          :class="{ on: !map }"
          @click="v ? open(v.id, false) : router.push('/review/' + pid)"
        >
          <BookOpenText />
          报告
        </button>
        <button :class="{ on: map }" @click="v ? open(v.id, true) : router.push('/mindmap/' + pid)">
          <Network />
          导图
        </button>
        <button @click="drawer = !drawer">历史 {{ v ? "· V" + v.id : "" }}</button>
        <button class="ink" :disabled="!!busy || !!preview || !job?.active" @click="prepare">
          {{ v ? "重新准备" : "预览证据" }}
        </button>
      </div>
      <p v-if="job" class="job">
        {{ jobs[job.status] }} {{ job.error }}
        <span v-if="running(job)">{{ job.done }} / {{ job.total }} · 建库完成后可预览</span>
        <button v-else-if="job.status !== 'ready'" :disabled="!!busy" @click="build">
          {{
            job.status === "none"
              ? "建立索引"
              : job.status === "empty"
                ? "请换用文字版 PDF 或重试"
                : "重建索引"
          }}
        </button>
        <span v-if="v">· {{ states[v.state] }} V{{ v.id }} · {{ v.model || "未调用模型" }}</span>
      </p>
      <section v-if="drawer" class="reviewDrawer">
        <button @click="close">关闭历史</button>
        <div v-for="e in data.items" :key="e.id" class="historyEntry">
          <button
            :disabled="!['outline', 'completed'].includes(e.state)"
            @click="open(e.id, e.state === 'outline')"
          >
            V{{ e.id }} · {{ states[e.state] }}
          </button>
          <small>{{ e.created.replace("T", " ") }} {{ e.error }}</small>
          <button :disabled="e.state === 'running'" @click="remove(e)">删除版本</button>
        </div>
        <button v-if="page > 1" @click="list(page - 1)">上一页</button>
        <button v-if="data.more" @click="list(page + 1)">下一页</button>
        <button @click="list(page)">刷新历史</button>
      </section>
    </template>
    <p v-if="error" role="alert">
      {{ error }}
      <RouterLink to="/library">文献库</RouterLink>
      <button @click="mapEditor?.guard() !== false && refresh()">重新加载</button>
    </p>
    <p v-if="busy" role="status">
      {{ busy }}…
      <button v-if="stream" @click="stop">停止生成</button>
    </p>
    <p v-if="v?.stale || stale" role="alert">引用已失效，保留历史内容。请重新准备证据。</p>
    <section v-if="preview" class="previewSheet">
      <div class="lineTools">
        <b>本地证据预览 · {{ preview.coverage.mode }}</b>
        <button :disabled="!!busy" @click="cancel">取消预览</button>
      </div>
      <p>
        {{ chosen.length }} / {{ preview.items.length }} 条 · 覆盖
        {{ new Set(refs.map((s) => s.page)).size }} / {{ preview.coverage.pages }} 页 · {{ cost }} /
        {{ preview.coverage.budget }} 字符 · 约 {{ Math.ceil(cost * 0.75) }} 输入
        Token（仅摘录粗估）
      </p>
      <small>
        共 {{ preview.coverage.chunks }} 块，未选或跳过
        {{ preview.coverage.chunks - chosen.length }} 块。整块保留，无截短。未覆盖章节 ·
        {{ missing.join("、") || "无" }}。请核对多栏顺序、表格和公式，不支持 OCR。
      </small>
      <div class="excerpts">
        <article v-for="(e, i) in preview.items" :key="e.chunk_id">
          <label>
            <input v-model="chosen" :disabled="!!busy" type="checkbox" :value="e.chunk_id" />
            {{ preview.refs[i].group }} · 第 {{ e.page }} 页 · {{ e.section }}
          </label>
          <blockquote>{{ e.text }}</blockquote>
          <button :disabled="!!busy" @click="original(e)">查看原文 ↗</button>
        </article>
      </div>
      <p>
        确认后仅向 DeepSeek（{{ preview.model }}）发送勾选原文、章节、页码、编号和任务说明，最多输出
        {{ preview.coverage.output }} Token。一次请求可能计费，新版本保留已有报告和手动编辑。预览 10
        分钟有效。
      </p>
      <p v-if="!preview.configured">未配置密钥，可免费建立本地章节提纲。</p>
      <div class="lineTools">
        <button :disabled="!chosen.length || !!busy" @click="generate(true)">
          建立本地章节提纲
        </button>
        <button
          class="ink"
          :disabled="!chosen.length || !!busy || !preview.configured"
          @click="generate(false)"
        >
          确认生成精读报告
        </button>
      </div>
    </section>
    <template v-if="v && data">
      <ReviewMap
        v-if="map"
        v-show="!preview"
        :key="v.id"
        ref="mapEditor"
        :version="v"
        :target="target"
        @cite="cite"
        @reload="refresh"
        @report="open(v.id, false, $event)"
      />
      <div v-else-if="v.report" v-show="!preview" class="reportBody">
        <div class="lineTools">
          <button @click="directory = !directory">目录</button>
          <button @click="exportReport">导出报告 Markdown</button>
        </div>
        <div v-if="directory" class="reviewDrawer left">
          <button @click="directory = false">关闭目录</button>
          <button
            v-for="s in report"
            :key="s.key"
            class="outlineItem"
            @click="
              body?.querySelector('#sec-' + s.key)?.scrollIntoView();
              directory = false;
            "
          >
            {{ s.name }}
          </button>
        </div>
        <div ref="body" class="reportScroll" @scroll="rememberTop">
          <h1>{{ data.paper.title }}</h1>
          <p>
            {{
              [data.paper.authors, data.paper.year, data.paper.venue, data.paper.doi]
                .filter(Boolean)
                .join(" · ")
            }}
          </p>
          <small>
            覆盖 {{ new Set(v.refs.map((r) => r.page)).size }} / {{ data.paper.pages }} 页 ·
            编号用于回查来源，结论仍需核实。
          </small>
          <section v-for="s in report" :id="'sec-' + s.key" :key="s.key">
            <h2>{{ s.name }}</h2>
            <p v-if="!s.rows.length">所选证据未覆盖</p>
            <div v-else-if="s.key === 'results'" class="tableScroll">
              <table>
                <thead>
                  <tr>
                    <th
                      v-for="h in [
                        '数据集',
                        '条件',
                        '方法',
                        '指标',
                        '数值',
                        '单位',
                        '中文说明',
                        '核对',
                        '来源',
                      ]"
                      :key="h"
                    >
                      {{ h }}
                    </th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="(r, i) in v.report.results" :id="'item-results-' + i" :key="i">
                    <td
                      v-for="(field, j) in [
                        r.dataset,
                        r.setting,
                        r.method,
                        r.metric,
                        r.value,
                        r.unit,
                        r.note,
                        r.pending ? '待核实' : '原文有对应字段',
                      ]"
                      :key="j"
                    >
                      {{ field || "—" }}
                    </td>
                    <td>
                      <Capture
                        kind="review"
                        :parent="v.id"
                        :codes="r.refs"
                        :summary="[r.dataset, r.method, r.metric, r.value, r.unit].join(' ')"
                      />
                      <button v-for="n in r.refs" :key="n" @click="cite(n)">[{{ n }}]</button>
                      <button @click="open(v.id, true, 'results-' + i)">导图</button>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
            <p v-for="r in s.key === 'results' ? [] : s.rows" :id="'item-' + r.id" :key="r.id">
              <small>{{ r.kind }}</small>
              {{ r.text }}
              <button v-for="n in r.refs" :key="n" class="reviewRef" @click="cite(n)">
                [{{ n }}]
              </button>
              <Capture
                v-if="r.refs.length"
                kind="review"
                :parent="v.id"
                :codes="r.refs"
                :summary="r.text"
              />
              <button v-if="s.key === 'questions'" @click="ask(r.text)">带入问答</button>
              <button @click="open(v.id, true, r.id)">导图 ↗</button>
            </p>
          </section>
        </div>
      </div>
      <div v-else-if="!preview" class="reviewEmpty">
        此版本为本地章节提纲，未生成 AI 报告。
        <button @click="open(v.id, true)">打开导图</button>
      </div>
    </template>
    <div v-else-if="data && !busy && !preview" class="reviewEmpty">
      <h1>{{ data.paper.title }}</h1>
      选择“预览证据”核对材料，可生成报告或仅在本地整理章节提纲。
    </div>
    <section v-if="source" class="reviewDrawer">
      <button @click="close">
        <X />
        关闭来源
      </button>
      <h2>[{{ selected }}] {{ source.title }}</h2>
      <p>{{ source.section || v?.refs[selected - 1]?.group }} · 第 {{ source.page }} 页</p>
      <blockquote>{{ source.text }}</blockquote>
      <button @click="cite(selected, true)">查看原文 ↗</button>
    </section>
  </div>
</template>
