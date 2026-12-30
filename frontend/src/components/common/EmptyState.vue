<script setup lang="ts">
defineProps<{ title: string; description: string }>();
</script>
<template>
  <section class="empty panel">
    <div class="symbol"><slot name="icon" /></div>
    <h2>{{ title }}</h2>
    <p>{{ description }}</p>
    <slot />
  </section>
</template>
