import { defineStore } from "pinia";
import { ref, watch } from "vue";
export const useUi = defineStore("ui", () => {
  const dark = ref(localStorage.theme === "dark");
  const collapsed = ref(false);
  const drawer = ref(false);
  watch(
    dark,
    (value) => {
      document.documentElement.classList.toggle("dark", value);
      localStorage.theme = value ? "dark" : "light";
    },
    { immediate: true },
  );
  return { dark, collapsed, drawer };
});
