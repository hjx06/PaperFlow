<script setup lang="ts">
import { computed, ref } from "vue";
import { request } from "@/api/http";
import { labels as status, type Job } from "@/api/retrieval";
import { dims, labels, states, type Plan, type Book, type Summary } from "@/api/comparison";
import { move } from "./format";
const props = defineProps<{
  books: Book[];
  history: Summary[];
  page: number;
  more: boolean;
  initial: Plan;
  busy: string;
  signal: AbortSignal;
}>();
const emit = defineEmits<{
  create: [Plan];
  page: [number];
  remove: [number];
  reload: [];
  error: [string];
}>();
const plan = ref(JSON.parse(JSON.stringify(props.initial)) as Plan);
const find = ref(""),
  folder = ref(""),
  building = ref(false);
const chosen = computed(() =>
  plan.value.members.map((m) => props.books.find((b) => b.id === m.paper_id)),
);
const missing = computed(() =>
  !plan.value.dimensions.length
    ? "至少选择一个维度"
    : plan.value.members.length < 2 || plan.value.members.length > 4
      ? "请选择 2 至 4 篇论文"
      : new Set(plan.value.members.map((m) => m.paper_id)).size !== plan.value.members.length
        ? "同一篇论文不能重复加入"
        : chosen.value.some((b) => !b)
          ? "存在不可访问的文献，请移除或替换"
          : chosen.value.some((b) => !b?.version)
            ? "请先建库，无文字页需更换文字版 PDF"
            : plan.value.members.some(
                  (m, i) => m.review_id && !chosen.value[i]?.reviews.includes(m.review_id),
                )
              ? "所选报告已失效，请明确重选"
              : "",
);
const available = computed(() =>
  props.books.filter(
    (b) =>
      (!folder.value || folder.value === b.folder) &&
      [b.title, b.authors, b.year]
        .join(" ")
        .toLowerCase()
        .includes(find.value.trim().toLowerCase()),
  ),
);
function select(b: Book) {
  const a = plan.value.members,
    i = a.findIndex((m) => m.paper_id === b.id);
  if (i >= 0) a.splice(i, 1);
  else if (a.length < 4) a.push({ paper_id: b.id, review_id: null });
}
async function build(id: number) {
  building.value = true;
  try {
    const url = "/papers/" + id + "/index";
    await request({ url, method: "POST", signal: props.signal });
    while (!props.signal.aborted) {
      await new Promise((r) => setTimeout(r, 1500));
      const j = await request<Job>({ url, signal: props.signal });
      if (["ready", "keyword", "failed", "empty", "cancelled", "stale"].includes(j.status)) {
        emit("reload");
        break;
      }
    }
  } catch (e) {
    if (!props.signal.aborted) emit("error", (e as Error).message);
  } finally {
    building.value = false;
  }
}
</script>
<template>
  <div class="selection9">
    <section>
      <h2>
        选择文献
        <small>按勾选顺序编号</small>
      </h2>
      <div class="bar9">
        <input v-model="find" placeholder="搜索题名、作者或年份" aria-label="查找文献" />
        <select v-model="folder" aria-label="筛选文件夹">
          <option value="">全部文件夹</option>
          <option v-for="f in new Set(books.map((b) => b.folder).filter(Boolean))" :key="String(f)">
            {{ f }}
          </option>
        </select>
      </div>
      <div class="books9">
        <label v-for="b in available" :key="b.id">
          <input
            type="checkbox"
            :checked="chosen.includes(b)"
            :disabled="chosen.length >= 4 && !chosen.includes(b)"
            @change="select(b)"
          />
          <span>
            {{ b.title }}
            <small>
              #{{ b.id }} · {{ b.authors || "作者未录入" }} · {{ b.year || "年份未知" }} ·
              {{ status[b.status] }}
            </small>
          </span>
        </label>
        <p v-if="!available.length">
          没有符合条件的论文。
          <RouterLink to="/library">前往文献库</RouterLink>
        </p>
      </div>
      <h2>历史对比</h2>
      <div v-for="r in history" :key="r.id" class="entry9">
        <RouterLink :to="'/comparison/' + r.id">{{ r.title }} · V{{ r.id }}</RouterLink>
        <small>{{ states[r.state] }} · {{ r.updated.slice(0, 10) }}</small>
        <button @click="emit('remove', r.id)">删除</button>
      </div>
      <button v-if="page > 1" @click="emit('page', page - 1)">上一页</button>
      <button v-if="more" @click="emit('page', page + 1)">下一页</button>
    </section>
    <section>
      <h2>
        对比范围
        <small>{{ chosen.length }} / 4</small>
      </h2>
      <article v-for="(m, i) in plan.members" :key="i" class="pick9">
        <strong>{{ "ABCD"[i] }}　{{ chosen[i]?.title || "文献不可用" }}</strong>
        <small>
          #{{ m.paper_id }} · {{ chosen[i]?.authors || "作者未知" }} ·
          {{ chosen[i]?.year || "年份未知" }} · {{ status[chosen[i]?.status || "none"] }} · 索引
          {{ chosen[i]?.version || "—" }}
        </small>
        <div class="bar9">
          <select v-model="m.review_id" :aria-label="'取材 ' + i">
            <option :value="null">本地章节取材</option>
            <option v-for="v in chosen[i]?.reviews" :key="v" :value="v">精读 V{{ v }}</option>
          </select>
          <button :disabled="!i" @click="plan.members = move(plan.members, i, i - 1)">上移</button>
          <button
            :disabled="i === chosen.length - 1"
            @click="plan.members = move(plan.members, i, i + 1)"
          >
            下移
          </button>
          <button @click="plan.members.splice(i, 1)">移除</button>
          <RouterLink :to="'/reader/' + m.paper_id">阅读</RouterLink>
          <RouterLink :to="'/review/' + m.paper_id">精读</RouterLink>
          <button
            v-if="chosen[i] && !chosen[i]?.version"
            :disabled="building"
            @click="build(m.paper_id)"
          >
            {{ building ? "建库中…" : "建立索引" }}
          </button>
        </div>
      </article>
      <p v-if="!chosen.length">从文献库中勾选论文。可混用已保存的精读报告与可定位的原文候选。</p>
      <h2>关注维度</h2>
      <div class="bar9">
        <label v-for="d in dims" :key="d">
          <input v-model="plan.dimensions" type="checkbox" :value="d" />
          {{ labels[d] }}
        </label>
      </div>
      <textarea
        v-model="plan.question"
        maxlength="300"
        placeholder="关注问题（选填，最多 300 字）"
        aria-label="关注问题"
      />
      <div class="bar9">
        <button class="ink9" :disabled="!!missing || !!busy" @click="emit('create', plan)">
          建立本地矩阵
        </button>
        <small>{{ missing || "仅在本机取材，另存为独立版本。" }}</small>
      </div>
    </section>
  </div>
</template>
