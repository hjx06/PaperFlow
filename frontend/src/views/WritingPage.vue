<script setup lang="ts">
import { ref, computed, nextTick, onBeforeUnmount, watch } from "vue";
import { useRouter, useRoute, onBeforeRouteLeave } from "vue-router";
import {
  api,
  bundle,
  type Doc,
  type Edition,
  type Note,
  type Sources,
  type Offer,
  type Section,
  type Para,
} from "@/api/writing";
import { postStream } from "@/api/http";
import { readStream } from "@/api/ai";
import type { Results } from "@/api/retrieval";
import { section, paragraph, order, changed, moveBy, risk } from "@/components/writing/structure";
import { auditRows, revisionDelta, groupPages, budgets } from "@/components/writing/evidence";
const siblings = ref<string[]>([]);
import Evidence from "@/components/writing/Evidence.vue";
import { lengthOf } from "@/components/writing/evidence";
import Bibliography from "@/components/writing/Bibliography.vue";
import Proof from "@/components/writing/Proof.vue";
import Consent from "@/components/writing/Consent.vue";
import Export from "@/components/writing/Export.vue";
import "@/styles/writing.css";
const router = useRouter();
const confirm = window.confirm.bind(window);
const route = useRoute();
const doc = ref<Doc>(),
  src = ref<Sources>({}),
  ns = ref<Note[]>([]),
  historyList = ref<Edition["versions"]>([]),
  recent = ref<
    { id: number; title: string; updated: string; question?: string; revision: number }[]
  >([]),
  page = ref(1);
const id = ref(0),
  rev = ref(0),
  past = ref(0),
  dirty = ref(false),
  preview = ref(false),
  before = ref<Doc>(),
  busy = ref(""),
  error = ref(""),
  proof = ref(""),
  offer = ref<Offer>(),
  status = ref(""),
  stream = ref<AbortController>();
const list = ref<{ id: number; title: string }[]>([]),
  query = ref(""),
  chosen = ref<number[]>([]),
  search = ref(""),
  extra = ref<Results["items"]>([]),
  paper = ref(0),
  catalog = ref<{ id: number; title: string }[]>([]);
const path = computed(() => "/syntheses/" + id.value),
  refs = computed(() => (doc.value ? order(doc.value, src.value) : []));
const undo = ref<Doc[]>([]);
let last = "";
function undoChange() {
  const val = undo.value.pop();
  if (val) {
    loading = true;
    doc.value = val;
    last = JSON.stringify(val);
    dirty.value = true;
    void nextTick(() => {
      loading = false;
    });
  }
}
function rememberCaret(event: Event) {
  const el = event.target as HTMLTextAreaElement;
  if (!id.value || past.value || !el.closest(".para10")) return;
  sessionStorage.setItem(
    "pf-review-caret-" + id.value,
    JSON.stringify([el.closest(".para10")?.id, el.selectionStart, el.selectionEnd]),
  );
}
function resume() {
  const raw = sessionStorage.getItem("pf-review-caret-" + id.value);
  if (!raw || past.value || preview.value) return;
  const [key, a, b] = JSON.parse(raw);
  const el = document.getElementById(key)?.querySelector("textarea");
  if (el) {
    el.focus({ preventScroll: true });
    el.setSelectionRange(a, b);
    el.scrollIntoView({ block: "center" });
  }
}
function goChapter(key: string) {
  rail.value = false;
  document.getElementById("chapter-" + key)?.scrollIntoView({ block: "start" });
}
const focused = ref(false);
const panel = ref(""),
  moreTools = ref(false),
  rail = ref(false);
