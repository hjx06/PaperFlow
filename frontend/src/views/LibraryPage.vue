<script setup lang="ts">
import { stages } from "@/components/desk11";
import { computed, ref, watch, onBeforeUnmount, onMounted } from "vue";
import { useRoute, useRouter, type LocationQueryRaw } from "vue-router";
import { Download, Star, FileUp, SlidersHorizontal, Search, Trash2, Undo2 } from "lucide-vue-next";
import { ElMessage } from "element-plus";
import { useIndexes } from "@/composables/useIndexes";
import { labels as indexLabels, running } from "@/api/retrieval";
import { useRetrieval } from "@/stores/retrieval";
import { useLibrary } from "@/stores/library";
import * as api from "@/api/library";
import type { Group, GroupKind, Paper, Action, Listing } from "@/types/library";
import PaperList from "@/components/library/PaperList.vue";
import SheetDialog from "@/components/library/SheetDialog.vue";
import GroupManager from "@/components/library/GroupManager.vue";
import PaperDetails from "@/components/library/PaperDetails.vue";
const route = useRoute(),
  router = useRouter(),
  lib = useLibrary();
const trash = computed(() => route.path === "/trash"),
  favorites = computed(() => route.path === "/favorites");
const query = computed(() => route.query),
  page = computed(() => Number(query.value.page) || 1);
const folders = ref<Group[]>([]),
  tags = ref<Group[]>([]),
  result = ref<Listing>(),
  error = ref(""),
  loading = ref(true);
const selected = ref<number[]>([]),
  panel = ref<"filters" | "groups" | Action>(),
  target = ref(0),
  busy = ref(false),
  problem = ref("");
const q = ref(""),
  filters = ref({ folder: "", tag: "", year: "", favorite: false });
