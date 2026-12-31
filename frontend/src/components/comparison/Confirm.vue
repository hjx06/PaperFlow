<script setup lang="ts">
import { computed, ref } from "vue";
import { labels, type Offer, type Detail } from "@/api/comparison";
import { source } from "./format";
const props = defineProps<{ offer: Offer; data: Detail; busy: string }>();
const emit = defineEmits<{ cancel: []; generate: [string[]] }>();
const entries = props.offer.papers.flatMap((p) => Object.entries(p.sources));
const checked = ref(entries.map(([k]) => k));
const selected = computed(() => entries.filter(([k]) => checked.value.includes(k)));
const cost = computed(() => selected.value.reduce((s, [, v]) => s + v.length, 0));
const invalid = computed(() =>
  props.offer.papers.some((p) => !Object.keys(p.sources).some((k) => checked.value.includes(k))),
);
</script>
<template>
  <section class="offer9">
    <h2>发送前核对 · {{ offer.model }}</h2>
    <p>
      {{ offer.question || "未指定关注问题" }} ·
      {{ offer.dimensions.map((d) => labels[d]).join(" / ") }}
    </p>
    <small>
      仅向 DeepSeek 发送问题、维度、题名、成员编号及勾选的完整原文和编号。不发送报告、批注或
      PDF。一次请求可能计费，10 分钟有效。
    </small>
    <div class="excerpt9">
      <section v-for="(p, i) in offer.papers" :key="p.member">
        <strong>{{ p.member }} · {{ p.title }}</strong>
        <small>
          已选 {{ Object.keys(p.sources).filter((k) => checked.includes(k)).length }} /
          {{ Object.keys(data.columns[i].sources).length }} 条 · 超预算整块跳过 · 未截断 · 已选覆盖
          {{
            new Set(
              Object.keys(p.sources)
                .filter((k) => checked.includes(k))
                .map((k) => source(data.columns, k)?.page),
            ).size
          }}
          页
        </small>
        <label v-for="(s, k) in p.sources" :key="k">
          <input v-model="checked" type="checkbox" :disabled="!!busy" :value="k" />
          [{{ k }}] 第 {{ source(data.columns, k)?.page }} 页 · {{ source(data.columns, k)?.group }}
          <blockquote>{{ s }}</blockquote>
        </label>
      </section>
    </div>
    <div class="bar9">
      <small>
        {{ checked.length }} 条 · {{ cost }} / {{ offer.budget }} 字符 · 摘录约
        {{ Math.ceil(cost * 0.75) }} Token · 输出上限 {{ offer.output }}
      </small>
      <button :disabled="!!busy" @click="emit('cancel')">取消预览</button>
      <button
        class="ink9"
        :disabled="invalid || !!busy || !data.configured"
        @click="
          emit(
            'generate',
            selected.map(([k]) => k),
          )
        "
      >
        确认发送并分析
      </button>
      <span v-if="invalid">每篇至少保留一个来源</span>
    </div>
  </section>
</template>
