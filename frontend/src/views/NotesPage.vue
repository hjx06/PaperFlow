<script setup lang="ts">
import { ref, watch, onBeforeUnmount, computed, nextTick } from "vue";
import { onBeforeRouteLeave, useRoute, useRouter } from "vue-router";
import { api, query, bundle, kinds, type Sources, type Note } from "@/api/writing";
import { tags } from "@/components/writing/structure";
import Capture from "@/components/writing/Capture.vue";
import Proof from "@/components/writing/Proof.vue";
import Export from "@/components/writing/Export.vue";
import "@/styles/writing.css";
const route = useRoute(),
  router = useRouter();
const defaults = () => ({
  q: "",
  kind: "",
  topic: "",
  tag: "",
  paper: "",
  favorite: false,
  deleted: false,
});
const filters = ref(defaults()),
  page = ref(1),
  more = ref(false),
  rows = ref<Note[]>([]),
  chosen = ref<number[]>([]),
  topics = ref<{ id: number; name: string }[]>([]),
  books = ref<{ id: number; title: string }[]>([]);
const note = ref<Note>(),
  src = ref<Sources>({}),
  proof = ref(""),
  marks = ref<{ id: number; title: string; text: string; page: number; note: string }[]>(),
  markPage = ref(1),
  error = ref(""),
  status = ref(""),
  busy = ref(false),
  dirty = ref(false),
  tag = ref("");
let current: AbortController,
  listing: AbortController,
  timer = 0,
  search = 0,
  loading = false,
  serial = 0;
const key = computed(() => Number(route.query.id));
function fail(e: unknown) {
  error.value = (e as Error).message;
}
async function list() {
  listing?.abort();
  const ctrl = (listing = new AbortController());
  try {
    const params = new URLSearchParams({ page: String(page.value) });
    for (const [k, v] of Object.entries(filters.value)) if (v) params.set(k, String(v));
    const r = await api<{ items: Note[]; more: boolean }>(
      "/notes?" + params,
      "GET",
      undefined,
      ctrl.signal,
    );
    rows.value = r.items;
    more.value = r.more;
  } catch (e) {
    if (!ctrl.signal.aborted) fail(e);
  }
}
watch(
  filters,
  () => {
    clearTimeout(search);
    page.value = 1;
    search = window.setTimeout(list, 250);
  },
  { deep: true },
);
async function load() {
  current?.abort();
  const ctrl = (current = new AbortController());
  clearTimeout(timer);
  dirty.value = false;
  note.value = undefined;
  error.value = status.value = "";
  proof.value = "";
  marks.value = undefined;
  if (!key.value) return;
  try {
    const r = await api<{ note: Note; sources: Sources }>(
      "/notes/" + key.value,
      "GET",
      undefined,
      ctrl.signal,
    );
    loading = true;
    note.value = r.note;
    src.value = r.sources;
    tag.value = r.note.tags.join("，");
    await nextTick();
    loading = false;
    const pos = history.state?.writing;
    if (pos?.id === key.value) {
      document.getElementById(pos.focus)?.focus();
      window.scrollTo(0, pos.y);
    }
  } catch (e) {
    if (!ctrl.signal.aborted) fail(e);
  }
}
watch(key, load, { immediate: true });
watch(
  note,
  () => {
    if (loading || !note.value) return;
    dirty.value = true;
    serial++;
    status.value = "未保存";
    clearTimeout(timer);
    timer = window.setTimeout(() => save(), 900);
  },
  { deep: true },
);
function payload(n: Note) {
  const { title, body, summary, topic, favorite, revision, deleted, refs, tags } = n;
  return { title, body, summary, topic, favorite, revision, deleted, refs, tags };
}
async function save() {
  clearTimeout(timer);
  const n = note.value;
  if (!n || !dirty.value) return true;
  if (busy.value) return false;
  const ver = serial;
  busy.value = true;
  error.value = "";
  try {
    const rev = await api<number>("/notes/" + n.id, "PUT", payload(n));
    if (note.value !== n) return false;
    loading = true;
    n.revision = rev;
    await nextTick();
    loading = false;
    dirty.value = ver !== serial;
    status.value = dirty.value ? "未保存" : "已保存";
    if (dirty.value) timer = window.setTimeout(() => save(), 600);
    void list();
    return !dirty.value;
  } catch (e) {
    fail(e);
    status.value = "保存失败";
    return false;
  } finally {
    busy.value = false;
  }
}
async function open(id?: number) {
  if (!(await save())) return;
  marks.value = undefined;
  await router.push({ path: "/notes", query: id ? { id } : {} });
}
async function create(copy = false) {
  if (busy.value || (!copy && !(await save()))) return;
  try {
    const id = await api<number>(
      "/notes",
      "POST",
      copy && note.value
        ? payload(note.value)
        : { title: "未命名笔记", topic: Number(filters.value.topic) || null },
    );
    dirty.value = false;
    filters.value = defaults();
    void list();
    await open(id);
  } catch (e) {
    fail(e);
  }
}
async function topic(remove = false) {
  try {
    if (remove) {
      if (!filters.value.topic || !confirm("删除专题？笔记将保留在未分类中。") || !(await save()))
        return;
      await api("/note-topics/" + filters.value.topic, "DELETE");
      filters.value.topic = "";
      await load();
    } else {
      const name = prompt("专题名称")?.trim();
      if (!name) return;
      const id = await api<number>("/note-topics", "POST", { name });
      if (note.value) note.value.topic = id;
      else filters.value.topic = String(id);
    }
    topics.value = await api("/note-topics");
  } catch (e) {
    fail(e);
  }
}
async function showMarks(p: number) {
  if (!(await save())) return;
  try {
    marks.value = await api("/notes/annotations?page=" + p);
    markPage.value = p;
  } catch (e) {
    fail(e);
  }
}
async function bind() {
  if (!note.value) return;
  try {
    const r = await bundle(chosen.value);
    Object.assign(src.value, r.sources);
    note.value.refs = [...new Set([...note.value.refs, ...Object.keys(r.sources)])];
  } catch (e) {
    fail(e);
  }
}
async function trash() {
  const n = note.value;
  if (!n || (!n.deleted && !confirm("移入已删除？原文与批注不受影响。"))) return;
  n.deleted = !n.deleted;
  await nextTick();
  if (await save()) {
    chosen.value = chosen.value.filter((x) => x !== n.id);
    await open();
  }
}
async function draft() {
  if (await save()) router.push({ path: "/reviews", query: { notes: chosen.value.join(",") } });
}
async function view(k: string) {
  if (!(await save())) return;
  history.replaceState(
    { ...history.state, writing: { id: key.value, y: scrollY, focus: "proof" + k } },
    "",
  );
  proof.value = k;
}
function guard(e: BeforeUnloadEvent) {
  if (dirty.value) e.preventDefault();
}
window.addEventListener("beforeunload", guard);
onBeforeRouteLeave(
  async () => !dirty.value || (await save()) || confirm("笔记尚未保存，放弃此次修改？"),
);
onBeforeUnmount(() => {
  clearTimeout(timer);
  clearTimeout(search);
  current?.abort();
  listing?.abort();
  window.removeEventListener("beforeunload", guard);
});
void list();
api<typeof topics.value>("/note-topics")
  .then((x) => (topics.value = x))
  .catch(fail);
