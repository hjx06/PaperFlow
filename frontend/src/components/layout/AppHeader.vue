<script setup lang="ts">
import { Menu, Search, Upload, UserRound } from "lucide-vue-next";
import ThemeToggle from "@/components/common/ThemeToggle.vue";
import { useUi } from "@/stores/ui";
const ui = useUi();
</script>
<template>
  <header class="bar">
    <button class="icon mobile" aria-label="打开导航" @click="ui.drawer = true">
      <Menu />
    </button>
    <strong class="mr-auto">{{ $route.meta.title }}</strong>
    <button disabled title="全局搜索尚未接入" aria-label="搜索尚未接入" class="search">
      <Search />
      <span>搜索文献 · 待接入</span>
    </button>
    <button disabled title="上传文献尚未接入" aria-label="上传尚未接入" class="primary">
      <Upload />
      <span>上传文献</span>
    </button>
    <ThemeToggle />
    <RouterLink class="icon" aria-label="登录" title="登录（尚未接入）" to="/login">
      <UserRound />
    </RouterLink>
  </header>
</template>
