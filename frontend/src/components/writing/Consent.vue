<script setup lang="ts">
import { computed, ref } from "vue";
import type { Offer, Doc } from "@/api/writing";
const props = defineProps<{ offer: Offer; doc: Doc }>();
const emit = defineEmits<{ cancel: []; send: [string[], number[], string[]] }>();
const previous = ref<string[]>([]);
const linked = props.offer.outline[0].keys;
const checked = ref(
    props.offer.section && linked.length ? [...linked] : props.offer.items.map((s) => s.key),
  ),
  personal = ref<number[]>([]);
const papers = [...new Set(props.offer.items.map((s) => s.paper_id))];
const picked = computed(() => props.offer.items.filter((s) => checked.value.includes(s.key)));
const full = computed(() => picked.value.length === props.offer.items.length);
const scope = computed(() => papers.filter((id) => count(id) > 0));
const per = computed(() => Math.floor(props.offer.budget / Math.max(1, scope.value.length)));
const estimate = computed(
  () =>
    props.offer.target * (props.doc.language === "English" ? 1.3 : 0.8) +
    props.offer.outline.length * 96 +
    48,
);
const large = computed(() => estimate.value > props.offer.output);
function assignment(keys: string[]) {
  return (
    picked.value.flatMap((s, i) => (keys.includes(s.key) ? [i + 1] : [])).join("、") || "未指定"
  );
}

function count(id: number) {
  return picked.value
    .filter((s) => s.paper_id === id)
    .reduce((a, s) => a + Array.from(s.text).length, 0);
}
const total = computed(
  () =>
    (full.value
      ? (props.offer.previous || [])
          .filter((p) => previous.value.includes(p.id))
          .reduce((a, p) => a + Array.from(p.text).length, 0)
      : 0) +
    papers.reduce((n, p) => n + count(p), 0) +
    (full.value
      ? props.offer.personal
          .filter((n) => personal.value.includes(n.id))
          .reduce((a, b) => a + Array.from(b.body).length, 0)
      : 0),
);
</script>
<template>
  <section>
    <h2>发送前核对 · {{ offer.section ? "仅重写所选章节" : "生成整篇候选稿" }}</h2>
    <p>
      {{ doc.title }}　{{ doc.question }} · {{ doc.language }} · 约 {{ offer.target }}
      {{ doc.language === "English" ? "词" : "字" }} · {{ offer.strategy }}
    </p>
    <p v-for="(r, i) in offer.outline" :key="i">
      {{ r.title }} · {{ r.task || "按标题展开" }} · {{ r.target }}
      {{ doc.language === "English" ? "词" : "字" }} · 关联材料 {{ assignment(r.keys) }}
    </p>
    <p v-if="offer.section">
      相邻标题 ·
      {{
        Object.values(offer.neighbors).filter(Boolean).join(" / ") || "无"
      }}　只发送本节任务与所选原文，前文默认不发送。
    </p>
    <p>
      勾选文字 {{ total }} / {{ offer.budget }} 字符 · 预计输出约 {{ Math.ceil(estimate) }} /
      {{ offer.output }} Token，含结构和引用预留，非账单。
    </p>
    <p v-if="large" role="alert">预计输出过长，请缩短目标或分节改写。</p>
    <p v-if="!offer.section && scope.length !== papers.length" role="alert">
      整篇需保留每篇至少一段。
    </p>
    <p>{{ scope.length }} 篇入选 · {{ scope.length > 1 ? "多篇综合" : "单篇研读" }}</p>
    <div class="tools10">
      <button @click="emit('cancel')">取消预览</button>
      <button
        class="ink10"
        :disabled="
          !offer.configured ||
          total > offer.budget ||
          large ||
          !scope.length ||
          (!offer.section && scope.length !== papers.length) ||
          scope.some((id) => count(id) > per)
        "
        @click="
          emit(
            'send',
            picked.map((s) => s.key),
            full ? personal : [],
            full ? previous : [],
          )
        "
      >
        确认发送并生成
      </button>
      <small>{{ offer.model }} · 预计 1 次调用 · 已选 {{ total }} / {{ offer.budget }} 字符</small>
    </div>
    <p v-if="!offer.configured">未配置模型，仍可手动写作。</p>
    <small>发送以上写作要求、所选题录和原文。超限请取消部分勾选。确认后可能产生费用。</small>
    <article v-for="id in papers" :key="id">
      <h3>{{ offer.items.find((i) => i.paper_id === id)?.title }}</h3>
      <small>
        {{ offer.items.find((i) => i.paper_id === id)?.authors }}
        {{ offer.items.find((i) => i.paper_id === id)?.year }}　{{ count(id) }} / {{ per }} 字符
      </small>
      <label
        v-for="s in offer.items.filter((i) => i.paper_id === id)"
        :key="s.key"
        class="choice10"
      >
        <input v-model="checked" type="checkbox" :value="s.key" />
        {{ picked.includes(s) ? "材料 " + (picked.indexOf(s) + 1) + " · " : "" }}第 {{ s.page }} 页
        <blockquote>{{ s.text }}</blockquote>
      </label>
    </article>
    <h3 v-if="offer.previous?.length">前文衔接 · 仅发送勾选的段落，排除原文后禁用</h3>
    <label v-for="p in offer.previous" :key="p.id" class="choice10">
      <input v-model="previous" type="checkbox" :value="p.id" :disabled="!full" />
      {{ p.text }}
    </label>
    <h3 v-if="offer.personal.length">个人文字 · 默认不发送，排除原文后禁用</h3>
    <label v-for="n in offer.personal" :key="n.id">
      <input v-model="personal" type="checkbox" :value="n.id" :disabled="!full" />
      {{ n.body }}
    </label>
  </section>
</template>
