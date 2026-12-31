<script setup lang="ts">
import { computed, ref, onBeforeUnmount, onMounted, nextTick, watch } from "vue";
import { onBeforeRouteLeave, onBeforeRouteUpdate } from "vue-router";
import { useAuth } from "@/stores/auth";
import { request, ApiError } from "@/api/http";
import type { Version, Branch } from "@/api/review";
import { layout, change, copy, checkpoint, rewind, descendants, mark, exportTree } from "./map";
const props = defineProps<{ version: Version; target?: string }>();
const emit = defineEmits<{ cite: [number]; reload: []; report: [string]; verify: [] }>();
const auth = useAuth();
const v = props.version;
const slot = "pf-review-map-" + v.id;
const previous =
  history.state.reviewMap?.v === v.id
    ? history.state.reviewMap
    : JSON.parse(sessionStorage.getItem(slot) || "null");
const tree = ref(copy(v.tree)),
  revision = ref(v.revision),
  selected = ref(props.target || previous?.id || "root"),
  edit = ref(!!props.target),
  outline = ref(false),
  query = ref(""),
  error = ref("");
const current = computed(() => tree.value.find((n) => n.id === selected.value) || tree.value[0]);
const original = computed(() => v.initial.find((n) => n.id === current.value.id));
const candidates = computed(() =>
  tree.value.filter((n) => !descendants(tree.value, current.value.id).includes(n.id)),
);
const graph = computed(() => layout(tree.value, v));
const past = ref<Branch[][]>([]),
  future = ref<Branch[][]>([]);
const dirty = ref(false),
  saving = ref(false),
  conflict = ref(false),
  controller = new AbortController();
let timer = 0,
  seq = 0;
function schedule() {
  dirty.value = true;
  seq++;
  clearTimeout(timer);
  if (!conflict.value) timer = window.setTimeout(save, 900);
}
function replace(nodes: Branch[]) {
  checkpoint(past.value, tree.value);
  future.value = [];
  tree.value = nodes;
  schedule();
}
function act(action: string, value = "") {
  error.value = "";
  if (action === "delete" && !confirm("删除该节点及全部下级节点？")) return;
  try {
    const id = action === "add" ? "u-" + crypto.randomUUID() : value,
      prev = current.value;
    replace(change(tree.value, prev.id, action, id));
    if (action === "add" || action === "move") void locate(action === "add" ? id : prev.id);
    if (action === "delete") select(prev.parent!);
  } catch (e) {
    error.value = (e as Error).message;
  }
}
function undo(redo = false) {
  tree.value = redo
    ? rewind(future.value, past.value, tree.value)
    : rewind(past.value, future.value, tree.value);
  if (!tree.value.some((n) => n.id === selected.value)) selected.value = "root";
  schedule();
}
function modify(fields: Partial<Branch>) {
  const nodes = copy(tree.value),
    n = nodes.find((n) => n.id === current.value.id)!;
  Object.assign(n, fields);
  if (n.origin !== "manual") n.edited = true;
  replace(nodes);
}
function toggleRef(i: number) {
  const a = current.value.refs;
  modify({ refs: a.includes(i) ? a.filter((x) => x !== i) : [...a, i] });
}
function reset() {
  if (confirm("恢复初始结构？保存后仍可在本次编辑中撤销。")) {
    replace(copy(v.initial));
    select("root");
  }
}
async function save() {
  if (saving.value || conflict.value || !dirty.value) return;
  if (tree.value.some((n) => !n.title.trim())) {
    error.value = "节点标题不能为空";
    return;
  }
  const at = seq;
  saving.value = true;
  error.value = "";
  try {
    const result = await request<{ tree: Branch[]; revision: number }>({
      url: "/mindmaps/" + v.id,
      method: "PUT",
      data: { tree: tree.value, revision: revision.value },
      signal: controller.signal,
    });
    revision.value = result.revision;
    v.revision = result.revision;
    v.tree = result.tree;
    if (at === seq) {
      tree.value = copy(result.tree);
      dirty.value = false;
    }
  } catch (e) {
    error.value = "保存失败 · " + (e as Error).message;
    conflict.value = e instanceof ApiError && e.status === 409;
  } finally {
    saving.value = false;
    if (at !== seq && !controller.signal.aborted && !conflict.value) void save();
  }
}
function reload() {
  if (confirm("放弃本地草稿并重新加载已保存版本？")) emit("reload");
}
function guard() {
  if (auth.user && dirty.value && !confirm("仍有未保存的修改。放弃本地草稿并离开？")) return false;
}
function warn(e: BeforeUnloadEvent) {
  if (dirty.value) {
    e.preventDefault();
    e.returnValue = true;
  }
}
onBeforeRouteLeave(guard);
onBeforeRouteUpdate(guard);
defineExpose({ guard });
const canvas = ref<HTMLElement>(),
  x = ref(0),
  y = ref(0),
  scale = ref(1);
