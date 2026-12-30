<script setup lang="ts">
import { onBeforeUnmount, ref } from "vue";
import type { Edit, Group, Paper } from "@/types/library";
import { bytes } from "@/types/library";
import * as api from "@/api/library";
import SheetDialog from "./SheetDialog.vue";
import CitationDetail from "./CitationDetail.vue";
const props = defineProps<{ id: number; folders: Group[]; tags: Group[] }>();
const emit = defineEmits<{ close: []; saved: [] }>();
const ctrl = new AbortController(),
  paper = ref<Paper>(),
  form = ref<Edit>(),
  error = ref(""),
  busy = ref(false),
  year = ref("");
onBeforeUnmount(() => ctrl.abort());
async function load() {
  error.value = "";
  try {
    const p = await api.detail(props.id, ctrl.signal);
    paper.value = p;
    year.value = p.year?.toString() || "";
    const { title, authors, venue, abstract, doi, folder_id } = p;
    form.value = {
      title,
      authors,
      venue,
      abstract,
      doi,
      folder_id,
      year: p.year,
      tag_ids: p.tags.map((t) => t.id),
    };
  } catch (e) {
    error.value = (e as Error).message;
  }
}
void load();
async function run(save: boolean) {
  if (!paper.value || !form.value || busy.value) return;
  busy.value = true;
  error.value = "";
  try {
    if (save) {
      await api.modify(props.id, { ...form.value, year: Number(year.value) || null });
      emit("saved");
    } else await api.saveFile(paper.value, ctrl.signal);
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    busy.value = false;
  }
}
</script>
<template>
  <SheetDialog title="文献详情" side @close="emit('close')">
    <template v-if="paper && form">
      <CitationDetail :paper="paper" />
      <div class="groupRow row">
        <p class="flex-1 min-w-0">
          {{ paper.filename }} · {{ paper.pages }} 页 · {{ bytes(paper.size) }}
        </p>
        <RouterLink v-if="!paper.deleted_at" class="link" :to="'/reader/' + paper.id">
          阅读
        </RouterLink>
        <button class="link" @click="run(false)">下载原件</button>
      </div>
      <form v-if="!paper.deleted_at" class="stack" @submit.prevent="run(true)">
        <label>
          题名
          <textarea v-model="form.title" rows="2" required maxlength="512" />
        </label>
        <label>
          作者
          <input v-model="form.authors" maxlength="1024" />
        </label>
        <div class="row">
          <label class="w-24">
            发表年份
            <input v-model="year" inputmode="numeric" pattern="[1-9][0-9]{3}" placeholder="年份" />
          </label>
          <label class="flex-1 min-w-0">
            期刊或会议
            <input v-model="form.venue" maxlength="512" />
          </label>
        </div>
        <label>
          DOI
          <input v-model="form.doi" maxlength="255" />
        </label>
        <label>
          文件夹
          <select v-model="form.folder_id">
            <option :value="null">未分类</option>
            <option v-for="g in folders" :key="g.id" :value="g.id">{{ g.name }}</option>
          </select>
        </label>
        <fieldset v-if="tags.length">
          <legend>标签</legend>
          <label v-for="g in tags" :key="g.id" class="tagChoice">
            <input v-model="form.tag_ids" type="checkbox" :value="g.id" />
            {{ g.name }}
          </label>
        </fieldset>
        <label>
          摘要
          <textarea v-model="form.abstract" rows="4" maxlength="12000" />
        </label>
        <footer class="actions">
          <button class="primary" :disabled="busy || !form.title.trim()">保存题录</button>
        </footer>
      </form>
      <template v-else>
        <p>已移入回收站，恢复后可以编辑。</p>
        <p>{{ paper.tags.map((g) => g.name).join(" · ") }}</p>
        <p>{{ paper.abstract }}</p>
      </template>
    </template>
    <p v-else-if="!error">正在加载题录…</p>
    <p v-if="error" role="alert">
      {{ error }}
      <button v-if="!paper" @click="load">重试</button>
    </p>
  </SheetDialog>
</template>
