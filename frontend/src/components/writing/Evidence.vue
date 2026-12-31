<script setup lang="ts">
import { computed, ref } from "vue";
import type { Doc, Sources, Note } from "@/api/writing";
import { matrix, inspect } from "./evidence";
const props = defineProps<{
  doc: Doc;
  src: Sources;
  notes: Note[];
  mode: string;
  plans: { actual: number; target: number }[];
  editable: boolean;
}>();
const emit = defineEmits<{ compress: [string]; close: []; show: [string]; locate: [string] }>();
const rows = computed(() => matrix(props.doc, props.src));
const issues = computed(() => inspect(props.doc, props.src));
const theme = ref("");
const papers = computed(() => [...new Map(rows.value.map((r) => [r.s.paper_id, r.s])).values()]);
const fields = {
  method: "方法线索",
  conditions: "条件与对照",
  finding: "发现",
  limit: "限制",
  values: "原文数字与单位",
  split: "数据划分",
  denominator: "分母线索",
  metric: "评价对象",
};
</script>
<template>
  <section class="audit10" @keydown.esc="emit('close')">
    <button style="float: right" @click="emit('close')">返回正文</button>
    <template v-if="mode === 'matrix'">
      <h2>跨文献证据矩阵</h2>
      <p>
        {{ new Set(rows.map((r) => r.s.paper_id)).size }} 篇文献 · {{ rows.length }} 个不同片段　
        <select v-model="theme" aria-label="主题">
          <option value="">全部主题</option>
          <option v-for="t in new Set(rows.map((r) => r.fields.theme))" :key="t">{{ t }}</option>
        </select>
      </p>
      <details v-if="papers.length > 1" open>
        <summary>按篇对读 · 点击页码查看原文</summary>
        <div class="compareDepth">
          <div v-for="paper in papers" :key="paper.paper_id">
            <strong>{{ paper.title }}</strong>
            <template v-for="(label, k) in fields" :key="k">
              <div v-if="['method', 'conditions', 'finding', 'limit', 'denominator'].includes(k)">
                <small>{{ label }}</small>
                <button
                  v-for="row in rows.filter(
                    (r) =>
                      r.s.paper_id === paper.paper_id &&
                      r.fields[k] &&
                      (!theme || r.fields.theme === theme),
                  )"
                  :key="row.s.key"
                  :title="row.fields[k]"
                  @click="emit('show', row.s.key)"
                >
                  p.{{ row.s.page }} · {{ row.fields[k]?.slice(0, 68)
                  }}{{ (row.fields[k]?.length || 0) > 68 ? "…" : "" }}
                </button>
                <span
                  v-if="
                    !rows.some(
                      (r) =>
                        r.s.paper_id === paper.paper_id &&
                        r.fields[k] &&
                        (!theme || r.fields.theme === theme),
                    )
                  "
                >
                  待补证据
                </span>
              </div>
            </template>
          </div>
        </div>
      </details>
      <small>
        按原文词句归类，数字可能含年份与引文号。请先确认主语和实验条件。同一片段只列一次。
      </small>
      <p v-if="!rows.length || doc.refs.some((k) => !src[k])" role="alert">
        待补证据 · 缺少原文或部分来源已失效
      </p>
      <article v-for="r in rows.filter((r) => !theme || theme === r.fields.theme)" :key="r.s.key">
        <strong>{{ r.fields.theme }}　</strong>
        <button @click="emit('show', r.s.key)">{{ r.s.title }} · 第 {{ r.s.page }} 页</button>
        <small>
          {{ r.s.section }}　{{
            /abstract|摘要/i.test(r.s.section || "") ? "摘要片段，不能据此确认完整实验条件" : ""
          }}
        </small>
        <div class="facts10">
          <details v-for="(name, k) in fields" :key="k">
            <summary>
              {{ name }} · {{ r.fields[k]?.slice(0, 55) || "待补证据"
              }}{{ (r.fields[k]?.length || 0) > 55 ? "…" : "" }}
            </summary>
            {{ r.fields[k] || "未提取到对应语句，请对照原文。" }}
          </details>
        </div>
        <details>
          <summary>原文与关联笔记</summary>
          <blockquote>{{ r.s.text }}</blockquote>
          <div v-for="n in notes.filter((n) => n.refs.some((k) => r.keys.includes(k)))" :key="n.id">
            {{ n.title }}
            <p v-if="n.summary">{{ n.edited ? "人工修改" : "AI 归纳" }} · {{ n.summary }}</p>
            <small v-if="n.body">另有个人理解，默认不发送</small>
          </div>
        </details>
      </article>
    </template>
    <template v-else>
      <h2>草稿核查</h2>
      <div v-for="(b, i) in plans" :key="doc.sections[i].id">
        {{ doc.sections[i].title }} · 正文 {{ b.actual }} / 预算 {{ b.target }}
        {{ doc.language === "English" ? "词" : "字" }}
        <button
          v-if="editable && Math.abs(b.actual - b.target) > b.target * 0.15"
          @click="emit('compress', doc.sections[i].id)"
        >
          {{ b.actual > b.target ? "超出" : "还差" }} {{ Math.abs(b.actual - b.target) }} ·
          预览本节改写
        </button>
      </div>
      <small>题录存在和原文可定位不代表支持结论。逐条核对陈述与数值的可比性。</small>
      <p v-if="!issues.length">未发现规则能识别的问题，仍需核对原文。</p>
      <article v-for="(a, i) in issues" :key="i">
        <button @click="emit('locate', a.id)">{{ a.label }}　{{ a.reason }} ↗</button>
        <blockquote v-if="a.id.startsWith('para-')">
          {{ doc.sections.flatMap((s) => s.paragraphs).find((p) => "para-" + p.id === a.id)?.text }}
        </blockquote>
        {{ a.tip }}
        <div>
          <template v-for="k in a.refs" :key="k">
            <button v-if="src[k]" @click="emit('show', k)">
              {{ src[k].title }} · 第 {{ src[k].page }} 页
            </button>
            <small v-else>来源失效</small>
          </template>
        </div>
      </article>
    </template>
  </section>
</template>
