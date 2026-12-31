<script setup lang="ts">
import Capture from "@/components/writing/Capture.vue";
import { computed, nextTick, onBeforeUnmount, ref, watch } from "vue";
import { useReviewQuestion } from "@/stores/review";
import { useRouter, useRoute } from "vue-router";
import {
  PanelLeft,
  Plus,
  BookOpen,
  ArrowUpRight,
  X,
  Copy,
  RotateCcw,
  Pencil,
  Trash2,
  Search,
} from "lucide-vue-next";
import { request, postStream, ApiError } from "@/api/http";
import { aiStatus, readStream } from "@/api/ai";
import { groups } from "@/api/library";
import { modes, type Mode, type Catalog } from "@/api/retrieval";
import {
  fragments,
  type History,
  type Session,
  type Turn,
  type Source,
  type Scope,
} from "@/api/chat";
import type { Group } from "@/types/library";
import { ElMessage } from "element-plus";
const router = useRouter(),
  route = useRoute();
const base = "/chat/sessions";
const library = ref<Catalog>(),
  folders = ref<Group[]>([]),
  sessions = ref<Session[]>([]),
  page = ref(1),
  more = ref(false);
const chat = ref<Session>(),
  turns = ref<Turn[]>([]),
  enabled = ref(false),
  error = ref(""),
  busy = ref(""),
  q = ref(""),
  selected = ref<string[]>([]);
const range = ref("all"),
  ids = ref<number[]>([]),
  folder = ref(0),
  mode = ref<Mode>("hybrid"),
  picker = ref(false),
  list = ref(innerWidth >= 1200);
const compact = matchMedia("(max-width:1199px)");
function resize() {
  if (compact.matches) list.value = false;
}
compact.addEventListener("change", resize);
onBeforeUnmount(() => compact.removeEventListener("change", resize));
const source = ref<Turn>(),
  focus = ref(0),
  feed = ref<HTMLElement>(),
  input = ref<HTMLTextAreaElement>();
async function buildIndex(id: number) {
  if (busy.value) return;
  const signal = life.signal;
  busy.value = "提交中";
  try {
    await request({ url: "/papers/" + id + "/index", method: "POST", signal });
    if (!signal.aborted) await router.push("/library");
  } catch (e) {
    if (!signal.aborted) failure(e);
  } finally {
    if (!signal.aborted) busy.value = "";
  }
}
const endpoint = computed(() => base + "/" + chat.value?.id);
const scope = computed<Scope>(() =>
  range.value === "papers"
    ? { ids: ids.value }
    : range.value === "folder"
      ? { folder: folder.value }
      : {},
);
const pending = computed(() =>
  [...turns.value].reverse().find((m) => m.status === "prepared" && !!m.ticket),
);
const papers = computed(
  () =>
    library.value?.papers.filter(
      (p) =>
        range.value === "all" ||
        (range.value === "papers" ? ids.value.includes(p.id) : p.folder === folder.value),
    ) || [],
);
const ready = computed(
  () =>
    papers.value.filter((p) => p.status && (mode.value !== "vector" || p.status === "ready"))
      .length,
);
const label = computed(() =>
  range.value === "all"
    ? "全部文献"
    : range.value === "folder"
      ? folders.value.find((f) => f.id === folder.value)?.name || "指定文件夹"
      : "指定文献",
);
const dirty = computed(
  () =>
    pending.value &&
    (JSON.stringify(scope.value) !== JSON.stringify(pending.value.context.scope) ||
      mode.value !== pending.value.context.mode),
);
let sourceRequest = 0;
let life = new AbortController(),
  task: AbortController | undefined,
  refreshTimer = 0,
  sequence = 0;
