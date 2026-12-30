import { defineStore } from "pinia";
import { ref, watchEffect, computed } from "vue";
import type { Theme } from "@/types/account";
export const useUi = defineStore("ui", () => {
  const media = matchMedia("(prefers-color-scheme: dark)");
  const system = ref(media.matches);
  media.addEventListener("change", (e) => (system.value = e.matches));
  const theme = ref<Theme>(localStorage.theme || "light");
  const dark = computed(() => (theme.value === "system" ? system.value : theme.value === "dark"));
  const collapsed = ref(false),
    drawer = ref(false);
  watchEffect(() => document.documentElement.classList.toggle("dark", dark.value));
  return { theme, dark, collapsed, drawer };
});
