<script setup lang="ts">
import { ref, computed, onMounted, watch, nextTick } from "vue";
import type { PDFDocumentProxy, PDFPageProxy } from "pdfjs-dist";
import PdfPage from "./PdfPage.vue";
const props = defineProps<{ doc: PDFDocumentProxy; pages: PDFPageProxy[]; page: number }>();
defineEmits<{ link: [dest: unknown]; jump: [page: number] }>();
type Outline = Awaited<ReturnType<PDFDocumentProxy["getOutline"]>>;
const rows = ref<{ title: string; dest: unknown; level: number }[]>([]);
const thumbs = ref(false),
  list = ref<HTMLElement>(),
  start = ref(0);
function walk(items: Outline, level = 0) {
  for (const item of items || []) {
    rows.value.push({ title: item.title, dest: item.dest, level });
    walk(item.items, level + 1);
  }
}
onMounted(async () => {
  walk(await props.doc.getOutline().catch(() => []));
  thumbs.value = !rows.value.length;
});
const windowPages = computed(() =>
  props.pages.slice(start.value, start.value + 9).map((p, i) => {
    const view = p.getViewport({ scale: 1 });
    return {
      p,
      n: start.value + i + 1,
      v: p.getViewport({ scale: Math.min(132 / view.width, 157 / view.height) }),
    };
  }),
);
watch([() => props.page, thumbs], async () => {
  await nextTick();
  if (list.value) list.value.scrollTop = (props.page - 1) * 198;
});
</script>
<template>
  <div class="contentsPane">
    <div class="row">
      <button :aria-pressed="!thumbs" @click="thumbs = false">目录</button>
      <button :aria-pressed="thumbs" @click="thumbs = true">缩略图</button>
    </div>
    <template v-if="!thumbs">
      <p v-if="!rows.length">未嵌入目录，可使用缩略图或页码跳转。</p>
      <button
        v-for="(row, i) in rows"
        :key="i"
        :disabled="!row.dest"
        class="chapter"
        :style="{ paddingLeft: Math.min(5, row.level) * 14 + 'px' }"
        @click="$emit('link', row.dest)"
      >
        {{ row.title }}
      </button>
    </template>
    <div
      v-else
      ref="list"
      class="thumbList"
      @scroll="start = Math.max(0, Math.floor(list!.scrollTop / 198) - 1)"
    >
      <div :style="{ height: pages.length * 198 + 'px', position: 'relative' }">
        <button
          v-for="r in windowPages"
          :key="r.n"
          class="thumb"
          :style="{ top: (r.n - 1) * 198 + 'px' }"
          :aria-current="page === r.n"
          @click="$emit('jump', r.n)"
        >
          <div :style="{ width: r.v.width + 'px', height: r.v.height + 'px' }">
            <PdfPage :page="r.p" :view="r.v" :hits="[]" :marks="[]" :selected="0" thumb />
          </div>
          第 {{ r.n }} 页
        </button>
      </div>
    </div>
  </div>
</template>