function stop() {
  task?.abort();
}
function leave() {
  life.abort();
  stop();
  clearTimeout(refreshTimer);
  sequence++;
}
onBeforeUnmount(leave);
function apply(s: Scope, m: Mode) {
  ids.value = s.ids ? [...s.ids] : [];
  folder.value = s.folder || 0;
  range.value = s.ids ? "papers" : s.folder ? "folder" : "all";
  mode.value = m;
}
function failure(e: unknown) {
  error.value = (e as Error).message;
}
async function recent(n = 1) {
  const seq = ++sequence;
  const data = await request<{ items: Session[]; more: boolean }>({
    url: base,
    params: { page: n },
    signal: life.signal,
  });
  if (seq !== sequence) return;
  sessions.value = data.items;
  page.value = n;
  more.value = data.more;
}
async function scroll(end = true) {
  await nextTick();
  const el = feed.value;
  if (el) el.scrollTop = end ? el.scrollHeight : (history.state.qaTop ?? el.scrollHeight);
}
async function load(id: number, initial = false) {
  const signal = life.signal;
  const data = await request<History>({
    url: base + "/" + id + "/messages",
    signal,
    timeout: 60000,
  });
  if (signal.aborted) return;
  chat.value = data.session;
  turns.value = data.items;
  enabled.value = data.configured;
  if (initial) {
    apply(chat.value.scope, chat.value.mode);
    if (!library.value?.modes.includes(mode.value))
      error.value = "原检索模式暂不可用，请明确选择关键词检索。";
  }
  // 恢复页面不能替用户重新勾上此前排除的资料。
  if (initial) selected.value = [];
  else
    selected.value = selected.value.filter((id) =>
      pending.value?.sources.some((e) => e.chunk_id === id),
    );
  if (data.items.some((m) => m.status === "running"))
    refreshTimer = window.setTimeout(() => load(id).catch(failure), 900);
  if (initial) await scroll(false);
}
watch(
  () => route.fullPath,
  async () => {
    if (route.path !== "/chat") return;
    if (chat.value && String(chat.value.id) === route.query.session) return;
    leave();
    life = new AbortController();
    const signal = life.signal;
    task = undefined;
    library.value = undefined;
    folders.value = [];
    enabled.value = false;
    busy.value = "载入中";
    error.value = "";
    source.value = undefined;
    chat.value = undefined;
    turns.value = [];
    q.value = "";
    picker.value = false;
    try {
      const [cat, f, info] = await Promise.all([
        request<Catalog>({ url: "/retrieval/status", signal }),
        groups("folders", signal),
        aiStatus(),
        recent(),
      ]);
      if (signal.aborted) return;
      library.value = cat;
      folders.value = f;
      enabled.value = info.configured;
      const ids = String(route.query.papers || "")
        .split(",")
        .map(Number)
        .filter((i) => i > 0);
      apply(route.query.papers ? { ids } : {}, cat.modes.includes("hybrid") ? "hybrid" : "bm25");
      const draft = useReviewQuestion();
      if (
        (ids.length === 1 && draft.paper === ids[0]) ||
        (draft.papers && draft.papers === ids.join(","))
      )
        q.value = draft.text;
      draft.$reset();
      if (route.query.session) await load(Number(route.query.session), true);
    } catch (e) {
      if (!signal.aborted) failure(e);
    } finally {
      if (!signal.aborted) busy.value = "";
    }
  },
  { immediate: true },
);
async function create(signal: AbortSignal) {
  const data = await request<Session>({
    url: base,
    method: "POST",
    signal,
    data: { scope: scope.value, mode: mode.value },
  });
  signal.throwIfAborted();
  chat.value = data;
  await router.replace({ path: "/chat", query: { session: data.id } });
}
async function prepare() {
  if (busy.value || !q.value.trim() || !papers.value.length) return;
  if (!library.value?.modes.includes(mode.value)) {
    error.value = "原检索模式暂不可用，请明确选择关键词检索。";
    return;
  }
  const op = (task = new AbortController()),
    signal = op.signal;
  error.value = "";
  busy.value = "正在本机检索";
  source.value = undefined;
  picker.value = false;
  try {
    if (!chat.value) await create(signal);
    signal.throwIfAborted();
    const m = await request<Turn & { configured: boolean }>({
      url: endpoint.value + "/prepare",
      method: "POST",
      data: { scope: scope.value, mode: mode.value, question: q.value.trim() },
      signal,
      timeout: 120000,
    });
    if (task !== op) return;
    if (pending.value) {
      pending.value.status = "cancelled";
      pending.value.sources = [];
    }
    turns.value.push(m);
    enabled.value = m.configured;
    q.value = "";
    selected.value = m.sources.map((e) => e.chunk_id);
    if (chat.value) {
      chat.value.scope = m.context.scope;
      if (chat.value.title === "新会话") chat.value.title = m.content.slice(0, 38);
    }
    await nextTick();
    const pane = feed.value;
    if (pane) {
      const last = pane.lastElementChild;
      if (last)
        pane.scrollTop += last.getBoundingClientRect().top - pane.getBoundingClientRect().top;
    }
    await recent();
  } catch (e) {
    if (!signal.aborted) failure(e);
  } finally {
    if (task === op) {
      busy.value = "";
      task = undefined;
    }
  }
}
async function send() {
  const m = pending.value;
  if (!m || !enabled.value || busy.value || dirty.value || !selected.value.length) return;
  const op = (task = new AbortController()),
    id = chat.value!.id;
  const sources = m.sources
    .filter((e) => selected.value.includes(e.chunk_id))
    .map((e, i) => ({ ...e, citation: i + 1 }));
  error.value = "";
  busy.value = "等待首字";
  source.value = undefined;
  try {
    const res = await postStream(
      endpoint.value + "/stream",
      { ticket: m.ticket, ids: sources.map((e) => e.chunk_id), confirmed: true },
      op.signal,
    );
    if (task !== op) return;
    m.status = "sent";
    m.sources = [];
    turns.value.push({
      ...m,
      id: -1,
      role: "assistant",
      status: "running",
      sources,
      content: "",
      context: { ...m.context, question: m.content },
    });
    const row = turns.value[turns.value.length - 1];
    await scroll();
    await readStream(res, (text) => {
      if (task !== op) return;
      const el = feed.value,
        stick = el && el.scrollHeight - el.scrollTop - el.clientHeight < 100;
      busy.value = "生成中";
      row.content += text;
      if (stick) void scroll();
    });
  } catch (e) {
    if (!op.signal.aborted && task === op) failure(e);
  } finally {
    if (task === op) {
      const stick =
        feed.value &&
        feed.value.scrollHeight - feed.value.scrollTop - feed.value.clientHeight < 100;
      task = undefined;
      busy.value = "保存中";
      source.value = undefined;
      try {
        await load(id);
        if (stick && chat.value?.id === id) await scroll();
      } catch (e) {
        if (chat.value?.id === id) failure(e);
      }
      if (chat.value?.id === id) busy.value = "";
    }
  }
}
async function discard(edit = false) {
  if (!pending.value || busy.value) return;
  const m = pending.value;
  try {
    await request({ url: endpoint.value + "/cancel", method: "POST", signal: life.signal });
    m.status = "cancelled";
    m.sources = [];
    if (edit) {
      q.value = m.content;
      input.value?.focus();
    }
  } catch (e) {
    failure(e);
  }
}
function again(m: Turn) {
  apply(m.context.scope, m.context.mode);
  q.value = m.context.question || m.content;
  void prepare();
}
async function manage(remove: boolean) {
  if (!chat.value || busy.value) return;
  const title = remove ? "" : prompt("会话标题", chat.value.title)?.trim();
  if (remove ? !confirm("删除本地会话、消息及引用？脱敏用量记录将保留。") : !title) return;
  try {
    await request({
      url: endpoint.value,
      method: remove ? "DELETE" : "PATCH",
      data: remove ? undefined : { title },
      signal: life.signal,
    });
    if (remove) await router.replace("/chat");
    else {
      chat.value.title = title!;
      await recent();
    }
  } catch (e) {
    failure(e);
  }
}
async function original(m: Turn, e: Source) {
  try {
    const hit = await request<Source>({
      url: "/chat/messages/" + m.id + "/citations/" + e.citation,
      signal: life.signal,
    });
    history.replaceState({ ...history.state, qaTop: feed.value?.scrollTop }, "");
    await router.push({ path: "/reader/" + hit.paper_id, query: { evidence: hit.chunk_id } });
  } catch {
    e.invalid = true;
    error.value = "证据已失效，请重新检索";
  }
}
function moveCitation(ev: KeyboardEvent, step: number) {
  const nodes = Array.from(feed.value?.querySelectorAll<HTMLButtonElement>(".cite") ?? []);
  if (nodes.length)
    nodes[
      (nodes.indexOf(ev.currentTarget as HTMLButtonElement) + step + nodes.length) % nodes.length
    ]?.focus();
}
async function show(m: Turn, n = 0) {
  const signal = life.signal;
  const version = ++sourceRequest;
  if (m.id > 0) {
    try {
      const fresh = await Promise.all(
        m.sources.map(async (e) => {
          if (e.invalid || (n && n !== e.citation)) return e;
          try {
            return await request<Source>({
              url: "/chat/messages/" + m.id + "/citations/" + e.citation,
              signal,
            });
          } catch (err) {
            if (err instanceof ApiError && (err.status === 404 || err.status === 409))
              return { ...e, invalid: true, text: "", title: "" };
            throw err;
          }
        }),
      );
      if (signal.aborted || version !== sourceRequest) return;
      m.sources = fresh;
    } catch (e) {
      if (!signal.aborted) failure(e);
      return;
    }
  }
  source.value = m;
  focus.value = n;
  list.value = false;
  nextTick(() => document.querySelector<HTMLButtonElement>(".qaSources .closeSource")?.focus());
}
function key(e: KeyboardEvent) {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    void prepare();
  }
}
async function copy(text: string) {
  try {
    await navigator.clipboard.writeText(text);
    ElMessage.success("已复制");
  } catch {
    ElMessage.error("请手动选择复制");
  }
}
</script>
<template>
  <section
    class="qa"
    @keydown.esc="
      source = undefined;
      picker = false;
    "
  >
    <header class="qaHead">
      <button
        title="会话列表"
        @click="
          list = !list;
          source = undefined;
        "
      >
        <PanelLeft />
      </button>
      <h1>{{ chat?.title || "文献问答" }}</h1>
      <button v-if="chat" title="重命名" @click="manage(false)"><Pencil /></button>
      <button v-if="chat" title="删除会话" @click="manage(true)"><Trash2 /></button>
      <RouterLink to="/chat" class="newChat">
        <Plus />
        新会话
      </RouterLink>
    </header>
    <div class="qaBody">
      <section v-if="list" class="qaHistory">
        <div class="qaRow">
          <b>会话记录</b>
          <button title="收起" @click="list = false"><X /></button>
        </div>
        <RouterLink
          v-for="s in sessions"
          :key="s.id"
          :class="{ active: s.id === chat?.id }"
          :to="{ path: '/chat', query: { session: s.id } }"
          @click="list = false"
        >
          {{ s.title }}
        </RouterLink>
        <small v-if="!sessions.length">尚无历史会话</small>
        <div class="qaRow">
          <button v-if="page > 1" @click="recent(page - 1)">上一页</button>
          <button v-if="more" @click="recent(page + 1)">下一页</button>
        </div>
      </section>
      <div class="qaMain">
        <div class="qaBar">
          <button :aria-expanded="picker" :disabled="!!busy" @click="picker = !picker">
            <BookOpen />
            {{ label }} · {{ ready }} / {{ papers.length }} 篇⌄
          </button>
          <select v-model="mode" :disabled="!!busy" aria-label="检索方式">
            <option v-for="m in library?.modes" :key="m" :value="m">{{ modes[m] }}</option>
          </select>
        </div>
        <div v-if="picker" class="qaPicker">
          <div class="qaRow">
            <select v-model="range" aria-label="问答范围">
              <option value="all">全部文献</option>
              <option value="papers">指定文献</option>
              <option value="folder">文件夹</option>
            </select>
            <select v-if="range === 'folder'" v-model="folder" aria-label="指定文件夹">
              <option :value="0">请选择</option>
              <option v-for="f in folders" :key="f.id" :value="f.id">{{ f.name }}</option>
            </select>
            <button @click="picker = false">完成</button>
          </div>
          <label v-for="p in range === 'papers' ? library?.papers : papers" :key="p.id">
            <input v-if="range === 'papers'" v-model="ids" type="checkbox" :value="p.id" />
            {{ ids.includes(p.id) && range === "papers" ? ids.indexOf(p.id) + 1 + ". " : ""
            }}{{ p.title }}
            <button
              v-if="!p.status"
              type="button"
              :disabled="!!busy"
              @click.prevent="buildIndex(p.id)"
            >
              为此篇建索引 ↗
            </button>
          </label>
          <small>按勾选顺序指代第一篇、第二篇。更换范围后不沿用上一轮问题。</small>
        </div>
        <div ref="feed" class="qaFeed">
          <div v-if="!turns.length" class="qaIntro">
            <p>文献研读　 /　01</p>
            <h2>从原文里找答案</h2>
            <p>选择文献并提出问题。先在本机查找证据，核对摘录后再决定是否发送。</p>
            <button @click="picker = true">选择文献 ↗</button>
          </div>
          <article v-for="m in turns" :key="m.id" :class="m.role">
            <template v-if="m.role === 'user'">
              <h3>{{ m.content }}</h3>
              <small>
                {{ modes[m.context.mode] }} · 本轮检索 {{ m.context.indexed }} /
                {{ m.context.total }} 篇 · 命中 {{ m.context.found.length }} 篇 ·
                {{ m.context.ms }} ms
              </small>
              <p v-if="m.context.notice" class="qaNotice">{{ m.context.notice }}</p>
              <p v-if="m.status === 'insufficient'" class="qaNotice">证据不足，本轮不会发送。</p>
              <p v-if="m.status === 'cancelled'">已取消预览</p>
              <div v-if="m === pending" class="qaPreview">
                <b>发送前核对 · DeepSeek</b>
                <p>将发送上方问题与勾选的摘录、来源序号、章节及页码。预览 10 分钟内有效。</p>
                <p v-if="m.context.history">上文问题　{{ m.context.history }}</p>
                <div v-for="e in m.sources" :key="e.chunk_id" class="qaExcerpt">
                  <label>
                    <input
                      v-model="selected"
                      :disabled="!!busy"
                      type="checkbox"
                      :value="e.chunk_id"
                    />
                    第 {{ m.context.order.indexOf(e.paper_id) + 1 }} 篇 · {{ e.title }}
                  </label>
                  <small>第 {{ e.page }} 页　{{ e.section }}</small>
                  <blockquote>{{ e.text }}</blockquote>
                  <button @click="original(m, e)">
                    查看原文
                    <ArrowUpRight />
                  </button>
                </div>
                <p v-if="dirty" class="qaNotice">范围或方式已变更，请修改问题后重新检索。</p>
                <div class="qaRow">
                  <button :disabled="!!busy" @click="discard()">取消预览</button>
                  <button :disabled="!!busy" @click="discard(true)">修改问题</button>
                  <button
                    class="ink"
                    :disabled="!enabled || !!busy || dirty || !selected.length"
                    @click="send"
                  >
                    确认发送 {{ selected.length }} 条
                  </button>
                </div>
              </div>
              <template v-else-if="m.status === 'insufficient' || m.status === 'prepared'">
                <button v-if="m.sources.length" @click="show(m)">查看候选片段</button>
                <button :disabled="!!busy" @click="again(m)">重新检索</button>
                <small v-if="m.status === 'prepared'">预览过期或失效</small>
              </template>
            </template>
            <template v-else>
              <div class="answer">
                <template v-for="(part, i) in fragments(m)" :key="i">
                  <button
                    v-if="part.source && !part.source.invalid"
                    class="cite"
                    @keydown.left.prevent="moveCitation($event, -1)"
                    @keydown.right.prevent="moveCitation($event, 1)"
                    @click="show(m, part.source.citation)"
                  >
                    {{ part.text }}
                  </button>
                  <span v-else>{{ part.text }}</span>
                </template>
              </div>
              <p v-if="m.warning" class="qaNotice">{{ m.warning }}</p>
              <div class="qaRow">
                <small>
                  {{
                    m.status === "completed"
                      ? "已完成 · 请核对原文"
                      : m.status === "running"
                        ? "生成中"
                        : "未完成"
                  }}
                </small>
                <Capture v-if="m.status === 'completed' && m.id > 0" kind="chat" :parent="m.id" />
                <button @click="show(m)">来源 {{ m.sources.length }}</button>
                <button v-if="m.content" @click="copy(m.content)">
                  <Copy />
                  复制
                </button>
                <button :disabled="!!busy" @click="again(m)">
                  <RotateCcw />
                  重新生成
                </button>
              </div>
            </template>
          </article>
        </div>
        <div class="composer">
          <p v-if="error" role="alert">{{ error }}</p>
          <p v-if="!ready">
            当前范围没有可用索引。
            <RouterLink to="/library">去文献库建库 ↗</RouterLink>
          </p>
          <p v-if="!enabled && !busy">DeepSeek 未配置，仅支持本地检索和原文预览。</p>
          <div class="qaRow">
            <textarea
              ref="input"
              v-model="q"
              rows="2"
              maxlength="500"
              aria-label="文献问题"
              :disabled="busy === '载入中'"
              placeholder="输入问题，Enter 检索，Shift + Enter 换行"
              @keydown="key"
            />
            <button v-if="busy" class="ink" :disabled="!task" @click="stop">
              {{ busy }} · 停止
            </button>
            <button v-else class="ink" :disabled="!q.trim() || !papers.length" @click="prepare">
              <Search />
              本地检索
            </button>
          </div>
          <small>会话保存在本地，可删除。回收论文后保留回答，原文需重新鉴权。</small>
        </div>
      </div>
      <section v-if="source" class="qaSources">
        <div class="qaRow">
          <b>本轮来源</b>
          <button class="closeSource" title="关闭来源" @click="source = undefined"><X /></button>
        </div>
        <div
          v-for="e in source.sources.filter((x) => !focus || focus === x.citation)"
          :key="e.citation"
          class="qaExcerpt"
        >
          <b>[{{ e.citation }}] {{ e.title }}</b>
          <template v-if="!e.invalid">
            <p>第 {{ e.page }} 页　{{ e.section }}</p>
            <blockquote>{{ e.text }}</blockquote>
            <button :disabled="source.id < 0" @click="original(source, e)">
              查看原文
              <ArrowUpRight />
            </button>
          </template>
          <template v-else>
            引用已失效
            <button @click="again(source)">重新检索</button>
          </template>
        </div>
        <button v-if="focus" @click="show(source)">展开全部来源</button>
      </section>
    </div>
  </section>
</template>
<style scoped src="../styles/chat.css"></style>
