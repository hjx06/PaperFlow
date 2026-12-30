<script setup lang="ts">
import { Moon, Sun } from "lucide-vue-next";
import { useUi } from "@/stores/ui";
const ui = useUi();
</script>
<template>
  <button class="icon" aria-label="切换主题" title="切换主题" @click="ui.dark = !ui.dark">
    <Sun v-if="ui.dark" />
    <Moon v-else />
  </button>
</template>