function fit() {
  const el = canvas.value;
  if (!el) return;
  scale.value = Math.min(
    1.1,
    el.clientWidth / graph.value.width,
    el.clientHeight / graph.value.height,
  );
  x.value = (el.clientWidth - graph.value.width * scale.value) / 2;
  y.value = (el.clientHeight - graph.value.height * scale.value) / 2;
}
function zoom(f: number) {
  const el = canvas.value!,
    s = Math.min(3, Math.max(0.03, scale.value * f)),
    ratio = s / scale.value;
  x.value = x.value * ratio + (el.clientWidth / 2) * (1 - ratio);
  y.value = y.value * ratio + (el.clientHeight / 2) * (1 - ratio);
  scale.value = s;
}
function select(id: string) {
  selected.value = id;
  edit.value = true;
  outline.value = false;
}
async function locate(id: string) {
  select(id);
  const nodes = copy(tree.value);
  let a = nodes.find((n) => n.id === id),
    changed = false;
  while (a?.parent) {
    a = nodes.find((n) => n.id === a!.parent);
    if (a?.folded) {
      a.folded = false;
      changed = true;
    }
  }
  if (changed) replace(nodes);
  await nextTick();
  const e = graph.value.nodes.find((n) => n.n.id === id),
    el = canvas.value;
  if (!e || !el) return;
  scale.value = Math.min(1, el.clientWidth / 280);
  x.value = el.clientWidth / 2 - (e.x + 126) * scale.value;
  y.value = el.clientHeight / 2 - (e.y + e.h / 2) * scale.value;
}
function find() {
  const hits = tree.value.filter((n) =>
    (n.title + n.note).toLowerCase().includes(query.value.trim().toLowerCase()),
  );
  if (!hits.length) {
    error.value = "未找到节点";
    return;
  }
  error.value = "";
  void locate(hits[(hits.indexOf(current.value) + 1) % hits.length].id);
}
let drag: { id: number; x: number; y: number } | undefined;
function start(e: PointerEvent) {
  if ((e.target as Element).closest("[data-id]")) return;
  canvas.value!.setPointerCapture(e.pointerId);
  drag = { id: e.pointerId, x: e.clientX - x.value, y: e.clientY - y.value };
}
function pan(e: PointerEvent) {
  if (drag?.id === e.pointerId) {
    x.value = e.clientX - drag.x;
    y.value = e.clientY - drag.y;
  }
}
function remember() {
  if (!auth.user) return;
  sessionStorage.setItem(
    slot,
    JSON.stringify({
      v: v.id,
      id: selected.value,
      x: x.value,
      y: y.value,
      scale: scale.value,
      edit: edit.value,
    }),
  );
  history.replaceState(
    {
      ...history.state,
      node: "",
      reviewMap: {
        edit: edit.value,
        v: v.id,
        id: selected.value,
        x: x.value,
        y: y.value,
        scale: scale.value,
      },
    },
    "",
  );
}
watch([x, y, scale, selected, edit], remember);
function cite(i: number) {
  remember();
  emit("cite", i);
}
async function output(format: string) {
  try {
    const current = await request<Version>({ url: "/reviews/" + v.id, signal: controller.signal });
    v.stale = current.stale;
    await exportTree(tree.value, v, format);
  } catch (e) {
    error.value = (e as Error).message;
  }
}
onMounted(() => {
  window.addEventListener("beforeunload", warn);
  const a = previous;
  if (props.target) void locate(props.target);
  else if (a?.v === v.id) {
    x.value = a.x;
    y.value = a.y;
    scale.value = a.scale;
    edit.value = !!a.edit;
  } else fit();
});
onBeforeUnmount(() => {
  clearTimeout(timer);
  controller.abort();
  window.removeEventListener("beforeunload", warn);
});
</script>
<template>
  <div
    class="mapView"
    @keydown.esc="
      edit = false;
      outline = false;
    "
  >
    <div class="lineTools">
      <button
        @click="
          outline = !outline;
          edit = false;
        "
      >
        大纲
      </button>
      <input
        v-model="query"
        placeholder="搜索节点"
        aria-label="搜索节点"
        @keydown.enter="!$event.isComposing && find()"
      />
      <button @click="find">查找</button>
      <button @click="zoom(0.8)">−</button>
      {{ Math.round(scale * 100) }}%
      <button @click="zoom(1.25)">＋</button>
      <button @click="fit">适应</button>
      <button @click="locate('root')">根节点</button>
      <button :disabled="!past.length" @click="undo()">撤销</button>
      <button :disabled="!future.length" @click="undo(true)">重做</button>
      <button @click="reset">恢复初始</button>
      <button :disabled="saving || conflict" @click="save">保存</button>
      <small role="status">
        {{ saving ? "保存中" : conflict ? "保存冲突" : dirty ? "未保存" : "已保存" }} · r{{
          revision
        }}
      </small>
      <span>完整树</span>
      <button v-for="f in ['svg', 'png', 'md']" :key="f" @click="output(f)">
        {{ f.toUpperCase() }}
      </button>
    </div>
    <div v-if="error" role="alert">
      {{ error }}
      <button v-if="conflict" @click="reload">重新加载</button>
    </div>
    <div class="board">
      <div v-if="outline" class="inspector">
        <button @click="outline = false">关闭大纲</button>
        <button
          v-for="e in layout(tree, v, true).nodes"
          :key="e.n.id"
          class="outlineItem"
          :style="{ paddingLeft: e.depth * 13 + 6 + 'px' }"
          @click="locate(e.n.id)"
        >
          {{ e.n.title }}
        </button>
      </div>
      <div
        ref="canvas"
        class="mapCanvas"
        tabindex="0"
        @wheel.prevent="zoom($event.deltaY > 0 ? 0.9 : 1.1)"
        @pointerdown="start"
        @pointermove="pan"
        @lostpointercapture="drag = undefined"
      >
        <svg width="100%" height="100%" aria-label="论文结构图">
          <g :transform="'translate(' + x + ' ' + y + ') scale(' + scale + ')'">
            <path
              v-for="d in graph.paths"
              :key="d"
              :d="d"
              fill="none"
              stroke="var(--muted)"
              stroke-width="1.4"
            />
            <g
              v-for="e in graph.nodes"
              :key="e.n.id"
              :data-id="e.n.id"
              :transform="'translate(' + e.x + ' ' + e.y + ')'"
              tabindex="0"
              role="button"
              :aria-label="e.n.title"
              @keydown.enter="select(e.n.id)"
              @click="select(e.n.id)"
            >
              <rect
                width="252"
                :height="e.h"
                rx="6"
                :fill="
                  e.depth === 0
                    ? 'var(--primary)'
                    : e.n.id === selected
                      ? 'var(--hit)'
                      : 'var(--surface)'
                "
                :stroke="selected === e.n.id ? 'var(--amber)' : 'var(--line)'"
                stroke-width="2"
              />
              <text
                v-for="(s, i) in e.lines"
                :key="i"
                x="12"
                :y="26 + i * 22"
                :font-weight="e.depth < 2 ? 600 : 400"
                :fill="e.depth ? 'var(--text)' : 'var(--bg)'"
              >
                {{ s }}
              </text>
              <text
                v-if="e.has"
                x="232"
                y="20"
                fill="var(--amber)"
                @click.stop="
                  selected = e.n.id;
                  act('fold');
                "
              >
                {{ e.n.folded ? "+" : "−" }}
              </text>
              <text
                v-if="e.n.edited || e.n.origin === 'manual'"
                x="230"
                :y="e.h - 7"
                fill="var(--amber)"
              >
                ✎
              </text>
            </g>
          </g>
        </svg>
      </div>
      <div v-if="edit" class="inspector">
        <div class="lineTools">
          <b>节点编辑</b>
          <button @click="edit = false">关闭</button>
        </div>
        <small>{{ mark(current) || "原始节点" }}</small>
        <label>
          节点标题
          <textarea
            :value="current.title"
            :disabled="current.id === 'root'"
            maxlength="520"
            @input="modify({ title: ($event.target as HTMLTextAreaElement).value })"
          />
        </label>
        <label>
          我的说明
          <textarea
            :value="current.note"
            maxlength="1000"
            @input="modify({ note: ($event.target as HTMLTextAreaElement).value })"
          />
        </label>
        <div class="lineTools">
          <button @click="act('add')">新增子节点</button>
          <button @click="act('fold')">{{ current.folded ? "展开" : "折叠" }}</button>
          <template v-if="current.id !== 'root'">
            <button @click="act('up')">上移</button>
            <button @click="act('down')">下移</button>
            <button @click="act('delete')">删除子树</button>
          </template>
        </div>
        <label v-if="current.id !== 'root'">
          移动至
          <select
            :value="current.parent"
            @change="act('move', ($event.target as HTMLSelectElement).value)"
          >
            <option v-for="p in candidates" :key="p.id" :value="p.id">
              {{ p.title.slice(0, 32) }}
            </option>
          </select>
        </label>
        <p v-if="original && current.origin === 'report'">
          原报告 · {{ original.title }}
          <button
            v-for="i in original.refs"
            v-show="!current.refs.includes(i)"
            :key="i"
            @click="cite(i)"
          >
            原引用 [{{ i }}]
          </button>
          <button @click="emit('report', current.id)">回看条目</button>
        </p>
        <div>
          关联原文
          <button v-for="i in current.refs" :key="i" @click="cite(i)">
            [{{ i }}] {{ v.stale ? "失效" : "第 " + v.refs[i - 1].page + " 页" }}
          </button>
        </div>
        <details>
          <summary>调整引用</summary>
          <label v-for="(s, i) in v.refs" :key="i">
            <input
              type="checkbox"
              :checked="current.refs.includes(i + 1)"
              :disabled="v.stale && !current.refs.includes(i + 1)"
              @change="toggleRef(i + 1)"
            />
            [{{ i + 1 }}] {{ s.group }} · p.{{ s.page }}
          </label>
        </details>
      </div>
    </div>
  </div>
</template>