const countText = computed(
  () =>
    doc.value?.sections.reduce(
      (n, s) =>
        n +
        s.paragraphs
          .filter((p) => p.kind !== "待考证")
          .reduce((a, p) => a + lengthOf(p.text, doc.value!.language), 0),
      0,
    ) || 0,
);
function sectionRefs(s: Section) {
  return [
    ...new Set([
      ...ns.value.filter((n) => s.notes.includes(n.id)).flatMap((n) => n.refs),
      ...s.paragraphs.flatMap((p) => p.refs),
    ]),
  ].filter((k) => doc.value?.refs.includes(k) && src.value[k]);
}
async function locate(key: string) {
  panel.value = "";
  await nextTick();
  const el = document.getElementById(key);
  el?.focus({ preventScroll: true });
  el?.scrollIntoView({ block: "center" });
}
function togglePanel(mode: string) {
  panel.value = panel.value === mode ? "" : mode;
  nextTick(() => document.querySelector(".audit10")?.scrollIntoView({ block: "start" }));
}
const readOnly = computed(() => !!past.value || preview.value);
let loading = false,
  closed = false;
function editText(p: Para, event: Event) {
  if ((event as InputEvent).isComposing) return;
  const value = (event.target as HTMLTextAreaElement).value;
  if (value !== p.text) {
    p.text = value;
    changed(p);
  }
}
function editRef(p: Para, k: string, event: Event) {
  p.refs = (event.target as HTMLInputElement).checked
    ? [...new Set([...p.refs, k])]
    : p.refs.filter((x) => x !== k);
  changed(p);
}
function number(k: string) {
  return refs.value.findIndex((x) => x.paper_id === src.value[k]?.paper_id) + 1;
}
function fail(e: unknown) {
  error.value = (e as Error).message;
}
async function run(fn: () => Promise<void>, msg = "正在读取…") {
  if (busy.value) return;
  error.value = "";
  busy.value = msg;
  try {
    await fn();
  } catch (e) {
    fail(e);
  } finally {
    busy.value = "";
  }
}
async function recentPage(n: number) {
  recent.value = await api("/syntheses?page=" + n);
  page.value = n;
}
const topicFilter = ref("");
const topics = ref<{ id: number; name: string }[]>([]);
const keyword = ref(false);
const notePage = ref(1);
async function pick(n = 1) {
  list.value = (
    await api<{ items: typeof list.value }>(
      "/notes?q=" +
        encodeURIComponent(query.value) +
        "&page=" +
        n +
        (topicFilter.value ? "&topic=" + topicFilter.value : ""),
    )
  ).items;
  notePage.value = n;
}
async function useNotes(ids: number[], append = false) {
  if (!ids.length) {
    if (append && doc.value) {
      doc.value.notes = [];
      for (const s of doc.value.sections) s.notes = [];
    }
    ns.value = [];
    return;
  }
  const r = await bundle(ids);
  if (append && doc.value) {
    doc.value.notes = ids;
    for (const s of doc.value.sections) s.notes = s.notes.filter((i) => ids.includes(i));
    doc.value.refs = [
      ...new Set([
        ...doc.value.refs,
        ...r.notes.flatMap((n) => n.refs).filter((k) => r.sources[k]),
      ]),
    ];
    Object.assign(src.value, r.sources);
  }
  ns.value = r.notes;
}
function url() {
  if (!closed && String(route.query.id) !== String(id.value))
    void router.replace({ path: "/reviews", query: { id: id.value } });
}
async function load(key: number, v = 0) {
  const r = await api<Edition>("/syntheses/" + key + "?v=" + v);
  if (closed) return;
  loading = true;
  undo.value = [];
  id.value = key;
  rev.value = r.current;
  past.value = v === r.current ? 0 : v;
  panel.value = "";
  doc.value = r.doc;
  doc.value.strategy ??= "比较不同方法";
  doc.value.bibliography ??= {};
  src.value = r.sources;
  historyList.value = r.versions;
  offer.value = undefined;
  preview.value = false;
  before.value = undefined;
  chosen.value = r.doc.notes.slice();
  ns.value = [];
  try {
    await useNotes(chosen.value);
  } catch {
    error.value = "部分笔记已移除，请重新选择材料。";
  }
  await nextTick();
  loading = false;
  dirty.value = false;
  status.value =
    r.state === "running"
      ? "生成中，请稍后刷新"
      : r.state === "failed"
        ? "生成失败，工作稿已保留"
        : "已保存";
  url();
}
async function start() {
  if (dirty.value && !confirm("放弃未保存的修改？")) return;
  loading = true;
  undo.value = [];
  const ids = chosen.value.slice();
  src.value = {};
  const r = ids.length ? await bundle(ids) : { notes: [], sources: {} as Sources };
  ns.value = r.notes;
  src.value = r.sources;
  const sections = [
    "研究问题与核心判断",
    "关键机制与方法选择",
    "实验证据与评价口径",
    "适用条件与解释边界",
    "结论与验证思路",
  ].map(section);
  panel.value = "";
  const tasks = [
    "要解释的现象是什么，哪些条件限定了暂定回答？",
    "输入如何经过关键步骤，哪些选择带来代价？",
    "哪些结果有共同的评价对象、基线与变化因素？",
    "哪些替代解释同样符合观察，现有证据能排除什么？",
    "回到开篇，怎样设计可推翻解释的对照？",
  ];
  sections.forEach((s, i) => {
    s.task = tasks[i];
    s.target = 0;
  });
  doc.value = {
    revision: 0,
    bibliography: {},
    title: "未命名综述",
    question: "",
    language: "中文",
    target: 1800,
    strategy: "比较不同方法",
    notes: ids,
    refs: [...new Set(ns.value.flatMap((n) => n.refs).filter((k) => src.value[k]))],
    multi: new Set(Object.values(src.value).map((s) => s.paper_id)).size > 1,
    sections,
  };
  id.value = rev.value = past.value = 0;
  preview.value = false;
  offer.value = undefined;
  before.value = undefined;
  status.value = "本地提纲";
  historyList.value = [];
  await nextTick();
  loading = false;
  dirty.value = true;
}
async function save(copy = false) {
  const d = doc.value!;
  d.revision = rev.value;
  if (!dirty.value && !copy && id.value) return;
  if (!id.value || copy) {
    id.value = await api<number>("/syntheses", "POST", d);
    rev.value = 1;
  } else rev.value = await api<number>(path.value, "PUT", d);
  loading = true;
  d.revision = rev.value;
  await nextTick();
  loading = false;
  dirty.value = false;
  past.value = 0;
  status.value = "已保存";
  url();
  const current = await api<Edition>(path.value);
  historyList.value = current.versions;
  if (copy) await load(id.value);
  await recentPage(1);
}
async function prepare(section?: string) {
  await save();
  panel.value = "";
  offer.value = await api<Offer>(path.value + "/prepare", "POST", { revision: rev.value, section });
}
async function cancel() {
  const t = offer.value?.ticket;
  offer.value = undefined;
  await api(path.value + "/prepare?ticket=" + t, "DELETE");
}
async function generate(keys: string[], personal: number[], previous: string[]) {
  if (stream.value || !offer.value) return;
  const c = new AbortController();
  stream.value = c;
  try {
    const r = await postStream(
      path.value + "/stream",
      { keys, confirmed: true, ticket: offer.value!.ticket, private: personal, previous },
      c.signal,
    );
    const done = await readStream(
      r,
      () => {},
      (s) => (busy.value = s),
    );
    if (done.truncated) throw Error("输出不完整，原稿已保留");
    const current = await api<Edition>(path.value);
    if (closed) return;
    const v = Math.min(...current.versions.map((v) => v.id));
    if (v >= 0) throw Error("未生成候选稿，请核对材料");
    await load(id.value, v);
    before.value = current.doc;
  } catch (e) {
    if (!closed) error.value = c.signal.aborted ? "已停止，工作稿未改变" : (e as Error).message;
  } finally {
    offer.value = undefined;
    stream.value = undefined;
  }
}
async function adopt() {
  await api(path.value + "/restore?v=" + past.value + "&revision=" + rev.value, "POST");
  await load(id.value);
}
async function remove() {
  if (confirm("永久删除综述和历史版本？笔记将保留。")) {
    await api(path.value, "DELETE");
    dirty.value = false;
    doc.value = undefined;
    id.value = 0;
    await recentPage(1);
    void router.replace("/reviews");
  }
}
async function show(k: string, focus: string, group: string[] = [k]) {
  siblings.value = group;
  if (dirty.value) await save();
  history.replaceState(
    {
      ...history.state,
      writing: {
        id: id.value,
        v: past.value,
        focus,
        y: scrollY,
        preview: preview.value,
        focused: focused.value,
        panel: panel.value,
        rail: rail.value,
      },
    },
    "",
  );
  proof.value = k;
}
function unlink(k: string) {
  if (!confirm("从材料及所有段落移除此引用？")) return;
  const d = doc.value!;
  d.refs = d.refs.filter((i) => i !== k);
  for (const s of d.sections)
    for (const p of s.paragraphs)
      if (p.refs.includes(k)) {
        p.refs = p.refs.filter((i) => i !== k);
        changed(p);
      }
}
function add(s: Section, n: Note) {
  s.paragraphs.push(
    paragraph(
      n.body || n.summary || "",
      n.refs.filter((k) => doc.value!.refs.includes(k)),
    ),
  );
}
async function verify(p: Para) {
  await save();
  for (const k of p.refs) await api("/research-sources/" + k);
  p.status = "经人工核对";
  await nextTick();
  await save();
}
async function supplement() {
  extra.value = (
    await api<Results>("/retrieval/search", "POST", {
      query: search.value,
      scope: { ids: [paper.value] },
      mode:
        !keyword.value &&
        catalog.value.find((b) => b.id === paper.value && "status" in b && b.status === "ready")
          ? "hybrid"
          : "bm25",
      top_k: 10,
    })
  ).items;
}
async function include(pid: number, k: string) {
  const r = await api<{ id: number }>("/notes/capture", "POST", {
    kind: "chunk",
    parent: pid,
    codes: [k],
  });
  chosen.value = [...new Set([...chosen.value, r.id])];
  await useNotes(chosen.value, true);
}
watch(
  doc,
  () => {
    const snapshot = JSON.stringify(doc.value);
    if (!loading && doc.value && !past.value) {
      if (last && snapshot !== last) {
        undo.value.push(JSON.parse(last));
        if (undo.value.length > 25) undo.value.shift();
      }
      dirty.value = true;
      status.value = "未保存";
    }
    last = snapshot;
  },
  { deep: true },
);
function guard(e: BeforeUnloadEvent) {
  if (dirty.value || stream.value) e.preventDefault();
}
window.addEventListener("beforeunload", guard);
onBeforeRouteLeave(
  () => !(dirty.value || stream.value) || confirm("有未保存的内容或正在生成的稿件，仍要离开？"),
);
onBeforeUnmount(() => {
  closed = true;
  stream.value?.abort();
  window.removeEventListener("beforeunload", guard);
});
void run(async () => {
  await Promise.all([
    recentPage(1),
    pick(),
    api<typeof topics.value>("/note-topics").then((r) => (topics.value = r)),
  ]);
  catalog.value = await api("/comparisons/catalog");
  if (route.query.id) {
    const key = Number(route.query.id),
      pos = history.state?.writing;
    await load(key, pos?.id === key ? pos.v : 0);
    if (!pos) requestAnimationFrame(resume);
    if (pos?.id === key) {
      preview.value = !!pos.preview;
      focused.value = !!pos.focused;
      rail.value = !!pos.rail;
      panel.value = pos.panel || "";
      await nextTick();
      requestAnimationFrame(() => {
        const anchor = document.getElementById(pos.focus);
        const details = anchor?.closest("details");
        if (details) details.open = true;
        anchor?.focus({ preventScroll: true });
        window.scrollTo(0, pos.y);
      });
    }
  } else if (route.query.notes) {
    chosen.value = String(route.query.notes).split(",").map(Number);
    await start();
  }
});
</script>
<template>
  <main class="work10 writing10">
    <header :class="{ expanded10: moreTools }">
      <h1>综述写作</h1>
      <small v-if="doc" title="中文按非空白字符，英文按单词，不计标题、待考证问题和引文">
        {{ countText }} / {{ doc.target }} {{ doc.language === "English" ? "词" : "字" }}
      </small>
      <template v-if="doc && !offer && !stream">
        <button
          class="mobile10"
          @click="
            rail = !rail;
            focused = false;
          "
        >
          {{ rail ? "收起资料" : "资料" }}
        </button>
        <button class="moreSP" @click="moreTools = !moreTools">
          {{ moreTools ? "收起" : "更多" }}
        </button>
        <button class="secondary10" @click="togglePanel('matrix')">按主题整理</button>
        <button @click="togglePanel('audit')">检查草稿</button>
      </template>
      <button
        v-if="doc && !offer && !stream"
        class="secondary10"
        :aria-pressed="focused"
        @click="focused = !focused"
      >
        {{ focused ? "展开资料栏" : "专注写作" }}
      </button>
      <button v-if="doc && !offer && !stream" class="secondary10" @click="run(start)">
        新建综述
      </button>
      <small v-if="doc && countText && Math.abs(countText - doc.target) > doc.target * 0.15">
        {{ countText > doc.target ? "超出" : "还差" }} {{ Math.abs(countText - doc.target) }} ·
        按节调整
      </small>
      <small role="status">{{ busy || status }}</small>
      <button v-if="stream" @click="stream.abort()">停止生成</button>
      <template v-if="doc && !offer && !busy">
        <button v-if="!past && undo.length" @click="undoChange">撤销</button>
        <button v-if="!past" class="ink10" @click="run(() => save())">保存草稿</button>
        <button class="secondary10" @click="run(() => save(true))">另存</button>
        <button v-if="!past" class="secondary10" @click="run(() => prepare())">
          核对材料并生成
        </button>
        <button @click="preview = !preview">{{ preview ? "继续编辑" : "预览" }}</button>
        <Export v-if="id" :url="path + '/export?v=' + past" :disabled="dirty" />
      </template>
    </header>
    <p v-if="error" role="alert">
      {{ error }}
      <button
        v-if="id"
        @click="(!dirty || confirm('重新载入将放弃本地修改，是否继续？')) && run(() => load(id))"
      >
        重新载入
      </button>
    </p>
    <Evidence
      v-if="panel && doc"
      :mode="panel"
      :doc="doc"
      :src="src"
      :notes="ns"
      :plans="budgets(doc, ns)"
      :editable="!past"
      @close="panel = ''"
      @compress="(key) => run(() => prepare(key))"
      @locate="locate"
      @show="(k) => run(() => show(k, 'ref' + k))"
    />
    <Consent
      v-if="offer && !stream && doc"
      :doc="doc"
      :offer="offer"
      @cancel="run(cancel)"
      @send="(k, n, a) => run(() => generate(k, n, a), '生成中…')"
    />
    <div
      v-else-if="!stream"
      class="split10 manuscript10"
      :class="{ hideRail10: doc && !rail, focus10: doc && focused, reading10: readOnly }"
    >
      <div class="rail10">
        <nav v-if="doc" class="contents10" aria-label="综述目录">
          <strong>文章目录</strong>
          <a
            v-for="(s, i) in doc.sections"
            :key="s.id"
            :href="'#chapter-' + s.id"
            @click.prevent="goChapter(s.id)"
          >
            {{ i + 1 }}　{{ s.title }}
          </a>
        </nav>
        <details :open="!doc">
          <summary>选用笔记 · {{ chosen.length }}</summary>
          <select v-model="topicFilter" aria-label="笔记专题" @change="run(() => pick())">
            <option value="">全部专题</option>
            <option value="0">未分类</option>
            <option v-for="t in topics" :key="t.id" :value="String(t.id)">{{ t.name }}</option>
          </select>
          <input
            v-model="query"
            type="search"
            placeholder="搜索笔记"
            @keyup.enter="run(() => pick())"
          />
          <button @click="run(() => pick())">查找</button>
          <label v-for="n in list" :key="n.id" class="choice10">
            <input v-model="chosen" type="checkbox" :value="n.id" />
            {{ n.title }}
          </label>
          <button v-if="notePage > 1" @click="run(() => pick(notePage - 1))">上一页</button>
          <button v-if="list.length === 15" @click="run(() => pick(notePage + 1))">下一页</button>
          <button v-if="doc && !past" class="ink10" @click="run(() => useNotes(chosen, true))">
            更新笔记范围
          </button>
          <button v-else @click="run(start)">建立本地提纲</button>
        </details>
        <details v-if="doc && !past">
          <summary>按篇补充原文</summary>
          <select v-model="paper" @change="extra = []">
            <option :value="0">选择论文</option>
            <option v-for="b in catalog" :key="b.id" :value="b.id">{{ b.title }}</option>
          </select>
          <input v-model="search" placeholder="需要补证的论点" />
          <label>
            <input v-model="keyword" type="checkbox" />
            仅用关键词
          </label>
          <button :disabled="!paper || !search" @click="run(supplement)">在此论文检索</button>
          <article v-for="e in extra" :key="e.chunk_id">
            {{ e.text }}
            <button @click="run(() => include(e.paper_id, e.chunk_id))">存入笔记并引用</button>
          </article>
        </details>
        <template v-if="doc">
          <button @click="togglePanel('matrix')">按主题整理材料</button>
          <details>
            <summary>材料 · {{ doc.refs.length }}</summary>
            <article v-for="k in doc.refs" :key="k">
              <button :id="'ref' + k" @click="run(() => show(k, 'ref' + k))">
                {{ src[k] ? src[k].title + " · 第 " + src[k].page + " 页" : "来源失效" }}
              </button>
              <button v-if="!readOnly" @click="unlink(k)">移除</button>
            </article>
          </details>
          <details v-if="id">
            <summary>修改历史</summary>
            <button
              v-for="h in historyList"
              :key="h.id"
              class="choice10"
              @click="(!dirty || confirm('放弃未保存内容？')) && run(() => load(id, h.id))"
            >
              {{ h.label }} · {{ h.time.replace("T", " ") }}
            </button>
            <button @click="run(remove)">删除综述</button>
          </details>
        </template>
        <h2>我的综述</h2>
        <button
          v-for="d in recent"
          :key="d.id"
          class="choice10"
          @click="(!dirty || confirm('放弃未保存内容？')) && run(() => load(d.id))"
        >
          {{ d.title }}
          <small>
            {{ d.question || "未填问题" }} · {{ d.updated.slice(0, 16).replace("T", " ") }} UTC ·
            v{{ d.revision }} #{{ d.id }}
          </small>
        </button>
        <button v-if="page > 1" @click="run(() => recentPage(page - 1))">上一页</button>
        <button v-if="recent.length === 15" @click="run(() => recentPage(page + 1))">下一页</button>
      </div>
      <section v-if="doc" class="leaf10" :inert="!!busy">
        <div v-if="past" class="tools10">
          <strong>{{ past < 0 ? "候选稿 · 尚未采用" : "历史稿" }}</strong>
          <button class="ink10" @click="run(adopt)">
            {{ past < 0 ? "采用候选稿" : "恢复此稿" }}
          </button>
          <button
            @click="
              run(async () => {
                before = before ? undefined : (await api<Edition>(path)).doc;
              })
            "
          >
            对照工作稿
          </button>
          <button @click="run(() => load(id))">返回工作稿</button>
        </div>
        <template v-if="!readOnly">
          <textarea
            v-model="doc.title"
            rows="1"
            class="headline10"
            maxlength="150"
            aria-label="综述标题"
          />
          <details class="setupSP">
            <summary>研究问题与写作设置</summary>
            <textarea
              v-model="doc.question"
              rows="2"
              maxlength="500"
              aria-label="研究问题"
              placeholder="研究问题和写作重点"
            />
            <div class="tools10">
              <select v-model="doc.strategy" aria-label="组织思路">
                <option>比较不同方法</option>
                <option>解释一种现象</option>
                <option>分析争议与适用条件</option>
              </select>
              <select v-model="doc.language" aria-label="语言">
                <option>中文</option>
                <option>English</option>
              </select>
              <label>
                目标字数
                <input v-model.number="doc.target" type="number" min="200" max="3000" />
              </label>
              <label>
                <input v-model="doc.multi" type="checkbox" />
                多篇综合
              </label>
            </div>
          </details>
        </template>
        <h1 v-else>{{ doc.title }}</h1>
        <article v-for="(s, i) in doc.sections" :id="'chapter-' + s.id" :key="s.id" tabindex="-1">
          <small class="sectionNumber10">
            第 {{ i + 1 }} 节 · {{ sectionRefs(s).length }} 条关联来源
          </small>
          <small v-if="i && s.title === doc.sections[i - 1].title">相邻章节同名，可考虑合并</small>
          <template v-if="!readOnly">
            <input v-model="s.title" class="chapter10" aria-label="章节标题" />
            <details class="setupSP">
              <summary>章节目标、顺序与改写</summary>
              <div class="tools10">
                <input
                  v-model="s.task"
                  aria-label="这一节回答什么"
                  maxlength="240"
                  placeholder="这一节回答什么"
                  style="flex-basis: 60%"
                />
                <label>
                  本节目标
                  <input
                    aria-label="本节目标"
                    type="number"
                    :value="s.target || ''"
                    min="0"
                    max="3000"
                    placeholder="自动"
                    @input="s.target = Number(($event.target as HTMLInputElement).value)"
                  />
                </label>
              </div>
              <div class="tools10">
                <button @click="moveBy(doc.sections, i, -1)">上移章节</button>
                <button @click="moveBy(doc.sections, i, 1)">下移章节</button>
                <button
                  :disabled="doc.sections.length === 1"
                  @click="confirm('删除本章及段落？') && doc.sections.splice(i, 1)"
                >
                  删除章节
                </button>
                <button @click="run(() => prepare(s.id))">重写本节</button>
              </div>
              <details v-if="ns.length">
                <summary>分配笔记 · {{ s.notes.length }}</summary>
                <div v-for="n in ns" :key="n.id">
                  <label>
                    <input v-model="s.notes" type="checkbox" :value="n.id" />
                    {{ n.title }}
                  </label>
                  <button @click="add(s, n)">插入段落</button>
                </div>
              </details>
            </details>
          </template>
          <h2 v-else>{{ s.title }}</h2>
          <blockquote v-if="before">
            <div
              v-for="diff in [
                revisionDelta(
                  before.sections.find((x) => x.id === s.id),
                  s,
                  doc.language,
                ),
              ]"
              :key="diff.to"
            >
              正文 {{ diff.from }} → {{ diff.to }} {{ doc.language === "English" ? "词" : "字" }} ·
              新增引用 {{ diff.added.length }} · 移除 {{ diff.removed.length }}
              <div v-for="k in [...diff.added, ...diff.removed]" :key="k">
                {{ diff.added.includes(k) ? "＋" : "−" }} {{ src[k]?.title || "失效" }} 第
                {{ src[k]?.page || "?" }} 页 · {{ k.slice(-6) }}
              </div>
            </div>
            工作稿　{{
              before.sections
                .find((t) => t.id === s.id)
                ?.paragraphs.map((p) => p.text)
                .join(" ") || "暂无对应段落"
            }}
          </blockquote>
          <div
            v-for="(p, j) in s.paragraphs"
            :id="'para-' + p.id"
            :key="p.id"
            tabindex="-1"
            class="para10"
          >
            <textarea
              v-if="!readOnly"
              :value="p.text"
              aria-label="段落正文"
              rows="4"
              maxlength="4000"
              @blur="rememberCaret"
              @keyup="rememberCaret"
              @mouseup="rememberCaret"
              @input="editText(p, $event)"
              @compositionend="editText(p, $event)"
            />
            <p v-else :class="{ gap10: p.kind === '待考证' }">{{ p.text }}</p>
            <details>
              <summary>核对 · {{ p.status }}</summary>
              {{ p.kind }} {{ risk(p.text) }}
            </details>
            <details v-if="/\d/.test(p.text)" class="numericSP">
              <summary>核对数值 · {{ p.refs.length }} 条材料</summary>
              <p>{{ p.kind }} · 以下为摘录线索，需对照表头、行与单位。跨页不自动拼接。</p>
              <p v-if="!p.refs.length">缺少原文，请补充证据。</p>
              <section v-for="row in auditRows(p.refs, src)" :key="row.key">
                <button v-if="row.source" @click="run(() => show(row.key, p.id + row.key))">
                  {{ row.source.title }} · 第 {{ row.source.page }} 页
                </button>
                <span v-else>来源失效</span>
                <small>{{ row.key }}</small>
                <dl>
                  <template v-for="(v, label) in row.fields" :key="label">
                    <dt>{{ label }}</dt>
                    <dd>{{ v }}</dd>
                  </template>
                </dl>
              </section>
            </details>
            <button
              v-for="{ k, keys } in groupPages(p.refs, src)"
              :id="p.id + k"
              :key="k"
              @click="run(() => show(k, p.id + k, keys))"
            >
              {{
                src[k]
                  ? "[" +
                    number(k) +
                    "] 第 " +
                    src[k].page +
                    " 页" +
                    (keys.length > 1 ? " · " + keys.length + " 段" : "")
                  : "来源失效"
              }}
            </button>
            <template v-if="!readOnly">
              <details>
                <summary>调整段落与引用</summary>
                <div class="tools10">
                  <button @click="moveBy(s.paragraphs, j, -1)">上移</button>
                  <button @click="moveBy(s.paragraphs, j, 1)">下移</button>
                  <button @click="s.paragraphs.splice(j, 1)">删段</button>
                </div>
                <strong>插入引用与核对原文</strong>
                <div class="check10">
                  <p>{{ p.text }}</p>
                  <div>
                    <label v-for="k in doc.refs" :key="k" class="choice10">
                      <input
                        :checked="p.refs.includes(k)"
                        type="checkbox"
                        :value="k"
                        @change="editRef(p, k, $event)"
                      />
                      {{ src[k]?.title || "来源失效" }} · {{ src[k]?.page }}
                      <blockquote v-if="p.refs.includes(k)">{{ src[k]?.text }}</blockquote>
                    </label>
                  </div>
                </div>
                <button v-if="p.refs.length" @click="run(() => verify(p))">我已逐项核对</button>
              </details>
            </template>
          </div>
          <button v-if="!readOnly" @click="s.paragraphs.push(paragraph())">＋ 添加段落</button>
        </article>
        <button v-if="!readOnly" @click="doc.sections.push(section('新章节'))">＋ 新增章节</button>
        <h2>参考文献</h2>
        <p v-if="!refs.length">插入引用后按首次出现顺序编号。</p>
        <Bibliography v-model="doc.bibliography" :books="refs" :readonly="readOnly" />
      </section>
      <section v-else class="leaf10">
        <h2>从研究问题开始</h2>
        <p>可先写提纲，或选择已有笔记组织材料。引用会随正文顺序编号。</p>
        <button class="ink10" @click="run(start)">新建综述</button>
        <RouterLink to="/notes">整理笔记</RouterLink>
      </section>
    </div>
    <Proof v-if="proof" :source-key="proof" :siblings="siblings" @close="proof = ''" />
  </main>
</template>
