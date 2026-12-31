<script setup lang="ts">
import { ref, computed, onBeforeUnmount, onMounted, watch } from "vue";
import { Search, ArrowUpRight } from "lucide-vue-next";
import { modes, type Results, type Catalog } from "@/api/retrieval";
import { request } from "@/api/http";
import { groups } from "@/api/library";
import type { Group } from "@/types/library";
import { useAuth } from "@/stores/auth";
import { useRetrieval } from "@/stores/retrieval";
const form = useRetrieval(),
  catalog = ref<Catalog>(),
  folders = ref<Group[]>([]),
  result = ref<Results>(),
  error = ref(""),
  busy = ref(false);
const auth = useAuth();
function remember() {
  form.returning = true;
  // 刷新阅读器后仍能返回。只存本标签页的条件，不保存检索结果。
  sessionStorage.setItem(
    "paperflow-back",
    JSON.stringify({ owner: auth.user?.id, fields: form.$state, top: window.scrollY }),
  );
}
const life = new AbortController();
let current: AbortController | undefined;
const valid = computed(
  () =>
    !!form.query.trim() &&
    (form.range !== "papers" || form.ids.length) &&
    (form.range !== "folder" || form.folder) &&
    catalog.value?.modes.includes(form.mode),
);
function cancel() {
  current?.abort();
  current = undefined;
  busy.value = false;
}
async function search() {
  if (!valid.value || busy.value) return;
  const task = (current = new AbortController());
  busy.value = true;
  error.value = "";
  result.value = undefined;
  const scope =
    form.range === "papers"
      ? { ids: form.ids }
      : form.range === "folder"
        ? { folder: form.folder }
        : {};
  try {
    const data = await request<Results>({
      url: "/retrieval/search",
      method: "POST",
      timeout: 120000,
      signal: task.signal,
      data: { scope, query: form.query, mode: form.mode, top_k: form.limit },
    });
    if (task === current) result.value = data;
  } catch (e) {
    if (task === current) error.value = (e as Error).message;
  } finally {
    if (task === current) cancel();
  }
}
watch(
  () => [form.range, form.folder, form.ids.join(), form.mode, form.query, form.limit],
  () => {
    cancel();
    result.value = undefined;
    error.value = "";
  },
  { flush: "sync" },
);
async function load() {
  error.value = "";
  try {
    const [data, list] = await Promise.all([
      request<Catalog>({ url: "/retrieval/status", signal: life.signal }),
      groups("folders", life.signal),
    ]);
    if (life.signal.aborted) return;
    const saved = JSON.parse(sessionStorage.getItem("paperflow-back") || "null");
    sessionStorage.removeItem("paperflow-back");
    if (saved?.owner === auth.user?.id) form.$patch(saved.fields);
    catalog.value = data;
    folders.value = list;
    form.ids = form.ids.filter((id) => data.papers.some((p) => p.id === id));
    if (!data.modes.includes(form.mode)) form.mode = "bm25";
    if (form.returning) {
      form.returning = false;
      await search();
      if (saved?.owner === auth.user?.id && !life.signal.aborted) window.scrollTo(0, saved.top);
    }
  } catch (e) {
    if (!life.signal.aborted) error.value = (e as Error).message;
  }
}
onMounted(load);
onBeforeUnmount(() => {
  cancel();
  life.abort();
});
</script>
<template>
  <section class="retrieval">
    <div class="kicker">PAPERFLOW　 /　全文检索</div>
    <h1>检索原文</h1>
    <p class="hint">
      仅在本机检索已建立索引的文献。
      <RouterLink to="/library">管理索引 ↗</RouterLink>
    </p>
    <form @submit.prevent="search">
      <div class="searchBox">
        <Search />
        <input
          v-model="form.query"
          aria-label="全文检索"
          placeholder="输入研究问题、术语或指标"
          maxlength="500"
          required
        />
        <button v-if="busy" type="button" @click="cancel">取消</button>
        <button v-else :disabled="!valid">检索</button>
      </div>
      <div class="choices">
        <select v-model="form.range" aria-label="检索范围">
          <option value="all">全部文献</option>
          <option value="papers">指定文献</option>
          <option value="folder">按文件夹</option>
        </select>
        <select v-if="form.range === 'folder'" v-model="form.folder" aria-label="选择文件夹">
          <option :value="0">请选择文件夹</option>
          <option v-for="f in folders" :key="f.id" :value="f.id">{{ f.name }}</option>
        </select>
        <select v-model="form.limit" aria-label="结果上限">
          <option v-for="n in [3, 5, 10]" :key="n" :value="n">前 {{ n }} 条</option>
        </select>
        <div class="modes">
          <button
            v-for="(name, key) in modes"
            :key="key"
            type="button"
            :aria-pressed="form.mode === key"
            :disabled="!catalog?.modes.includes(key)"
            @click="form.mode = key"
          >
            {{ name }}
          </button>
        </div>
      </div>
      <div v-if="form.range === 'papers'" class="sources">
        <small>已选 {{ form.ids.length }} 篇</small>
        <label v-for="p in catalog?.papers" :key="p.id">
          <input v-model="form.ids" type="checkbox" :value="p.id" />
          {{ p.title }}
          <small v-if="!p.status">未建索引</small>
        </label>
      </div>
    </form>
    <p v-if="catalog && !catalog.modes.includes('vector')" class="hint">
      {{ !catalog.model ? "未准备本地模型" : "暂无可用向量索引" }}，仅关键词可用
    </p>
    <div v-if="error" role="alert">
      {{ error }}
      <button v-if="!catalog" @click="load">重试</button>
    </div>
    <p v-if="busy" role="status">
      正在本机检索{{ form.mode !== "bm25" && !catalog?.loaded ? "，首次使用需加载模型" : "" }}…
    </p>
    <template v-if="result">
      <div class="summary">
        {{ modes[result.mode] }} · 已检索 {{ result.indexed }} / {{ result.total }} 篇　 返回
        {{ result.items.length }} 条　{{ result.elapsed_ms }} ms
      </div>
      <p v-if="result.notice" class="hint">{{ result.notice }}</p>
      <article v-for="e in result.items" :key="e.chunk_id" class="evidence">
        <span class="number">{{ String(e.citation).padStart(2, "0") }}</span>
        <div>
          <h2>{{ e.title }}</h2>
          <div class="meta">
            第 {{ e.page }} 页　{{ e.section }}　{{
              e.channels.map((c) => (c === "bm25" ? "BM25" : "BGE-M3")).join(" + ")
            }}
          </div>
          <blockquote>{{ e.text }}</blockquote>
          <RouterLink :to="'/reader/' + e.paper_id + '?evidence=' + e.chunk_id" @click="remember">
            查看原文
            <ArrowUpRight />
          </RouterLink>
          <RouterLink
            style="margin-left: 1rem"
            :to="{ path: '/chat', query: { papers: String(e.paper_id) } }"
          >
            带入问答
          </RouterLink>
        </div>
      </article>
    </template>
  </section>
