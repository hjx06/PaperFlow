<script setup lang="ts">
import EmptyState from "@/components/common/EmptyState.vue";
import PageHeader from "@/components/common/PageHeader.vue";
</script>
<template>
  <PageHeader :title="String($route.meta.title)" />
  <EmptyState
    :title="$route.path === '/404' ? '404 · 页面不存在' : '此功能尚未接入'"
    :description="
      $route.path === '/404'
        ? '请检查访问地址，或从侧边栏选择页面。'
        : $route.meta.title + '将在后续阶段开放。'
    "
  >
    <template #icon><component :is="$route.meta.icon" /></template>
    <RouterLink class="link" to="/">返回首页</RouterLink>
  </EmptyState>
</template>
