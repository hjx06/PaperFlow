import { defineStore } from "pinia";
import type { Mode } from "@/api/retrieval";
export const useRetrieval = defineStore("retrieval", {
  state: () => ({
    query: "",
    ids: [] as number[],
    range: "all",
    folder: 0,
    mode: "hybrid" as Mode,
    limit: 5,
    returning: false,
  }),
  actions: {
    choose(ids: number[]) {
      sessionStorage.removeItem("paperflow-back");
      this.ids = [...ids];
      this.range = ids.length ? "papers" : "all";
      this.returning = false;
    },
  },
});