</template>
<style scoped>
.retrieval {
  max-width: 950px;
  margin: 12px auto;
  overflow-wrap: anywhere;
}
.kicker,
.number,
.meta,
.summary,
.hint,
small {
  color: var(--muted);
  font-size: 13px;
}
.kicker {
  letter-spacing: 0.14em;
  color: var(--amber);
}
.retrieval h1 {
  font: 600 34px var(--serif);
  margin: 10px 0;
}
.hint {
  margin: 10px 0 20px;
}
.retrieval a {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  color: var(--accent);
  font-size: 14px;
}
.retrieval svg {
  width: 18px;
  flex: none;
}
.searchBox,
.choices,
.modes {
  display: flex;
  align-items: center;
  gap: 12px;
}
.searchBox {
  background: var(--surface);
  border: 1px solid var(--line);
  border-bottom: 2px solid var(--amber);
  padding: 8px 10px 8px 15px;
  border-radius: 6px 6px 0 0;
}
.searchBox input {
  border: none;
  min-width: 0;
  background: transparent;
  flex: 1;
  font-size: 16px;
  padding: 4px;
}
.searchBox button {
  background: var(--text);
  color: var(--bg);
  padding: 9px 20px;
  flex: none;
  border-radius: 5px;
}
.choices {
  margin: 14px 0 24px;
  flex-wrap: wrap;
  font-size: 14px;
}
.choices select {
  max-width: 100%;
  width: auto;
  padding: 6px 10px;
}
.modes {
  margin-left: auto;
  gap: 4px;
  flex-wrap: wrap;
}
.modes button {
  padding: 7px 11px;
  border-radius: 5px;
}
.modes [aria-pressed="true"] {
  color: var(--amber);
  background: var(--hit);
}
button:disabled {
  opacity: 0.48;
  cursor: not-allowed;
}
.sources {
  max-height: 190px;
  overflow: auto;
  margin-bottom: 20px;
}
.sources label {
  display: block;
  margin: 8px 0;
  font-size: 14px;
}
.sources input {
  width: 16px;
  height: 16px;
  vertical-align: middle;
  margin-right: 10px;
  accent-color: var(--amber);
}
.summary {
  border-top: 1px solid var(--line);
  padding: 14px 0;
}
.evidence {
  display: grid;
  grid-template-columns: 48px minmax(0, 1fr);
  border-top: 1px solid var(--line);
  padding: 21px 0;
}
.number {
  font: italic 22px var(--serif);
  color: var(--amber);
}
.evidence h2 {
  font: 600 21px/1.4 var(--serif);
}
.meta {
  margin-top: 5px;
}
blockquote {
  font: 17px/1.8 var(--serif);
  margin: 15px 0;
  border-left: 2px solid var(--line);
  padding-left: 16px;
  white-space: pre-line;
  max-height: 13em;
  overflow: auto;
}
@media (max-width: 640px) {
  .modes {
    margin: 0;
  }
  .evidence {
    grid-template-columns: 32px minmax(0, 1fr);
  }
  .searchBox {
    gap: 4px;
    padding-left: 6px;
  }
  .searchBox input {
    font-size: 14px;
  }
  .searchBox button {
    padding: 8px 12px;
  }
}
</style>
