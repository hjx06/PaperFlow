<script setup lang="ts">
import Capture from "@/components/writing/Capture.vue";
import { computed, ref, onMounted, onBeforeUnmount, nextTick, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import {
  ArrowLeft,
  ListTree,
  ChevronLeft,
  ChevronRight,
  Minus,
  Plus,
  Search,
  Maximize,
  Minimize,
  PanelRight,
  Download,
  RotateCw,
  Ellipsis,
  X,
  Copy,
  Highlighter,
  MessageSquarePlus,
  Pencil,
  Trash2,
} from "lucide-vue-next";
import { reader, colors, type Color, type Mark, type Location, type Rect } from "@/api/reader";
import { detail, saveFile } from "@/api/library";
import type { Paper } from "@/types/library";
import { ApiError } from "@/api/http";
import { source, locationOf } from "@/api/retrieval";
import { useAuth } from "@/stores/auth";
import ThemeToggle from "@/components/common/ThemeToggle.vue";
import SelectionAssistant from "@/components/reader/SelectionAssistant.vue";
import { BookOpenText, MessagesSquare } from "lucide-vue-next";
import { actions, type Action } from "@/api/ai";
import PdfPage from "@/components/reader/PdfPage.vue";
import ContentsPane from "@/components/reader/ContentsPane.vue";
import { selectionRects } from "@/components/reader/location";
import { useFind } from "@/components/reader/find";
import { usePages } from "@/components/reader/usePages";
import "@/styles/reader.css";
const route = useRoute(),
  router = useRouter(),
  auth = useAuth(),
  id = Number(route.params.id);
const ctrl = new AbortController(),
  api = reader(id, ctrl.signal),
  paper = ref<Paper>(),
  root = ref<HTMLElement>();
const {
  doc,
  pages,
  scroller,
  scale,
  mode,
  page,
  rotation,
  visible,
  total,
  contentWidth,
  dpr,
  layout,
  started,
  ready,
  problem,
  saving,
  flush,
  open,
  scroll,
  jump,
  adjust,
  move,
  goToLocation,
  rendered,
  readyPages,
} = usePages(api, ctrl.signal);
const narrow = ref(window.innerWidth < 950),
  left = ref(false),
  right = ref(window.innerWidth >= 1250),
  more = ref(false),
  full = ref(false);
const error = ref(""),
  notice = ref(""),
  search = ref(false),
  field = ref<HTMLInputElement>(),
  pageField = ref<HTMLInputElement>();
const marks = ref<Mark[]>([]),
  selected = ref(0),
  filter = ref(""),
  notesOnly = ref(false);
const selectedText = ref<Location>(),
  popup = ref({ left: "0px", top: "0px" }),
  dialog = ref<HTMLDialogElement>();
const draft = ref(""),
  color = ref<Color>("gold"),
  editing = ref(0),
  busy = ref(false),
  failure = ref(""),
  origin = ref<Location>();
const filtered = computed(() =>
  marks.value.filter(
    (m) =>
      (!notesOnly.value || m.note) &&
      [m.note, m.quote].join(" ").toLowerCase().includes(filter.value.toLowerCase()),
  ),
);
const { query, sensitive, hits, active, status, step } = useFind(doc, (n) => {
  if (page.value !== n) jump(n);
});
let timer: number, selectionTimer: number;
function say(text: string) {
  notice.value = text;
  clearTimeout(timer);
  timer = window.setTimeout(() => (notice.value = ""), 3600);
}
function closeMobile() {
  if (narrow.value) left.value = right.value = false;
}
function toggle(side: "left" | "right") {
  if (side === "left") {
    left.value = !left.value;
    if (narrow.value) right.value = false;
  } else {
    right.value = !right.value;
    if (narrow.value) left.value = false;
  }
  more.value = false;
}
function back() {
  const prev = history.state?.back;
  if (
    typeof prev === "string" &&
    (/^\/(library|favorites|dashboard|retrieval|chat|notes|reviews)(\?|$)/.test(prev) ||
      /^\/comparison\/[1-9]\d*$/.test(prev) ||
      new RegExp("^/(review|mindmap)/" + id + "(?:[?]v=[1-9][0-9]*)?$").test(prev))
  )
    router.back();
  else router.replace("/library");
}
async function load() {
  if (!/^[1-9]\d{0,9}$/.test(String(route.params.id)) || id > 2147483647) {
    error.value = "文献编号无效";
    return;
  }
  try {
    const [file, info, position, list] = await Promise.all([
      api.content(),
      detail(id, ctrl.signal),
      api.progress(),
      api.marks(),
    ]);
    if (ctrl.signal.aborted) return;
    paper.value = info;
    marks.value = list;
    let hit: Location | undefined;
    if (route.query.proof) {
      try {
        const { api: fetchSource } = await import("@/api/writing");
        const s = await fetchSource<import("@/api/writing").Source>(
          "/research-sources/" + String(route.query.proof),
        );
        if (s.paper_id === id) hit = { page: s.page, quote: s.text, rects: s.boxes };
        else say("来源与文献不符");
      } catch {
        say("来源已失效");
      }
    } else if (route.query.evidence) {
      try {
        hit = locationOf(await source(id, String(route.query.evidence), ctrl.signal));
      } catch (e) {
        say((e as Error).message);
      }
      if (ctrl.signal.aborted) return;
    }
    const target = list.find((m) => m.id === Number(route.query.mark));
    const n = Number(route.query.page);
    if (route.query.mark && !target) say("标记不存在，已恢复阅读位置");
    if (target) selected.value = target.id;
    if (!target && route.query.page && (!Number.isInteger(n) || n < 1 || n > info.pages))
      say("页码无效，已恢复阅读位置");
    await open(
      file,
      position,
      hit ||
        target ||
        (Number.isInteger(n) && n >= 1 && n <= info.pages
          ? { page: n, rects: [], quote: "" }
          : undefined),
    );
    if (hit) {
      const loc = hit;
      const emphasize = () => {
        flash.value = loc;
        flashTimer = window.setTimeout(() => (flash.value = undefined), 6500);
      };
      if (readyPages.has(loc.page)) emphasize();
      else {
        const unwatch = watch(
          () => readyPages.has(loc.page),
          (ok) => {
            if (ok) {
              unwatch();
              emphasize();
            }
          },
        );
        ctrl.signal.addEventListener("abort", unwatch, { once: true });
      }
    }
  } catch (e) {
    if (!ctrl.signal.aborted)
      error.value =
        e instanceof ApiError ? e.message : "PDF 无法打开，请检查文件是否损坏或重新加载";
  }
}
const pageInput = ref("1");
watch(page, (n) => {
  if (document.activeElement !== pageField.value) pageInput.value = String(n);
});
function goto(n: number) {
  if (!Number.isInteger(n) || n < 1 || n > pages.value.length) say("请填写有效页码");
  else jump(n);
  pageInput.value = String(page.value);
  closeMobile();
}
async function destination(raw: unknown) {
  const pdf = doc.value;
  if (!pdf) return;
  try {
    const dest = typeof raw === "string" ? await pdf.getDestination(raw) : raw;
    if (!Array.isArray(dest)) throw Error();
    const n = (typeof dest[0] === "number" ? dest[0] : await pdf.getPageIndex(dest[0])) + 1;
    const v = layout.value[n - 1].view;
    const y = dest[1]?.name === "XYZ" ? dest[3] : dest[1]?.name === "FitH" ? dest[2] : null;
    if (typeof y === "number") {
      const x = dest[1]?.name === "XYZ" && typeof dest[2] === "number" ? dest[2] : v.viewBox[0];
      goToLocation({ page: n, rects: [[x, y, x, y]], quote: "" });
    } else goto(n);
    closeMobile();
  } catch {
    say("无法定位此目录或链接");
  }
}
function found(n: number, r: Rect) {
  if (hits.value[active.value]?.page === n) move(n, 0, r);
}
function find(show: boolean) {
  search.value = show;
  more.value = false;
  closeMobile();
  if (show)
    nextTick(() => {
      field.value?.focus();
      field.value?.select();
    });
  else query.value = "";
}
function keydown(e: KeyboardEvent) {
  if (dialog.value?.open) return;
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "f") {
    e.preventDefault();
    find(true);
  }
  if (e.key === "Escape") {
    if (selectedText.value) clearSelection();
    else if (more.value) more.value = false;
    else if (narrow.value && (left.value || right.value)) closeMobile();
    else if (search.value) find(false);
  }
}
function clearSelection() {
  selectedText.value = undefined;
  window.getSelection()?.removeAllRanges();
}
function capture() {
  if (dialog.value?.open || busy.value) return;
  const sel = window.getSelection();
  selectedText.value = undefined;
  if (!sel?.rangeCount || sel.isCollapsed) return;
  const range = sel.getRangeAt(0);
  const sheet = (node: Node) =>
    (node.nodeType === 1 ? (node as Element) : node.parentElement)?.closest<HTMLElement>(
      ".pdfSheet",
    );
  if (!scroller.value?.contains(range.commonAncestorContainer)) return;
  const a = sheet(range.startContainer),
    b = sheet(range.endContainer);
  if (!a && !b) return;
  if (a !== b || !a) {
    say("请在同一页内重新选择文字");
    return;
  }
  const n = Number(a.dataset.page),
    v = layout.value[n - 1]?.view,
    layer = a.querySelector<HTMLElement>(".textLayer");
  const quote = sel.toString().trim();
  if (!quote || !v || !layer) return;
  const rects = selectionRects(range, layer, v);
  if (!rects.length) return;
  if (rects.length > 256 || quote.length > 12000) {
    say("选区过长，请分段标记");
    return;
  }
  tools.value = false;
  selectedText.value = { page: n, rects, quote };
  const box = range.getBoundingClientRect();
  popup.value = {
    left:
      Math.max(
        6,
        Math.min(
          innerWidth - (innerWidth < 640 ? 342 : 520),
          box.left + box.width / 2 - (innerWidth < 640 ? 168 : 255),
        ),
      ) + "px",
    top:
      Math.max(
        6,
        Math.min(
          innerHeight - 108,
          box.top > 120 ? box.top - (innerWidth < 640 ? 92 : 56) : box.bottom + 10,
        ),
      ) + "px",
  };
}
function delayed() {
  clearTimeout(selectionTimer);
  selectionTimer = window.setTimeout(capture, 120);
}
async function copy() {
  try {
    await navigator.clipboard.writeText(selectedText.value!.quote);
    say("摘录已复制");
    clearSelection();
  } catch {
    say("请按 Ctrl+C 复制选区");
  }
}
const assistant = ref<InstanceType<typeof SelectionAssistant>>(),
  aiTab = ref(false),
  tools = ref(false),
  flash = ref<Location>();
