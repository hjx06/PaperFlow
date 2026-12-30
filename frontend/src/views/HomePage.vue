<script setup lang="ts">
import { ref, computed } from "vue";
import { Search, FileUp, ArrowUpRight } from "lucide-vue-next";
import BrandLink from "@/components/common/BrandLink.vue";
import ThemeToggle from "@/components/common/ThemeToggle.vue";
import PaperList from "@/components/library/PaperList.vue";
import CitationDetail from "@/components/library/CitationDetail.vue";
import SheetDialog from "@/components/library/SheetDialog.vue";
import { useAuth } from "@/stores/auth";
import { examples } from "@/types/examples";
import type { Citation } from "@/types/library";
const auth = useAuth(),
  q = ref(""),
  year = ref(""),
  active = ref<Citation>();
const matches = computed(() =>
  examples.filter(
    (p) =>
      (!year.value || String(p.year) === year.value) &&
      [p.title, p.authors, p.doi].join(" ").toLowerCase().includes(q.value.trim().toLowerCase()),
  ),
);
</script>
<template>
  <main class="edition">
    <header class="mast row">
      <BrandLink />
      <ThemeToggle />
      <RouterLink class="secondary" :to="auth.user ? '/dashboard' : '/login'">
        {{ auth.user ? "进入工作台" : "登录" }}
      </RouterLink>
    </header>
    <section class="intro">
      <div>
        <h1>把论文放在一起读</h1>
        <p>导入 PDF，按研究主题整理，用作者、题名或 DOI 找回文献。</p>
      </div>
      <RouterLink class="primary" to="/library?import=1">
        <FileUp />
        导入自己的 PDF
      </RouterLink>
    </section>
    <section class="sample">
      <div class="tools">
        <h2>
          示例文献库
          <small>{{ matches.length }} 篇</small>
        </h2>
        <label class="lookup">
          <Search />
          <input
            v-model="q"
            type="search"
            aria-label="搜索示例"
            placeholder="搜索题名、作者或 DOI"
          />
        </label>
        <select v-model="year" aria-label="按年份筛选">
          <option value="">全部年份</option>
          <option>2026</option>
          <option>2025</option>
        </select>
      </div>
      <PaperList v-if="matches.length" :items="matches" @open="active = $event">
        <template #before="{ paper }">
          <span class="ordinal">0{{ paper.id }}</span>
        </template>
        <template #after="{ paper }">
          <a
            class="link icon"
            :href="paper.source"
            title="在 ACL Anthology 查看来源"
            :aria-label="'查看来源 ' + paper.title"
            target="_blank"
            rel="noopener noreferrer"
          >
            <ArrowUpRight />
          </a>
        </template>
      </PaperList>
      <div v-else class="blank">
        未找到匹配的示例文献。
        <button
          class="link"
          @click="
            q = '';
            year = '';
          "
        >
          清除筛选
        </button>
      </div>
      <footer>
        题录来源 ·
        <a href="https://aclanthology.org/" class="link" target="_blank" rel="noopener noreferrer">
          ACL Anthology ↗
        </a>
      </footer>
    </section>
    <SheetDialog v-if="active" title="示例题录" @close="active = undefined">
      <CitationDetail :paper="active" />
    </SheetDialog>
  </main>
</template>
