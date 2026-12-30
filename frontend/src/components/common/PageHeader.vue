<script setup lang="ts">
defineProps<{ title: string }>();
</script>
<template>
  <div class="pageTitle">
    <h1>{{ title }}</h1>
    <slot />
  </div>
</template>
