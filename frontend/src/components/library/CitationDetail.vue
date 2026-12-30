<script setup lang="ts">
import { describe, type Citation } from "@/types/library";
defineProps<{ paper: Citation }>();
</script>
<template>
  <div class="citation">
    <h3>{{ paper.title }}</h3>
    <p>{{ describe(paper) }} · {{ paper.year || "年份待补充" }}</p>
    <a
      v-if="paper.source"
      class="link"
      :href="paper.source"
      target="_blank"
      rel="noopener noreferrer"
    >
      ACL Anthology ↗
    </a>
    <a
      v-if="paper.doi"
      class="link"
      :href="'https://doi.org/' + encodeURI(paper.doi)"
      target="_blank"
      rel="noopener noreferrer"
    >
      DOI {{ paper.doi }} ↗
    </a>
  </div>
</template>
