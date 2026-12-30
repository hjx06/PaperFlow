<script setup lang="ts" generic="T extends Citation">
import { describe, type Citation } from "@/types/library";
defineProps<{ items: T[] }>();
defineEmits<{ open: [paper: T] }>();
</script>
<template>
  <ol class="papers">
    <li v-for="p in items" :key="p.id">
      <slot name="before" :paper="p" />
      <div class="entry">
        <button class="paperTitle" @click="$emit('open', p)">{{ p.title }}</button>
        <p>{{ describe(p) }}</p>
        <slot name="meta" :paper="p" />
      </div>
      <time>{{ p.year || "—" }}</time>
      <slot name="after" :paper="p" />
    </li>
  </ol>
</template>
