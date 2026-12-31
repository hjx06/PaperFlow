<script setup lang="ts">
import type { Info, Source } from "@/api/writing";
import { ref } from "vue";
defineProps<{ books: Source[]; readonly: boolean }>();
const model = defineModel<Record<number, Info>>({ required: true });
const edit = ref(0),
  form = ref<Info>();
const fields = {
  authors: "作者（分号分隔）",
  venue: "刊名、会议录或出版者",
  year: "年份",
  volume: "卷",
  issue: "期",
  pages: "出版页码",
  doi: "DOI",
  basis: "补录依据（必填）",
};
function begin(b: Source) {
  edit.value = b.paper_id;
  form.value = {
    ...(model.value[b.paper_id] || {
      authors: b.authors || "",
      year: String(b.year || ""),
      venue: b.venue || "",
      doi: b.doi || "",
      volume: "",
      issue: "",
      pages: "",
      basis: "",
      category: "Z",
    }),
  };
}
function info(b: Source) {
  return { ...b, ...model.value[b.paper_id] };
}
function display(b: Source) {
  const m = info(b),
    names = m.authors?.split(";").map((x) => x.trim()) || [];
  const title =
    m.title +
    "[" +
    (m.category || "Z") +
    "]" +
    (m.category === "C" && m.venue ? "//" + m.venue : "");
  const pub =
    [m.category !== "C" && m.venue, m.year, m.volume].filter(Boolean).join(", ") +
    (m.issue ? "(" + m.issue + ")" : "") +
    (m.pages ? ": " + m.pages : "");
  return [
    names.slice(0, 3).join(", ") + (names.length > 3 ? ", et al" : ""),
    title,
    pub,
    m.doi ? "DOI: " + m.doi : "",
  ]
    .filter(Boolean)
    .join(". ");
}
</script>
<template>
  <article v-for="(b, i) in books" :key="b.paper_id">
    [{{ i + 1 }}] {{ display(b) }}
    <small
      v-if="
        !info(b).authors ||
        !info(b).year ||
        !info(b).venue ||
        !model[b.paper_id] ||
        info(b).category === 'Z'
      "
    >
      题录待补
    </small>
    <small
      v-if="
        info(b).doi && books.some((x) => x.paper_id !== b.paper_id && info(x).doi === info(b).doi)
      "
    >
      DOI 重复，请核对
    </small>
    <small v-if="model[b.paper_id]">补录依据 · {{ model[b.paper_id].basis }}</small>
    <button v-if="!readonly" @click="begin(b)">补录题录</button>
    <form
      v-if="!readonly && edit === b.paper_id && form"
      @submit.prevent="
        model[b.paper_id] = { ...form };
        edit = 0;
      "
    >
      <select v-model="form.category">
        <option value="J">期刊</option>
        <option value="C">会议</option>
        <option value="M">专著</option>
        <option value="Z">其他或未知</option>
      </select>
      <label v-for="(name, k) in fields" :key="k">
        {{ name }}
        <input
          v-model="form[k]"
          :required="k === 'basis'"
          :pattern="k === 'year' ? '[12][0-9]{3}' : undefined"
        />
      </label>
      <button type="submit">应用到本稿</button>
      <button type="button" @click="edit = 0">取消</button>
    </form>
  </article>
</template>
