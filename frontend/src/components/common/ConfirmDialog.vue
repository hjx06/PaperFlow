<script setup lang="ts">
import { ElDialog, ElButton } from "element-plus";
import "element-plus/es/components/dialog/style/css";
import "element-plus/es/components/button/style/css";
const visible = defineModel<boolean>({ required: true });
defineProps<{ title: string }>();
defineEmits<{ confirm: [] }>();
</script>
<template>
  <ElDialog v-model="visible" :title="title" width="min(400px,90vw)">
    <slot />
    <template #footer>
      <ElButton @click="visible = false">取消</ElButton>
      <ElButton
        type="primary"
        @click="
          visible = false;
          $emit('confirm');
        "
      >
        确认
      </ElButton>
    </template>
  </ElDialog>
</template>
