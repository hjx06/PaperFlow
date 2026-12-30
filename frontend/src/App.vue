<script setup lang="ts">
import ImportDialog from "@/components/library/ImportDialog.vue";
import { useLibrary } from "@/stores/library";
import { useAuth } from "@/stores/auth";
const lib = useLibrary(),
  auth = useAuth();
</script>
<template>
  <RouterView
    :key="
      $route.name === 'reader'
        ? auth.user?.id + '-' + $route.fullPath
        : $route.meta.private
          ? auth.user?.id
          : $route.path
    "
  />
  <ImportDialog v-if="lib.visible && auth.user" />
</template>
