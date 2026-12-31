<script setup lang="ts">
import Capture from "@/components/writing/Capture.vue";
import { computed } from "vue";
import type { Column, Pair } from "@/api/comparison";
import { phrase, raw, conditions, delta } from "./format";
const props = defineProps<{
  cols: Column[];
  pairs: Pair[];
  base: string;
  comparable: boolean;
  missing: boolean;
}>();
const emit = defineEmits<{ cite: [string, string[]]; ask: [string, string[]] }>();
const visible = computed(() =>
  props.pairs.filter((p) => !props.comparable || p.state === "条件一致"),
);
const rows = computed(() =>
  Object.fromEntries(props.cols.flatMap((c) => c.rows).map((r) => [r.id, r])),
);
const headers: Record<string, string> = {
  dataset: "数据集",
  setting: "设置",
  method: "方法",
  metric: "指标",
  value: "数值",
};
</script>
<template>
  <p class="note9">
    差值按当前值减基准值计算。百分数相减用百分点表示，差值不代表统计显著性。实验行与引用编号分开显示。
  </p>
  <table v-if="visible.length" class="pairs9">
    <thead>
      <tr>
        <th>实验行</th>
        <th>条件判断</th>
        <th>判断依据</th>
        <th>相对 {{ base }}</th>
      </tr>
    </thead>
    <tbody>
      <tr v-for="p in visible" :key="p.left + p.right">
        <td>
          <div v-for="key in [p.left, p.right]" :key="key">
            <strong>{{ key[0] }} · {{ raw(rows[key]) }}</strong>
            <small>实验行 {{ key }}</small>
            <button
              v-for="k in rows[key].refs"
              :key="k"
              :data-source="k"
              @click="emit('cite', k, rows[key].refs)"
            >
              [{{ k }}]
            </button>
          </div>
        </td>
        <td>
          <b>{{ p.state }}</b>
        </td>
        <td>
          <details>
            <summary>{{ p.reason.split("；")[0].split("（")[0] }}</summary>
            {{ p.reason }}
          </details>
        </td>
        <td>
          <strong>{{ phrase(p, base) }}</strong>
          <small v-if="p.state === '条件一致'">{{ delta(p, base) }}</small>
          <Capture
            :codes="[...new Set([...rows[p.left].refs, ...rows[p.right].refs])]"
            :summary="phrase(p, base) + ' · ' + p.reason"
          />
          <button @click="emit('ask', '实验条件和指标可比性', [p.left[0], p.right[0]])">
            继续追问
          </button>
        </td>
      </tr>
    </tbody>
  </table>
  <p v-else>当前没有满足筛选条件的跨篇实验对，请核对实验行或清除筛选。</p>
  <h2>实验原值与来源</h2>
  <template v-for="c in cols" :key="c.letter">
    <p v-if="!c.rows.length && missing && !comparable">
      {{ c.letter }} · {{ c.stale ? "来源失效" : "缺少结构化结果" }}
    </p>
    <template v-for="r in c.rows" :key="r.id">
      <article
        v-if="!comparable || visible.some((p) => p.left === r.id || p.right === r.id)"
        class="result9"
      >
        <div>
          <strong>{{ r.id }}　{{ r.method || "方法未明" }} · {{ r.metric }}　{{ raw(r) }}</strong>
          <small>
            {{ r.pending ? "待核实" : !r.normalized_unit ? "单位缺失，禁止换算" : "原文字段匹配" }}
          </small>
        </div>
        <div>
          {{ conditions(r) || "未覆盖实验条件" }}
          <button v-for="k in r.refs" :key="k" :data-source="k" @click="emit('cite', k, r.refs)">
            [{{ k }}]
          </button>
        </div>
        <p v-if="r.note">中文说明 · {{ r.note }}</p>
        <div class="bar9">
          <small v-for="(label, k) in headers" :key="k">
            {{ label }}
            <button v-for="key in r.field_refs?.[k]" :key="key" @click="emit('cite', key, r.refs)">
              [{{ key }}]
            </button>
            {{ r.field_refs?.[k]?.length ? "" : " · 待核实" }}
          </small>
        </div>
      </article>
    </template>
  </template>
</template>
