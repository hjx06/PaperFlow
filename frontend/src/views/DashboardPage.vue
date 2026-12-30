<script setup lang="ts">
import { Library, Columns3, NotebookPen, Settings, BookOpen, ArrowUpRight } from "lucide-vue-next";
import { useAuth } from "@/stores/auth";
const auth = useAuth();
const now = new Date(),
  hour = now.getHours();
const greeting = hour < 6 ? "夜深了" : hour < 12 ? "上午好" : hour < 18 ? "下午好" : "晚上好";
const links = [
  ["library", "文献库", Library],
  ["comparison", "文献对比", Columns3],
  ["notes", "科研笔记", NotebookPen],
  ["settings", "个人设置", Settings],
] as const;
</script>
<template>
  <div class="desk">
    <p class="eyebrow">
      {{ now.toLocaleDateString("zh-CN", { month: "long", day: "numeric", weekday: "long" }) }}
    </p>
    <h1>{{ greeting }}，{{ auth.user?.nickname || auth.user?.username }}</h1>
    <p>欢迎来到研析智库。先完善个人资料，选择适合你的工作区外观。</p>
    <div class="shortcuts panel">
      <RouterLink v-for="[path, title, icon] in links" :key="path" :to="'/' + path">
        <component :is="icon" />
        <div>
          <strong>{{ title }}</strong>
          <p>{{ path === "settings" ? "管理账号与偏好" : "规划中" }}</p>
        </div>
        <ArrowUpRight class="ml-auto" />
      </RouterLink>
    </div>
    <h2>最近阅读</h2>
    <section class="panel reading">
      <div class="symbol"><BookOpen /></div>
      <h3>还没有阅读记录</h3>
      <p>文献管理和阅读器正在规划中，开放后可在这里继续阅读。</p>
    </section>
    <div class="guide row">
      <Settings />
      <div>
        <h3>配置你的工作区</h3>
        <p>跟随系统切换明暗主题，或让侧边栏默认折叠。</p>
      </div>
      <RouterLink class="secondary ml-auto" to="/settings?tab=appearance">设置外观</RouterLink>
    </div>
  </div>
</template>
