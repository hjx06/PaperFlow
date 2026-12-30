<script setup lang="ts">
import { ArrowRight, ArrowUpRight, Library, MessagesSquare, Columns3 } from "lucide-vue-next";
import ThemeToggle from "@/components/common/ThemeToggle.vue";
import BrandLink from "@/components/common/BrandLink.vue";
import FlowArt from "@/components/FlowArt.vue";
const entries = [
  {
    to: "/library",
    icon: Library,
    name: "文献管理",
    text: "归类论文，整理题录与阅读批注。",
  },
  {
    to: "/chat",
    icon: MessagesSquare,
    name: "溯源问答",
    text: "围绕论文提问，回到原文核查引用。",
  },
  {
    to: "/comparison",
    icon: Columns3,
    name: "多文献对比",
    text: "按方法、数据集与实验指标横向比较。",
  },
];
</script>
<template>
  <div class="home">
    <header class="landing">
      <BrandLink />
      <span class="cn">研析智库</span>
      <div class="flex-1" />
      <ThemeToggle />
      <RouterLink class="secondary" to="/dashboard">
        科研工作台
        <ArrowUpRight />
      </RouterLink>
    </header>
    <main>
      <section class="hero">
        <div>
          <div class="eyebrow">
            <i />
            PAPERFLOW &nbsp; / &nbsp; 研析智库
          </div>
          <h1>
            读懂论文，
            <br />
            让
            <span>证据</span>
            串联起来。
          </h1>
          <p>
            在同一个科研工作台里整理文献、追溯问答依据，
            <br class="wide" />
            对照不同研究的方法与结论。
          </p>
          <div class="actions">
            <RouterLink class="primary" to="/dashboard">
              进入工作台
              <ArrowRight />
            </RouterLink>
            <a class="secondary" href="#modules">浏览功能</a>
          </div>
        </div>
        <FlowArt />
      </section>
      <section id="modules">
        <div class="sectionTitle">
          <h2>科研工具</h2>
          <span>规划中 · 尚未接入</span>
        </div>
        <div class="entries">
          <RouterLink v-for="item in entries" :key="item.to" :to="item.to">
            <div>
              <component :is="item.icon" />
              <strong>{{ item.name }}</strong>
              <ArrowUpRight class="ml-auto" />
            </div>
            <p>{{ item.text }}</p>
          </RouterLink>
        </div>
      </section>
    </main>
  </div>
</template>
