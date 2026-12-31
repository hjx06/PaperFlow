<script setup lang="ts">
import { computed, ref, onBeforeUnmount, onMounted, watch, nextTick } from "vue";
import { TextLayer, type PDFPageProxy, type PageViewport, type RenderTask } from "pdfjs-dist";
import type { Mark, Rect } from "@/api/reader";
import type { Hit } from "./find";
import { styleBox, selectionRects } from "./location";
const props = defineProps<{
  page: PDFPageProxy;
  view: PageViewport;
  marks: Mark[];
  source?: Rect[];
  selected: number;
  hits: Hit[];
  current?: Hit;
  thumb?: boolean;
}>();
const emit = defineEmits<{
  ready: [];
  link: [dest: unknown];
  focusMark: [id: number];
  found: [r: Rect];
  failed: [];
}>();
const canvas = ref<HTMLCanvasElement>(),
  text = ref<HTMLElement>(),
  done = ref(false),
  failed = ref(false),
  empty = ref(false);
let task: RenderTask | undefined,
  layer: TextLayer | undefined,
  dead = false;
const links = ref<{ rect: Rect; dest?: unknown; url?: string }[]>([]);
const boxes = ref<{ r: Rect; current: boolean }[]>([]);
const marks = computed(() => props.marks.flatMap((m) => m.rects.map((r) => ({ r, m }))));
function drawHits() {
  boxes.value = [];
  if (!layer || !text.value || !done.value || props.thumb) return;
  const spans = layer.textDivs;
  let offset = 0,
    i = 0;
  const result: typeof boxes.value = [];
  for (const span of spans) {
    const node = span.firstChild;
    if (!node) continue;
    const end = offset + (node.textContent?.length || 0);
    while (i < props.hits.length && props.hits[i].end <= offset) i++;
    for (let j = i; j < props.hits.length && props.hits[j].start < end; j++) {
      const hit = props.hits[j],
        range = new Range();
      range.setStart(node, Math.max(0, hit.start - offset));
      range.setEnd(node, Math.min(end, hit.end) - offset);
      for (const r of selectionRects(range, text.value, props.view))
        result.push({ r, current: hit === props.current });
    }
    offset = end;
  }
  boxes.value = result;
  const match = result.find((b) => b.current);
  if (match) emit("found", match.r);
}
watch(() => props.current, drawHits);
onMounted(async () => {
  const { page, view: v, thumb } = props;
  const c = canvas.value!;
  const ratio = Math.min(
    thumb ? 1.5 : devicePixelRatio,
    Math.sqrt(9000000 / (v.width * v.height)),
    8192 / Math.max(v.width, v.height),
  );
  c.width = Math.max(1, Math.round(v.width * ratio));
  c.height = Math.max(1, Math.round(v.height * ratio));
  try {
    task = page.render({
      canvas: c,
      viewport: v,
      transform: [c.width / v.width, 0, 0, c.height / v.height, 0, 0],
    });
    if (thumb) {
      await task.promise;
      return;
    }
    const [, source] = await Promise.all([task.promise, page.getTextContent()]);
    if (dead) return;
    empty.value = !source.items.some((x) => "str" in x && x.str.trim());
    // 固定文本排版的字号，避免 Edge 在部分字号下的字宽取整随缩放改变。整个文本层统一缩放。
    layer = new TextLayer({
      container: text.value!,
      viewport: v.clone({ scale: 2 }),
      textContentSource: source,
    });
    await layer.render();
    if (dead) return;
    // 浏览器的通用衬线字体会随系统语言替换。按 PDF 文本项的实际宽度校准，
    // 分开读取和写入布局，避免每个字都触发重新排版。
    const runs = source.items.filter((item) => "str" in item);
    const spans = layer.textDivs;
    for (const span of spans) {
      const family = span.style.fontFamily;
      if (family === "serif") span.style.fontFamily = '"Times New Roman",SimSun,serif';
      if (family === "sans-serif") span.style.fontFamily = 'Arial,"Microsoft YaHei",sans-serif';
    }
    const widths = spans.map((span) => span.offsetWidth);
    spans.forEach((span, i) => {
      const run = runs[i];
      if (!run || !widths[i] || !run.str.trim()) return;
      const length = source.styles[run.fontName]?.vertical ? run.height : run.width;
      if (length > 0)
        span.style.setProperty("--scale-x", String((length * 2 * v.userUnit) / widths[i]));
    });
    done.value = true;
    await nextTick();
    drawHits();
    emit("ready");
    const list = await page.getAnnotations({ intent: "display" }).catch(() => []);
    if (dead) return;
    for (const a of list) {
      if (a.subtype !== "Link" || !a.rect) continue;
      if (a.dest) links.value.push({ rect: a.rect, dest: a.dest });
      else if (a.url && /^https?:\/\//i.test(a.url)) links.value.push({ rect: a.rect, url: a.url });
    }
  } catch {
    if (!dead) {
      failed.value = true;
      if (!thumb) emit("failed");
    }
  }
});
function click(e: MouseEvent) {
  if (!window.getSelection()?.isCollapsed) return;
  const b = text.value!.getBoundingClientRect();
  const hit = marks.value.find(({ r }) => {
    const [x, y] = props.view.convertToPdfPoint(e.clientX - b.left, e.clientY - b.top);
    return x >= r[0] && x <= r[2] && y >= r[1] && y <= r[3];
  });
  if (hit) emit("focusMark", hit.m.id);
}
onBeforeUnmount(() => {
  dead = true;
  task?.cancel();
  layer?.cancel();
  if (canvas.value) canvas.value.width = canvas.value.height = 0;
});
</script>
<template>
  <canvas ref="canvas" :class="{ painted: done }" />
  <template v-if="!thumb">
    <div class="inkLayer">
      <i
        v-for="(r, i) in source"
        :key="'a' + i"
        class="mint emphasis aiOrigin"
        :style="styleBox(view, r)"
      />
      <i
        v-for="({ r, m }, i) in marks"
        :key="i"
        :data-mark="m.id"
        :class="[m.color, { emphasis: m.id === selected }]"
        :style="styleBox(view, r)"
      />
      <i
        v-for="({ r, current: isCurrent }, i) in boxes"
        :key="'s' + i"
        :class="['match', { current: isCurrent }]"
        :style="styleBox(view, r)"
      />
    </div>
    <div
      ref="text"
      class="textLayer"
      :style="{ '--total-scale-factor': 2 * view.userUnit, scale: String(view.scale / 2) }"
      @click="click"
    />
    <template v-for="(a, i) in links" :key="i">
      <a
        v-if="a.url"
        class="pdfLink"
        :style="styleBox(view, a.rect)"
        :href="a.url"
        :title="'在新标签页访问 ' + a.url"
        target="_blank"
        rel="noopener noreferrer"
      />
      <button
        v-else
        class="pdfLink"
        :style="styleBox(view, a.rect)"
        title="跳转到文内引用"
        @click="emit('link', a.dest)"
      />
    </template>
    <small v-if="empty && done" class="noText">此页无可选文字，无法划词或检索</small>
  </template>
  <p v-if="failed" class="noText">本页加载失败</p>
</template>
