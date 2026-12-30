<script setup lang="ts">
import { ref } from "vue";
import { setGroup } from "@/api/library";
import type { Group, GroupKind } from "@/types/library";
import SheetDialog from "./SheetDialog.vue";
const props = defineProps<{ folders: Group[]; tags: Group[] }>();
const emit = defineEmits<{ close: []; changed: [kind: GroupKind, removed?: number] }>();
const kind = ref<GroupKind>("folders"),
  name = ref(""),
  active = ref<number>(),
  busy = ref(false),
  error = ref("");
function edit(row?: Group) {
  active.value = row?.id;
  name.value = row?.name || "";
  error.value = "";
}
async function submit(remove = false) {
  if (busy.value) return;
  if (remove && !confirm("确认删除该分组？文献和原文件都会保留。")) return;
  busy.value = true;
  try {
    await setGroup(kind.value, name.value.trim(), active.value, remove);
    emit("changed", kind.value, remove ? active.value : undefined);
    edit();
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    busy.value = false;
  }
}
</script>
<template>
  <SheetDialog title="管理分组" @close="emit('close')">
    <div class="row">
      <button
        v-for="(label, key) in { folders: '文件夹', tags: '标签' }"
        :key="key"
        :class="kind === key ? 'primary' : 'secondary'"
        :disabled="busy"
        @click="
          kind = key;
          edit();
        "
      >
        {{ label }}
      </button>
    </div>
    <form class="row my-4" @submit.prevent="submit()">
      <input
        v-model="name"
        required
        maxlength="64"
        placeholder="分组名称"
        aria-label="分组名称"
        :disabled="busy"
      />
      <button class="primary" :disabled="busy || !name.trim()">
        {{ active ? "保存" : "新建" }}
      </button>
      <button v-if="active" type="button" :disabled="busy" @click="edit()">取消</button>
    </form>
    <p v-if="error" role="alert">{{ error }}</p>
    <p class="hint">
      {{ kind === "folders" ? "删除文件夹后，其中的文献回到未分类。" : "删除标签只会解除关联。" }}
    </p>
    <div v-for="g in props[kind]" :key="g.id" class="groupRow row">
      <strong class="flex-1 min-w-0">{{ g.name }}</strong>
      <button class="link" :disabled="busy" @click="edit(g)">改名</button>
      <button
        class="failed"
        :disabled="busy"
        @click="
          edit(g);
          submit(true);
        "
      >
        删除
      </button>
    </div>
  </SheetDialog>
</template>
