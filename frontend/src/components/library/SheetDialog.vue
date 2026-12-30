<script setup lang="ts">
import { onMounted, onBeforeUnmount, ref } from "vue";
import { X } from "lucide-vue-next";
defineProps<{ title: string; side?: boolean }>();
const emit = defineEmits<{ close: [] }>();
const el = ref<HTMLDialogElement>();
let trigger: HTMLElement | null;
onMounted(() => {
  trigger = document.activeElement as HTMLElement;
  el.value?.showModal();
});
onBeforeUnmount(() => {
  el.value?.close();
  trigger?.focus({ preventScroll: true });
});
</script>
<template>
  <Teleport to="body">
    <dialog
      ref="el"
      :class="['sheet', { side }]"
      :aria-label="title"
      @cancel.prevent="emit('close')"
      @click.self="emit('close')"
    >
      <div>
        <header class="row justify-between">
          <h2>{{ title }}</h2>
          <button type="button" class="icon" aria-label="关闭" @click="emit('close')"><X /></button>
        </header>
        <slot />
      </div>
    </dialog>
  </Teleport>
</template>
