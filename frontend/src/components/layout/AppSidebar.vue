<script setup lang="ts">
import BrandLink from "@/components/common/BrandLink.vue";
import { pages } from "@/router";
import { useUi } from "@/stores/ui";
import { PanelLeftClose, PanelLeftOpen, X } from "lucide-vue-next";
const ui = useUi();
</script>
<template>
  <aside>
    <div class="sideTop">
      <BrandLink />
      <button class="icon mobile" aria-label="关闭导航" @click="ui.drawer = false">
        <X />
      </button>
    </div>
    <nav>
      <template v-for="[path, title, icon] in pages.slice(0, 9)" :key="path">
        <hr v-if="['favorites', 'settings'].includes(path)" />
        <RouterLink :to="'/' + path" :title="title" :aria-label="title">
          <component :is="icon" />
          <span>{{ title }}</span>
        </RouterLink>
      </template>
    </nav>
    <button class="fold" aria-label="折叠或展开导航" @click="ui.collapsed = !ui.collapsed">
      <PanelLeftOpen v-if="ui.collapsed" />
      <PanelLeftClose v-else />
      <span>折叠导航</span>
    </button>
  </aside>
</template>
