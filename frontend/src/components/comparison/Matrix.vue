<script setup lang="ts">
import Capture from "@/components/writing/Capture.vue";
import { computed } from "vue";
import { labels, type Column, type Dim } from "@/api/comparison";
import { difference } from "./format";
const props = defineProps<{
  cols: Column[];
  dimensions: Dim[];
  different: boolean;
  missing: boolean;
}>();
const emit = defineEmits<{ cite: [string, string[]]; ask: [string, string[]]; move: [number] }>();
const visible = computed(() =>
  props.dimensions.filter(
    (d) =>
      (!props.different || difference(props.cols, d)) &&
      (props.missing || props.cols.every((c) => c.cells[d]?.length)),
  ),
);
</script>
<template>
  <table v-if="visible.length" class="grid9" :style="{ '--columns': cols.length }">
    <thead>
      <tr>
        <th>维度</th>
        <th v-for="(c, i) in cols" :key="c.letter">
          <button v-if="i" class="swap9" :aria-label="'左移 ' + c.letter" @click="emit('move', i)">
            ← 左移
          </button>
          <b>{{ c.letter }}</b>
          <span :title="c.title">{{ c.title }}</span>
          <small>
            {{ [c.authors, c.year].filter(Boolean).join(" · ") }}　{{
              Object.keys(c.sources).length
            }}
            条证据
          </small>
          <small v-if="c.stale">来源已失效，请重新取证</small>
          <template v-else>
            <RouterLink v-if="c.review_id" :to="'/review/' + c.paper_id + '?v=' + c.review_id">
              打开精读
            </RouterLink>
            <small v-else>原文候选</small>
            <details>
              <summary>来源详情</summary>
              {{ c.title }}　文献 #{{ c.paper_id }}
              <span v-if="c.review_id">精读记录 #{{ c.review_id }}</span>
              <small>
                索引 {{ c.version }} · {{ c.mode === "hybrid" ? "混合" : "仅关键词" }} ·
                {{ Object.keys(c.sources).length }} 条
              </small>

              <button
                v-for="(s, k) in c.sources"
                :key="k"
                @click="emit('cite', k, Object.keys(c.sources))"
              >
                [{{ k }}] p.{{ s.page }}
              </button>
            </details>
            <details v-if="c.gaps.length">
              <summary>证据缺口</summary>
              {{ c.gaps.join("、") }}
            </details>
          </template>
        </th>
      </tr>
    </thead>
    <tbody>
      <tr v-for="d in visible" :key="d">
        <th>
          {{ labels[d] }}
          <button
            @click="
              emit(
                'ask',
                labels[d],
                cols.filter((c) => !c.stale).map((c) => c.letter),
              )
            "
          >
            继续追问
          </button>
        </th>
        <td v-for="c in cols" :key="c.letter" :data-paper="c.letter + ' · ' + c.title">
          <span v-if="!c.cells[d]?.length">{{ c.stale ? "引用失效" : "所选证据未覆盖" }}</span>
          <template v-for="(item, j) in c.cells[d]" :key="j">
            <component :is="j ? 'details' : 'div'" class="claim9">
              <summary v-if="j">
                {{ item.kind === c.cells[d]?.[j - 1]?.kind ? "" : item.kind + " · " }}
                {{ item.text.slice(0, 32) }}…
              </summary>
              <small v-else>{{ item.kind }}</small>
              <details v-if="item.text.length > 168">
                <summary>{{ item.text.slice(0, 145) }}… 展开</summary>
                {{ item.text }}
              </details>
              <span v-else>{{ item.text }}</span>
              <button
                v-for="k in item.refs"
                :key="k"
                class="ref9"
                :data-source="k"
                @click="emit('cite', k, item.refs)"
              >
                [{{ k }}]
              </button>
              <Capture :codes="item.refs" :summary="item.kind === '原文候选' ? '' : item.text" />
            </component>
          </template>
        </td>
      </tr>
    </tbody>
  </table>
  <p v-else>当前筛选没有可显示的维度，请清除筛选。</p>
</template>
