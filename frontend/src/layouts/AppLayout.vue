<script setup lang="ts">
import AppSidebar from "@/components/layout/AppSidebar.vue";
import AppHeader from "@/components/layout/AppHeader.vue";
import { useUi } from "@/stores/ui";
import { useRouter } from "vue-router";
import { onUnmounted } from "vue";
const ui = useUi();
const remove = useRouter().afterEach(() => (ui.drawer = false));
onUnmounted(remove);
</script>
<template>
  <div
    class="workspace"
    :class="{ compact: ui.collapsed, opened: ui.drawer }"
    @keydown.esc="ui.drawer = false"
  >
    <button v-if="ui.drawer" class="veil" aria-label="关闭菜单" @click="ui.drawer = false" />
    <AppSidebar />
    <div class="min-w-0 flex-1">
      <AppHeader />
      <main class="content"><RouterView /></main>
    </div>
  </div>
</template>