api<typeof books.value>("/comparisons/catalog")
  .then((x) => (books.value = x))
  .catch(fail);
</script>
<template>
  <main class="work10" :class="{ inside: note || marks }">
    <header>
      <h1>科研笔记</h1>
      <button @click="showMarks(1)">摘录与批注</button>
      <button class="ink10" @click="create()">新建笔记</button>
    </header>
    <p v-if="error" role="alert">
      {{ error }}
      <button @click="load">重新载入</button>
      <button v-if="note" @click="create(true)">另存副本</button>
    </p>
    <div class="split10">
      <div class="rail10">
        <input
          v-model="filters.q"
          type="search"
          placeholder="搜索标题或我的理解"
          aria-label="搜索笔记"
        />
        <div class="tools10">
          <select v-model="filters.topic" aria-label="专题筛选">
            <option value="">全部专题</option>
            <option value="0">未分类</option>
            <option v-for="t in topics" :key="t.id" :value="String(t.id)">{{ t.name }}</option>
          </select>
          <button @click="topic()">新建专题</button>
          <button v-if="Number(filters.topic)" @click="topic(true)">删除专题</button>
        </div>
        <div class="tools10">
          <select v-model="filters.kind" aria-label="笔记类型">
            <option value="">全部类型</option>
            <option value="personal">个人笔记</option>
            <option value="ai">含归纳</option>
            <option v-for="(name, k) in kinds" :key="k" :value="k">{{ name }}</option>
          </select>
          <select v-model="filters.paper" aria-label="来源论文">
            <option value="">全部论文</option>
            <option v-for="b in books" :key="b.id" :value="String(b.id)">{{ b.title }}</option>
          </select>
          <input v-model="filters.tag" placeholder="标签" />
        </div>
        <div class="tools10">
          <label>
            <input v-model="filters.favorite" type="checkbox" />
            收藏
          </label>
          <label>
            <input v-model="filters.deleted" type="checkbox" />
            已删除
          </label>
          <button @click="filters = defaults()">清空筛选</button>
        </div>
        <div v-if="chosen.length" class="tools10">
          <button class="ink10" @click="draft">加入综述 · {{ chosen.length }}</button>
          <button @click="chosen = []">取消选择</button>
          <Export :url="'/notes/export?' + query(chosen)" :disabled="dirty" />
        </div>
        <article v-for="n in rows" :key="n.id" class="row10" :class="{ active: n.id === key }">
          <input
            v-if="!filters.deleted"
            v-model="chosen"
            type="checkbox"
            :aria-label="'选择 ' + n.title"
            :value="n.id"
          />
          <button @click="open(n.id)">
            {{ n.favorite ? "★ " : "" }}{{ n.title }}
            <small>
              {{ n.updated.slice(0, 10) }}　{{ n.count ? n.count + " 条来源" : "个人笔记" }}　{{
                n.tags.join(" · ")
              }}
            </small>
          </button>
        </article>
        <p v-if="!rows.length">
          没有匹配的笔记。可从
          <RouterLink to="/library">文献库</RouterLink>
          阅读并摘录。
        </p>
        <button
          v-if="page > 1"
          @click="
            page--;
            list();
          "
        >
          上一页
        </button>
        <button
          v-if="more"
          @click="
            page++;
            list();
          "
        >
          下一页
        </button>
      </div>
      <section class="leaf10">
        <button class="mobile10" @click="open()">返回列表</button>
        <template v-if="marks">
          <h2>摘录与批注</h2>
          <article v-for="a in marks" :key="a.id">
            <strong>{{ a.title }} · 第 {{ a.page }} 页</strong>
            <blockquote>{{ a.text }}</blockquote>
            {{ a.note }}
            <Capture kind="annotation" :parent="a.id" />
          </article>
          <p v-if="!marks.length">
            暂无批注。
            <RouterLink to="/library">打开文献库</RouterLink>
          </p>
          <button v-if="markPage > 1" @click="showMarks(markPage - 1)">上一页</button>
          <button v-if="marks.length === 20" @click="showMarks(markPage + 1)">下一页</button>
        </template>
        <template v-else-if="note">
          <div class="tools10">
            <small role="status">{{ status || "上次更新 " + note.updated.slice(0, 10) }}</small>
            <button @click="note.favorite = !note.favorite">
              {{ note.favorite ? "取消收藏" : "收藏笔记" }}
            </button>
            <button @click="trash">{{ note.deleted ? "恢复笔记" : "删除笔记" }}</button>
            <button class="ink10" :disabled="busy" @click="save">
              {{ error ? "重试保存" : "保存" }}
            </button>
            <Export v-if="!note.deleted" :disabled="dirty" :url="'/notes/export?ids=' + note.id" />
          </div>
          <input v-model="note.title" class="headline10" aria-label="笔记标题" maxlength="150" />
          <div class="tools10">
            <select v-model="note.topic" aria-label="所属专题">
              <option :value="null">未分类</option>
              <option v-for="t in topics" :key="t.id" :value="t.id">{{ t.name }}</option>
            </select>
            <input
              v-model="tag"
              placeholder="标签，用逗号分隔"
              @input="note.tags = tags(($event.target as HTMLInputElement).value)"
            />
          </div>
          <h2>我的理解</h2>
          <textarea
            v-model="note.body"
            aria-label="我的理解"
            maxlength="15000"
            rows="6"
            placeholder="记录问题、解释或下一步想法…"
          />
          <template v-if="note.summary">
            <h2>
              AI 归纳
              <small>{{ note.edited ? "人工修改 · " : "" }}待复核</small>
            </h2>
            <textarea v-model="note.summary" rows="4" @input="note.edited = true" />
          </template>
          <h2>原文摘录</h2>
          <button v-if="chosen.length" @click="bind">补充所选笔记的引用</button>
          <article v-for="(k, i) in note.refs" :key="k">
            <template v-if="src[k]">
              <small>
                {{ kinds[src[k].kind] }} · {{ src[k].title }} · 第 {{ src[k].page }} 页　{{
                  src[k].section
                }}
              </small>
              <blockquote>{{ src[k].text }}</blockquote>
              <button :id="'proof' + k" @click="view(k)">核对原文</button>
            </template>
            <strong v-else>来源失效</strong>
            <button @click="note.refs.splice(i, 1)">解除引用</button>
          </article>
          <p v-if="!note.refs.length">个人笔记可独立保存。勾选列表中的笔记可补充引用。</p>
        </template>
        <template v-else>
          <h2>最近修改</h2>
          <p>选择一条笔记继续编辑，或勾选多条笔记整理综述。</p>
          <button @click="showMarks(1)">从已有批注摘录</button>
        </template>
      </section>
    </div>
    <Proof v-if="proof" :source-key="proof" @close="proof = ''" />
  </main>
</template>
