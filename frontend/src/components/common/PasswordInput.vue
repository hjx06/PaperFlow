<script setup lang="ts">
import { Eye, EyeOff } from "lucide-vue-next";
import { ref } from "vue";
const value = defineModel<string>({ required: true });
defineProps<{ label: string; current?: boolean }>();
const visible = ref(false);
</script>
<template>
  <div class="field">
    <label>
      {{ label }}
      <input
        v-model="value"
        :aria-label="label"
        :type="visible ? 'text' : 'password'"
        :autocomplete="current ? 'current-password' : 'new-password'"
        :placeholder="current ? '请输入密码' : '请输入' + label"
        required
        maxlength="128"
      />
    </label>
    <button
      class="icon"
      type="button"
      :aria-label="visible ? '隐藏密码' : '显示密码'"
      @click="visible = !visible"
    >
      <EyeOff v-if="visible" />
      <Eye v-else />
    </button>
  </div>
</template>
