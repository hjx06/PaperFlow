<script setup lang="ts">
import BrandLink from "@/components/common/BrandLink.vue";
import { pages } from "@/router";
import { useUi } from "@/stores/ui";
import { useLibrary } from "@/stores/library";
const lib = useLibrary();
import { BookOpenText, FileUp, PanelLeftClose, PanelLeftOpen, X } from "lucide-vue-next";
import { useAuth } from "@/stores/auth";
import UserAvatar from "@/components/common/UserAvatar.vue";
const ui = useUi(),
  auth = useAuth();
</script>
<template>
  <aside>
    <div class="sideTop">
      <BrandLink />
      <button class="icon mobile" aria-label="关闭导航" @click="ui.drawer = false">
        <X />
      </button>
    </div>
    <button
      v-if="$route.path !== '/dashboard'"
      class="fold importSide"
      aria-label="导入 PDF"
      @click="
        ui.drawer = false;
        lib.open();
      "
    >
      <FileUp />
      <span>{{ lib.running ? "导入中" : "导入 PDF" }}</span>
    </button>
    <nav>
      <template v-for="[path, title, icon] in pages.slice(0, auth.admin ? 11 : 10)" :key="path">
        <RouterLink
          v-if="path === 'comparison'"
          to="/review"
          title="论文精读"
          aria-label="论文精读"
        >
          <BookOpenText />
          <span>论文精读</span>
        </RouterLink>
        <hr v-if="['favorites', 'settings'].includes(path)" />
        <RouterLink
          :to="'/' + path"
          :title="title"
          :class="{ 'router-link-active': path === 'admin' && $route.path.startsWith('/admin/') }"
          :aria-label="title"
        >
          <component :is="icon" />
          <span>{{ title }}</span>
        </RouterLink>
      </template>
    </nav>
    <RouterLink v-if="auth.user" to="/settings" class="sideAccount row">
      <UserAvatar :user="auth.user" />
      <span class="truncate">{{ auth.user.nickname || auth.user.username }}</span>
    </RouterLink>
    <button class="fold" aria-label="折叠或展开导航" @click="ui.collapsed = !ui.collapsed">
      <PanelLeftOpen v-if="ui.collapsed" />
      <PanelLeftClose v-else />
      <span>折叠导航</span>
    </button>
  </aside>
</template>
