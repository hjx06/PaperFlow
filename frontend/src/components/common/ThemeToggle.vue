<script setup lang="ts">
import { Moon, Sun } from "lucide-vue-next";
import { useUi } from "@/stores/ui";
import { useAuth } from "@/stores/auth";
const ui = useUi(),
  auth = useAuth();
</script>
<template>
  <button
    class="icon"
    :disabled="auth.saving"
    aria-label="切换主题"
    title="切换主题"
    @click="auth.save({ theme: ui.dark ? 'light' : 'dark' })"
  >
    <Sun v-if="ui.dark" />
    <Moon v-else />
  </button>
</template>