let flashTimer: number;
function assist(task: Action) {
  const loc = selectedText.value;
  if (!loc) return;
  const snapshot: Location = {
    page: loc.page,
    quote: loc.quote,
    rects: loc.rects.map((r) => [...r]),
  };
  clearSelection();
  right.value = true;
  aiTab.value = true;
  if (narrow.value) left.value = false;
  assistant.value?.select(snapshot, task);
}
function locate(loc: Location) {
  closeMobile();
  clearTimeout(flashTimer);
  flash.value = undefined;
  nextTick(() => {
    goToLocation(loc);
    flash.value = loc;
    flashTimer = window.setTimeout(() => (flash.value = undefined), 3000);
  });
}
function showEditor(mark?: Mark, source?: Location, text = "") {
  origin.value = mark || source || selectedText.value;
  if (!origin.value) return;
  draft.value = mark?.note || text;
  color.value = mark?.color || color.value;
  editing.value = mark?.id || 0;
  failure.value = "";
  clearSelection();
  dialog.value?.showModal();
  nextTick(() => dialog.value?.querySelector("textarea")?.focus());
}
async function save(quick = false) {
  if (busy.value) return;
  if (quick) {
    editing.value = 0;
    origin.value = selectedText.value;
    draft.value = "";
  }
  if (!origin.value || Array.from(draft.value).length > 8000) return;
  busy.value = true;
  failure.value = "";
  const data = { color: color.value, note: draft.value };
  try {
    const result = editing.value
      ? await api.update(editing.value, data)
      : await api.create({ ...origin.value, ...data });
    marks.value = [...marks.value.filter((m) => m.id !== result.id), result].sort(
      (a, b) => a.page - b.page || a.id - b.id,
    );
    dialog.value?.close();
    clearSelection();
    focusMark(result.id, !narrow.value);
  } catch (e) {
    failure.value = (e as Error).message;
    if (quick) dialog.value?.showModal();
  } finally {
    busy.value = false;
  }
}
async function remove(m: Mark) {
  if (busy.value || !confirm("删除这条高亮及其批注？")) return;
  busy.value = true;
  try {
    await api.remove(m.id);
    marks.value = marks.value.filter((x) => x.id !== m.id);
    selected.value = 0;
  } catch (e) {
    say((e as Error).message);
  } finally {
    busy.value = false;
  }
}
function focusMark(mid: number, reveal = true) {
  aiTab.value = false;
  selected.value = mid;
  filter.value = "";
  notesOnly.value = false;
  if (!reveal) return;
  right.value = true;
  if (narrow.value) left.value = false;
  nextTick(() => document.getElementById("mark-" + mid)?.scrollIntoView({ block: "nearest" }));
}
function show(m: Mark) {
  closeMobile();
  selected.value = 0;
  nextTick(() => {
    selected.value = m.id;
    goToLocation(m);
  });
}
async function fullscreen() {
  more.value = false;
  try {
    if (document.fullscreenElement) await document.exitFullscreen();
    else await root.value?.requestFullscreen();
  } catch {
    say("浏览器不允许全屏，请检查窗口权限");
  }
}
function syncFull() {
  full.value = !!document.fullscreenElement;
}
function resize() {
  const small = innerWidth < 950;
  if (small !== narrow.value) {
    left.value = false;
    right.value = !small && innerWidth >= 1250;
    narrow.value = small;
  }
  clearSelection();
}
async function download() {
  if (paper.value)
    try {
      await saveFile(paper.value, ctrl.signal);
    } catch (e) {
      say((e as Error).message);
    }
}
watch(
  () => auth.user?.id,
  () => {
    ctrl.abort();
    clearSelection();
  },
  { flush: "sync" },
);
onMounted(() => {
  document.addEventListener("selectionchange", delayed);
  document.addEventListener("fullscreenchange", syncFull);
  window.addEventListener("keydown", keydown);
  window.addEventListener("resize", resize);
  void load();
});
onBeforeUnmount(() => {
  ctrl.abort();
  clearTimeout(timer);
  clearTimeout(flashTimer);
  clearTimeout(selectionTimer);
  document.removeEventListener("selectionchange", delayed);
  document.removeEventListener("fullscreenchange", syncFull);
  window.removeEventListener("keydown", keydown);
  window.removeEventListener("resize", resize);
  clearSelection();
});
</script>
<template>
  <main ref="root" class="reader">
    <header class="rbar">
      <button title="返回" aria-label="返回" @click="back"><ArrowLeft /></button>
      <button title="目录与缩略图" :aria-pressed="left" :disabled="!doc" @click="toggle('left')">
        <ListTree />
      </button>
      <h1 :title="paper?.title">{{ paper?.title || "文献阅读" }}</h1>
      <button title="精读" aria-label="精读" @click="router.push('/review/' + id)">
        <BookOpenText />
      </button>
      <button
        title="问这篇论文"
        aria-label="问这篇论文"
        @click="router.push({ path: '/chat', query: { papers: String(id) } })"
      >
        <MessagesSquare />
      </button>
      <div class="paging">
        <button title="上一页" :disabled="page <= 1" @click="goto(page - 1)">
          <ChevronLeft />
        </button>
        <input
          ref="pageField"
          v-model="pageInput"
          aria-label="当前页"
          inputmode="numeric"
          :disabled="!doc"
          @keydown.enter="($event.target as HTMLInputElement).blur()"
          @blur="goto(Number(pageInput))"
        />
        <span>/ {{ pages.length || "—" }}</span>
        <button title="下一页" :disabled="page >= pages.length" @click="goto(page + 1)">
          <ChevronRight />
        </button>
      </div>
      <div class="rzoom" :class="{ expanded: more }">
        <button title="缩小" :disabled="scale <= 0.25" @click="adjust('custom', scale - 0.25)">
          <Minus />
        </button>
        <select
          aria-label="缩放"
          :value="mode === 'custom' ? Math.round(scale * 100) : mode"
          @change="
            (e) => {
              const v = (e.target as HTMLSelectElement).value;
              adjust(v === 'width' || v === 'page' ? v : 'custom', Number(v) / 100);
            }
          "
        >
          <option value="width">适宽</option>
          <option value="page">适页</option>
          <option
            v-if="
              mode === 'custom' &&
              ![25, 50, 75, 100, 125, 150, 175, 200, 250, 300, 400].includes(
                Math.round(scale * 100),
              )
            "
            :value="Math.round(scale * 100)"
          >
            {{ Math.round(scale * 100) }}%
          </option>
          <option
            v-for="z in [25, 50, 75, 100, 125, 150, 175, 200, 250, 300, 400]"
            :key="z"
            :value="z"
          >
            {{ z }}%
          </option>
        </select>
        <button title="放大" :disabled="scale >= 4" @click="adjust('custom', scale + 0.25)">
          <Plus />
        </button>
        <button title="顺时针旋转" @click="adjust(mode, undefined, true)"><RotateCw /></button>
        <button :title="full ? '退出全屏' : '全屏'" @click="fullscreen">
          <Minimize v-if="full" />
          <Maximize v-else />
        </button>
        <button title="下载 PDF" :disabled="!paper" @click="download"><Download /></button>
        <ThemeToggle />
      </div>
      <button title="文内查找" :aria-pressed="search" @click="find(!search)"><Search /></button>
      <button title="批注" :aria-pressed="right" @click="toggle('right')"><PanelRight /></button>
      <button class="moreReader" title="更多操作" @click="more = !more"><Ellipsis /></button>
    </header>
    <div v-if="search" class="finder">
      <input
        ref="field"
        v-model="query"
        type="search"
        placeholder="在本文中查找"
        maxlength="256"
        @keydown.enter="step($event.shiftKey ? -1 : 1)"
      />
      <label>
        <input v-model="sensitive" type="checkbox" />
        区分大小写
      </label>
      <span aria-live="polite">
        {{ status || (hits.length ? active + 1 + " / " + hits.length : "") }}
      </span>
      <button title="上一条" :disabled="!hits.length" @click="step(-1)"><ChevronLeft /></button>
      <button title="下一条" :disabled="!hits.length" @click="step(1)"><ChevronRight /></button>
      <button title="关闭查找" @click="find(false)"><X /></button>
    </div>
    <div class="readingBody" @pointerdown="more = false">
      <button
        v-if="narrow && (left || right)"
        class="scrim"
        aria-label="关闭侧栏"
        @click="closeMobile"
      />
      <section v-if="left && doc" class="rside leftPane">
        <ContentsPane :doc="doc" :pages="pages" :page="page" @jump="goto" @link="destination" />
      </section>
      <div
        ref="scroller"
        class="scrollPDF"
        tabindex="0"
        aria-label="文献正文"
        @scroll="
          scroll();
          selectedText = undefined;
        "
      >
        <div v-if="error" class="rstate" role="alert">
          {{ error }}
          <button class="secondary" @click="$router.go(0)">重新加载</button>
        </div>
        <div v-else-if="!started" class="rstate">正在载入 PDF…</div>
        <div class="paperStack" :style="{ width: contentWidth + 'px', height: total + 'px' }">
          <div
            v-for="row in visible"
            :key="row.n"
            class="pdfSheet"
            :data-page="row.n"
            :style="{
              width: row.view.width + 'px',
              height: row.view.height + 'px',
              top: row.y + 'px',
              left: (contentWidth - row.view.width) / 2 + 'px',
            }"
          >
            <PdfPage
              :key="[row.n, row.view.scale, row.view.rotation, dpr].join('-')"
              :page="row.p"
              :view="row.view"
              :marks="marks.filter((m) => m.page === row.n)"
              :selected="selected"
              :source="flash?.page === row.n ? flash.rects : undefined"
              :hits="hits.filter((h) => h.page === row.n)"
              :current="hits[active]"
              @vue:before-unmount="readyPages.delete(row.n)"
              @ready="rendered(row.n)"
              @failed="error = '页面解析失败，请重试'"
              @focus-mark="focusMark"
              @found="found(row.n, $event)"
              @link="destination"
            />
          </div>
        </div>
      </div>
      <section v-show="right" class="rside notesPane">
        <div class="row sideTabs">
          <button :aria-pressed="!aiTab" @click="aiTab = false">
            批注
            <small>{{ marks.length }}</small>
          </button>
          <button :aria-pressed="aiTab" @click="aiTab = true">选段助手</button>
          <button class="ml-auto" title="关闭侧栏" @click="right = false"><X /></button>
        </div>
        <SelectionAssistant
          v-show="aiTab"
          :id="id"
          ref="assistant"
          :signal="ctrl.signal"
          @locate="locate"
          @save="(loc, text) => showEditor(undefined, loc, text)"
          @notice="say"
        />
        <template v-if="!aiTab">
          <input v-model="filter" type="search" placeholder="检索摘录与批注" />
          <label>
            <input v-model="notesOnly" type="checkbox" />
            只看有批注的摘录
          </label>
          <p v-if="!filtered.length">
            {{ marks.length ? "没有符合条件的标记" : "选中正文，添加高亮或批注。" }}
          </p>
          <article
            v-for="m in filtered"
            :id="'mark-' + m.id"
            :key="m.id"
            :class="[m.color, { chosen: selected === m.id }]"
          >
            <div class="row">
              <button @click="show(m)">第 {{ m.page }} 页</button>
              <button title="编辑批注" class="ml-auto" @click="showEditor(m)"><Pencil /></button>
              <button title="删除标记" @click="remove(m)"><Trash2 /></button>
            </div>
            <button class="excerpt" @click="show(m)">{{ m.quote }}</button>
            <p v-if="m.note">{{ m.note }}</p>
            <Capture kind="annotation" :parent="m.id" />
          </article>
        </template>
      </section>
    </div>
    <footer class="rfoot">
      <span>{{ paper?.filename }}</span>
      <span>{{ Math.round(scale * 100) }}% · {{ rotation }}°</span>
      <button v-if="problem" class="failed" @click="flush">{{ problem }}，重试</button>
      <span v-else>{{ saving ? "保存中…" : ready ? "进度已同步" : "正在准备" }}</span>
    </footer>
    <div v-if="selectedText" class="selectionMenu" :style="popup" @pointerdown.prevent>
      <button @click="copy">
        <Copy />
        复制
      </button>
      <button @click="save(true)">
        <Highlighter />
        高亮
      </button>
      <button @click="showEditor()">
        <MessageSquarePlus />
        写批注
      </button>
      <Capture :key="selectedText.quote" kind="selection" :selection="selectedText" :parent="id" />
      <button class="aiMore" :aria-expanded="tools" @click="tools = !tools">更多</button>
      <div class="aiSelect" :class="{ expanded: tools }">
        <button v-for="(name, key) in actions" :key="key" @click="assist(key)">{{ name }}</button>
      </div>
    </div>
    <dialog ref="dialog" class="noteDialog" @cancel="busy && $event.preventDefault()">
      <form @submit.prevent="save()">
        <h2>{{ editing ? "编辑批注" : "添加批注" }}</h2>
        <blockquote>{{ origin?.quote }}</blockquote>
        <div class="row">
          <button
            v-for="(name, c) in colors"
            :key="c"
            type="button"
            class="swatch"
            :class="c"
            :title="name"
            :aria-pressed="color === c"
            @click="color = c"
          >
            {{ color === c ? "✓" : "" }}
          </button>
        </div>
        <textarea v-model="draft" rows="5" placeholder="记录观点、疑问或研究线索"></textarea>
        <small :class="{ failed: Array.from(draft).length > 8000 }">
          {{ Array.from(draft).length }} / 8000 字
          {{ Array.from(draft).length > 8000 ? "请精简后保存" : "" }}
        </small>
        <p v-if="failure" class="failed" role="alert">{{ failure }}</p>
        <div class="row justify-end">
          <button type="button" class="secondary" :disabled="busy" @click="dialog?.close()">
            取消
          </button>
          <button class="primary" :disabled="busy || Array.from(draft).length > 8000">
            {{ busy ? "保存中…" : "保存标记" }}
          </button>
        </div>
      </form>
    </dialog>
    <div v-if="notice" class="rnotice" role="status">{{ notice }}</div>
  </main>
</template>
