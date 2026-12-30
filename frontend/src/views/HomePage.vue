<script setup lang="ts">
import {
  ArrowRight,
  Library,
  BookOpen,
  ScanText,
  MessagesSquare,
  Network,
  Columns3,
} from "lucide-vue-next";
import BrandLink from "@/components/common/BrandLink.vue";
import ThemeToggle from "@/components/common/ThemeToggle.vue";
import { useAuth } from "@/stores/auth";
const auth = useAuth();
const features = [
  [Library, "智能文献管理", "用分类和标签整理论文，按题录快速检索。"],
  [BookOpen, "PDF 在线阅读", "对照目录阅读，在原文上高亮、批注。"],
  [ScanText, "AI 智能精读", "梳理研究问题、方法、实验与局限。"],
  [MessagesSquare, "原文溯源问答", "从回答中的引用跳回论文对应页。"],
  [Network, "交互式思维导图", "沿着章节与论点，逐层展开研究思路。"],
  [Columns3, "多文献对比", "对照数据集、实验条件与评价指标。"],
] as const;
</script>
<template>
  <div class="home">
    <header class="landing">
      <BrandLink />
      <a href="#modules" class="wide">产品功能</a>
      <a href="#steps" class="wide">使用流程</a>
      <div class="flex-1" />
      <ThemeToggle />
      <RouterLink v-if="!auth.user" to="/login">登录</RouterLink>
      <RouterLink class="primary" :to="auth.user ? '/dashboard' : '/register'">
        {{ auth.user ? "进入工作台" : "开始使用" }}
      </RouterLink>
    </header>
    <main>
      <section class="hero">
        <div>
          <div class="eyebrow">
            <i />
            研析智库 · PAPERFLOW
          </div>
          <h1>
            读懂论文，
            <br />
            让
            <span>证据</span>
            串联起来。
          </h1>
          <p>
            从单篇研读到多篇对比，循着引用回到原文，
            <br class="wide" />
            看清每项研究的方法、条件与结论。
          </p>
          <div class="actions">
            <RouterLink class="primary" :to="auth.user ? '/dashboard' : '/register'">
              {{ auth.user ? "进入工作台" : "开始使用" }}
              <ArrowRight />
            </RouterLink>
            <RouterLink class="secondary" :to="auth.user ? '/settings' : '/login'">
              {{ auth.user ? "个人设置" : "登录工作区" }}
            </RouterLink>
          </div>
        </div>
        <img class="art" src="/folio.svg" alt="论文、批注与引用之间的关系示意" />
      </section>
      <section id="modules">
        <div class="sectionTitle">
          <h2>科研工具</h2>
          <span>功能规划 · 尚未上线</span>
        </div>
        <div class="features">
          <section v-for="[icon, title, desc] in features" :key="title">
            <component :is="icon" />
            <h3>{{ title }}</h3>
            <p>{{ desc }}</p>
          </section>
        </div>
      </section>
      <section id="steps">
        <h2>使用流程</h2>
        <div class="row">
          <span>01　创建账号</span>
          <ArrowRight />
          <span>02　设置个人偏好</span>
          <ArrowRight />
          <span>03　导入论文与研读（规划中）</span>
        </div>
      </section>
    </main>
    <footer class="row">
      <BrandLink />
      <p>研析智库 · 学术文献研读与对比分析</p>
    </footer>
  </div>
</template>