const changed = computed(() =>
  ["folder", "tag", "year", "favorite", "stage", "indexed"].some((k) => query.value[k]),
);
const sort = computed(() => String(query.value.sort || (trash.value ? "deleted" : "created")));
const params = computed(() => ({
  q: query.value.q,
  indexed: query.value.indexed,
  stage: query.value.stage,
  folder: query.value.folder,
  tag: query.value.tag,
  year: query.value.year,
  favorite: favorites.value || query.value.favorite === "true",
  trash: trash.value,
  sort: sort.value,
  page: page.value,
}));
const { jobs, busyIndex, indexAction } = useIndexes(
  computed(() => (trash.value ? [] : result.value?.items.map((p) => p.id) || [])),
);
const retrieval = useRetrieval();
function fullText() {
  retrieval.choose(selected.value);
  router.push("/retrieval");
}
const life = new AbortController();
let timer: number;
function navigate(fields: LocationQueryRaw, replace = false) {
  const to = { path: route.path, query: { ...route.query, page: undefined, ...fields } };
  return replace ? router.replace(to) : router.push(to);
}
function filterStage(v: string) {
  const legacy = ["true", "false"].includes(v);
  navigate({ stage: !legacy && v ? v : undefined, indexed: legacy ? v : undefined });
}
function search() {
  clearTimeout(timer);
  timer = window.setTimeout(() => navigate({ q: q.value.trim() || undefined }), 320);
}
function close() {
  navigate({ paper: undefined, page: query.value.page }, true);
}
function saved() {
  lib.revision++;
  close();
  ElMessage.success("题录已保存");
}
onMounted(() => {
  if (route.query.import === "1") {
    navigate({ import: undefined }, true);
    lib.open();
  }
});
onBeforeUnmount(() => {
  clearTimeout(timer);
  life.abort();
});
watch(
  () => route.fullPath,
  () => {
    clearTimeout(timer);
    q.value = String(route.query.q || "");
    panel.value = undefined;
    selected.value = [];
  },
  { immediate: true },
);
// 详情打开和关闭不重建列表，保持触发按钮和键盘焦点。
watch(
  [() => JSON.stringify(params.value), () => lib.revision],
  async ([current], [previous], cleanup) => {
    // 切换筛选或进入回收站时，不能让旧列表接受新页面的批量操作。
    if (previous !== current) result.value = undefined;
    const ctrl = new AbortController(),
      s = ctrl.signal;
    cleanup(() => ctrl.abort());
    loading.value = true;
    error.value = "";
    try {
      const [f, t, list] = await Promise.all([
        api.groups("folders", s),
        api.groups("tags", s),
        api.listing(params.value, s),
      ]);
      if (s.aborted) return;
      folders.value = f;
      tags.value = t;
      result.value = list;
      selected.value = selected.value.filter((id) => list.items.some((p) => p.id === id));
      if (!list.items.length && page.value > 1)
        navigate({ page: Math.ceil(list.total / 15) || 1 }, true);
    } catch (e) {
      if (!s.aborted) error.value = (e as Error).message;
    } finally {
      if (!s.aborted) loading.value = false;
    }
  },
  { immediate: true },
);
function filter() {
  const r = query.value;
  filters.value = {
    folder: String(r.folder ?? ""),
    tag: String(r.tag ?? ""),
    year: String(r.year ?? ""),
    favorite: r.favorite === "true",
  };
  panel.value = "filters";
}
function apply() {
  const f = filters.value;
  panel.value = undefined;
  navigate({
    folder: f.folder || undefined,
    tag: f.tag || undefined,
    year: f.year || undefined,
    favorite: f.favorite ? "true" : undefined,
  });
}
function regroup(kind: GroupKind, removed?: number) {
  const key = kind === "tags" ? "tag" : "folder";
  if (removed && Number(query.value[key]) === removed) navigate({ [key]: undefined }, true);
  lib.revision++;
}
function selectAll() {
  const rows = result.value?.items || [];
  selected.value = selected.value.length === rows.length ? [] : rows.map((p) => p.id);
}
async function operate(task: () => Promise<unknown>, refresh = true) {
  if (busy.value) return;
  busy.value = true;
  problem.value = "";
  try {
    await task();
    if (!life.signal.aborted && refresh) lib.revision++;
  } catch (e) {
    if (!life.signal.aborted) {
      problem.value = (e as Error).message;
      if (!panel.value) ElMessage.error(problem.value);
    }
  } finally {
    busy.value = false;
  }
}
const labels = { move: "移动到", tag: "添加标签", trash: "移入回收站", restore: "恢复" };
const ids = ref<number[]>([]);
function choose(action: Action, id?: number) {
  ids.value = id ? [id] : [...selected.value];
  problem.value = "";
  target.value = 0;
  panel.value = action;
}
function execute(action: Action) {
  operate(async () => {
    const count = await api.batch(action, ids.value, target.value);
    if (life.signal.aborted) return;
    panel.value = undefined;
    selected.value = [];
    ElMessage.success("操作完成，共 " + count + " 篇");
  });
}
function star(p: Paper) {
  operate(() => api.star(p));
}
</script>
<template>
  <section class="shelf">
    <h1 class="sr-only">{{ $route.meta.title }}</h1>
    <div class="tools">
      <label class="lookup">
        <Search />
        <input
          v-model="q"
          type="search"
          maxlength="255"
          aria-label="检索文献"
          placeholder="搜题录 · 题名、作者、DOI 或文件名"
          @input="search"
        />
      </label>
      <button class="secondary" @click="filter">
        <SlidersHorizontal />
        筛选{{ changed ? " •" : "" }}
      </button>
      <select
        aria-label="排序"
        :value="sort"
        @change="navigate({ sort: ($event.target as HTMLSelectElement).value })"
      >
        <option v-if="trash" value="deleted">最近删除</option>
        <option value="created">最近导入</option>
        <option value="updated">最近更新</option>
        <option value="year">年份降序</option>
        <option value="title">题名升序</option>
      </select>
      <button v-if="!trash" class="primary" @click="lib.open">
        <FileUp />
        {{ lib.running ? "导入中" : "导入 PDF" }}
      </button>
    </div>
    <div class="selection row">
      <button v-if="!trash" class="link" @click="fullText">全文检索 ↗</button>
      <select
        v-if="!trash"
        class="indexFilter"
        aria-label="索引状态"
        :value="query.stage || query.indexed || ''"
        @change="filterStage(($event.target as HTMLSelectElement).value)"
      >
        <option value="">全部索引状态</option>
        <option v-for="(label, k) in stages" :key="k" :value="k">{{ label }}</option>
        <option value="true">已建索引</option>
        <option value="false">未建索引</option>
      </select>
      <label v-if="result?.items.length && !error">
        <input
          type="checkbox"
          :checked="selected.length === result.items.length"
          :indeterminate="!!selected.length && selected.length < result.items.length"
          @change="selectAll"
        />
        全选本页
      </label>
      <template v-if="selected.length">
        <b>已选 {{ selected.length }} 篇</b>
        <template v-if="!trash">
          <button
            class="link"
            @click="router.push({ path: '/chat', query: { papers: selected.join(',') } })"
          >
            针对所选论文提问
          </button>
          <button
            class="link"
            :disabled="selected.length < 2 || selected.length > 4"
            title="按勾选顺序选择 2 至 4 篇"
            @click="router.push({ path: '/comparison', query: { papers: selected.join(',') } })"
          >
            对比文献
          </button>
          <button class="link" :disabled="busyIndex" @click="indexAction(selected)">
            建立索引
          </button>
          <button :disabled="busyIndex" @click="indexAction(selected, 'rebuild')">批量重建</button>
          <button
            v-if="selected.some((i) => jobs[i] && running(jobs[i]))"
            @click="indexAction(selected, 'stop')"
          >
            停止建库
          </button>
          <button @click="choose('move')">移动到</button>
          <button @click="choose('tag')">添加标签</button>
          <button class="failed" @click="choose('trash')">移入回收站</button>
        </template>
        <button v-else @click="choose('restore')">恢复</button>
      </template>
      <template v-else>
        <span v-if="result && !error">共 {{ result.total }} 篇</span>
        <button v-if="changed || query.q || error" class="link" @click="$router.push(route.path)">
          清除筛选
        </button>
      </template>
      <button class="link ml-auto" @click="panel = 'groups'">管理分组</button>
    </div>
    <p v-if="error" role="alert">
      {{ error }}
      <button @click="lib.revision++">重试</button>
    </p>
    <p v-else-if="loading && !result">正在加载文献…</p>
    <template v-else-if="result">
      <PaperList
        v-if="result.items.length"
        :items="result.items"
        :aria-busy="loading"
        @open="navigate({ paper: $event.id, page: query.page })"
      >
        <template #before="{ paper: p }">
          <input v-model="selected" type="checkbox" :value="p.id" :aria-label="'选择 ' + p.title" />
        </template>
        <template #meta="{ paper: p }">
          <div class="tags">
            <button v-if="p.folder_id" @click="navigate({ folder: p.folder_id })">
              {{ folders.find((f) => f.id === p.folder_id)?.name }}
            </button>
            <button v-for="t in p.tags" :key="t.id" @click="navigate({ tag: t.id })">
              # {{ t.name }}
            </button>
          </div>
          <div v-if="!trash && jobs[p.id]" class="indexLine">
            <template v-for="j in [jobs[p.id]]" :key="j.id || 0">
              <span :class="{ available: j.active }">{{ indexLabels[j.status] }}</span>
              <template v-if="running(j)">
                <progress
                  v-if="['encoding', 'splitting', 'parsing'].includes(j.status)"
                  :max="j.total"
                  :value="j.done"
                />
                <span v-if="['encoding', 'splitting', 'parsing'].includes(j.status)">
                  {{ j.done }} / {{ j.total }} {{ j.status === "encoding" ? "块" : "页" }}
                </span>
                <button :disabled="busyIndex" @click="indexAction([p.id], 'stop')">停止</button>
              </template>
              <template v-else>
                <span v-if="j.chunks">{{ j.chunks }} 块</span>
                <span v-if="j.skipped">跳过 {{ j.skipped }} 页</span>
                <button
                  :disabled="busyIndex"
                  @click="indexAction([p.id], j.status === 'none' ? 'start' : 'rebuild')"
                >
                  {{ j.status === "none" ? "建立索引" : j.status === "ready" ? "重建" : "重试" }}
                </button>
                <button v-if="j.id" :disabled="busyIndex" @click="indexAction([p.id], 'remove')">
                  移除索引
                </button>
                <span v-if="j.error" class="failed">{{ j.error }}</span>
              </template>
              <span v-if="j.active && j.active !== j.status">原索引仍可用</span>
            </template>
          </div>
        </template>
        <template #after="{ paper: p }">
          <div class="row itemActions">
            <RouterLink v-if="!trash" class="link" :to="'/reader/' + p.id">阅读</RouterLink>
            <RouterLink v-if="!trash" class="link" :to="'/review/' + p.id">精读</RouterLink>
            <button
              v-if="!trash"
              class="icon"
              :disabled="busy"
              :aria-label="p.favorite ? '取消收藏' : '收藏'"
              :aria-pressed="p.favorite"
              @click="star(p)"
            >
              <Star :fill="p.favorite ? 'currentColor' : 'none'" />
            </button>
            <button
              class="icon"
              aria-label="下载原件"
              @click="operate(() => api.saveFile(p, life.signal), false)"
            >
              <Download />
            </button>
            <button
              class="icon"
              :aria-label="trash ? '恢复' : '移入回收站'"
              @click="choose(trash ? 'restore' : 'trash', p.id)"
            >
              <Undo2 v-if="trash" />
              <Trash2 v-else />
            </button>
          </div>
        </template>
      </PaperList>
      <div v-else class="blank">
        <h2>
          {{
            lib.running
              ? "正在导入文献…"
              : changed || query.q
                ? "没有符合条件的文献"
                : trash
                  ? "回收站为空"
                  : favorites
                    ? "还没有收藏"
                    : "导入第一篇文献"
          }}
        </h2>
        <p v-if="!changed && !query.q && !trash">
          {{
            favorites
              ? "在文献库点击星标即可收藏。"
              : "选择一份或多份 PDF，提取题名和作者后可以继续编辑。"
          }}
        </p>
      </div>
      <div v-if="result.total > 15" class="row justify-center my-6">
        <button :disabled="page <= 1" @click="navigate({ page: page - 1 })">上一页</button>
        {{ page }} / {{ Math.ceil(result.total / 15) }}
        <button :disabled="page * 15 >= result.total" @click="navigate({ page: page + 1 })">
          下一页
        </button>
      </div>
    </template>
    <SheetDialog v-if="panel === 'filters'" title="筛选文献" side @close="panel = undefined">
      <form class="stack" @submit.prevent="apply">
        <label>
          文件夹
          <select v-model="filters.folder">
            <option value="">所有文件夹</option>
            <option value="0">未分类</option>
            <option v-for="g in folders" :key="g.id" :value="String(g.id)">{{ g.name }}</option>
          </select>
        </label>
        <label>
          标签
          <select v-model="filters.tag">
            <option value="">所有标签</option>
            <option v-for="g in tags" :key="g.id" :value="String(g.id)">{{ g.name }}</option>
          </select>
        </label>
        <label>
          发表年份
          <input
            v-model="filters.year"
            inputmode="numeric"
            pattern="[1-9][0-9]{3}"
            placeholder="四位年份"
          />
        </label>
        <label v-if="!favorites">
          <input v-model="filters.favorite" type="checkbox" />
          仅收藏
        </label>
        <button class="primary">应用筛选</button>
      </form>
    </SheetDialog>
    <GroupManager
      v-else-if="panel === 'groups'"
      :folders="folders"
      :tags="tags"
      @close="panel = undefined"
      @changed="regroup"
    />
    <SheetDialog
      v-else-if="panel"
      :title="labels[panel] + ' · ' + ids.length + ' 篇'"
      @close="panel = undefined"
    >
      <div class="stack">
        <select v-if="panel === 'move' || panel === 'tag'" v-model="target" aria-label="目标分组">
          <option :value="0" :disabled="panel === 'tag'">
            {{ panel === "move" ? "未分类" : "请选择标签" }}
          </option>
          <option v-for="g in panel === 'move' ? folders : tags" :key="g.id" :value="g.id">
            {{ g.name }}
          </option>
        </select>
        <p v-if="panel === 'tag' && !tags.length">请先在管理分组中新建标签。</p>
        <p v-if="panel === 'trash'">原文件、收藏和分组会保留，可在回收站恢复。</p>
        <p v-if="problem" role="alert">{{ problem }}</p>
        <button
          class="primary"
          :disabled="busy || (panel === 'tag' && !target)"
          @click="execute(panel)"
        >
          确认{{ labels[panel] }}
        </button>
      </div>
    </SheetDialog>
    <PaperDetails
      v-if="query.paper"
      :id="Number(query.paper)"
      :key="String(query.paper)"
      :folders="folders"
      :tags="tags"
      @close="close"
      @saved="saved"
    />
  </section>
</template>
