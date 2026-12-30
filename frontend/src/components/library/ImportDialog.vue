<script setup lang="ts">
import { ref } from "vue";
import { useRouter } from "vue-router";
import { FileUp, Check, FileText } from "lucide-vue-next";

import { useLibrary } from "@/stores/library";
import { batch } from "@/api/library";
import { bytes } from "@/types/library";
import SheetDialog from "./SheetDialog.vue";
const lib = useLibrary(),
  router = useRouter(),
  picker = ref<HTMLInputElement>(),
  drag = ref(false),
  saving = ref(false);
function choose() {
  const input = picker.value;
  if (input?.files) {
    lib.add(Array.from(input.files));
    input.value = "";
  }
}
function view(id: number) {
  lib.visible = false;
  router.push({ path: "/library", query: { paper: id } });
}
async function restore(row: (typeof lib.queue)[number]) {
  if (!row.conflict || saving.value) return;
  saving.value = true;
  try {
    await batch("restore", [row.conflict.id]);
    row.id = row.conflict.id;
    row.state = "已恢复";
    row.reason = "";
    row.conflict = undefined;
    lib.revision++;
  } catch (e) {
    lib.error = (e as Error).message;
  } finally {
    saving.value = false;
  }
}
</script>
<template>
  <SheetDialog title="导入 PDF" @close="lib.visible = false">
    <p v-if="lib.error" role="alert">
      {{ lib.error }}
      <button v-if="!lib.limit" class="link" @click="lib.open">重试</button>
    </p>
    <input
      ref="picker"
      hidden
      type="file"
      multiple
      accept=".pdf,application/pdf"
      @change="choose"
    />
    <button
      class="dropzone"
      :class="{ drag }"
      :disabled="lib.running || !lib.limit"
      @click="picker?.click()"
      @dragover.prevent="drag = true"
      @dragleave="drag = false"
      @drop.prevent="
        drag = false;
        lib.add(Array.from($event.dataTransfer?.files || []));
      "
    >
      <FileUp />
      <strong>{{ lib.running ? "导入中，请稍候" : "选择 PDF 或将文件拖到这里" }}</strong>
      <small v-if="lib.limit">每批最多 10 个 · 单个不超过 {{ lib.limit }} MB</small>
      <small v-else>正在读取上传限制</small>
    </button>
    <p class="hint">读取内嵌题名、作者与页数。扫描件可保存，暂不识别图片文字。</p>
    <ul aria-live="polite">
      <li v-for="(row, i) in lib.queue" :key="i" class="queueRow row">
        <Check v-if="row.id" class="ok" />
        <FileText v-else />
        <div class="flex-1 min-w-0">
          <strong>{{ row.file.name }}</strong>
          <p :class="{ failed: row.state === '导入失败' }">
            {{ bytes(row.file.size) }} · {{ row.state }}
            {{ row.state === "上传中" ? row.progress + "%" : "" }} {{ row.reason }}
          </p>
          <progress v-if="row.state === '上传中'" :value="row.progress" max="100" />
        </div>
        <button v-if="row.state === '等待上传'" @click="row.state = '已取消'">取消</button>
        <button
          v-if="row.state === '导入失败' || row.state === '已取消'"
          class="link"
          :disabled="lib.running"
          @click="lib.retry(row)"
        >
          重试
        </button>
        <button v-if="row.conflict?.trash" class="link" :disabled="saving" @click="restore(row)">
          恢复已有文献
        </button>
        <button v-else-if="row.conflict" class="link" @click="view(row.conflict.id)">
          查看已有文献
        </button>
        <button v-else-if="row.id" class="link" @click="view(row.id)">查看题录</button>
      </li>
    </ul>
    <footer class="actions">
      <button class="secondary" @click="lib.visible = false">
        {{ lib.running ? "后台继续" : "完成" }}
      </button>
    </footer>
  </SheetDialog>
</template>
