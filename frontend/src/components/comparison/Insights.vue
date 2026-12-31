<script setup lang="ts">
import Capture from "@/components/writing/Capture.vue";
import { risk } from "@/components/writing/structure";
import { labels, type Detail } from "@/api/comparison";
defineProps<{ data: Detail }>();
const emit = defineEmits<{ cite: [string, string[]]; ask: [string, string[]] }>();
</script>
<template>
  <section class="insights9">
    <p v-if="data.columns.some((c) => c.stale)">
      存在已失效来源，综合分析暂停显示。请更换成员或重新取证。
    </p>
    <p v-else-if="!data.analysis.length">
      分析尚未发布。核对拟发送的原文后，可确认生成；已有本地矩阵会保留。
    </p>
    <p v-else>模型归纳 · 请逐项核对原文，数值可比性以实验指标页为准。</p>
    <article v-for="(f, i) in data.analysis" :key="i">
      <h2>{{ f.kind }}　{{ f.dimension ? labels[f.dimension] : "" }}</h2>
      <p v-for="p in f.parts" :key="p.member">
        <b>{{ p.member }}</b>
        　{{ p.text }}
        <small v-if="risk(p.text)">{{ risk(p.text) }}</small>
        <Capture :codes="p.refs" :summary="p.text" />
        <button v-for="k in p.refs" :key="k" :data-source="k" @click="emit('cite', k, p.refs)">
          [{{ k }}]
        </button>
      </p>
      <p v-if="f.question">{{ f.question }}</p>
      <button
        @click="
          emit(
            'ask',
            f.question || f.kind + (f.dimension ? labels[f.dimension] : ''),
            f.parts.length ? f.parts.map((p) => p.member) : data.columns.map((c) => c.letter),
          )
        "
      >
        继续追问
      </button>
    </article>
  </section>
</template>
