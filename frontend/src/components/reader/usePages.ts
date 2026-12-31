import {
  computed,
  ref,
  shallowReactive,
  shallowRef,
  onMounted,
  onBeforeUnmount,
  nextTick,
} from "vue";
import {
  getDocument,
  GlobalWorkerOptions,
  type PDFDocumentProxy,
  type PDFPageProxy,
} from "pdfjs-dist";
import worker from "pdfjs-dist/build/pdf.worker.min.mjs?url";
import { project } from "./location";
import type { Location, Position, Rect, reader } from "@/api/reader";
import { onBeforeRouteLeave, onBeforeRouteUpdate } from "vue-router";
GlobalWorkerOptions.workerSrc = worker;
export function usePages(api: ReturnType<typeof reader>, signal: AbortSignal) {
  const doc = shallowRef<PDFDocumentProxy>(),
    pages = shallowRef<PDFPageProxy[]>([]),
    scroller = ref<HTMLDivElement>();
  const width = ref(800),
    height = ref(700),
    zoom = ref(1),
    mode = ref<Position["mode"]>("width"),
    rotation = ref(0),
    page = ref(1),
    top = ref(0),
    dpr = ref(devicePixelRatio);
  const problem = ref(""),
    started = ref(false),
    ready = ref(false),
    saving = ref(false);
  let task: ReturnType<typeof getDocument> | undefined, observer: ResizeObserver | undefined;
  let pending: Position | undefined,
    writing: Promise<void> | undefined,
    timer: number,
    reflow = false;
  const layout = computed(() => {
    let y = 16;
    return pages.value.map((p, i) => {
      const angle = (p.rotate + rotation.value) % 360;
      const natural = p.getViewport({ scale: 1, rotation: angle });
      const fit = (width.value - (width.value < 600 ? 24 : 56)) / natural.width;
      const scale =
        mode.value === "custom"
          ? zoom.value
          : mode.value === "width"
            ? fit
            : Math.min(fit, (height.value - 32) / natural.height);
      const view = p.getViewport({ scale: Math.max(0.01, scale), rotation: angle });
      const row = { p, n: i + 1, y, view };
      y += view.height + 18;
      return row;
    });
  });
  const total = computed(() => {
    const last = layout.value.at(-1);
    return last ? last.y + Math.max(last.view.height, height.value - 32) + 16 : 0;
  });
  const contentWidth = computed(() =>
    layout.value.reduce((n, r) => Math.max(n, r.view.width + 16), width.value),
  );
  const visible = computed(() =>
    layout.value.filter(
      (r) => r.y + r.view.height > top.value - 400 && r.y < top.value + height.value + 400,
    ),
  );
  const scale = computed(() => layout.value[page.value - 1]?.view.scale || 1);
  const readyPages = shallowReactive(new Set<number>());
  function locate(y: number) {
    const probe = y + 20;
    return layout.value.find((r) => r.y + r.view.height + 9 > probe) || layout.value.at(-1);
  }
  function snapshot(): Position | undefined {
    const r = layout.value[page.value - 1];
    if (!r) return;
    return {
      page: r.n,
      position: Math.min(1, Math.max(0, (top.value + 16 - r.y) / r.view.height)),
      mode: mode.value,
      zoom: zoom.value,
      rotation: rotation.value,
    };
  }
  // 单个写入队列只保留最新一份等待中的位置，允许用户向前回读。
  async function flush() {
    clearTimeout(timer);
    if (writing) return writing;
    if (!pending || signal.aborted) return;
    writing = (async () => {
      saving.value = true;
      while (pending && !signal.aborted) {
        const value: Position = pending;
        pending = undefined;
        try {
          await api.save(value);
          problem.value = "";
        } catch {
          pending ??= value;
          problem.value = "进度未保存";
          break;
        }
      }
      saving.value = false;
    })().finally(() => {
      writing = undefined;
    });
    return writing;
  }
  function schedule(now = false) {
    if (!ready.value || signal.aborted || !readyPages.has(page.value)) return;
    pending = snapshot();
    saving.value = true;
    clearTimeout(timer);
    if (now) void flush();
    else timer = window.setTimeout(flush, 450);
  }
  function scroll() {
    const el = scroller.value;
    if (!el || reflow) return;
    top.value = el.scrollTop;
    const row = locate(top.value);
    if (row) {
      page.value = row.n;
      schedule();
    }
  }
  function move(n: number, position = 0, rect?: Rect) {
    const el = scroller.value,
      row = layout.value[n - 1];
    if (!el || !row) return;
    page.value = n;
    let y = row.y - 16 + row.view.height * position;
    if (rect) {
      const [x, t, u] = project(row.view, rect);
      y = row.y + Math.max(-16, t - height.value * 0.28);
      el.scrollLeft = (contentWidth.value - row.view.width) / 2 + (x + u - width.value) / 2;
    }
    el.scrollTop = y;
    top.value = el.scrollTop;
    schedule(true);
  }
  let pendingTarget: Location | undefined;
  function goToLocation(loc: Location) {
    if (!layout.value[loc.page - 1]) return;
    pendingTarget = loc;
    move(loc.page);
    if (readyPages.has(loc.page)) {
      move(loc.page, 0, loc.rects[0]);
      pendingTarget = undefined;
    }
  }
  function jump(n: number) {
    pendingTarget = undefined;
    move(Math.max(1, Math.min(layout.value.length, n)));
  }
  function rendered(n: number) {
    readyPages.add(n);
    if (pendingTarget?.page === n) {
      move(n, 0, pendingTarget.rects[0]);
      pendingTarget = undefined;
    }
    if (n === page.value) {
      ready.value = true;
      schedule(true);
    }
  }
  async function resize(change?: () => void) {
    const el = scroller.value;
    if (!el) return;
    const anchor = snapshot();
    reflow = true;
    change?.();
    width.value = el.clientWidth;
    height.value = el.clientHeight;
    dpr.value = devicePixelRatio;
    await nextTick();
    if (anchor) move(anchor.page, anchor.position);
    reflow = false;
  }
  function adjust(next: Position["mode"], factor?: number, turn = false) {
    return resize(() => {
      mode.value = next;
      if (factor) zoom.value = Math.min(4, Math.max(0.25, factor));
      if (turn) rotation.value = (rotation.value + 90) % 360;
    });
  }
  async function open(blob: Blob, saved: Position | null, target?: Location) {
    const data = await blob.arrayBuffer();
    if (signal.aborted) return;
    const base = new URL("/pdfjs/", location.origin).href;
    task = getDocument({
      data,
      cMapUrl: base + "cmaps/",
      cMapPacked: true,
      standardFontDataUrl: base + "standard_fonts/",
      wasmUrl: base + "wasm/",
      iccUrl: base + "iccs/",
      isEvalSupported: false,
      enableXfa: false,
      stopAtErrors: true,
    });
    const pdf = await task.promise;
    if (signal.aborted) return;
    if (saved) {
      mode.value = saved.mode;
      zoom.value = saved.zoom;
      rotation.value = saved.rotation;
    }
    const all: PDFPageProxy[] = [];
    // 预读各页的尺寸与旋转元数据，不创建离屏页面的图像和文本层。
    for (let i = 1; i <= pdf.numPages; i += 16) {
      if (signal.aborted) return;
      all.push(
        ...(await Promise.all(
          Array.from({ length: Math.min(16, pdf.numPages - i + 1) }, (_, j) => pdf.getPage(i + j)),
        )),
      );
    }
    if (signal.aborted) return;
    const wanted = target && all[target.page - 1] ? target : undefined;
    const n = wanted?.page || (saved && all[saved.page - 1] ? saved.page : 1);
    doc.value = pdf;
    page.value = n;
    pages.value = all;
    await nextTick();
    if (signal.aborted) return;
    if (wanted) goToLocation(wanted);
    else move(n, saved?.position || 0);
    started.value = true;
  }
  function visibility() {
    if (document.hidden) void flush();
  }
  const windowResize = () => void resize();
  onMounted(() => {
    const el = scroller.value!;
    width.value = el.clientWidth;
    height.value = el.clientHeight;
    observer = new ResizeObserver(() => {
      if (width.value !== el.clientWidth || height.value !== el.clientHeight) void resize();
    });
    observer.observe(el);
    document.addEventListener("visibilitychange", visibility);
    window.addEventListener("resize", windowResize);
  });
  onBeforeRouteLeave(async () => {
    await flush();
  });
  onBeforeRouteUpdate(async () => {
    await flush();
  });
  onBeforeUnmount(() => {
    clearTimeout(timer);
    observer?.disconnect();
    document.removeEventListener("visibilitychange", visibility);
    window.removeEventListener("resize", windowResize);
    void task?.destroy().catch(() => {});
  });
  return {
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
  };
}
